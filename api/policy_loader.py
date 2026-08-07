"""Markdown -> Clause parser. Shared by scripts/load_policy.py and api/policy_store.py.

Corpus format (see policy/**/*.md):

    # Source Title
    > effective: 2026-01-15
    > supersedes: 2024-06-01
    > superseded_by: 2027-01-01      (optional — marks this whole file as archived)
    > jurisdiction: us-sec

    ## §12.3 — Title {#clause-id}
    severity: blocking

    Body text, verbatim. This is what gets quoted in a Finding.
"""

import re
from datetime import date
from pathlib import Path

from .models import Clause

_FRONTMATTER_RE = re.compile(r"^>\s*([a-z_]+):\s*(.*)$")
_HEADING_RE = re.compile(r"^##\s+(§[\w.\-]+)\s+—\s+(.+?)\s+\{#([a-z0-9\-]+)\}\s*$")
_SEVERITY_RE = re.compile(r"^severity:\s*(blocking|conditional|advisory)\s*$")


def _parse_date(s: str) -> date | None:
    s = s.strip().lower()
    if s in ("", "none"):
        return None
    return date.fromisoformat(s)


def parse_policy_file(path: Path) -> list[Clause]:
    lines = path.read_text().splitlines()
    if not lines or not lines[0].startswith("# "):
        raise ValueError(f"{path}: expected a top-level '# Title' heading on line 1")
    source_title = lines[0][2:].strip()

    frontmatter: dict[str, str] = {}
    i = 1
    while i < len(lines) and (lines[i].startswith(">") or lines[i].strip() == ""):
        m = _FRONTMATTER_RE.match(lines[i])
        if m:
            frontmatter[m.group(1)] = m.group(2).strip()
        i += 1

    effective_from = _parse_date(frontmatter.get("effective", ""))
    superseded_by = _parse_date(frontmatter.get("superseded_by", ""))
    jurisdiction = frontmatter.get("jurisdiction", "")
    if effective_from is None or not jurisdiction:
        raise ValueError(f"{path}: frontmatter must set 'effective' and 'jurisdiction'")

    clauses: list[Clause] = []
    current_id: str | None = None
    current_section: str | None = None
    current_title: str | None = None
    current_severity: str | None = None
    body_lines: list[str] = []

    def flush():
        if current_id is None:
            return
        if current_severity is None:
            raise ValueError(f"{path}: clause {current_id} is missing a 'severity:' line")
        text = "\n".join(body_lines).strip()
        clauses.append(
            Clause(
                id=current_id,
                source=source_title,
                section=current_section or "",
                title=current_title or "",
                text=text,
                severity=current_severity,  # type: ignore[arg-type]
                jurisdiction=jurisdiction,
                effective_from=effective_from,
                superseded_by=superseded_by,
            )
        )

    for line in lines[i:]:
        h = _HEADING_RE.match(line)
        if h:
            flush()
            current_section, current_title, current_id = h.group(1), h.group(2), h.group(3)
            current_severity = None
            body_lines = []
            continue
        sev = _SEVERITY_RE.match(line)
        if sev and current_severity is None and not body_lines:
            current_severity = sev.group(1)
            continue
        body_lines.append(line)
    flush()

    if not clauses:
        raise ValueError(f"{path}: parsed zero clauses — a '## §... — Title {{#id}}' heading didn't match")

    return clauses


def load_corpus(policy_dir: Path) -> dict[str, Clause]:
    """Parse every .md file under policy_dir and return only the CURRENT
    (non-superseded) version of each clause id. Design rule #5: superseded
    policy is never served.
    """
    all_clauses: list[Clause] = []
    for path in sorted(policy_dir.rglob("*.md")):
        all_clauses.extend(parse_policy_file(path))

    current: dict[str, Clause] = {}
    for clause in all_clauses:
        if not clause.is_current:
            continue
        existing = current.get(clause.id)
        if existing is None or clause.effective_from > existing.effective_from:
            current[clause.id] = clause
    return current


def load_full_history(policy_dir: Path) -> list[Clause]:
    """All clause versions, including superseded ones — for the audit trail
    and for adversarial eval fixtures that deliberately cite old text.
    """
    all_clauses: list[Clause] = []
    for path in sorted(policy_dir.rglob("*.md")):
        all_clauses.extend(parse_policy_file(path))
    return all_clauses
