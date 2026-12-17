"""Orchestrator flow with fake stores and agents. No model or network calls."""

import asyncio
import time

import pytest

from api import ledger, orchestrator
from api.models import Adjudication, AdviceRequest, ClientProfile, Proposal

DELAY = 0.2


def request(product="index-fund"):
    return AdviceRequest(
        request_id="orch-1",
        query="Is an index fund suitable?",
        product_type=product,
        notional=10_000,
        jurisdiction="us-sec",
        client=ClientProfile(client_id="c", tier="retail", jurisdiction="us-sec"),
    )


class SlowPolicyStore:
    def __init__(self):
        self.calls = []

    async def search(self, query, jurisdiction):
        self.calls.append((query, jurisdiction))
        await asyncio.sleep(DELAY)
        return []


class SlowPrecedentStore:
    def __init__(self):
        self.searched = 0
        self.written = []

    async def search(self, request):
        self.searched += 1
        await asyncio.sleep(DELAY)
        return []

    async def write(self, request, verdict, clause_ids, rounds_used):
        self.written.append(verdict)
        return "prec-test"


class FakeGenerator:
    async def propose(self, request, prior_findings):
        return Proposal(recommendation="Hold a broad index fund.", rationale="Low cost."), 10, 5


class FakeChecker:
    async def adjudicate(self, proposal, clauses, precedent, policy_store):
        return Adjudication(verdict="cleared"), 7, 3


@pytest.fixture
def stores(tmp_path, monkeypatch):
    monkeypatch.setenv("LEDGER_SQLITE_PATH", str(tmp_path / "ledger.db"))
    policy, precedent = SlowPolicyStore(), SlowPrecedentStore()
    monkeypatch.setattr(orchestrator, "get_policy_store", lambda: policy)
    monkeypatch.setattr(orchestrator, "get_precedent_store", lambda: precedent)
    monkeypatch.setattr(orchestrator, "Generator", FakeGenerator)
    monkeypatch.setattr(orchestrator, "Checker", FakeChecker)
    return policy, precedent


async def collect(req):
    return [e async for e in orchestrator.adjudicate_stream(req)]


def test_lookups_run_side_by_side(stores):
    policy, precedent = stores
    start = time.monotonic()
    events = asyncio.run(collect(request()))
    elapsed = time.monotonic() - start

    assert policy.calls == [("Is an index fund suitable? index-fund", "us-sec")]
    assert precedent.searched == 1
    # Sequential lookups would take at least 2 * DELAY.
    assert elapsed < 2 * DELAY
    assert events[-1].type == "final"


def test_cleared_run_is_audited(stores):
    _, precedent = stores
    events = asyncio.run(collect(request()))

    assert [e.type for e in events] == [
        "round_started",
        "round_started",
        "round_progress",
        "round",
        "final",
    ]
    audit = events[-1].data["audit"]
    assert audit["final_verdict"] == "cleared"
    assert audit["precedent_case_id"] == "prec-test"
    assert audit["total_input_tokens"] == 17
    assert precedent.written == ["cleared"]
    assert ledger.get_audit_record("orch-1")["final_verdict"] == "cleared"


def test_gate_block_skips_lookups(stores):
    policy, precedent = stores
    events = asyncio.run(collect(request(product="binary-option")))

    assert [e.type for e in events] == ["gate_blocked"]
    assert policy.calls == [] and precedent.searched == 0
