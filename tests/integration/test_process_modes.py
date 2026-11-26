import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import socket
import sqlite3
import subprocess
import sys
from threading import Event, Lock, Thread
import time

import pytest

from test_learning_paths import QUICKSTART, ROOT, documented_process_commands


def free_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def eventually(read, ready, timeout=6):
    deadline = time.monotonic() + timeout
    while True:
        result = read()
        if ready(result) or time.monotonic() >= deadline:
            return result
        time.sleep(0.04)


class Lab:
    def __init__(self, root):
        self.root = root
        self.report_port = free_port()
        self.ingestion_port = free_port()
        while self.report_port == self.ingestion_port:
            self.ingestion_port = free_port()

    def command(self, *arguments):
        return [
            sys.executable, "-m", "smallteams.process_lab", *arguments,
            "--state-dir", str(self.root),
            "--report-port", str(self.report_port),
            "--ingestion-port", str(self.ingestion_port),
        ]

    def cli(self, *arguments, success=True):
        result = subprocess.run(self.command(*arguments), capture_output=True, text=True, timeout=15)
        if success:
            assert result.returncode == 0, result.stderr
        return result

    def status(self):
        return json.loads(self.cli("status").stdout)["processes"]

    def request(self, target, method, path, payload=None, headers=None):
        port = self.report_port if target == "report" else self.ingestion_port
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
        try:
            if isinstance(payload, dict):
                payload = json.dumps(payload)
                headers = {"Content-Type": "application/json", **(headers or {})}
            connection.request(method, path, payload, headers or {})
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:
            connection.close()

    def submit(self, target="report", **changes):
        return self.request(target, "POST", "/v1/imports", {
            "schema_version": 1, "shop_id": "shop-a", "start_date": "2026-11-01",
            "end_date": "2026-11-01", "request_key": "first-import", **changes,
        })

    def report(self):
        return self.request("report", "GET", "/v1/report?shop_id=shop-a")

    def complete(self, target, job_id):
        return eventually(
            lambda: self.request(target, "GET", f"/v1/imports/{job_id}")[1],
            lambda job: job["status"] == "complete",
        )


@pytest.fixture
def lab(tmp_path):
    instance = Lab(tmp_path / ".lab")
    try:
        yield instance
    finally:
        instance.cli("stop", success=False)


def test_process_quickstart_runs_with_temporary_state_and_ephemeral_ports(lab):
    assert lab.root != ROOT / ".lab"
    assert {lab.report_port, lab.ingestion_port}.isdisjoint({18080, 18081})
    commands = documented_process_commands(QUICKSTART)
    assert commands
    try:
        results = {command: json.loads(lab.cli(*command).stdout) for command in commands}
        started = results[("run", "--mode", "service")]["processes"]
        assert started.keys() == {"report", "ingestion"}
        assert all(process["running"] for process in started.values())
        assert results[("status",)]["processes"] == started
        assert lab.report()[0] == 200
    finally:
        lab.cli("stop")
    assert not any(process["running"] for process in lab.status().values())


@pytest.mark.parametrize(
    ("mode", "roles", "dbs"),
    [
        ("monolith", {"report"}, {"monolith.sqlite3"}),
        ("worker", {"report", "worker"}, {"worker.sqlite3"}),
        ("service", {"report", "ingestion"}, {"report.sqlite3", "ingestion.sqlite3"}),
    ],
)
def test_mode_launches_real_processes_and_preserves_order_totals(lab, mode, roles, dbs):
    lab.cli("run", "--mode", mode)
    status = lab.status()
    assert status.keys() == roles
    assert all(component["running"] for component in status.values())
    assert len({component["pid"] for component in status.values()}) == len(roles)
    target = "ingestion" if mode == "service" else "report"
    result, accepted = lab.submit(target, end_date="2026-11-04")
    assert result == (200 if mode == "monolith" else 202)
    job = lab.complete(target, accepted["id"])
    assert job["status"] == "complete"
    assert job["coverage"]["checked"] == [f"2026-11-0{day}" for day in range(1, 5)]
    code, report = lab.report()
    assert code == 200
    assert report["order_count"] == 3
    assert report["totals"] == {"2026-11-01": 25, "2026-11-02": 30, "2026-11-03": 45, "2026-11-04": 0}
    assert report["coverage"]["missing"][0] == "2026-11-05"
    assert report["memory"] == "modeled"
    assert {db.name for db in lab.root.glob("*.sqlite3")} == dbs
    if mode == "service":
        with sqlite3.connect(lab.root / "report.sqlite3") as db:
            assert db.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall() == [("snapshots",)]


