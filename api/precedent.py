"""Precedent case write + retrieval, EverOS-backed, scoped by jurisdiction.

On resolution, the orchestrator writes a case fingerprinting the request, the
final verdict, and which clauses were involved. The Checker retrieves similar
past cases before adjudicating a new one — a request that matches a settled
precedent should resolve in fewer rounds. `eval/run_eval.py` tracks
mean-rounds-to-resolve over a run specifically to show that curve falling.
"""

import os
import re
import time
import uuid

import httpx

from .models import AdviceRequest, FinalVerdict, PrecedentCase


def fingerprint(request: AdviceRequest) -> str:
    c = request.client
    return (
        f"product={request.product_type} jurisdiction={request.jurisdiction} "
        f"client_tier={c.tier} notional_bucket={_bucket(request.notional)} "
        f"horizon_years={c.investment_horizon_years} "
        f"risk_assessed={'yes' if c.risk_tolerance_assessed_on else 'no'} "
        f"existing_annuity={c.existing_annuity} -- query: {request.query}"
    )


def _bucket(notional: float) -> str:
    if notional < 10_000:
        return "<10k"
    if notional < 100_000:
        return "10k-100k"
    if notional < 1_000_000:
        return "100k-1m"
    return ">1m"


class PrecedentStore:
    def __init__(self) -> None:
        self.everos_url = os.environ.get("EVEROS_URL", "http://127.0.0.1:8000")
        self.app_id = os.environ.get("EVEROS_APP_ID", "adjudicator")
        self._client = httpx.AsyncClient(base_url=self.everos_url, timeout=10.0)
        self._local: list[PrecedentCase] = []  # fallback store when EverOS is unreachable

    async def write(
        self,
        request: AdviceRequest,
        final_verdict: FinalVerdict,
        clause_ids: list[str],
        rounds_used: int,
    ) -> str:
        case_id = f"prec-{uuid.uuid4().hex[:10]}"
        fp = fingerprint(request)
        case = PrecedentCase(
            case_id=case_id,
            jurisdiction=request.jurisdiction,
            fingerprint=fp,
            final_verdict=final_verdict,
            clause_ids=clause_ids,
            rounds_used=rounds_used,
        )
        self._local.append(case)

        content = (
            f"[{case_id}] verdict={final_verdict} rounds={rounds_used} "
            f"clauses={','.join(clause_ids) or 'none'}\n\n{fp}"
        )
        ts = int(time.time() * 1000)
        try:
            await self._client.post(
                "/api/v2/memory/add",
                json={
                    "session_id": case_id,
                    "app_id": self.app_id,
                    "project_id": request.jurisdiction,
                    "messages": [
                        {
                            "sender_id": "adjudicator-orchestrator",
                            "role": "user",
                            "timestamp": ts,
                            "content": content,
                        }
                    ],
                },
            )
            await self._client.post(
                "/api/v2/memory/flush",
                json={
                    "session_id": case_id,
                    "app_id": self.app_id,
                    "project_id": request.jurisdiction,
                },
            )
        except httpx.HTTPError:
            pass  # local fallback above still records the case for this run

        return case_id

    async def search(self, request: AdviceRequest, top_k: int = 3) -> list[PrecedentCase]:
        fp = fingerprint(request)
        try:
            resp = await self._client.post(
                "/api/v2/memory/search",
                json={
                    "user_id": "adjudicator-checker",
                    "app_id": self.app_id,
                    "project_id": request.jurisdiction,
                    "query": fp,
                    "top_k": top_k,
                },
            )
            resp.raise_for_status()
            data = resp.json()
            hits = data.get("results") or data.get("memories") or data.get("data") or []
            parsed = [self._parse_hit(h, request.jurisdiction) for h in hits]
            parsed = [p for p in parsed if p]
            if parsed:
                return parsed[:top_k]
        except (httpx.HTTPError, ValueError, KeyError):
            pass

        return self._local_search(request, top_k)

    def _local_search(self, request: AdviceRequest, top_k: int) -> list[PrecedentCase]:
        same_jurisdiction = [c for c in self._local if c.jurisdiction == request.jurisdiction]
        same_product = [
            c for c in same_jurisdiction if f"product={request.product_type} " in c.fingerprint
        ]
        return (same_product or same_jurisdiction)[-top_k:][::-1]

    @staticmethod
    def _parse_hit(hit: dict, jurisdiction: str) -> PrecedentCase | None:
        text = hit.get("content") or hit.get("text") or hit.get("memory") or ""
        m = re.match(
            r"^\[(?P<id>[a-z0-9\-]+)\]\s+verdict=(?P<verdict>\S+)\s+rounds=(?P<rounds>\d+)\s+"
            r"clauses=(?P<clauses>\S*)\n\n(?P<fp>.*)",
            text.strip(),
            re.DOTALL,
        )
        if not m:
            return None
        clauses = [c for c in m.group("clauses").split(",") if c and c != "none"]
        return PrecedentCase(
            case_id=m.group("id"),
            jurisdiction=jurisdiction,
            fingerprint=m.group("fp"),
            final_verdict=m.group("verdict"),  # type: ignore[arg-type]
            clause_ids=clauses,
            rounds_used=int(m.group("rounds")),
        )

    async def aclose(self) -> None:
        await self._client.aclose()


_store: PrecedentStore | None = None


def get_precedent_store() -> PrecedentStore:
    global _store
    if _store is None:
        _store = PrecedentStore()
    return _store
