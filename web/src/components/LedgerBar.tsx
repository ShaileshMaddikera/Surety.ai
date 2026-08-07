import type { AuditRecord } from "../types";

function fmtMs(ms: number): string {
  return ms >= 1000 ? `${(ms / 1000).toFixed(1)}s` : `${ms}ms`;
}

export function LedgerBar({ audit }: { audit: AuditRecord | null }) {
  if (!audit) {
    return (
      <div className="font-data text-xs text-annotation px-6 py-3 border-t border-rule bg-record">
        No adjudications yet. Submit a recommendation to open a docket.
      </div>
    );
  }

  const totalTokens = audit.total_input_tokens + audit.total_output_tokens;
  const precedentCount = audit.precedent_case_id ? 1 : 0;

  return (
    <div className="font-data text-xs px-6 py-3 border-t border-rule bg-record flex flex-wrap gap-x-6 gap-y-1">
      <span>{audit.rounds.length} round{audit.rounds.length !== 1 ? "s" : ""}</span>
      <span>{fmtMs(audit.total_duration_ms)}</span>
      <span>{totalTokens.toLocaleString()} tok</span>
      <span>${audit.estimated_cost_usd.toFixed(3)}</span>
      <span>{precedentCount} precedent{precedentCount !== 1 ? "s" : ""} applied</span>
      <span className="text-annotation ml-auto">{audit.jurisdiction}</span>
    </div>
  );
}
