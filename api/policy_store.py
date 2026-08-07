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

        try:
            resp = await self._client.post(
                "/api/v2/memory/search",
                json={
                    "user_id": "adjudicator-checker",
                    "app_id": self.app_id,
                    "project_id": jurisdiction,
                    "query": query,
                    "top_k": top_k,
                },
            )
            resp.raise_for_status()
            data = resp.json()
            hits = data.get("results") or data.get("memories") or data.get("data") or []
            ranked_ids = [self._extract_clause_id(h) for h in hits]
            ranked_ids = [cid for cid in ranked_ids if cid]
            resolved = [self._corpus[cid] for cid in ranked_ids if cid in self._corpus]
            if resolved:
                return resolved[:top_k]
        except (httpx.HTTPError, ValueError, KeyError):
            pass

        return self._keyword_rank(query, candidates, top_k)

    @staticmethod
    def _extract_clause_id(hit: dict) -> str | None:
        text = hit.get("content") or hit.get("text") or hit.get("memory") or ""
        m = re.match(r"^\[([a-z0-9\-]+)\]", text.strip())
        return m.group(1) if m else None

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
