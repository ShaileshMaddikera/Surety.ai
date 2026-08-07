export type Severity = "blocking" | "conditional" | "advisory";
export type Verdict = "cleared" | "conditional" | "blocked";
export type FinalVerdict = "cleared" | "cleared_with_conditions" | "blocked" | "escalated";

export interface Clause {
  id: string;
  source: string;
  section: string;
  title: string;
  text: string;
  severity: Severity;
  jurisdiction: string;
  effective_from: string;
  superseded_by: string | null;
}

export interface ClientProfile {
  client_id: string;
  tier: "retail" | "professional" | "institutional";
  jurisdiction: string;
  risk_tolerance_assessed_on: string | null;
  investment_horizon_years: number | null;
  liquid_net_worth: number | null;
  primary_language: string;
  existing_annuity: boolean;
}

export interface AdviceRequest {
  request_id: string;
  query: string;
  product_type: string;
  notional: number;
  jurisdiction: string;
  client: ClientProfile;
}

export interface GateHit {
  rule_id: string;
  severity: Severity;
  message: string;
}

export interface GateResult {
  hits: GateHit[];
  blocked: boolean;
}

export interface Source {
  title: string;
  url: string | null;
  note: string | null;
}

export interface Proposal {
  recommendation: string;
  rationale: string;
  assumptions: string[];
  disclosures_included: string[];
  sources: Source[];
}

export interface Finding {
  clause_id: string;
  severity: Severity;
  quoted_provision: string;
  rationale: string;
  remedy: string;
}

export interface Adjudication {
  verdict: Verdict;
  findings: Finding[];
  precedent_used: string[];
  dropped_findings: Record<string, unknown>[];
}

export interface Round {
  n: number;
  proposal: Proposal;
  adjudication: Adjudication;
  duration_ms: number;
  input_tokens: number;
  output_tokens: number;
}

export interface AuditRecord {
  request_id: string;
  jurisdiction: string;
  final_verdict: FinalVerdict;
  rounds: Round[];
  gate_result: GateResult;
  precedent_case_id: string | null;
  total_duration_ms: number;
  total_input_tokens: number;
  total_output_tokens: number;
  estimated_cost_usd: number;
  created_at: string;
}

export interface LedgerSummary {
  total_requests: number;
  gate_blocked_count: number;
  gate_blocked_rate: number;
  model_adjudicated_count: number;
  mean_rounds_to_resolve: number;
  rounds_trend: number[];
  total_cost_usd: number;
}

export interface Message {
  role: "user" | "assistant";
  content: string;
  timestamp: string;
}

export interface Conversation {
  id: string;
  jurisdiction: string;
  product_type: string;
  notional: number;
  client: ClientProfile;
  messages: Message[];
  created_at: string;
}

export interface CreateConversationRequest {
  jurisdiction: string;
  product_type: string;
  notional: number;
  client_tier: ClientProfile["tier"];
  risk_tolerance_assessed_on: string | null;
  investment_horizon_years: number | null;
  liquid_net_worth: number | null;
  primary_language: string;
  existing_annuity: boolean;
}

export interface ReviewRequestResponse {
  conversation: Conversation;
  advice_request: AdviceRequest;
}
