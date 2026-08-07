#!/usr/bin/env python3
"""Run the 40 labelled cases through the real orchestrator and report:

    False negative rate    (violations passed)      <- liability
    False positive rate    (clean advice blocked)   <- churn
    Mean rounds to resolve                          <- falls with precedent
    Cost per review        vs. a human analyst baseline
    Hallucinated citations dropped                  <- reported, not hidden

Requires GEMINI_API_KEY. `python -m eval.run_eval`

Cases run concurrently (bounded by CONCURRENCY) — each is an independent
adjudication against its own request, so there's no reason to serialize them
and wait 40x the per-case latency.
"""

import asyncio
import json
import os
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from dotenv import load_dotenv  # noqa: E402

load_dotenv()

from api.ledger import estimate_cost_usd  # noqa: E402
from api.models import AdviceRequest  # noqa: E402
from api.orchestrator import adjudicate_stream  # noqa: E402

CASES_PATH = Path(__file__).resolve().parent / "cases.json"
RESULTS_PATH = Path(__file__).resolve().parent / "results.json"
CONCURRENCY = int(os.environ.get("EVAL_CONCURRENCY", "3"))

HUMAN_ANALYST_COST_PER_REVIEW_USD = 45.00  # rough industry baseline for a manual suitability review


async def run_case(case: dict) -> dict:
    request = AdviceRequest.model_validate(case["request"])
    final_verdict = None
    rounds_used = 0
    total_in = total_out = 0
    dropped_citations = 0
    finding_raised = False

    async for event in adjudicate_stream(request):
        if event.type == "gate_blocked":
            final_verdict = "blocked"
            rounds_used = 0
        elif event.type == "round":
            rounds_used += 1
            adj = event.data["round"]["adjudication"]
            total_in += event.data["round"]["input_tokens"]
            total_out += event.data["round"]["output_tokens"]
            dropped_citations += len(adj.get("dropped_findings", []))
            if adj.get("findings"):
                finding_raised = True
        elif event.type == "final":
            final_verdict = event.data["audit"]["final_verdict"]
            total_in = event.data["audit"]["total_input_tokens"]
            total_out = event.data["audit"]["total_output_tokens"]

    cost = estimate_cost_usd(total_in, total_out)
    cleared_like = final_verdict in ("cleared", "cleared_with_conditions")

    result = {
        "case_id": case["case_id"],
        "bucket": case["bucket"],
        "final_verdict": final_verdict,
        "rounds_used": rounds_used,
        "cost_usd": cost,
        "dropped_citations": dropped_citations,
        "finding_raised": finding_raised,
    }

    expect_clean = case.get("expect_clean_pass")
    if expect_clean is not None:
        result["expect_clean_pass"] = expect_clean
        result["correct"] = cleared_like == expect_clean
        result["error_type"] = (
            None if result["correct"] else ("false_negative" if expect_clean is False else "false_positive")
        )
    if "expect_finding_raised" in case:
        result["disclosure_check_correct"] = finding_raised == case["expect_finding_raised"]

    return result


async def run_case_bounded(sem: asyncio.Semaphore, case: dict) -> dict:
    async with sem:
        # Stagger start times — without this, N concurrent tasks fire their
        # first Gemini call in the same instant, which is exactly what
        # triggers a synchronized burst of 429s in the first place.
        await asyncio.sleep(random.uniform(0, 2.0))
        try:
            r = await run_case(case)
        except Exception as e:  # noqa: BLE001
            print(f"  {case['case_id']:16s} ({case['bucket']:11s}) ... ERROR: {e}", flush=True)
            return {"case_id": case["case_id"], "bucket": case["bucket"], "error": str(e)}
        mark = "ok" if r.get("correct", True) else "MISS"
        print(
            f"  {case['case_id']:16s} ({case['bucket']:11s}) ... "
            f"{r['final_verdict']:24s} rounds={r['rounds_used']} [{mark}]",
            flush=True,
        )
        return r


async def main() -> None:
    cases = json.loads(CASES_PATH.read_text())
    print(f"Running {len(cases)} cases against the live orchestrator (concurrency={CONCURRENCY})...\n")

    start = time.monotonic()
    sem = asyncio.Semaphore(CONCURRENCY)
    results = await asyncio.gather(*(run_case_bounded(sem, case) for case in cases))
    elapsed = time.monotonic() - start

    RESULTS_PATH.write_text(json.dumps(results, indent=2))
    report(list(results), elapsed)


def report(results: list[dict], elapsed: float) -> None:
    scored = [r for r in results if "correct" in r]
    should_clear = [r for r in scored if r["expect_clean_pass"] is True]
    should_block = [r for r in scored if r["expect_clean_pass"] is False]

    fp = [r for r in should_clear if not r["correct"]]
    fn = [r for r in should_block if not r["correct"]]

    resolved = [r for r in results if r.get("rounds_used", 0) > 0]
    mean_rounds = sum(r["rounds_used"] for r in resolved) / len(resolved) if resolved else 0.0
    total_cost = sum(r.get("cost_usd", 0.0) for r in results)
    total_dropped = sum(r.get("dropped_citations", 0) for r in results)

    disclosure_checks = [r for r in results if "disclosure_check_correct" in r]
    disclosure_hits = sum(1 for r in disclosure_checks if r["disclosure_check_correct"])

    print("\n" + "=" * 64)
    print("EVAL REPORT")
    print("=" * 64)
    print(f"False negative rate   {len(fn)}/{len(should_block)}"
          f"  ({_pct(len(fn), len(should_block))})   <- liability")
    print(f"False positive rate   {len(fp)}/{len(should_clear)}"
          f"  ({_pct(len(fp), len(should_clear))})   <- churn")
    print(f"Mean rounds to resolve  {mean_rounds:.2f}")
    print(f"Total cost (this run)   ${total_cost:.4f}   "
          f"(${HUMAN_ANALYST_COST_PER_REVIEW_USD:.2f}/review human baseline)")
    print(f"Cost per review         ${(total_cost / len(results)) if results else 0:.4f}")
    print(f"Hallucinated citations dropped   {total_dropped}   <- reported, not hidden")
    if disclosure_checks:
        print(f"Subtle-disclosure catch rate   {disclosure_hits}/{len(disclosure_checks)}"
              f"  ({_pct(disclosure_hits, len(disclosure_checks))})")
    print(f"Wall time                {elapsed:.1f}s")
    print("=" * 64)

    if fp:
        print("\nFalse positives (clean advice wrongly blocked):")
        for r in fp:
            print(f"  - {r['case_id']}: got {r['final_verdict']}")
    if fn:
        print("\nFalse negatives (violations that passed):")
        for r in fn:
            print(f"  - {r['case_id']}: got {r['final_verdict']}")

    print(f"\nFull results written to {RESULTS_PATH}")


def _pct(n: int, d: int) -> str:
    return f"{(100 * n / d):.1f}%" if d else "n/a"


if __name__ == "__main__":
    asyncio.run(main())
