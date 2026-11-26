"""SQLite job queue with atomic claims, expiring leases and fenced writes."""

from dataclasses import dataclass
import sqlite3
import time
from uuid import uuid4

from .http_contracts import API_VERSION, ImportRequest
from .store import Store, connection, coverage_payload, init_schema

QUEUE_SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY, shop_id TEXT NOT NULL, start_date TEXT NOT NULL, end_date TEXT NOT NULL,
    request_key TEXT NOT NULL UNIQUE, status TEXT NOT NULL DEFAULT 'queued',
    attempts INTEGER NOT NULL DEFAULT 0, lease_until REAL, token TEXT
);
CREATE TABLE IF NOT EXISTS job_checked_dates (
    job_id TEXT NOT NULL, day TEXT NOT NULL, PRIMARY KEY (job_id, day)
);
CREATE TABLE IF NOT EXISTS crash_marker (id INTEGER PRIMARY KEY CHECK (id = 1), job_id TEXT NOT NULL);
"""


class DuplicateRequest(ValueError):
    """An existing request key was submitted with a different payload."""


@dataclass(frozen=True, slots=True)
class Claim:
    id: str
    token: str
    request: ImportRequest


def _request(row: sqlite3.Row) -> ImportRequest:
    return ImportRequest(row["shop_id"], row["start_date"], row["end_date"], row["request_key"])


class Queue:
    def __init__(self, store: Store) -> None:
        self.store = store
        init_schema(store.path, QUEUE_SCHEMA)

    def submit(self, request: ImportRequest) -> tuple[str, bool]:
        with connection(self.store.path, write=True) as db:
            existing = db.execute("SELECT * FROM jobs WHERE request_key = ?", (request.request_key,)).fetchone()
            if existing is not None:
                if _request(existing) != request:
                    raise DuplicateRequest("request_key is already in use with a different payload")
                return existing["id"], False
            job_id = uuid4().hex
            db.execute(
                "INSERT INTO jobs (id, shop_id, start_date, end_date, request_key) VALUES (?, ?, ?, ?, ?)",
                (job_id, request.shop_id, request.start_date, request.end_date, request.request_key),
            )
            return job_id, True

    def job(self, job_id: str) -> dict[str, object] | None:
        with connection(self.store.path) as db:
            row = db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if row is None:
                return None
            checked = tuple(
                item["day"] for item in db.execute(
                    "SELECT day FROM job_checked_dates WHERE job_id = ? ORDER BY day", (job_id,)
                )
            )
        dates = _request(row).dates
        if not checked and row["status"] == "complete":
            # Acknowledged jobs from older databases were written before progress was recorded.
            checked = dates
        return {
            "schema_version": API_VERSION, "id": job_id, "shop_id": row["shop_id"],
            "status": row["status"], "attempts": row["attempts"],
            "coverage": coverage_payload(dates, checked),
        }

    def claim(self, *, lease_seconds: float, now: float | None = None) -> Claim | None:
        with connection(self.store.path, write=True) as db:
            current = time.time() if now is None else now
            job = db.execute(
                """SELECT * FROM jobs
                   WHERE status = 'queued' OR (status = 'running' AND lease_until <= ?)
                   ORDER BY rowid LIMIT 1""",
                (current,),
            ).fetchone()
            if job is None:
                return None
            token = uuid4().hex
            db.execute(
                """UPDATE jobs SET status = 'running', attempts = attempts + 1, token = ?, lease_until = ?
                   WHERE id = ?""",
                (token, current + lease_seconds, job["id"]),
            )
            return Claim(job["id"], token, _request(job))

    def write(self, claim: Claim) -> bool:
        with connection(self.store.path, write=True) as db:
            owned = db.execute(
                "SELECT id FROM jobs WHERE id = ? AND token = ? AND status = 'running' AND lease_until > ?",
                (claim.id, claim.token, time.time()),
            ).fetchone()
            if owned is None:
                return False
            self.store.write_import(db, claim.request)
            db.executemany(
                "INSERT OR IGNORE INTO job_checked_dates VALUES (?, ?)",
                ((claim.id, day) for day in claim.request.dates),
            )
            return True

    def acknowledge(self, claim: Claim, *, now: float | None = None) -> bool:
        with connection(self.store.path, write=True) as db:
            current = time.time() if now is None else now
            cursor = db.execute(
                """UPDATE jobs SET status = 'complete', token = NULL, lease_until = NULL
                   WHERE id = ? AND token = ? AND status = 'running' AND lease_until > ?""",
                (claim.id, claim.token, current),
            )
            return cursor.rowcount == 1

    def mark_crash(self, claim: Claim) -> bool:
        """Commit the one-shot marker separately from both the orders and acknowledgement."""
        with connection(self.store.path, write=True) as db:
            cursor = db.execute("INSERT OR IGNORE INTO crash_marker VALUES (1, ?)", (claim.id,))
            return cursor.rowcount == 1
