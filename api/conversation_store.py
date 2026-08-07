"""SQLite-backed conversation store — transcript is the evidence base for review."""

import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime

from .models import (
    ClientProfile,
    Conversation,
    CreateConversationRequest,
    Message,
    MessageRole,
    UpdateConversationRequest,
)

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


def init_conversations_db() -> None:
    with _conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                jurisdiction TEXT NOT NULL,
                product_type TEXT NOT NULL,
                notional REAL NOT NULL,
                client_json TEXT NOT NULL,
                messages_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )


def _row_to_conversation(row: sqlite3.Row) -> Conversation:
    return Conversation(
        id=row["id"],
        jurisdiction=row["jurisdiction"],
        product_type=row["product_type"],
        notional=row["notional"],
        client=ClientProfile.model_validate_json(row["client_json"]),
        messages=[Message.model_validate(m) for m in json.loads(row["messages_json"])],
        created_at=datetime.fromisoformat(row["created_at"]),
    )


def create_conversation(req: CreateConversationRequest) -> Conversation:
    conv_id = f"conv-{uuid.uuid4().hex[:12]}"
    client = ClientProfile(
        client_id=f"c-{conv_id}",
        tier=req.client_tier,
        jurisdiction=req.jurisdiction,
        risk_tolerance_assessed_on=req.risk_tolerance_assessed_on,
        investment_horizon_years=req.investment_horizon_years,
        liquid_net_worth=req.liquid_net_worth,
        primary_language=req.primary_language,
        existing_annuity=req.existing_annuity,
    )
    conv = Conversation(
        id=conv_id,
        jurisdiction=req.jurisdiction,
        product_type=req.product_type,
        notional=req.notional,
        client=client,
    )
    with _conn() as conn:
        conn.execute(
            """
            INSERT INTO conversations (id, jurisdiction, product_type, notional, client_json, messages_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                conv.id,
                conv.jurisdiction,
                conv.product_type,
                conv.notional,
                client.model_dump_json(),
                "[]",
                conv.created_at.isoformat(),
            ),
        )
    return conv


def get_conversation(conv_id: str) -> Conversation | None:
    with _conn() as conn:
        row = conn.execute("SELECT * FROM conversations WHERE id = ?", (conv_id,)).fetchone()
    if row is None:
        return None
    return _row_to_conversation(row)


def _save(conv: Conversation) -> None:
    with _conn() as conn:
        conn.execute(
            """
            UPDATE conversations
            SET jurisdiction = ?, product_type = ?, notional = ?, client_json = ?, messages_json = ?
            WHERE id = ?
            """,
            (
                conv.jurisdiction,
                conv.product_type,
                conv.notional,
                conv.client.model_dump_json(),
                json.dumps([m.model_dump(mode="json") for m in conv.messages]),
                conv.id,
            ),
        )


def append_message(conv_id: str, role: MessageRole, content: str) -> Conversation | None:
    conv = get_conversation(conv_id)
    if conv is None:
        return None
    conv.messages.append(Message(role=role, content=content))
    _save(conv)
    return conv


def update_conversation(conv_id: str, patch: UpdateConversationRequest) -> Conversation | None:
    conv = get_conversation(conv_id)
    if conv is None:
        return None
    if patch.product_type is not None:
        conv.product_type = patch.product_type
    if patch.notional is not None:
        conv.notional = patch.notional
    if patch.client_tier is not None:
        conv.client.tier = patch.client_tier
    if patch.risk_tolerance_assessed_on is not None:
        conv.client.risk_tolerance_assessed_on = patch.risk_tolerance_assessed_on
    if patch.investment_horizon_years is not None:
        conv.client.investment_horizon_years = patch.investment_horizon_years
    if patch.liquid_net_worth is not None:
        conv.client.liquid_net_worth = patch.liquid_net_worth
    if patch.existing_annuity is not None:
        conv.client.existing_annuity = patch.existing_annuity
    _save(conv)
    return conv
