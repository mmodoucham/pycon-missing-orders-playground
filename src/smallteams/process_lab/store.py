"""Durable synthetic orders, successful source checks and report snapshots."""

from collections.abc import Iterator
from contextlib import closing, contextmanager
import json
from pathlib import Path
import sqlite3

from smallteams.contracts import Order
from smallteams.coverage import coverage_status
from smallteams.fixtures import FIXTURES, FIXTURE_DATES
from smallteams.persistence import apply_order
from smallteams.reporting import rebuild_totals

from .http_contracts import API_VERSION, ImportRequest
from .state_files import validate_sqlite_files

ORDER_SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
    shop_id TEXT NOT NULL, source_order_id TEXT NOT NULL, source_version INTEGER NOT NULL,
    report_date TEXT NOT NULL, amount INTEGER NOT NULL, PRIMARY KEY (shop_id, source_order_id)
);
CREATE TABLE IF NOT EXISTS checked_dates (
    shop_id TEXT NOT NULL, day TEXT NOT NULL, PRIMARY KEY (shop_id, day)
);
"""
SNAPSHOT_SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshots (
    shop_id TEXT PRIMARY KEY, payload TEXT NOT NULL
);
"""


@contextmanager
def connection(path: Path, *, write: bool = False) -> Iterator[sqlite3.Connection]:
    validate_sqlite_files(path)
    db = sqlite3.connect(path, timeout=1.0)
    db.row_factory = sqlite3.Row
    try:
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield db
        db.commit()
    finally:
        db.close()


def init_schema(path: Path, schema: str) -> None:
    validate_sqlite_files(path)
    with closing(sqlite3.connect(path, timeout=1.0)) as db:
        db.executescript(f"BEGIN IMMEDIATE;\n{schema}\nCOMMIT;")


def coverage_payload(expected: tuple[str, ...], checked: tuple[str, ...]) -> dict[str, object]:
    coverage = coverage_status(expected, checked)
    return {
        "expected": list(coverage.expected), "checked": list(coverage.checked),
        "missing": list(coverage.missing), "complete": coverage.complete,
    }


def unavailable_report(shop_id: str) -> dict[str, object]:
    return {
        "schema_version": API_VERSION, "shop_id": shop_id, "order_count": None, "totals": None,
        "coverage": None, "freshness": "unavailable", "upstream": "unavailable", "memory": "modeled",
    }


class Store:
    def __init__(self, path: Path) -> None:
        self.path = path
        init_schema(path, ORDER_SCHEMA)

    @staticmethod
    def orders(db: sqlite3.Connection, shop_id: str) -> tuple[Order, ...]:
        rows = db.execute(
            """SELECT shop_id, source_order_id, source_version, report_date, amount
               FROM orders WHERE shop_id = ?""",
            (shop_id,),
        )
        return tuple(Order(*row) for row in rows)

    def write_import(self, db: sqlite3.Connection, request: ImportRequest) -> None:
        dates = request.dates
        existing = self.orders(db, request.shop_id)
        orders = existing
        for order in FIXTURES["coverage"]:
            if order.shop_id == request.shop_id and order.report_date in dates:
                orders = apply_order(orders, order)

        by_id = {order.source_order_id: order for order in existing}
        db.executemany(
            """INSERT INTO orders VALUES (?, ?, ?, ?, ?)
               ON CONFLICT (shop_id, source_order_id) DO UPDATE SET
               source_version = excluded.source_version, report_date = excluded.report_date,
               amount = excluded.amount""",
            (
                (order.shop_id, order.source_order_id, order.source_version, order.report_date, order.amount)
                for order in orders if by_id.get(order.source_order_id) != order
            ),
        )
        db.executemany("INSERT OR IGNORE INTO checked_dates VALUES (?, ?)", ((request.shop_id, day) for day in dates))

    def report(self, shop_id: str) -> dict[str, object]:
        with connection(self.path) as db:
            orders = self.orders(db, shop_id)
            checked = tuple(row[0] for row in db.execute(
                "SELECT day FROM checked_dates WHERE shop_id = ? ORDER BY day", (shop_id,)
            ))
        totals = rebuild_totals(orders)
        return {
            "schema_version": API_VERSION, "shop_id": shop_id, "order_count": len(orders),
            "totals": {**dict.fromkeys(checked, 0), **totals},
            "coverage": coverage_payload(FIXTURE_DATES, checked),
            "freshness": "fresh", "upstream": "available", "memory": "modeled",
        }


class Snapshots:
    def __init__(self, path: Path) -> None:
        self.path = path
        with connection(path, write=True) as db:
            db.execute(SNAPSHOT_SCHEMA)
            columns = {row["name"] for row in db.execute("PRAGMA table_info(snapshots)")}
            if "requested_at" in columns:
                db.execute("ALTER TABLE snapshots RENAME TO legacy_snapshots")
                db.execute(SNAPSHOT_SCHEMA)
                db.execute("INSERT INTO snapshots SELECT shop_id, payload FROM legacy_snapshots")
                db.execute("DROP TABLE legacy_snapshots")

    def save(self, shop_id: str, payload: dict[str, object]) -> None:
        with connection(self.path, write=True) as db:
            db.execute(
                """INSERT INTO snapshots VALUES (?, ?)
                   ON CONFLICT (shop_id) DO UPDATE SET payload = excluded.payload""",
                (shop_id, json.dumps(payload)),
            )

    def stale(self, shop_id: str) -> dict[str, object] | None:
        with connection(self.path) as db:
            row = db.execute("SELECT payload FROM snapshots WHERE shop_id = ?", (shop_id,)).fetchone()
        if row is None:
            return None
        snapshot: dict[str, object] = json.loads(row[0])
        return {**snapshot, "freshness": "stale", "upstream": "unavailable"}