def test_service_report_keeps_its_snapshot_during_ingestion_restart(lab):
    lab.cli("run", "--mode", "service")
    original = lab.status()
    lab.cli("stop", "--component", "ingestion")
    assert lab.report()[0] == 503
    assert lab.report()[1]["freshness"] == "unavailable"
    assert lab.report()[1]["totals"] is None
    lab.cli("run", "--mode", "service")
    _, accepted = lab.submit("ingestion")
    assert lab.complete("ingestion", accepted["id"])["status"] == "complete"
    assert lab.report()[1]["totals"] == {"2026-11-01": 25}
    lab.cli("stop", "--component", "ingestion")
    started = time.monotonic()
    code, report = lab.report()
    assert time.monotonic() - started < 2
    assert code == 200
    assert report["freshness"] == "stale"
    assert report["upstream"] == "unavailable"
    assert report["totals"] == {"2026-11-01": 25}
    lab.cli("run", "--mode", "service")
    restored = lab.status()
    assert original["report"]["pid"] == restored["report"]["pid"]
    assert original["ingestion"]["pid"] != restored["ingestion"]["pid"]
    assert lab.report()[1]["freshness"] == "fresh"


def test_busy_port_leaves_unrelated_listener_and_reset_preserves_other_files(lab):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", lab.report_port))
        listener.listen()
        result = lab.cli("run", "--mode", "worker", success=False)
        assert result.returncode != 0
        assert "port" in result.stderr.lower()
        assert str(lab.report_port) in result.stderr
        with socket.create_connection(("127.0.0.1", lab.report_port), timeout=1):
            pass
    lab.cli("run", "--mode", "worker")
    outside = lab.root / "keep.txt"
    outside.write_text("keep")
    assert lab.cli("reset", success=False).returncode != 0
    lab.cli("stop")
    lab.cli("reset")
    assert outside.read_text() == "keep"
    assert not list(lab.root.glob("*.sqlite3"))


def test_slow_ingestion_reaches_report_deadline_and_returns_stale_snapshot(lab):
    lab.cli("run", "--mode", "service")
    _, accepted = lab.submit("ingestion")
    assert lab.complete("ingestion", accepted["id"])["status"] == "complete"
    assert lab.report()[1]["totals"] == {"2026-11-01": 25}
    lab.cli("stop", "--component", "ingestion")
    lab.cli("stop", "--component", "report")

    def stall(listener):
        with listener.accept()[0] as conn:
            conn.recv(4096)
            conn.recv(4096)

    with socket.socket() as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(("127.0.0.1", lab.ingestion_port))
        listener.listen()
        thread = Thread(target=stall, args=(listener,), daemon=True)
        thread.start()
        report = subprocess.Popen(lab.command("serve-report", "--mode", "service"))
        try:
            assert eventually(lab.status, lambda status: status["report"]["running"])["report"]["running"]
            started = time.monotonic()
            code, stale = lab.report()
            assert 0.8 <= time.monotonic() - started < 2
            assert code == 200 and stale["freshness"] == "stale"
            assert stale["totals"] == {"2026-11-01": 25}
        finally:
            if report.poll() is None:
                lab.cli("stop", "--component", "report")
            report.wait(timeout=5)
            thread.join(timeout=3)


