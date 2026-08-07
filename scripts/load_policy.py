#!/usr/bin/env python3
"""Load the policy corpus (policy/**/*.md) into EverOS, one memory per current
clause, scoped by jurisdiction (project_id). Run this once after `everos server
start`, and again any time the corpus changes.

    python -m scripts.load_policy

Superseded versions are intentionally NOT pushed — design rule #5. They stay in
the corpus on disk (git history + the archived .md file itself) for audit
purposes, but retrieval must never see them. `api/policy_store.py` resolves
clause IDs and quoted text from the local parse of the CURRENT corpus, not from
whatever EverOS's own extraction step distills a memory into — so paraphrase
drift in the memory layer can never change what gets quoted in a Finding.

Clauses load concurrently (bounded by CONCURRENCY below) — each add+flush is a
network round trip dominated by EverOS's own LLM boundary-detection latency,
not our CPU, so running several in flight at once cuts wall-clock time
roughly by the concurrency factor. Re-running is safe: a clause that already
succeeded just gets re-added (same session_id), it doesn't duplicate work
elsewhere in the corpus.
"""

import asyncio
import os
import sys
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from api.models import Clause  # noqa: E402
from api.policy_loader import load_corpus  # noqa: E402

load_dotenv()

EVEROS_URL = os.environ.get("EVEROS_URL", "http://127.0.0.1:8000")
APP_ID = os.environ.get("EVEROS_APP_ID", "adjudicator")
POLICY_DIR = Path(__file__).resolve().parent.parent / "policy"
CONCURRENCY = int(os.environ.get("LOAD_POLICY_CONCURRENCY", "6"))


async def load_one(client: httpx.AsyncClient, sem: asyncio.Semaphore, clause: Clause) -> tuple[Clause, Exception | None]:
    async with sem:
        ts = int(time.time() * 1000)
        content = (
            f"[{clause.id}] {clause.section} {clause.title} "
            f"(severity: {clause.severity}, effective: {clause.effective_from})\n\n"
            f"{clause.text}"
        )
        payload = {
            "session_id": f"policy-{clause.id}",
            "app_id": APP_ID,
            "project_id": clause.jurisdiction,
            "messages": [
                {"sender_id": "policy-corpus", "role": "user", "timestamp": ts, "content": content}
            ],
        }
        try:
            resp = await client.post("/api/v2/memory/add", json=payload)
            resp.raise_for_status()
            flush_resp = await client.post(
                "/api/v2/memory/flush",
                json={"session_id": f"policy-{clause.id}", "app_id": APP_ID, "project_id": clause.jurisdiction},
            )
            flush_resp.raise_for_status()
            print(f"  loaded {clause.id} -> project_id={clause.jurisdiction}")
            return clause, None
        except httpx.HTTPError as e:
            print(f"  FAILED {clause.id} -> project_id={clause.jurisdiction}: {e}")
            return clause, e


async def main_async() -> None:
    corpus = load_corpus(POLICY_DIR)
    print(f"Parsed {len(corpus)} current clauses from {POLICY_DIR}")
    print(f"Loading with concurrency={CONCURRENCY}\n")

    async with httpx.AsyncClient(base_url=EVEROS_URL, timeout=120.0) as client:
        try:
            health = await client.get("/health")
            health.raise_for_status()
        except httpx.HTTPError as e:
            print(f"EverOS not reachable at {EVEROS_URL}: {e}")
            print("Start it with `everos server start` and re-run this script.")
            sys.exit(1)

        sem = asyncio.Semaphore(CONCURRENCY)
        results = await asyncio.gather(*(load_one(client, sem, c) for c in corpus.values()))

    by_jurisdiction: dict[str, int] = {}
    failures: list[tuple[Clause, Exception]] = []
    for clause, err in results:
        if err is None:
            by_jurisdiction[clause.jurisdiction] = by_jurisdiction.get(clause.jurisdiction, 0) + 1
        else:
            failures.append((clause, err))

    print("\nLoaded by jurisdiction:")
    for jur, n in sorted(by_jurisdiction.items()):
        print(f"  {jur}: {n} clauses")

    if failures:
        print(f"\n{len(failures)} clause(s) failed — re-run this script to retry just the corpus, it's idempotent:")
        for clause, err in failures:
            print(f"  {clause.id}: {err}")
        sys.exit(1)


def main() -> None:
    asyncio.run(main_async())


if __name__ == "__main__":
    main()
