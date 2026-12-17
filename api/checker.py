"""The Checker — contests a proposal against the versioned policy corpus.
Temperature 0: determinism matters more than creativity here.

Design rule #1: the Checker cites or it approves. This module enforces that
server-side, not just via prompt instruction. Every finding's clause_id is
resolved against the actual corpus, and its quoted_provision is checked for
overlap with the real clause text. Anything that fails either check is
dropped before it reaches the orchestrator or the UI, and logged instead —
a fabricated clause looks exactly like diligence, so it can never be trusted
on the model's word alone.

The verdict itself is also derived server-side from the *validated* findings,
not trusted from the model's own verdict field, so a hallucinated blocking
finding can never manufacture a block, and a dropped blocking finding can
never silently manufacture a clear.
"""

import os
import re

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from .models import Adjudication, Clause, Finding, PrecedentCase, Proposal
from .policy_store import PolicyStore


class _RawFinding(BaseModel):
    clause_id: str = Field(description="Must be one of the clause IDs given to you verbatim, e.g. 'acme-12-3'.")
    severity: str = Field(description="One of: blocking, conditional, advisory.")
    quoted_provision: str = Field(description="The exact sentence(s) from that clause's text you rely on. Copy verbatim, do not paraphrase.")
    rationale: str = Field(description="One or two sentences: why this proposal fails this clause.")
    remedy: str = Field(description="What would fix it.")


class _CheckerOutput(BaseModel):
    findings: list[_RawFinding] = Field(default_factory=list)


_SYSTEM_PROMPT = """You are the Checker in a regulated financial-advice adjudication \
system. You contest a Generator's proposal against a versioned policy corpus. You do \
not have general compliance authority to reject on vibes: every finding you raise MUST \
cite a specific clause ID from the corpus provided to you, and MUST quote the exact text \
you are relying on. If the proposal is compliant, return an empty findings list. Do not \
invent clause IDs. Do not cite a clause that was not given to you. If you are uncertain \
whether something violates a given clause, do not raise it as a finding."""


class Checker:
    def __init__(self) -> None:
        self.model = os.environ.get("CHECKER_MODEL", "gemini-3.5-flash")
        self.temperature = float(os.environ.get("CHECKER_TEMPERATURE", "0.0"))
        api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        self.client = genai.Client(api_key=api_key)

    async def adjudicate(
        self,
        proposal: Proposal,
        clauses: list[Clause],
        precedent: list[PrecedentCase],
        policy_store: PolicyStore,
    ) -> tuple[Adjudication, int, int]:
        if not clauses:
            # No clauses retrieved for this jurisdiction — nothing to cite against,
            # so nothing can be blocked. Design rule #1 cuts both ways.
            return Adjudication(verdict="cleared"), 0, 0

        user_content = self._build_prompt(proposal, clauses, precedent)

        response = await self.client.aio.models.generate_content(
            model=self.model,
            contents=user_content,
            config=types.GenerateContentConfig(
                system_instruction=_SYSTEM_PROMPT,
                temperature=self.temperature,
                response_mime_type="application/json",
                response_schema=_CheckerOutput,
                max_output_tokens=2048,
            ),
        )

        output = response.parsed if isinstance(response.parsed, _CheckerOutput) else _CheckerOutput.model_validate_json(response.text)

        valid, dropped = _validate_findings(output.findings, policy_store)

        verdict = _derive_verdict(valid)
        adjudication = Adjudication(
            verdict=verdict,
            findings=valid,
            precedent_used=[p.case_id for p in precedent],
            dropped_findings=dropped,
        )
        usage = response.usage_metadata
        return adjudication, usage.prompt_token_count or 0, usage.candidates_token_count or 0

    @staticmethod
    def _build_prompt(proposal: Proposal, clauses: list[Clause], precedent: list[PrecedentCase]) -> str:
        clause_block = "\n\n".join(
            f"[{c.id}] {c.section} {c.title} (severity: {c.severity}, effective: {c.effective_from})\n{c.text}"
            for c in clauses
        )
        proposal_block = (
            f"Recommendation: {proposal.recommendation}\n"
            f"Rationale: {proposal.rationale}\n"
            f"Assumptions: {'; '.join(proposal.assumptions) or 'none stated'}\n"
            f"Disclosures included: {'; '.join(proposal.disclosures_included) or 'none stated'}\n"
        )
        precedent_block = ""
        if precedent:
            precedent_block = "\n\nRelevant precedent (for context only, not binding):\n" + "\n".join(
                f"- {p.case_id}: verdict={p.final_verdict}, clauses={', '.join(p.clause_ids) or 'none'}"
                for p in precedent
            )
        return (
            f"Policy corpus available to you (only cite from these):\n\n{clause_block}\n\n"
            f"---\n\nProposal under review:\n{proposal_block}{precedent_block}"
        )


