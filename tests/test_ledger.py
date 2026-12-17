from datetime import datetime, timedelta

import pytest

from api import ledger
from api.models import AdviceRequest, AuditRecord, ClientProfile, GateHit, GateResult


@pytest.fixture(autouse=True)
def temp_ledger(tmp_path, monkeypatch):
    monkeypatch.setenv("LEDGER_SQLITE_PATH", str(tmp_path / "ledger.db"))
    ledger.init_db()


def audit(request_id, minutes, verdict="cleared"):
    return AuditRecord(
        request_id=request_id,
        jurisdiction="us-sec",
        final_verdict=verdict,
        rounds=[],
        gate_result=GateResult(),
        total_duration_ms=10,
        total_input_tokens=100,
        total_output_tokens=50,
        estimated_cost_usd=0.001,
        created_at=datetime(2026, 12, 1) + timedelta(minutes=minutes),
    )


def seed(n):
    for i in range(n):
        ledger.record_audit(audit(f"req-{i}", i))


def ids(records):
    return [r["request_id"] for r in records]


def test_all_records_unpaged_keeps_old_behaviour():
    seed(3)
    assert ids(ledger.all_audit_records()) == ["req-0", "req-1", "req-2"]


def test_paging():
    seed(5)
    assert ids(ledger.all_audit_records(limit=2)) == ["req-0", "req-1"]
    assert ids(ledger.all_audit_records(limit=2, offset=2)) == ["req-2", "req-3"]
    assert ids(ledger.all_audit_records(limit=2, offset=4)) == ["req-4"]
    assert ids(ledger.all_audit_records(offset=3)) == ["req-3", "req-4"]


def test_newest_first():
    seed(3)
    assert ids(ledger.all_audit_records(limit=2, newest_first=True)) == ["req-2", "req-1"]


def test_page_size_is_capped(monkeypatch):
    monkeypatch.setattr(ledger, "MAX_PAGE_SIZE", 2)
    seed(4)
    assert len(ledger.all_audit_records(limit=100)) == 2


def test_get_audit_record():
    seed(2)
    record = ledger.get_audit_record("req-1")
    assert record["request_id"] == "req-1"
    assert record["final_verdict"] == "cleared"
    assert ledger.get_audit_record("missing") is None


def test_get_gate_block():
    request = AdviceRequest(
        request_id="blocked-1",
        query="q",
        product_type="binary-option",
        notional=1000,
        jurisdiction="us-sec",
        client=ClientProfile(client_id="c", tier="retail", jurisdiction="us-sec"),
    )
    result = GateResult(
        hits=[GateHit(rule_id="prohibited-product", severity="blocking", message="m")], blocked=True
    )
    ledger.record_gate_block(request, result)
    block = ledger.get_gate_block("blocked-1")
    assert block["product_type"] == "binary-option"
    assert block["gate_result"]["blocked"] is True
    assert ledger.get_gate_block("missing") is None


def test_api_lookup_and_paging():
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from api.main import app

    seed(3)
    client = TestClient(app)
    assert ids(client.get("/ledger/records", params={"limit": 1, "offset": 1}).json()) == ["req-1"]
    assert client.get("/ledger/records", params={"limit": 0}).status_code == 422
    found = client.get("/ledger/records/req-2").json()
    assert found["kind"] == "audit_record"
    assert found["record"]["request_id"] == "req-2"
    assert client.get("/ledger/records/nope").status_code == 404
