"""Local SQLite audit ledger — stands in for the Snowflake ledger in this POC.

Same responsibilities Snowflake would have: an immutable audit record per
adjudication, plus gate-block events logged separately so "N% of requests
never reached a model" is a real, queryable number. Swapping this for a real
Snowflake connector later means replacing this module only — callers
(orchestrator.py, main.py) depend on the functions below, not on SQLite.
"""

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime

from .models import AdviceRequest, AuditRecord, GateResult, PrecedentCase

# Approximate Gemini 2.5 Flash PAID-TIER pricing (USD per million tokens), used
# only as a cost *estimate* for the ledger bar / eval report once free-tier
# quota is exceeded — within the free tier, actual cost is $0. Not a billing
# source of truth.
PRICE_PER_MTOK_IN = 0.30
PRICE_PER_MTOK_OUT = 2.50


def _db_path() -> str:
    return os.environ.get("LEDGER_SQLITE_PATH", "./adjudicator_ledger.db")


@contextmanager
def _conn():
    conn = sqlite3.connect(_db_path())
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with _conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS gate_blocks (
                request_id TEXT PRIMARY KEY,
                jurisdiction TEXT,
                product_type TEXT,
                gate_result_json TEXT,
                created_at TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_records (
                request_id TEXT PRIMARY KEY,
                jurisdiction TEXT,
                final_verdict TEXT,
                rounds_used INTEGER,
                total_duration_ms INTEGER,
                total_input_tokens INTEGER,
                total_output_tokens INTEGER,
                estimated_cost_usd REAL,
                precedent_case_id TEXT,
                record_json TEXT,
                created_at TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS precedent_cases (
                case_id TEXT PRIMARY KEY,
                jurisdiction TEXT,
                fingerprint TEXT,
                final_verdict TEXT,
                clause_ids_json TEXT,
                rounds_used INTEGER,
                created_at TEXT
            )
            """
        )


def estimate_cost_usd(input_tokens: int, output_tokens: int) -> float:
    return (input_tokens / 1_000_000) * PRICE_PER_MTOK_IN + (output_tokens / 1_000_000) * PRICE_PER_MTOK_OUT


def record_gate_block(request: AdviceRequest, gate_result: GateResult) -> None:
    with _conn() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO gate_blocks VALUES (?, ?, ?, ?, ?)",
            (
                request.request_id,
                request.jurisdiction,
                request.product_type,
                gate_result.model_dump_json(),
                datetime.utcnow().isoformat(),
            ),
        )


def record_audit(record: AuditRecord) -> None:
    with _conn() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO audit_records VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                record.request_id,
                record.jurisdiction,
                record.final_verdict,
                len(record.rounds),
                record.total_duration_ms,
                record.total_input_tokens,
                record.total_output_tokens,
                record.estimated_cost_usd,
                record.precedent_case_id,
                record.model_dump_json(),
                record.created_at.isoformat(),
            ),
        )


def record_precedent(case: PrecedentCase) -> None:
    with _conn() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO precedent_cases VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                case.case_id,
                case.jurisdiction,
                case.fingerprint,
                case.final_verdict,
                json.dumps(case.clause_ids),
                case.rounds_used,
                case.created_at.isoformat(),
            ),
        )


def all_precedent_cases() -> list[PrecedentCase]:
    """Hydrate the in-memory PrecedentStore fallback from disk at startup, so
    accumulated precedent survives a server restart instead of resetting to
    empty every time — without this, "rounds fall as precedent accumulates"
    would only ever be true within a single process lifetime.
    """
    with _conn() as conn:
        rows = conn.execute("SELECT * FROM precedent_cases ORDER BY created_at ASC").fetchall()
    return [
        PrecedentCase(
            case_id=r["case_id"],
            jurisdiction=r["jurisdiction"],
            fingerprint=r["fingerprint"],
            final_verdict=r["final_verdict"],
            clause_ids=json.loads(r["clause_ids_json"]),
            rounds_used=r["rounds_used"],
        )
        for r in rows
    ]


def get_ledger_summary() -> dict:
    """Aggregate stats for the ledger bar: gate-block rate, mean rounds,
    total cost, rounds-per-adjudication trend (falls as precedent accumulates).
    """
    with _conn() as conn:
        gate_total = conn.execute("SELECT COUNT(*) c FROM gate_blocks").fetchone()["c"]
        model_rows = conn.execute(
            "SELECT rounds_used, total_duration_ms, total_input_tokens, "
            "total_output_tokens, estimated_cost_usd, created_at FROM audit_records "
            "ORDER BY created_at ASC"
        ).fetchall()

    model_total = len(model_rows)
    total_requests = gate_total + model_total
    mean_rounds = sum(r["rounds_used"] for r in model_rows) / model_total if model_total else 0.0
    total_cost = sum(r["estimated_cost_usd"] for r in model_rows)
    rounds_trend = [r["rounds_used"] for r in model_rows]

    return {
        "total_requests": total_requests,
        "gate_blocked_count": gate_total,
        "gate_blocked_rate": (gate_total / total_requests) if total_requests else 0.0,
        "model_adjudicated_count": model_total,
        "mean_rounds_to_resolve": mean_rounds,
        "rounds_trend": rounds_trend,
        "total_cost_usd": total_cost,
    }


def all_audit_records() -> list[dict]:
    with _conn() as conn:
        rows = conn.execute("SELECT record_json FROM audit_records ORDER BY created_at ASC").fetchall()
    return [json.loads(r["record_json"]) for r in rows]
