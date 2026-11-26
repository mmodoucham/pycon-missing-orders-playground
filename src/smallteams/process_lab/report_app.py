"""Service-mode reporting consumes only the versioned ingestion HTTP contract."""

from http.client import HTTPConnection, HTTPException
import socket
from threading import Lock, Timer
import time
from typing import cast

from smallteams.fixtures import FIXTURE_DATES

from .http_contracts import API_VERSION, LOOPBACK, MAX_BODY, SHOPS, Response, Route, decode_json, json_object, report_route
from .store import Snapshots, coverage_payload, unavailable_report

UPSTREAM_TIMEOUT = 1.0
REPORT_FIELDS = {"schema_version", "shop_id", "order_count", "totals", "coverage", "freshness", "upstream", "memory"}


def checked_report(value: object, shop: str) -> dict[str, object]:
    """Validate the v1 response before displaying or caching it."""
    payload = json_object(value)
    if payload is None or payload.keys() != REPORT_FIELDS:
        raise ValueError("Invalid upstream report structure")
    if type(payload["schema_version"]) is not int or payload["schema_version"] != API_VERSION:
        raise ValueError("Unsupported upstream report version")
    if payload["shop_id"] != shop or payload["freshness"] != "fresh" or payload["upstream"] != "available":
        raise ValueError("Invalid upstream report identity or freshness")
    if type(payload["order_count"]) is not int or payload["order_count"] < 0 or payload["memory"] != "modeled":
        raise ValueError("Invalid upstream report metadata")
    totals = json_object(payload["totals"])
    if totals is None or any(
        day not in FIXTURE_DATES or type(total) is not int or total < 0 for day, total in totals.items()
    ):
        raise ValueError("Invalid upstream totals")
    coverage = json_object(payload["coverage"])
    if coverage is None or type(coverage.get("complete")) is not bool:
        raise ValueError("Invalid upstream coverage")
    checked = coverage.get("checked")
    if not isinstance(checked, list):
        raise ValueError("Invalid upstream checked dates")
    checked_dates = tuple(day for day in cast(list[object], checked) if isinstance(day, str) and day in totals)
    if coverage != coverage_payload(FIXTURE_DATES, checked_dates):
        raise ValueError("Invalid upstream checked dates")
    return payload


def _close_socket(connection: socket.socket) -> None:
    try:
        connection.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass


def _fetch_report(ingestion_port: int, shop: str, deadline: float) -> dict[str, object]:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("Report refresh deadline elapsed")
    connection = HTTPConnection(LOOPBACK, ingestion_port, timeout=remaining)
    try:
        connection.connect()
        sock = connection.sock
        assert sock is not None
        timer = Timer(max(0, deadline - time.monotonic()), _close_socket, args=(sock,))
        timer.daemon = True
        timer.start()
        try:
            connection.request("GET", f"/v1/report?shop_id={shop}")
            with connection.getresponse() as response:
                if response.status != 200 or response.headers.get_content_type() != "application/json":
                    raise ValueError("Ingestion report is unavailable")
                raw = response.read(MAX_BODY + 1)
                if len(raw) > MAX_BODY or time.monotonic() > deadline:
                    raise ValueError("Ingestion response exceeds the lab limits")
                return checked_report(decode_json(raw), shop)
        finally:
            timer.cancel()
    finally:
        connection.close()


def service_routes(snapshots: Snapshots, ingestion_port: int) -> Route:
    refresh_locks = {shop: Lock() for shop in SHOPS}

    def fallback(shop: str) -> Response:
        stale = snapshots.stale(shop)
        return (503, unavailable_report(shop)) if stale is None else (200, stale)

    def report(shop: str) -> Response:
        deadline = time.monotonic() + UPSTREAM_TIMEOUT
        refresh = refresh_locks[shop]
        if not refresh.acquire(timeout=UPSTREAM_TIMEOUT):
            return fallback(shop)
        try:
            try:
                fresh = _fetch_report(ingestion_port, shop, deadline)
            except (OSError, HTTPException, ValueError, RecursionError):
                return fallback(shop)
            snapshots.save(shop, fresh)
            return 200, fresh
        finally:
            refresh.release()

    def route(method: str, path: str, query: str, body: object) -> Response:
        return report_route(report, method, path, query)

    return route
