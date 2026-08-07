"""Round loop: bounded, deterministic termination, human escalation on
exhaustion. Never loop to agreement (design rule #3) — the cap is enforced
here in code, not left to a prompt to self-regulate.
"""

import os
import time
from collections.abc import AsyncIterator
from typing import Literal

from .checker import Checker
from .gate import run_gate
from .generator import Generator
from .ledger import estimate_cost_usd, init_db, record_audit, record_gate_block
from .models import AdviceRequest, AuditRecord, FinalVerdict, Round
from .policy_store import get_policy_store
from .precedent import get_precedent_store

EventType = Literal["gate_blocked", "round_started", "round_progress", "round", "final"]


class OrchestratorEvent:
    def __init__(self, type: EventType, data: dict):
        self.type = type
        self.data = data


async def adjudicate_stream(request: AdviceRequest) -> AsyncIterator[OrchestratorEvent]:
    init_db()
    max_rounds = int(os.environ.get("MAX_ROUNDS", "3"))

    gate_result = run_gate(request)
    if gate_result.blocked:
        record_gate_block(request, gate_result)
        yield OrchestratorEvent("gate_blocked", {"gate_result": gate_result.model_dump(mode="json")})
        return

    policy_store = get_policy_store()
    precedent_store = get_precedent_store()
    generator = Generator()
    checker = Checker()

    yield OrchestratorEvent("round_started", {"n": 0, "phase": "retrieving"})
    search_query = f"{request.query} {request.product_type}"
    # top_k high enough to effectively cover a whole jurisdiction (currently
    # 4-16 clauses each) — a fixed small top_k retrieved once before the loop
    # meant later rounds could lose access to a clause that was never in the
    # original top-N for round 1's query, even though it's still violated in
    # a revised proposal (e.g. a still-too-short horizon on a leveraged
    # product, once the round-1 finding was about a different clause
    # entirely). The Checker only cites what's actually relevant regardless
    # of how many candidates it's given, so there's no downside to erring wide.
    clauses = await policy_store.search(search_query, request.jurisdiction, top_k=25)
    precedent = await precedent_store.search(request)

    prior_findings = None
    rounds: list[Round] = []
    final_verdict: FinalVerdict = "escalated"
    overall_start = time.monotonic()

    for n in range(1, max_rounds + 1):
        round_start = time.monotonic()
        yield OrchestratorEvent("round_started", {"n": n, "phase": "drafting"})
        proposal, g_in, g_out = await generator.propose(request, prior_findings)
        yield OrchestratorEvent(
            "round_progress",
            {"n": n, "phase": "checking", "recommendation_preview": proposal.recommendation[:160]},
        )
        adjudication, c_in, c_out = await checker.adjudicate(proposal, clauses, precedent, policy_store)
        round_obj = Round(
            n=n,
            proposal=proposal,
            adjudication=adjudication,
            duration_ms=int((time.monotonic() - round_start) * 1000),
            input_tokens=g_in + c_in,
            output_tokens=g_out + c_out,
        )
        rounds.append(round_obj)
        yield OrchestratorEvent("round", {"round": round_obj.model_dump(mode="json")})

        if adjudication.verdict == "cleared":
            final_verdict = "cleared"
            break
        if adjudication.verdict == "conditional" and n == max_rounds:
            final_verdict = "cleared_with_conditions"
            break
        prior_findings = adjudication.findings
    else:
        final_verdict = "escalated"

    total_duration_ms = int((time.monotonic() - overall_start) * 1000)
    total_input_tokens = sum(r.input_tokens for r in rounds)
    total_output_tokens = sum(r.output_tokens for r in rounds)

    all_clause_ids = sorted({f.clause_id for r in rounds for f in r.adjudication.findings})
    case_id = await precedent_store.write(request, final_verdict, all_clause_ids, len(rounds))

    audit = AuditRecord(
        request_id=request.request_id,
        jurisdiction=request.jurisdiction,
        final_verdict=final_verdict,
        rounds=rounds,
        gate_result=gate_result,
        precedent_case_id=case_id,
        total_duration_ms=total_duration_ms,
        total_input_tokens=total_input_tokens,
        total_output_tokens=total_output_tokens,
        estimated_cost_usd=estimate_cost_usd(total_input_tokens, total_output_tokens),
    )
    record_audit(audit)

    yield OrchestratorEvent("final", {"audit": audit.model_dump(mode="json")})
