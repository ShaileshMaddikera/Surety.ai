import { useState } from "react";
import { getClause, streamAdjudication } from "./api";
import { DocketRail } from "./components/DocketRail";
import { ProposalPane } from "./components/ProposalPane";
import { ClausePanel } from "./components/ClausePanel";
import { LedgerBar } from "./components/LedgerBar";
import { RequestForm } from "./components/RequestForm";
import type { AdviceRequest, AuditRecord, Clause, GateResult, Round } from "./types";

export default function App() {
  const [rounds, setRounds] = useState<Round[]>([]);
  const [audit, setAudit] = useState<AuditRecord | null>(null);
  const [gateResult, setGateResult] = useState<GateResult | null>(null);
  const [selectedRoundN, setSelectedRoundN] = useState(1);
  const [clauseDetail, setClauseDetail] = useState<Clause | null>(null);
  const [quotedProvision, setQuotedProvision] = useState<string | undefined>(undefined);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [started, setStarted] = useState(false);

  async function handleSubmit(request: AdviceRequest) {
    setStarted(true);
    setSubmitting(true);
    setError(null);
    setRounds([]);
    setAudit(null);
    setGateResult(null);
    setClauseDetail(null);

    try {
      for await (const evt of streamAdjudication(request)) {
        if (evt.event === "gate_blocked") {
          const data = evt.data as { gate_result: GateResult };
          setGateResult(data.gate_result);
        } else if (evt.event === "round") {
          const data = evt.data as { round: Round };
          setRounds((prev) => [...prev, data.round]);
          setSelectedRoundN(data.round.n);
        } else if (evt.event === "final") {
          const data = evt.data as { audit: AuditRecord };
          setAudit(data.audit);
        }
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSubmitting(false);
    }
  }

  async function handleCiteClause(clauseId: string, quoted: string) {
    setQuotedProvision(quoted);
    try {
      const clause = await getClause(clauseId);
      setClauseDetail(clause);
    } catch {
      setClauseDetail(null);
    }
  }

  function resetToForm() {
    setStarted(false);
    setRounds([]);
    setAudit(null);
    setGateResult(null);
    setClauseDetail(null);
  }

  const selectedRound = rounds.find((r) => r.n === selectedRoundN) ?? rounds[rounds.length - 1];

  if (!started || (rounds.length === 0 && !gateResult && !submitting)) {
    return (
      <div className="min-h-screen bg-ground">
        <RequestForm onSubmit={handleSubmit} submitting={submitting} />
        {error && <p className="text-center font-data text-xs text-oxblood">{error}</p>}
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-ground flex flex-col">
      <header className="flex items-center justify-between px-6 py-4 border-b border-rule">
        <h1 className="font-display text-xl">Adjudicator</h1>
        <button
          onClick={resetToForm}
          className="font-data text-xs uppercase tracking-widest border border-rule px-3 py-1.5 hover:border-ink"
        >
          + New adjudication
        </button>
      </header>

      {gateResult && (
        <div className="px-6 py-6">
          <div className="max-w-2xl">
            <div className="font-data text-xs uppercase tracking-widest mb-2" style={{ color: "var(--oxblood)" }}>
              Blocked at gate — zero model spend
            </div>
            <ul className="font-body text-sm space-y-2">
              {gateResult.hits.map((h, i) => (
                <li key={i} className="border border-rule bg-record px-3 py-2">
                  <span className="font-data text-xs uppercase mr-2" style={{ color: "var(--oxblood)" }}>
                    {h.rule_id}
                  </span>
                  {h.message}
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}

      {!gateResult && (
        <div className="flex flex-1 relative">
          <nav className="w-[220px] shrink-0 border-r border-rule px-3 py-6 overflow-y-auto">
            <DocketRail
              rounds={rounds}
              finalVerdict={audit?.final_verdict ?? null}
              selectedRound={selectedRoundN}
              onSelectRound={setSelectedRoundN}
            />
          </nav>

          <main className="flex-1 px-8 py-8 overflow-y-auto">
            {selectedRound && (
              <ProposalPane
                round={selectedRound}
                revised={selectedRound.n > 1}
                onCiteClause={handleCiteClause}
              />
            )}
            {submitting && rounds.length === 0 && (
              <p className="font-data text-sm text-annotation">Opening docket…</p>
            )}
          </main>

          <ClausePanel
            clause={clauseDetail}
            quotedProvision={quotedProvision}
            onClose={() => setClauseDetail(null)}
          />
        </div>
      )}

      <LedgerBar audit={audit} />
    </div>
  );
}
