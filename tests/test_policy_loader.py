from pathlib import Path

import pytest

from api.policy_loader import load_corpus, load_full_history, parse_policy_file

POLICY_DIR = Path(__file__).resolve().parent.parent / "policy"


def write(tmp_path, name, body):
    path = tmp_path / name
    path.write_text(body)
    return path


def test_real_corpus_parses(corpus):
    assert "acme-12-3" in corpus
    for clause in corpus.values():
        assert clause.text, clause.id
        assert clause.severity in {"blocking", "conditional", "advisory"}


def test_superseded_version_is_never_served(corpus):
    text = corpus["acme-12-3"].text
    assert "12 months" in text
    assert "24 months" not in text


def test_full_history_keeps_superseded_version():
    versions = [c for c in load_full_history(POLICY_DIR) if c.id == "acme-12-3"]
    assert len(versions) == 2


def test_parse_clause_fields(tmp_path):
    path = write(
        tmp_path,
        "p.md",
        "# Test Policy\n> effective: 2026-01-01\n> jurisdiction: us-sec\n\n"
        "## §1.1 — First rule {#t-1-1}\nseverity: blocking\n\nDo not do the thing.\n",
    )
    [clause] = parse_policy_file(path)
    assert (clause.id, clause.section, clause.title) == ("t-1-1", "§1.1", "First rule")
    assert clause.severity == "blocking"
    assert clause.text == "Do not do the thing."


def test_missing_severity_is_an_error(tmp_path):
    path = write(
        tmp_path,
        "p.md",
        "# T\n> effective: 2026-01-01\n> jurisdiction: us-sec\n\n## §1 — R {#r-1}\n\nBody.\n",
    )
    with pytest.raises(ValueError, match="severity"):
        parse_policy_file(path)


def test_missing_frontmatter_is_an_error(tmp_path):
    path = write(tmp_path, "p.md", "# T\n\n## §1 — R {#r-1}\nseverity: advisory\n\nBody.\n")
    with pytest.raises(ValueError, match="frontmatter"):
        parse_policy_file(path)


def test_newest_current_version_wins(tmp_path):
    clause = "## §1 — R {{#r-1}}\nseverity: advisory\n\n{body}\n"
    write(tmp_path, "a.md", "# A\n> effective: 2025-01-01\n> jurisdiction: x\n\n" + clause.format(body="old"))
    write(tmp_path, "b.md", "# B\n> effective: 2026-01-01\n> jurisdiction: x\n\n" + clause.format(body="new"))
    assert load_corpus(tmp_path)["r-1"].text == "new"
