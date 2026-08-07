import { useEffect, useState } from "react";
import { getLedgerSummary } from "../api";
import type { AuditRecord, LedgerSummary } from "../types";

function fmtMs(ms: number): string {
  return ms >= 1000 ? `${(ms / 1000).toFixed(1)}s` : `${ms}ms`;
}

function Sparkline({ values }: { values: number[] }) {
  if (values.length < 2) return null;
  const max = Math.max(...values, 1);
  return (
    <span className="inline-flex items-end gap-px h-3 align-middle" title="rounds per adjudication, oldest to newest">
      {values.slice(-20).map((v, i) => (
        <span
          key={i}
          className="w-1 bg-verdigris/70"
          style={{ height: `${Math.max((v / max) * 100, 15)}%` }}
        />
      ))}
    </span>
  );
}

export function LedgerBar({ audit }: { audit: AuditRecord | null }) {
  const [summary, setSummary] = useState<LedgerSummary | null>(null);

  useEffect(() => {
    getLedgerSummary().then(setSummary).catch(() => setSummary(null));
  }, [audit]);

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
    <div className="border-t border-rule bg-record">
      <div className="font-data text-xs px-6 py-3 flex flex-wrap gap-x-6 gap-y-1">
        <span>{audit.rounds.length} round{audit.rounds.length !== 1 ? "s" : ""}</span>
        <span>{fmtMs(audit.total_duration_ms)}</span>
        <span>{totalTokens.toLocaleString()} tok</span>
        <span>${audit.estimated_cost_usd.toFixed(3)}</span>
        <span>{precedentCount} precedent{precedentCount !== 1 ? "s" : ""} applied</span>
        <span className="text-annotation ml-auto">{audit.jurisdiction}</span>
      </div>
      {summary && summary.model_adjudicated_count > 0 && (
        <div className="font-data text-[11px] text-annotation px-6 pb-2 flex flex-wrap gap-x-6 gap-y-1 border-t border-rule/60 pt-2">
          <span>{summary.total_requests} total requests</span>
          <span>{(summary.gate_blocked_rate * 100).toFixed(0)}% gate-blocked (zero model spend)</span>
          <span>mean {summary.mean_rounds_to_resolve.toFixed(2)} rounds/adjudication</span>
          <span>${summary.total_cost_usd.toFixed(4)} total spend</span>
          {summary.rounds_trend.length >= 2 && (
            <span className="flex items-center gap-1.5">
              rounds trend <Sparkline values={summary.rounds_trend} />
            </span>
          )}
        </div>
      )}
    </div>
  );
}
