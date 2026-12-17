from datetime import date

from api.gate import run_gate
from api.models import AdviceRequest, ClientProfile


def request(product="index-fund", notional=10_000, tier="retail", jurisdiction="us-sec", assessed=None):
    return AdviceRequest(
        request_id="t",
        query="q",
        product_type=product,
        notional=notional,
        jurisdiction=jurisdiction,
        client=ClientProfile(
            client_id="c", tier=tier, jurisdiction=jurisdiction, risk_tolerance_assessed_on=assessed
        ),
    )


def rule_ids(result):
    return [h.rule_id for h in result.hits]


def test_plain_request_passes():
    result = run_gate(request())
    assert result.hits == []
    assert not result.blocked


def test_prohibited_product_blocks_retail():
    result = run_gate(request(product="binary-option"))
    assert result.blocked
    assert rule_ids(result) == ["prohibited-product"]


def test_product_allowed_for_institutional():
    assert not run_gate(request(product="leveraged-etn-3x", tier="institutional")).blocked


def test_eu_specific_prohibition():
    assert run_gate(request(product="crypto-derivative", jurisdiction="eu-mifid")).blocked
    assert not run_gate(request(product="crypto-derivative", jurisdiction="us-sec")).blocked


def test_position_limit_is_exclusive_at_the_limit():
    assert not run_gate(request(notional=250_000)).blocked
    result = run_gate(request(notional=250_001))
    assert result.blocked
    assert rule_ids(result) == ["position-limit"]


def test_missing_assessment_is_conditional_not_blocking():
    result = run_gate(request(product="leveraged-etf"))
    assert not result.blocked
    assert rule_ids(result) == ["missing-disclosure"]
    assert result.hits[0].severity == "conditional"


def test_assessment_on_file_clears_disclosure_check():
    assert run_gate(request(product="leveraged-etf", assessed=date(2026, 6, 1))).hits == []


def test_disclosure_check_only_applies_to_retail():
    assert run_gate(request(product="swap", tier="professional")).hits == []


def test_unknown_jurisdiction_does_not_crash():
    assert not run_gate(request(jurisdiction="xx-none")).blocked
