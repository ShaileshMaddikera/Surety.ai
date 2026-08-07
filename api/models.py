from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

Severity = Literal["blocking", "conditional", "advisory"]
Verdict = Literal["cleared", "conditional", "blocked"]
FinalVerdict = Literal["cleared", "cleared_with_conditions", "blocked", "escalated"]


class Clause(BaseModel):
    id: str  # e.g. "acme-12-3"
    source: str  # e.g. "Acme Capital — Suitability Policy"
    section: str  # e.g. "§12.3"
    title: str
    text: str
    severity: Severity
    jurisdiction: str
    effective_from: date
    superseded_by: date | None = None  # effective_from of the version that replaced it

    @property
    def is_current(self) -> bool:
        if self.superseded_by is None:
            return True
        return self.superseded_by > date.today()


class ClientProfile(BaseModel):
    client_id: str
    tier: Literal["retail", "professional", "institutional"]
    jurisdiction: str
    risk_tolerance_assessed_on: date | None = None
    investment_horizon_years: float | None = None
    liquid_net_worth: float | None = None
    primary_language: str = "en"
    existing_annuity: bool = False


class AdviceRequest(BaseModel):
    request_id: str
    query: str
    product_type: str
    notional: float
    jurisdiction: str
    client: ClientProfile

    @property
    def client_tier(self) -> str:
        return self.client.tier


class GateHit(BaseModel):
    rule_id: str
    severity: Severity
    message: str


class GateResult(BaseModel):
    hits: list[GateHit] = Field(default_factory=list)
    blocked: bool = False


class Source(BaseModel):
    title: str
    url: str | None = None
    note: str | None = None


class Proposal(BaseModel):
    recommendation: str
    rationale: str
    assumptions: list[str] = Field(default_factory=list)
    disclosures_included: list[str] = Field(default_factory=list)
    sources: list[Source] = Field(default_factory=list)


class Finding(BaseModel):
    clause_id: str
    severity: Severity
    quoted_provision: str
    rationale: str
    remedy: str


class Adjudication(BaseModel):
    verdict: Verdict
    findings: list[Finding] = Field(default_factory=list)
    precedent_used: list[str] = Field(default_factory=list)
    dropped_findings: list[dict] = Field(default_factory=list)  # hallucinated citations, logged not shown


class Round(BaseModel):
    n: int
    proposal: Proposal
    adjudication: Adjudication
    duration_ms: int
    input_tokens: int
    output_tokens: int


class PrecedentCase(BaseModel):
    case_id: str
    jurisdiction: str
    fingerprint: str
    final_verdict: FinalVerdict
    clause_ids: list[str] = Field(default_factory=list)
    rounds_used: int
    created_at: datetime = Field(default_factory=datetime.utcnow)


class AuditRecord(BaseModel):
    request_id: str
    jurisdiction: str
    final_verdict: FinalVerdict
    rounds: list[Round]
    gate_result: GateResult
    precedent_case_id: str | None = None
    total_duration_ms: int
    total_input_tokens: int
    total_output_tokens: int
    estimated_cost_usd: float
    created_at: datetime = Field(default_factory=datetime.utcnow)


MessageRole = Literal["user", "assistant"]


class Message(BaseModel):
    role: MessageRole
    content: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class Conversation(BaseModel):
    id: str
    jurisdiction: str
    product_type: str
    notional: float
    client: ClientProfile
    messages: list[Message] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=datetime.utcnow)


class CreateConversationRequest(BaseModel):
    jurisdiction: str = "us-sec"
    product_type: str = "leveraged-etf"
    notional: float = 22000
    client_tier: Literal["retail", "professional", "institutional"] = "retail"
    risk_tolerance_assessed_on: date | None = None
    investment_horizon_years: float | None = 2
    liquid_net_worth: float | None = 150000
    primary_language: str = "en"
    existing_annuity: bool = False


class SendMessageRequest(BaseModel):
    content: str


class UpdateConversationRequest(BaseModel):
    product_type: str | None = None
    notional: float | None = None
    client_tier: Literal["retail", "professional", "institutional"] | None = None
    risk_tolerance_assessed_on: date | None = None
    investment_horizon_years: float | None = None
    liquid_net_worth: float | None = None
    existing_annuity: bool | None = None
