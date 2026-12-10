"""The checker's server-side validation is the safety boundary of the whole
system (see CLAUDE.md). These tests pin it down without any model calls."""

import pytest

from api.checker import _RawFinding, _derive_verdict, _quote_overlaps, _validate_findings
from api.models import Finding

ACME_12_3_SUPERSEDED = (
    "documented risk-tolerance assessment has been completed within the preceding 24 months."
)


def raw(clause_id, quote, severity="advisory"):
    return _RawFinding(
        clause_id=clause_id,
        severity=severity,
        quoted_provision=quote,
        rationale="r",
        remedy="m",
    )


class TestQuoteOverlaps:
    def test_exact_substring_passes(self, corpus):
        text = corpus["acme-12-3"].text
        assert _quote_overlaps("completed within the preceding 12 months", text)

    def test_whitespace_and_case_are_ignored(self, corpus):
        text = corpus["acme-12-3"].text
        assert _quote_overlaps("COMPLETED   within\nthe preceding 12 MONTHS", text)

    def test_minor_drift_still_passes(self, corpus):
        text = corpus["acme-12-3"].text
        # Missing "a", trailing punctuation changed.
        assert _quote_overlaps(
            "may not be recommended to retail client unless a documented risk-tolerance assessment",
            text,
        )

    def test_empty_quote_fails(self, corpus):
        assert not _quote_overlaps("   ", corpus["acme-12-3"].text)

    def test_superseded_text_with_changed_number_fails(self, corpus):
        # The 2024 version said 24 months; the current clause says 12.
        assert not _quote_overlaps(ACME_12_3_SUPERSEDED, corpus["acme-12-3"].text)

    def test_common_words_alone_fail(self, corpus):
        assert not _quote_overlaps(
            "the client is in the and of a to it", corpus["acme-12-3"].text
        )

    def test_shuffled_clause_words_fail(self, corpus):
        shuffled = (
            "months preceding the within completed been has assessment "
            "risk-tolerance documented"
        )
        assert not _quote_overlaps(shuffled, corpus["acme-12-3"].text)

    def test_words_inside_other_words_do_not_count(self):
        # Old check used substring search, so "act" matched "contract" etc.
        clause = "The contract requires an annual statement of account."
        assert not _quote_overlaps("act requires annual state count", clause)

    def test_short_paraphrase_fails(self, corpus):
        assert not _quote_overlaps("retail risk rules", corpus["acme-12-3"].text)


class TestValidateFindings:
    def test_unknown_clause_is_dropped(self, policy_store):
        valid, dropped = _validate_findings([raw("acme-99-9", "anything at all here")], policy_store)
        assert valid == []
        assert dropped[0]["drop_reason"].startswith("clause_id does not resolve")

    def test_fabricated_quote_is_dropped(self, policy_store):
        valid, dropped = _validate_findings(
            [raw("acme-12-3", "clients must hold at least one million dollars in cash")],
            policy_store,
        )
        assert valid == []
        assert "quoted_provision not found" in dropped[0]["drop_reason"]

    def test_superseded_quote_is_dropped(self, policy_store):
        valid, dropped = _validate_findings([raw("acme-12-3", ACME_12_3_SUPERSEDED)], policy_store)
        assert valid == []
        assert len(dropped) == 1

    def test_severity_comes_from_corpus_not_model(self, policy_store, corpus):
        quote = "completed within the preceding 12 months"
        valid, dropped = _validate_findings(
            [raw("acme-12-3", quote, severity="advisory")], policy_store
        )
        assert dropped == []
        assert valid[0].severity == corpus["acme-12-3"].severity == "blocking"

    def test_mixed_batch_keeps_only_valid(self, policy_store):
        findings = [
            raw("acme-12-3", "completed within the preceding 12 months"),
            raw("made-up-1", "completed within the preceding 12 months"),
            raw("acme-12-3", ACME_12_3_SUPERSEDED),
        ]
        valid, dropped = _validate_findings(findings, policy_store)
        assert [f.clause_id for f in valid] == ["acme-12-3"]
        assert len(dropped) == 2


def finding(severity):
    return Finding(clause_id="x", severity=severity, quoted_provision="q", rationale="r", remedy="m")


@pytest.mark.parametrize(
    "severities, expected",
    [
        ([], "cleared"),
        (["advisory"], "cleared"),
        (["advisory", "conditional"], "conditional"),
        (["conditional", "blocking"], "blocked"),
        (["blocking"], "blocked"),
    ],
)
def test_derive_verdict(severities, expected):
    assert _derive_verdict([finding(s) for s in severities]) == expected


def test_dropped_blocking_finding_cannot_block(policy_store):
    # A hallucinated blocking finding must never turn into a block.
    valid, _ = _validate_findings([raw("acme-12-3", "invented text that is not in the clause")], policy_store)
    assert _derive_verdict(valid) == "cleared"