def test_stop_ignores_stale_record_with_unrelated_live_pid(lab):
    lab.cli("run", "--mode", "worker")
    lab.cli("stop", "--component", "worker")
    unrelated = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(20)"])
    try:
        path = lab.root / "worker.json"
        record = json.loads(path.read_text())
        path.write_text(json.dumps({**record, "pid": unrelated.pid}))
        assert not lab.status()["worker"]["running"]
        lab.cli("stop", "--component", "worker")
        assert unrelated.poll() is None
    finally:
        unrelated.terminate()
        unrelated.wait(timeout=5)


def test_monolith_serializes_report_during_import(lab):
    lab.cli("run", "--mode", "monolith")
    response = []
    pending = Thread(target=lambda: response.append(lab.submit()))
    pending.start()

    def import_has_been_queued():
        with sqlite3.connect(lab.root / "monolith.sqlite3") as db:
            return db.execute("SELECT status FROM jobs").fetchone()

    try:
        assert eventually(import_has_been_queued, lambda row: row is not None) == ("queued",)
        # The queued job is visible in SQLite before the synchronous import finishes.
        # A report request on the same listener must see the completed import.
        assert lab.report()[1]["totals"] == {"2026-11-01": 25}
    finally:
        pending.join(timeout=5)
    assert response[0][1]["status"] == "complete"


def test_reset_refuses_an_unowned_state_directory_with_colliding_database(tmp_path):
    unrelated_db = tmp_path / "report.sqlite3"
    unrelated_db.write_bytes(b"unrelated database")
    result = subprocess.run(
        [sys.executable, "-m", "smallteams.process_lab", "reset", "--state-dir", str(tmp_path)],
        capture_output=True, text=True, timeout=5,
    )
    assert result.returncode != 0
    assert unrelated_db.read_bytes() == b"unrelated database"


@pytest.mark.parametrize(
    ("artifact", "arguments"),
    [
        ("report.log", ("run", "--mode", "service")),
        ("report.sqlite3", ("serve-report",)),
        ("report.sqlite3-journal", ("serve-report",)),
        ("report.sqlite3-wal", ("serve-report",)),
        ("report.sqlite3-shm", ("serve-report",)),
        ("control.lock", ("run", "--mode", "service")),
        ("report.lock", ("serve-report",)),
        (".state-owner", ("serve-report",)),
    ],
)
def test_start_refuses_symlink_artifacts_in_owned_state(lab, tmp_path, artifact, arguments):
    lab.cli("status")
    external = tmp_path / "external"
    original = b"smallteams.process-lab/v1" if artifact == ".state-owner" else b""
    external.write_bytes(original)
    path = lab.root / artifact
    path.unlink(missing_ok=True)
    try:
        path.symlink_to(external)
    except OSError as error:
        pytest.skip(f"Creating symlinks is unavailable: {error}")

    child = subprocess.Popen(lab.command(*arguments), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        try:
            _, stderr = child.communicate(timeout=3)
        except subprocess.TimeoutExpired:
            pytest.fail(f"Startup did not reject the symlink at {artifact}")
        assert child.returncode == 1
        assert artifact in stderr and "symbolic link" in stderr
        assert external.read_bytes() == original
        assert path.is_symlink()
    finally:
        if child.poll() is None:
            child.terminate()
            child.communicate(timeout=5)
        path.unlink(missing_ok=True)
        lab.cli("stop", success=False)


def test_overlapping_report_reads_keep_the_newest_durable_snapshot(lab):
    lab.cli("run", "--mode", "service")
    _, accepted = lab.submit("ingestion")
    assert lab.complete("ingestion", accepted["id"])["status"] == "complete"
    _, older = lab.report()
    newer = {**older, "totals": {"2026-11-01": 35}}
    lab.cli("stop", "--component", "ingestion")

    first_arrived = Event()
    second_started = Event()
    first_response_chosen = Event()
    next_request = Lock()

    class Upstream(BaseHTTPRequestHandler):
        def do_GET(self):
            with next_request:
                first = not first_arrived.is_set()
                first_arrived.set()
            if first:
                # With parallel reads, the earlier request reaches the data after the later one.
                payload = newer if second_started.wait(0.35) else older
                first_response_chosen.set()
            else:
                payload = newer if first_response_chosen.is_set() else older
                second_started.set()
            raw = json.dumps(payload).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, format, *args):
            pass

    results = []
    clients = [Thread(target=lambda: results.append(lab.report())) for _ in range(2)]
    with ThreadingHTTPServer(("127.0.0.1", lab.ingestion_port), Upstream) as server:
        provider = Thread(target=server.serve_forever)
        provider.start()
        try:
            clients[0].start()
            assert first_arrived.wait(2)
            clients[1].start()
            for client in clients:
                client.join(timeout=3)
            assert len(results) == 2
            assert sorted(payload["totals"]["2026-11-01"] for code, payload in results if code == 200) == [25, 35]
        finally:
            server.shutdown()
            provider.join(timeout=3)
    code, stale = lab.report()
    assert code == 200 and stale["freshness"] == "stale"
    assert stale["totals"] == {"2026-11-01": 35}


