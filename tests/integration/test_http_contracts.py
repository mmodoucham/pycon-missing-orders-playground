import sqlite3

import pytest

from test_process_modes import lab  # noqa: F401


@pytest.mark.parametrize(
    ("body", "headers", "expected"),
    [
        ("{", {"Content-Type": "application/json"}, 400),
        ('{"shop_id":"shop-a","shop_id":"shop-b"}', {"Content-Type": "application/json"}, 400),
        ("[]", {"Content-Type": "application/json"}, 400),
        ("{}", {"Content-Type": "text/plain"}, 415),
        ("", {"Content-Type": "application/json", "Content-Length": "65537"}, 413),
        ("{}", {"Content-Type": "application/json", "Origin": "https://foreign.example"}, 403),
        ("{}", {"Content-Type": "application/json", "Host": "foreign.example"}, 403),
    ],
)
def test_import_http_input_is_bounded_and_loopback_only(lab, body, headers, expected):
    lab.cli("run", "--mode", "monolith")
    code, _ = lab.request("report", "POST", "/v1/imports", body, headers)
    assert code == expected


@pytest.mark.parametrize(
    "changes",
    [
        {"schema_version": True},
        {"shop_id": "elsewhere"},
        {"start_date": "2026-10-31"},
        {"end_date": "2026-11-31"},
        {"start_date": "2026-11-02"},
        {"request_key": ""},
        {"unexpected": 3},
    ],
)
def test_import_rejects_invalid_request_fields(lab, changes):
    lab.cli("run", "--mode", "monolith")
    assert lab.submit(**changes)[0] == 400


def test_duplicate_keys_reuse_job_and_conflicting_payload_is_rejected(lab):
    lab.cli("run", "--mode", "worker")
    code, first = lab.submit()
    assert code == 202
    assert first["status"] in ("queued", "running", "complete")
    code, repeat = lab.submit()
    assert code == 200 and repeat["id"] == first["id"] and repeat["schema_version"] == 1
    assert lab.submit(end_date="2026-11-02")[0] == 409
    assert lab.complete("report", first["id"])["status"] == "complete"
    assert lab.report()[1]["totals"] == {"2026-11-01": 25}


def test_report_read_contract_is_versioned_and_shop_scoped(lab):
    lab.cli("run", "--mode", "service")
    assert lab.request("ingestion", "GET", "/v2/report?shop_id=shop-a")[0] == 404
    assert lab.request("ingestion", "GET", "/v1/report?shop_id=elsewhere")[0] == 400
    assert lab.request("ingestion", "GET", "/v1/report?shop_id=shop-a&shop_id=shop-b")[0] == 400
    code, accepted = lab.submit("ingestion", shop_id="shop-b")
    assert code == 202
    assert lab.complete("ingestion", accepted["id"])["status"] == "complete"
    upstream = lab.request("ingestion", "GET", "/v1/report?shop_id=shop-b")[1]
    public = lab.request("report", "GET", "/v1/report?shop_id=shop-b")[1]
    assert upstream == public
    assert public["schema_version"] == 1
    assert public["totals"] == {"2026-11-01": 0}
    assert public["order_count"] == 0
    assert lab.report()[1]["totals"] == {}


def test_service_replay_keeps_newer_order_date_and_reports_unchecked_dates(lab):
    lab.cli("run", "--mode", "service")
    _, first = lab.submit("ingestion")
    assert lab.complete("ingestion", first["id"])["status"] == "complete"
    with sqlite3.connect(lab.root / "ingestion.sqlite3") as db:
        db.execute(
            "UPDATE orders SET source_version = ?, report_date = ?, amount = ? WHERE shop_id = ? AND source_order_id = ?",
            (2, "2026-11-02", 35, "shop-a", "101"),
        )
    _, replay = lab.submit("ingestion", request_key="replay-older")
    assert lab.complete("ingestion", replay["id"])["status"] == "complete"
    code, report = lab.report()
    assert code == 200
    assert report["order_count"] == 1
    assert report["totals"] == {"2026-11-01": 0, "2026-11-02": 35}
    assert report["coverage"]["checked"] == ["2026-11-01"]
    assert report["coverage"]["missing"][0] == "2026-11-02"
