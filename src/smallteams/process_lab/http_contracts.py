"""Version 1 request validation and loopback HTTP transport."""

from collections.abc import Callable
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer
import json
import re
from typing import cast
from urllib.parse import parse_qs, urlsplit

from smallteams.fixtures import FIXTURE_DATES, SHOP_A, SHOP_B

LOOPBACK = "127.0.0.1"
API_VERSION = 1
MAX_BODY = 64 * 1024
SHOPS = (SHOP_A, SHOP_B)
REQUEST_FIELDS = {"schema_version", "shop_id", "start_date", "end_date", "request_key"}


class HTTPError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True, slots=True)
class ImportRequest:
    shop_id: str
    start_date: str
    end_date: str
    request_key: str

    @property
    def dates(self) -> tuple[str, ...]:
        return tuple(day for day in FIXTURE_DATES if self.start_date <= day <= self.end_date)


def shop_id(value: object) -> str:
    if isinstance(value, str) and value in SHOPS:
        return value
    raise HTTPError(400, "shop_id must be shop-a or shop-b")


def json_object(value: object) -> dict[str, object] | None:
    # A decoded JSON object always has string keys.
    return cast(dict[str, object], value) if isinstance(value, dict) else None


def parse_import(value: object) -> ImportRequest:
    payload = json_object(value)
    if payload is None or payload.keys() != REQUEST_FIELDS:
        raise HTTPError(400, "Expected only schema_version, shop_id, start_date, end_date and request_key")
    version = payload["schema_version"]
    if type(version) is not int or version != API_VERSION:
        raise HTTPError(400, "schema_version must be 1")
    shop = shop_id(payload["shop_id"])
    start, end = payload["start_date"], payload["end_date"]
    if not isinstance(start, str) or not isinstance(end, str):
        raise HTTPError(400, "Expected string dates in YYYY-MM-DD format")
    if start not in FIXTURE_DATES or end not in FIXTURE_DATES or start > end:
        raise HTTPError(400, "Date range must be ordered and within 2026-11-01 through 2026-11-30")
    key = payload["request_key"]
    if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", key):
        raise HTTPError(400, "request_key must be 1–128 letters, digits, dots, hyphens or underscores")
    return ImportRequest(shop, start, end, key)


def parse_report_query(query: str) -> str:
    try:
        values = parse_qs(query, keep_blank_values=True, strict_parsing=True, max_num_fields=1)
    except ValueError as error:
        raise HTTPError(400, "Expected a single shop_id query parameter") from error
    if values.keys() != {"shop_id"}:
        raise HTTPError(400, "Expected a single shop_id query parameter")
    return shop_id(values["shop_id"][0])


def unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON field")
        result[key] = value
    return result


def reject_constant(value: str) -> object:
    raise ValueError(f"Invalid JSON constant {value}")


def decode_json(raw: bytes) -> object:
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object, parse_constant=reject_constant)


Response = tuple[int, dict[str, object]]
Route = Callable[[str, str, str, object], Response]


def report_route(report: Callable[[str], Response], method: str, path: str, query: str) -> Response:
    if path != "/v1/report":
        raise HTTPError(404, "API route not found")
    if method != "GET":
        raise HTTPError(405, "Use GET for /v1/report")
    return report(parse_report_query(query))


class GracefulHTTPServer(ThreadingHTTPServer):
    daemon_threads = False


def make_server(port: int, route: Route, *, synchronous: bool = False) -> HTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def setup(self) -> None:
            self.request.settimeout(1.0)
            super().setup()

        def log_message(self, format: str, *args: object) -> None:
            pass

        def do_GET(self) -> None:
            self.handle_api("GET")

        def do_POST(self) -> None:
            self.handle_api("POST")

        def do_OPTIONS(self) -> None:
            self.handle_api("OPTIONS")

        def handle_api(self, method: str) -> None:
            try:
                self.check_loopback()
                target = urlsplit(self.path)
                if target.scheme or target.netloc or target.fragment:
                    raise HTTPError(400, "Use an origin-relative API path")
                body = self.read_body() if method == "POST" else None
                status, payload = route(method, target.path, target.query, body)
            except HTTPError as error:
                status, payload = error.status, {"schema_version": API_VERSION, "error": str(error)}
            except (ValueError, RecursionError):
                status, payload = 400, {"schema_version": API_VERSION, "error": "Invalid request"}
            except TimeoutError:
                status, payload = 408, {"schema_version": API_VERSION, "error": "Request body timed out"}

            response = json.dumps(payload, separators=(",", ":")).encode("utf-8")
            try:
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(response)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(response)
            except (BrokenPipeError, ConnectionResetError, TimeoutError):
                pass

        def check_loopback(self) -> None:
            hosts = self.headers.get_all("Host", [])
            origins = self.headers.get_all("Origin", [])
            allowed_hosts = {f"{LOOPBACK}:{port}", f"localhost:{port}"}
            if len(hosts) != 1 or hosts[0] not in allowed_hosts:
                raise HTTPError(403, "Host must address the loopback lab on this port")
            if origins and origins != [f"http://{hosts[0]}"]:
                raise HTTPError(403, "Origin must match the loopback lab address")

        def read_body(self) -> object:
            if self.headers.get_all("Transfer-Encoding"):
                raise HTTPError(400, "Transfer-Encoding is unsupported")
            lengths = self.headers.get_all("Content-Length", [])
            if len(lengths) != 1 or not re.fullmatch(r"[0-9]+", lengths[0]):
                raise HTTPError(400, "Supply one numeric Content-Length header")
            length_text = lengths[0].lstrip("0")
            if len(length_text) > 5 or int(length_text or "0") > MAX_BODY:
                raise HTTPError(413, "Request body exceeds 64 KiB")
            length = int(length_text or "0")
            content_types = self.headers.get_all("Content-Type", [])
            if len(content_types) != 1 or self.headers.get_content_type() != "application/json":
                raise HTTPError(415, "Content-Type must be application/json")
            body = self.rfile.read(length)
            if len(body) != length:
                raise HTTPError(400, "Incomplete request body")
            try:
                return decode_json(body)
            except (ValueError, RecursionError) as error:
                raise HTTPError(400, "Invalid JSON request body") from error

    server_type = HTTPServer if synchronous else GracefulHTTPServer
    try:
        return server_type((LOOPBACK, port), Handler)
    except OSError as error:
        raise RuntimeError(f"Cannot bind {LOOPBACK} port {port}: {error}. Choose another port or stop its owner.") from error
