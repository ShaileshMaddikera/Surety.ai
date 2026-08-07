"""EverOS-backed policy retrieval, scoped by jurisdiction.

Two responsibilities, deliberately split:

1. `resolve(clause_id)` / `all_for(jurisdiction)` — exact lookups against a
   locally-parsed, in-memory index of the CURRENT corpus (api/policy_loader.py).
   Clause-ID resolution is an `if` statement, not a judgment call (design rule
   #2), and the *quoted_provision* the Checker cites must be the verbatim
   corpus text, not a paraphrase — so the ground truth for both never goes
   through EverOS's own LLM-based memory extraction.

2. `search(query, jurisdiction, top_k)` — the fuzzy part. Delegates to EverOS's
   `/api/v2/memory/search`, with `project_id` used as the jurisdiction scope
   key, to semantically rank which of the (already-authoritative) clauses are
   relevant to a given proposal. Falls back to local keyword scoring if EverOS
   is unreachable or unconfigured, so the adjudicator still runs end-to-end in
   dev without the EverOS embedding/rerank provider keys set.
"""

import os
import re
from pathlib import Path

import httpx

from .models import Clause
from .policy_loader import load_corpus

POLICY_DIR = Path(__file__).resolve().parent.parent / "policy"

# Scrapped for now: EverOS's semantic layer added latency and inconsistent
# free-tier-model reliability without being load-bearing — the local corpus
# parse below is the actual source of truth either way (see module docstring)
# and _keyword_rank() is a perfectly good ranker on its own. Flip back on
# with EVEROS_ENABLED=true once EverOS is stable again; nothing else changes.
EVEROS_ENABLED = os.environ.get("EVEROS_ENABLED", "false").lower() == "true"

# EverOS scopes memory by the identity that wrote it (sender_id at add-time
# becomes user_id at search-time) — this MUST match the sender_id used in
# scripts/load_policy.py, or every search silently returns nothing.
EVEROS_POLICY_USER_ID = "policy-corpus"


class PolicyStore:
    def __init__(self) -> None:
        self.everos_url = os.environ.get("EVEROS_URL", "http://127.0.0.1:8000")
        self.app_id = os.environ.get("EVEROS_APP_ID", "adjudicator")
        self._corpus: dict[str, Clause] = load_corpus(POLICY_DIR)
        self._client = httpx.AsyncClient(base_url=self.everos_url, timeout=10.0)

    def reload(self) -> None:
        """Re-parse the corpus from disk. Call this after editing a policy
        file — the demo's headline moment is a live edit changing an outcome.
        """
        self._corpus = load_corpus(POLICY_DIR)

    def resolve(self, clause_id: str) -> Clause | None:
        return self._corpus.get(clause_id)

    def all_for(self, jurisdiction: str) -> list[Clause]:
        return [c for c in self._corpus.values() if c.jurisdiction == jurisdiction]

    async def search(self, query: str, jurisdiction: str, top_k: int = 6) -> list[Clause]:
        candidates = self.all_for(jurisdiction)
        if not candidates:
            return []

        if EVEROS_ENABLED:
            try:
                resp = await self._client.post(
                    "/api/v2/memory/search",
                    json={
                        "user_id": EVEROS_POLICY_USER_ID,
                        "app_id": self.app_id,
                        "project_id": jurisdiction,
                        "query": query,
                        "top_k": top_k,
                    },
                )
                resp.raise_for_status()
                episodes = resp.json().get("data", {}).get("episodes", [])
                ranked_ids = self._rank_clause_ids(episodes, candidates)
                resolved = [self._corpus[cid] for cid in ranked_ids if cid in self._corpus]
                if resolved:
                    return resolved[:top_k]
            except (httpx.HTTPError, ValueError, KeyError):
                pass

        return self._keyword_rank(query, candidates, top_k)

    @staticmethod
    def _rank_clause_ids(episodes: list[dict], candidates: list[Clause]) -> list[str]:
        # EverOS's own LLM rewrites stored content into an episode summary —
        # it isn't the verbatim "[clause-id] ..." text we wrote (that's the
        # whole point of resolving clause_id/quoted_provision locally, see
        # module docstring). In practice the clause ID token itself survives
        # the rewrite (it's a compact, distinctive identifier), so scan the
        # episode text for known IDs rather than assuming any fixed format.
        # `episodes` arrives pre-sorted by EverOS's relevance score.
        seen: list[str] = []
        for ep in episodes:
            text = " ".join(filter(None, (ep.get("summary"), ep.get("episode"), ep.get("subject"))))
            for c in candidates:
                if c.id in text and c.id not in seen:
                    seen.append(c.id)
        return seen

    @staticmethod
    def _keyword_rank(query: str, candidates: list[Clause], top_k: int) -> list[Clause]:
        terms = {t for t in re.findall(r"[a-z0-9]+", query.lower()) if len(t) > 2}

        def score(clause: Clause) -> int:
            haystack = f"{clause.title} {clause.text} {clause.section}".lower()
            return sum(haystack.count(term) for term in terms)

        scored = sorted(candidates, key=score, reverse=True)
        nonzero = [c for c in scored if score(c) > 0]
        return (nonzero or scored)[:top_k]

    async def aclose(self) -> None:
        await self._client.aclose()


_store: PolicyStore | None = None


def get_policy_store() -> PolicyStore:
    global _store
    if _store is None:
        _store = PolicyStore()
    return _store
