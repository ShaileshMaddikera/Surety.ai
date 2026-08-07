import { useState } from "react";
import { getClause, streamAdjudication } from "./api";
import { DocketRail } from "./components/DocketRail";
import { ProposalPane } from "./components/ProposalPane";
import { ClausePanel } from "./components/ClausePanel";
import { LedgerBar } from "./components/LedgerBar";
import { RequestForm } from "./components/RequestForm";
import { ChatScreen } from "./components/ChatScreen";
import { TranscriptBanner } from "./components/TranscriptBanner";
import { ProgressBanner, type ProgressState } from "./components/ProgressBanner";
import type { AdviceRequest, AuditRecord, Clause, Conversation, GateResult, Round } from "./types";

type AppMode = "chat" | "manual" | "courtroom";

export default function App() {
  const [mode, setMode] = useState<AppMode>("chat");
  const [sourceConversation, setSourceConversation] = useState<Conversation | null>(null);
  const [rounds, setRounds] = useState<Round[]>([]);
  const [audit, setAudit] = useState<AuditRecord | null>(null);
  const [gateResult, setGateResult] = useState<GateResult | null>(null);
  const [selectedRoundN, setSelectedRoundN] = useState(1);
  const [clauseDetail, setClauseDetail] = useState<Clause | null>(null);
  const [quotedProvision, setQuotedProvision] = useState<string | undefined>(undefined);
  const [submitting, setSubmitting] = useState(false);
  const [progress, setProgress] = useState<ProgressState | null>(null);
  const [startedAt, setStartedAt] = useState(0);
  const [error, setError] = useState<string | null>(null);

  async function runAdjudication(request: AdviceRequest, conversation: Conversation | null) {
    setMode("courtroom");
    setSourceConversation(conversation);
    setSubmitting(true);
    setError(null);
    setRounds([]);
    setAudit(null);
    setGateResult(null);
    setClauseDetail(null);
    setProgress(null);
    setStartedAt(Date.now());

    try {
      for await (const evt of streamAdjudication(request)) {
        if (evt.event === "gate_blocked") {
          const data = evt.data as { gate_result: GateResult };
          setGateResult(data.gate_result);
          setProgress(null);
        } else if (evt.event === "round_started") {
          const data = evt.data as { n: number; phase: "retrieving" | "drafting" };
          setProgress({ n: data.n, phase: data.phase });
        } else if (evt.event === "round_progress") {
          const data = evt.data as { n: number; phase: "checking"; recommendation_preview: string };
          setProgress({ n: data.n, phase: data.phase, preview: data.recommendation_preview });
        } else if (evt.event === "round") {
          const data = evt.data as { round: Round };
          setRounds((prev) => [...prev, data.round]);
          setSelectedRoundN(data.round.n);
          setProgress(null);
        } else if (evt.event === "final") {
          const data = evt.data as { audit: AuditRecord };
          setAudit(data.audit);
          setProgress(null);
        }
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setProgress(null);
    } finally {
      setSubmitting(false);
    }
  }

  function handleReviewFromChat(request: AdviceRequest, conversation: Conversation) {
    runAdjudication(request, conversation);
  }

  function handleManualSubmit(request: AdviceRequest) {
    runAdjudication(request, null);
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

  function goToChat() {
    setMode("chat");
    setSourceConversation(null);
    setRounds([]);
    setAudit(null);
    setGateResult(null);
    setClauseDetail(null);
    setProgress(null);
    setError(null);
  }

  function goToManual() {
    setMode("manual");
    setSourceConversation(null);
    setRounds([]);
    setAudit(null);
    setGateResult(null);
    setError(null);
  }

  if (mode === "chat") {
    return <ChatScreen onReview={handleReviewFromChat} onManualReview={goToManual} />;
  }

  if (mode === "manual") {
    return (
      <div className="min-h-screen bg-ground">
        <div className="px-6 py-4 border-b border-rule flex justify-between items-center">
          <h1 className="font-display text-xl">Manual compliance review</h1>
          <button
            onClick={goToChat}
            className="font-data text-xs uppercase tracking-widest border border-rule px-3 py-1.5 hover:border-ink"
          >
            Back to chat
          </button>
        </div>
        <RequestForm onSubmit={handleManualSubmit} submitting={submitting} />
      </div>
    );
  }

  const selectedRound = rounds.find((r) => r.n === selectedRoundN) ?? rounds[rounds.length - 1];

  return (
    <div className="min-h-screen bg-ground flex flex-col">
      <header className="flex items-center justify-between px-6 py-4 border-b border-rule">
        <h1 className="font-display text-xl">Compliance review</h1>
        <button
          onClick={goToChat}
          className="font-data text-xs uppercase tracking-widest border border-rule px-3 py-1.5 hover:border-ink"
        >
          Back to chat
        </button>
      </header>

      {sourceConversation && (
        <div className="px-6 pt-6">
          <TranscriptBanner conversation={sourceConversation} />
        </div>
      )}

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

      {error && !gateResult && (
        <div className="px-6 py-6">
          <div className="max-w-2xl border border-oxblood/40 bg-record px-5 py-4">
            <div className="font-data text-xs uppercase tracking-widest mb-2" style={{ color: "var(--oxblood)" }}>
              Adjudication failed
            </div>
            <p className="font-body text-sm text-ink/80">{error}</p>
            <p className="font-data text-xs text-annotation mt-3">
              Check that the API is running on :8080 and GEMINI_API_KEY is set in .env.
            </p>
          </div>
        </div>
      )}

      {!gateResult && !error && (
        <div className="flex flex-1 relative">
          {rounds.length > 0 && (
            <nav className="w-[220px] shrink-0 border-r border-rule px-3 py-6 overflow-y-auto">
              <DocketRail
                rounds={rounds}
                finalVerdict={audit?.final_verdict ?? null}
                selectedRound={selectedRoundN}
                onSelectRound={setSelectedRoundN}
              />
            </nav>
          )}

          <main className="flex-1 px-8 py-8 overflow-y-auto">
            {progress && <ProgressBanner progress={progress} startedAt={startedAt} />}
            {selectedRound && !progress && (
              <ProposalPane
                round={selectedRound}
                revised={selectedRound.n > 1}
                onCiteClause={handleCiteClause}
              />
            )}
            {selectedRound && progress && (
              <div className="mt-6 opacity-50">
                <ProposalPane
                  round={selectedRound}
                  revised={selectedRound.n > 1}
                  onCiteClause={handleCiteClause}
                />
              </div>
            )}
            {submitting && rounds.length === 0 && !progress && (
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
