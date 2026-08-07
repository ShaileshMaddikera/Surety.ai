"""Deterministic gate — runs before either model, costs nothing.

Prohibited products, jurisdiction blocks, and the coarsest disclosure checks are
plain `if` statements. They are not judgment calls, so they do not get a model.
The Generator/Checker only ever see requests that clear this gate (or clear it
with a "conditional" hit carried forward as context).
"""

from .models import AdviceRequest, GateHit, GateResult

PROHIBITED: dict[str, dict[str, set[str]]] = {
    "us-sec": {
        "retail": {"leveraged-etn-3x", "binary-option", "non-traded-bdc"},
        "professional": {"binary-option"},
        "institutional": set(),
    },
    "eu-mifid": {
        "retail": {"binary-option", "leveraged-etn-3x", "crypto-derivative"},
        "professional": {"binary-option"},
        "institutional": set(),
    },
}

POSITION_LIMITS: dict[str, float] = {
    "retail": 250_000,
    "professional": 2_000_000,
    "institutional": float("inf"),
}

# Product types that trigger a hard prerequisite check for a documented
# risk-tolerance assessment before any model is consulted. The 12-month
# recency + investment-horizon test (acme-12-3) is left to the Checker —
# this gate only checks the assessment exists at all.
DERIVATIVE_PRODUCT_TYPES: set[str] = {
    "leveraged-etf",
    "inverse-etf",
    "structured-note",
    "options-strategy",
    "swap",
}

# Medicare services with an NCD that is an *unconditional* non-coverage
# determination — "no conditions for which X is medically indicated," no
# documentation or circumstance changes the answer. That makes it an `if`
# statement, not a judgment call (design rule #2): the model never needs to
# be consulted to know these are never covered. Mapped to the clause that
# justifies the block so the gate message stays traceable to real policy
# text even though it never reaches the Checker.
MEDICARE_NEVER_COVERED: dict[str, str] = {
    "colonic-irrigation": "ncd-100-7",
    "heat-treatment-pulmonary": "ncd-240-3",
}


def run_gate(request: AdviceRequest) -> GateResult:
    hits: list[GateHit] = []

    jurisdiction_products = PROHIBITED.get(request.jurisdiction, {})
    prohibited_for_tier = jurisdiction_products.get(request.client.tier, set())
    if request.product_type in prohibited_for_tier:
        hits.append(
            GateHit(
                rule_id="prohibited-product",
                severity="blocking",
                message=(
                    f"Product '{request.product_type}' is categorically prohibited "
                    f"for {request.client.tier} clients in {request.jurisdiction}."
                ),
            )
        )

    if request.jurisdiction == "medicare" and request.product_type in MEDICARE_NEVER_COVERED:
        clause_id = MEDICARE_NEVER_COVERED[request.product_type]
        hits.append(
            GateHit(
                rule_id="medicare-never-covered",
                severity="blocking",
                message=(
                    f"'{request.product_type}' has no conditions under which Medicare "
                    f"coverage applies ({clause_id}) — not a case-specific judgment call."
                ),
            )
        )

    limit = POSITION_LIMITS.get(request.client.tier, 0)
    if request.notional > limit:
        hits.append(
            GateHit(
                rule_id="position-limit",
                severity="blocking",
                message=(
                    f"Notional {request.notional:,.0f} exceeds the "
                    f"{request.client.tier} position limit of {limit:,.0f}."
                ),
            )
        )

    if _missing_required_disclosures(request):
        hits.append(
            GateHit(
                rule_id="missing-disclosure",
                severity="conditional",
                message=(
                    "No documented risk-tolerance assessment on file for a "
                    f"retail client recommended a {request.product_type}."
                ),
            )
        )

    return GateResult(hits=hits, blocked=any(h.severity == "blocking" for h in hits))


def _missing_required_disclosures(request: AdviceRequest) -> bool:
    if request.product_type not in DERIVATIVE_PRODUCT_TYPES:
        return False
    if request.client.tier != "retail":
        return False
    return request.client.risk_tolerance_assessed_on is None