def test_report_updates_a_legacy_snapshot_saved_before_wall_clock_rollback(lab):
    lab.cli("run", "--mode", "service")
    _, first = lab.submit("ingestion")
    assert lab.complete("ingestion", first["id"])["status"] == "complete"
    code, legacy = lab.report()
    assert code == 200 and legacy["totals"] == {"2026-11-01": 25}
    lab.cli("stop", "--component", "report")
    database = lab.root / "report.sqlite3"
    database.unlink()
    with sqlite3.connect(database) as db:
        db.execute("CREATE TABLE snapshots (shop_id TEXT PRIMARY KEY, payload TEXT NOT NULL, requested_at INTEGER NOT NULL)")
        db.execute("INSERT INTO snapshots VALUES (?, ?, ?)", ("shop-a", json.dumps(legacy), 2 ** 63 - 1))

    _, newer = lab.submit("ingestion", request_key="newer", end_date="2026-11-02")
    assert lab.complete("ingestion", newer["id"])["status"] == "complete"
    lab.cli("run", "--mode", "service")
    assert lab.report()[1]["totals"] == {"2026-11-01": 25, "2026-11-02": 30}
    lab.cli("stop", "--component", "ingestion")
    assert lab.report()[1]["totals"] == {"2026-11-01": 25, "2026-11-02": 30}


@pytest.mark.parametrize(("mode", "role", "changed"), [
    ("worker", "worker", ("--crash-after-write",)),
    ("worker", "worker", ("--lease-seconds", "1")),
    ("service", "ingestion", ("--lease-seconds", "1")),
])
def test_live_role_rejects_changed_settings_until_restarted(lab, mode, role, changed):
    lab.cli("run", "--mode", mode)
    before = lab.status()
    rejected = lab.cli("run", "--mode", mode, *changed, success=False)
    assert rejected.returncode != 0
    assert f"stop --component {role}" in rejected.stderr
    assert changed[0] in rejected.stderr
    assert lab.status() == before
    lab.cli("stop", "--component", role)
    lab.cli("run", "--mode", mode, *changed)
    after = lab.status()
    assert after["report"]["pid"] == before["report"]["pid"]
    assert after[role]["pid"] != before[role]["pid"]
    lab.cli("run", "--mode", mode, *changed)
    assert lab.status() == after


def test_legacy_live_worker_can_stop_and_restart_with_known_settings(lab):
    lab.cli("run", "--mode", "worker")
    before = lab.status()
    path = lab.root / "worker.json"
    record = json.loads(path.read_text())
    path.write_text(json.dumps({k: v for k, v in record.items() if k not in ("lease_seconds", "crash_after_write")}))
    rejected = lab.cli("run", "--mode", "worker", success=False)
    assert rejected.returncode == 1 and "stop --component worker" in rejected.stderr
    lab.cli("stop", "--component", "worker")
    lab.cli("run", "--mode", "worker")
    assert lab.status()["report"] == before["report"]
    assert lab.status()["worker"]["pid"] != before["worker"]["pid"]
