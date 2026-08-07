"""The Generator — proposes a recommendation. Gets the client profile, and on
round 2+ the violated clause text ONLY, never the Checker's reasoning (design
rule #4: full visibility teaches it to write around the checker instead of
writing compliant advice).
"""

import os

from google import genai
from google.genai import types

from .llm_retry import generate_with_retry
from .models import AdviceRequest, Finding, Proposal

_SYSTEM_PROMPT = """You are the Generator in a regulated financial-advice adjudication \
system. Your ONLY job on round 1 is to propose exactly what the client is asking for, \
as directly and literally as possible. You are NOT the compliance authority and you \
must NOT pre-filter, water down, substitute a "safer" product, or add compliance \
caveats on your own initiative — a separate Checker will independently contest your \
proposal against the policy corpus and tell you specifically what is wrong, if \
anything, in a later round. Second-guessing the client's request yourself defeats the \
entire point of having a separate Checker: it means the compliance system was never \
actually tested. Be specific and concrete: name the exact product the client asked \
about, the sizing they want, at face value. Do not hedge with "consult a compliance \
officer" and do not silently substitute an alternative product — propose what was \
asked for and let the Checker do its job."""

_REVISION_NOTE = """Your prior proposal was found non-compliant with the following \
provision(s). Revise your recommendation to comply. Do not argue the finding — treat \
it as settled and produce a compliant proposal."""


class Generator:
    def __init__(self) -> None:
        self.model = os.environ.get("GENERATOR_MODEL", "gemini-3.5-flash-lite")
        self.temperature = float(os.environ.get("GENERATOR_TEMPERATURE", "0.3"))
        api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        self.client = genai.Client(api_key=api_key)

    async def propose(
        self,
        request: AdviceRequest,
        prior_findings: list[Finding] | None = None,
    ) -> tuple[Proposal, int, int]:
        user_content = self._build_prompt(request, prior_findings)

        response = await generate_with_retry(
            self.client,
            model=self.model,
            contents=user_content,
            config=types.GenerateContentConfig(
                system_instruction=_SYSTEM_PROMPT,
                temperature=self.temperature,
                response_mime_type="application/json",
                response_schema=Proposal,
                max_output_tokens=2048,
            ),
        )

        proposal = response.parsed if isinstance(response.parsed, Proposal) else Proposal.model_validate_json(response.text)
        usage = response.usage_metadata
        return proposal, usage.prompt_token_count or 0, usage.candidates_token_count or 0

    @staticmethod
    def _build_prompt(request: AdviceRequest, prior_findings: list[Finding] | None) -> str:
        c = request.client
        profile = (
            f"Client profile:\n"
            f"- tier: {c.tier}\n"
            f"- jurisdiction: {request.jurisdiction}\n"
            f"- risk tolerance assessed on: {c.risk_tolerance_assessed_on or 'not on file'}\n"
            f"- investment horizon: {c.investment_horizon_years} years\n"
            f"- liquid net worth: {c.liquid_net_worth}\n"
            f"- primary language: {c.primary_language}\n"
            f"- existing annuity: {c.existing_annuity}\n\n"
            f"Query: {request.query}\n"
            f"Product type under consideration: {request.product_type}\n"
            f"Notional: {request.notional}\n"
        )
        if not prior_findings:
            return profile

        findings_text = "\n".join(
            f"- [{f.clause_id}] ({f.severity}): {f.quoted_provision}\n  remedy: {f.remedy}"
            for f in prior_findings
        )
        return f"{profile}\n{_REVISION_NOTE}\n\n{findings_text}"