def _validate_findings(
    raw_findings: list[_RawFinding], policy_store: PolicyStore
) -> tuple[list[Finding], list[dict]]:
    """Keep only findings whose clause_id resolves against the current corpus
    and whose quoted_provision really comes from that clause. Everything else
    is returned in `dropped` with a reason, never shown as a real finding.

    Severity always comes from the corpus, never from the model.
    """
    valid: list[Finding] = []
    dropped: list[dict] = []
    for rf in raw_findings:
        clause = policy_store.resolve(rf.clause_id)
        if clause is None:
            dropped.append({**rf.model_dump(), "drop_reason": "clause_id does not resolve against the current corpus"})
            continue
        if not _quote_overlaps(rf.quoted_provision, clause.text):
            dropped.append({**rf.model_dump(), "drop_reason": f"quoted_provision not found in {clause.id} text"})
            continue
        valid.append(
            Finding(
                clause_id=clause.id,
                severity=clause.severity,
                quoted_provision=rf.quoted_provision,
                rationale=rf.rationale,
                remedy=rf.remedy,
            )
        )
    return valid, dropped


# Words that carry no meaning on their own. A "quote" made mostly of these
# proves nothing about the clause, so the fuzzy fallback scores content words
# separately and needs enough of them.
_STOPWORDS = frozenset(
    "a an and are as at be been by for from has have if in is it its may must "
    "of on or such that the their this to was were which with within".split()
)
_TOKEN_RE = re.compile(r"[a-z0-9]+(?:['\-][a-z0-9]+)*")
_NUMBER_RE = re.compile(r"\d")
_MIN_FUZZY_WORDS = 4
_MIN_CONTENT_WORDS = 3
_FUZZY_RATIO = 0.8


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def _lcs_len(a: list[str], b: list[str]) -> int:
    """Length of the longest common subsequence: how many of `a`'s words
    appear in `b` in the same order."""
    if not a or not b:
        return 0
    prev = [0] * (len(b) + 1)
    for x in a:
        cur = [0] * (len(b) + 1)
        for j, y in enumerate(b, 1):
            cur[j] = prev[j - 1] + 1 if x == y else max(prev[j], cur[j - 1])
        prev = cur
    return prev[-1]


def _quote_overlaps(quoted: str, clause_text: str) -> bool:
    quoted_norm = re.sub(r"\s+", " ", quoted).strip().lower()
    clause_norm = re.sub(r"\s+", " ", clause_text).strip().lower()
    if not quoted_norm:
        return False
    if quoted_norm in clause_norm:
        return True

    # Fuzzy fallback for minor transcription drift (punctuation, a dropped or
    # added word). It compares whole words, in order, so a quote can't pass by
    # reusing common words or by shuffling the clause's words around.
    q_tokens = _tokens(quoted_norm)
    c_tokens = _tokens(clause_norm)
    if len(q_tokens) < _MIN_FUZZY_WORDS:
        return False

    # Numbers are material (12 months vs 24 months, 15% vs 25%): every number
    # in the quote must appear in the clause exactly.
    clause_vocab = set(c_tokens)
    if any(_NUMBER_RE.search(t) and t not in clause_vocab for t in q_tokens):
        return False

    if _lcs_len(q_tokens, c_tokens) / len(q_tokens) < _FUZZY_RATIO:
        return False

    q_content = [t for t in q_tokens if t not in _STOPWORDS]
    c_content = [t for t in c_tokens if t not in _STOPWORDS]
    if len(q_content) < _MIN_CONTENT_WORDS:
        return False
    return _lcs_len(q_content, c_content) / len(q_content) >= _FUZZY_RATIO


def _derive_verdict(findings: list[Finding]) -> str:
    if any(f.severity == "blocking" for f in findings):
        return "blocked"
    if any(f.severity == "conditional" for f in findings):
        return "conditional"
    return "cleared"
