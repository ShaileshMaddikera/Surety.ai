import type { Round } from "../types";

const SEVERITY_COLOR: Record<string, string> = {
  blocking: "var(--oxblood)",
  conditional: "var(--brass)",
  advisory: "var(--annotation)",
};

export function ProposalPane({
  round,
  revised,
  onCiteClause,
}: {
  round: Round;
  revised: boolean;
  onCiteClause: (clauseId: string, quotedProvision: string) => void;
}) {
  const { proposal, adjudication } = round;

  return (
    <div className="max-w-2xl">
      <div
        className={`pl-5 ${revised ? "border-l-2" : "border-l-2 border-transparent"}`}
        style={revised ? { borderColor: "var(--brass)" } : undefined}
      >
        {revised && (
          <div className="font-data text-xs uppercase tracking-widest mb-2" style={{ color: "var(--brass)" }}>
            Revised from Round {String(round.n - 1).padStart(2, "0")}
          </div>
        )}
        <h2 className="font-display text-2xl leading-snug">{proposal.recommendation}</h2>
        <p className="font-body text-[15px] leading-relaxed mt-4 text-ink/90">{proposal.rationale}</p>

        {proposal.disclosures_included.length > 0 && (
          <div className="mt-4">
            <div className="font-data text-xs text-annotation uppercase tracking-widest mb-1">
              Disclosures included
            </div>
            <ul className="font-body text-sm list-disc list-inside text-ink/80">
              {proposal.disclosures_included.map((d, i) => (
                <li key={i}>{d}</li>
              ))}
            </ul>
          </div>
        )}

        {proposal.assumptions.length > 0 && (
          <div className="mt-4">
            <div className="font-data text-xs text-annotation uppercase tracking-widest mb-1">
              Assumptions
            </div>
            <ul className="font-body text-sm list-disc list-inside text-ink/80">
              {proposal.assumptions.map((a, i) => (
                <li key={i}>{a}</li>
              ))}
            </ul>
          </div>
        )}
      </div>

      <div className="mt-8 border border-rule bg-record">
        <div className="font-data text-xs text-annotation uppercase tracking-widest px-4 py-3 border-b border-rule">
          Findings
        </div>
        {adjudication.findings.length === 0 ? (
          <div className="px-4 py-4 font-body text-sm text-annotation">No findings raised this round.</div>
        ) : (
          <ul>
            {adjudication.findings.map((f, i) => (
              <li
                key={i}
                className={`px-4 py-3 ${i > 0 ? "border-t border-rule" : ""} font-body text-sm`}
              >
                <button
                  onClick={() => onCiteClause(f.clause_id, f.quoted_provision)}
                  className="font-data text-xs px-1.5 py-0.5 border rounded-none mr-2 align-middle"
                  style={{ color: SEVERITY_COLOR[f.severity], borderColor: SEVERITY_COLOR[f.severity] }}
                >
                  {f.clause_id}
                </button>
                <span
                  className="font-data text-[11px] uppercase tracking-wider align-middle"
                  style={{ color: SEVERITY_COLOR[f.severity] }}
                >
                  {f.severity}
                </span>
                <p className="mt-2 italic text-ink/80">&ldquo;{f.quoted_provision}&rdquo;</p>
                <p className="mt-1 text-ink/70">{f.rationale}</p>
                <p className="mt-1 font-data text-xs text-annotation">remedy: {f.remedy}</p>
              </li>
            ))}
          </ul>
        )}
      </div>

      {adjudication.dropped_findings.length > 0 && (
        <div className="mt-3 font-data text-xs text-annotation">
          {adjudication.dropped_findings.length} citation
          {adjudication.dropped_findings.length > 1 ? "s" : ""} dropped — did not resolve against the current corpus.
        </div>
      )}
    </div>
  );
}
