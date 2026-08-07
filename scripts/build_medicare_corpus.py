#!/usr/bin/env python3
"""One-time (re-runnable) converter: pulls a curated slice of real NCD/LCD
coverage determinations out of context/medicare-coverage-database/ and
writes them as policy/medicare/*.md clauses in our standard corpus format.

This is NOT a general CSV-to-corpus pipeline — the source CSVs hold ~950
active LCDs and ~360 NCDs, most as multi-thousand-word HTML. Hand-curating
which records go in (and how much of each to excerpt) is a real editorial
judgment call per record, same as authoring the original financial corpus
was. To add more: extend CURATED_NCD / CURATED_LCD below with a new
(id, our_clause_id, section, title, severity, extractor) entry, and re-run.

    python -m scripts.build_medicare_corpus
"""

import csv
import html
import re
import sys
from pathlib import Path

csv.field_size_limit(sys.maxsize)

ROOT = Path(__file__).resolve().parent.parent
NCD_CSV = ROOT / "context/medicare-coverage-database/ncd/csv/ncd_trkg.csv"
LCD_CSV = ROOT / "context/medicare-coverage-database/current_lcd/csv/lcd.csv"
OUT_DIR = ROOT / "policy/medicare"


def clean_html(text: str) -> str:
    text = html.unescape(text)
    text = re.sub(r"<li[^>]*>", " - ", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\s*\n\s*", "\n", text)
    return text.strip()


def excerpt(text: str, start_marker: str | None, max_chars: int) -> str:
    if start_marker:
        idx = text.find(start_marker)
        if idx >= 0:
            text = text[idx:]
    text = text[:max_chars].strip()
    return text + " […]" if len(text) == max_chars else text


# (NCD_id, our_id, section, title, severity, effective_date, start_marker, max_chars)
CURATED_NCD = [
    ("2", "ncd-100-7", "§100.7", "Colonic Irrigation", "blocking", None, 4000),
    (
        "4",
        "ncd-240-3",
        "§240.3",
        "Heat Treatment for Pulmonary Conditions",
        "blocking",
        None,
        4000,
    ),
    (
        "3",
        "ncd-150-1",
        "§150.1",
        "Manipulation of the Rib Cage and Head",
        "conditional",
        None,
        4000,
    ),
    (
        "1",
        "ncd-310-1",
        "§310.1",
        "Routine Costs in Clinical Trials",
        "conditional",
        None,
        2500,
    ),
]

# (LCD_id, our_id, section, title, severity, start_marker, max_chars)
CURATED_LCD = [
    (
        "33267",
        "lcd-33267-covered",
        "L33267",
        "B-Type Natriuretic Peptide (BNP) — Covered Indications",
        "conditional",
        "Covered Indications",
        1400,
    ),
    (
        "33267",
        "lcd-33267-limits",
        "L33267",
        "B-Type Natriuretic Peptide (BNP) — Limitations",
        "blocking",
        "Limitations",
        1200,
    ),
    (
        "33261",
        "lcd-33261",
        "L33261",
        "Allergy Testing — Covered Indications (excerpt)",
        "conditional",
        "Covered Indications",
        2000,
    ),
    (
        "33252",
        "lcd-33252",
        "L33252",
        "Psychiatric Diagnostic Evaluation (excerpt)",
        "conditional",
        "Section I: Psychiatric Diagnostic Evaluation",
        2000,
    ),
]


def load_ncd_rows() -> dict[str, dict]:
    with open(NCD_CSV, encoding="utf-8", errors="replace") as f:
        return {r["NCD_id"]: r for r in csv.DictReader(f)}


def load_lcd_rows() -> dict[str, dict]:
    with open(LCD_CSV, encoding="utf-8", errors="replace") as f:
        return {r["lcd_id"]: r for r in csv.DictReader(f)}


def fmt_date(raw: str) -> str:
    return raw.split(" ")[0] if raw else "1966-01-01"


def build() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ncd_rows = load_ncd_rows()
    lcd_rows = load_lcd_rows()

    ncd_blocks = []
    for ncd_id, our_id, section, title, severity, start_marker, max_chars in CURATED_NCD:
        row = ncd_rows[ncd_id]
        text = excerpt(clean_html(row["indctn_lmtn"]), start_marker, max_chars)
        eff = fmt_date(row["NCD_efctv_dt"])
        ncd_blocks.append(
            f"## {section} — {title} {{#{our_id}}}\n"
            f"severity: {severity}\n\n"
            f"{text}\n\n"
            f"*Source: NCD Manual Section {row['NCD_mnl_sect']}, effective {eff}.*"
        )

    ncd_doc = (
        "# CMS National Coverage Determinations (NCD) — curated excerpts\n"
        "> effective: 2026-08-07\n"
        "> supersedes: none\n"
        "> jurisdiction: medicare\n"
        ">\n"
        "> A curated slice of real NCDs from the CMS Medicare Coverage Database\n"
        "> (context/medicare-coverage-database/ncd/), not the full ~360-record set.\n"
        "> NCDs are nationwide — they take precedence over any conflicting LCD.\n"
        "> Extend via scripts/build_medicare_corpus.py.\n\n"
        + "\n\n".join(ncd_blocks)
        + "\n"
    )
    (OUT_DIR / "ncd-coverage-determinations.md").write_text(ncd_doc)

    lcd_blocks = []
    for lcd_id, our_id, section, title, severity, start_marker, max_chars in CURATED_LCD:
        row = lcd_rows[lcd_id]
        text = excerpt(clean_html(row["indication"]), start_marker, max_chars)
        eff = fmt_date(row["rev_eff_date"] or row["orig_det_eff_date"])
        lcd_blocks.append(
            f"## {section} — {title} {{#{our_id}}}\n"
            f"severity: {severity}\n\n"
            f"{text}\n\n"
            f"*Source: {row['title']}, LCD {lcd_id}, revision effective {eff}. "
            f"Local coverage — applies where no conflicting NCD exists.*"
        )

    lcd_doc = (
        "# CMS Local Coverage Determinations (LCD) — curated excerpts\n"
        "> effective: 2026-08-07\n"
        "> supersedes: none\n"
        "> jurisdiction: medicare\n"
        ">\n"
        "> A curated slice of real active LCDs from the CMS Medicare Coverage\n"
        "> Database (context/medicare-coverage-database/current_lcd/), not the\n"
        "> full ~950-record set. LCDs are regional (Medicare Administrative\n"
        "> Contractor-specific); if an NCD conflicts with an LCD, the NCD wins.\n"
        "> Extend via scripts/build_medicare_corpus.py.\n\n"
        + "\n\n".join(lcd_blocks)
        + "\n"
    )
    (OUT_DIR / "lcd-coverage-determinations.md").write_text(lcd_doc)

    print(f"Wrote {len(CURATED_NCD)} NCD clauses -> {OUT_DIR / 'ncd-coverage-determinations.md'}")
    print(f"Wrote {len(CURATED_LCD)} LCD clauses -> {OUT_DIR / 'lcd-coverage-determinations.md'}")


if __name__ == "__main__":
    build()
