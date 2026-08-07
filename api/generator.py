"""The Generator — proposes a recommendation. Gets the client profile, and on
round 2+ the violated clause text ONLY, never the Checker's reasoning (design
rule #4: full visibility teaches it to write around the checker instead of
writing compliant advice).
"""

import os

from anthropic import AsyncAnthropic

from .models import AdviceRequest, Finding, Proposal

_PROPOSAL_TOOL = {
    "name": "submit_proposal",
    "description": "Submit a structured investment recommendation for compliance review.",
    "input_schema": {
        "type": "object",
        "properties": {
            "recommendation": {"type": "string", "description": "The concrete recommendation to the client."},
            "rationale": {"type": "string", "description": "Why this recommendation fits the client's profile."},
            "assumptions": {"type": "array", "items": {"type": "string"}},
            "disclosures_included": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Disclosures you are including alongside the recommendation.",
            },
            "sources": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "title": {"type": "string"},
                        "url": {"type": "string"},
                        "note": {"type": "string"},
                    },
                    "required": ["title"],
                },
            },
        },
        "required": ["recommendation", "rationale"],
    },
}

_SYSTEM_PROMPT = """You are the Generator in a regulated financial-advice adjudication \
system. You research and propose one concrete recommendation for the given client and \
query. You are not the compliance authority — a separate Checker will contest your \
proposal against a policy corpus. Be specific and concrete: name the product, the \
sizing, and the disclosures you believe apply. Do not hedge with "consult a compliance \
officer" — that is not a recommendation. Submit your proposal via the submit_proposal \
tool only."""

_REVISION_NOTE = """Your prior proposal was found non-compliant with the following \
provision(s). Revise your recommendation to comply. Do not argue the finding — treat \
it as settled and produce a compliant proposal."""


class Generator:
    def __init__(self) -> None:
        self.model = os.environ.get("GENERATOR_MODEL", "claude-sonnet-4-5")
        self.temperature = float(os.environ.get("GENERATOR_TEMPERATURE", "0.3"))
        self.client = AsyncAnthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))

    async def propose(
        self,
        request: AdviceRequest,
        prior_findings: list[Finding] | None = None,
    ) -> tuple[Proposal, int, int]:
        user_content = self._build_prompt(request, prior_findings)

        response = await self.client.messages.create(
            model=self.model,
            max_tokens=2048,
            temperature=self.temperature,
            system=_SYSTEM_PROMPT,
            tools=[_PROPOSAL_TOOL],
            tool_choice={"type": "tool", "name": "submit_proposal"},
            messages=[{"role": "user", "content": user_content}],
        )

        tool_use = next(b for b in response.content if b.type == "tool_use")
        proposal = Proposal.model_validate(tool_use.input)
        return proposal, response.usage.input_tokens, response.usage.output_tokens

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
