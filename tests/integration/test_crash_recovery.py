import sqlite3
import subprocess

from test_process_modes import eventually, lab  # noqa: F401


def test_worker_exits_after_commit_before_ack_then_replays_once(lab):
    lab.cli("run", "--mode", "worker")
    lab.cli("stop", "--component", "worker")
    first = subprocess.Popen(lab.command("serve-worker", "--lease-seconds", "2", "--crash-after-write"))
    try:
        ready = eventually(lab.status, lambda status: status["worker"]["running"])
        assert ready["worker"]["pid"] == first.pid
        status, job = lab.submit()
        assert status == 202
        assert first.wait(timeout=6) == 75
        report = lab.report()[1]
        assert report["totals"] == {"2026-11-01": 25}
        assert report["order_count"] == 1
        pending = lab.request("report", "GET", f"/v1/imports/{job['id']}")[1]
        assert pending["status"] == "running"
        assert pending["attempts"] == 1
        assert pending["coverage"] == {
            "expected": ["2026-11-01"], "checked": ["2026-11-01"], "missing": [], "complete": True,
        }

        lab.cli("run", "--mode", "worker", "--crash-after-write")
        result = lab.complete("report", job["id"])
        assert result["status"] == "complete"
        assert result["attempts"] == 2
        assert lab.status()["worker"]["running"]
        recovered = lab.report()[1]
        assert recovered["totals"] == {"2026-11-01": 25}
        assert recovered["order_count"] == 1
        with sqlite3.connect(lab.root / "worker.sqlite3") as database:
            assert database.execute("SELECT COUNT(*) FROM orders").fetchone() == (1,)
    finally:
        if first.poll() is None:
            first.terminate()
            first.wait(timeout=5)


def test_expired_ack_cannot_complete_a_reclaimed_job(tmp_path):
    from smallteams.process_lab.http_contracts import ImportRequest
    from smallteams.process_lab.queue import Queue
    from smallteams.process_lab.store import Store

    store = Store(tmp_path / "lease.sqlite3")
    queue = Queue(store)
    job_id, created = queue.submit(ImportRequest("shop-a", "2026-11-01", "2026-11-01", "lease"))
    assert created
    first = queue.claim(now=10, lease_seconds=2)
    assert first is not None and first.id == job_id
    assert not queue.acknowledge(first, now=12)
    second = queue.claim(now=12, lease_seconds=2)
    assert second is not None and second.id == first.id and second.token != first.token
    assert not queue.acknowledge(first, now=12)
    assert queue.acknowledge(second, now=12)
