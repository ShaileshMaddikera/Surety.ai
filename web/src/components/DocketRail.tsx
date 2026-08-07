import type { FinalVerdict, Round } from "../types";
import { VerdictStamp } from "./VerdictStamp";

export function DocketRail({
  rounds,
  finalVerdict,
  selectedRound,
  onSelectRound,
}: {
  rounds: Round[];
  finalVerdict: FinalVerdict | null;
  selectedRound: number;
  onSelectRound: (n: number) => void;
}) {
  return (
    <div className="flex flex-col gap-4">
      {rounds.map((r) => (
        <button
          key={r.n}
          onClick={() => onSelectRound(r.n)}
          className={`text-left px-3 py-3 border transition-colors ${
            selectedRound === r.n ? "border-ink bg-record" : "border-rule bg-record/60 hover:bg-record"
          }`}
        >
          <div className="font-data text-xs text-annotation uppercase tracking-widest mb-2">
            Round {String(r.n).padStart(2, "0")}
          </div>
          <VerdictStamp verdict={r.adjudication.verdict} />
          <div className="font-data text-xs text-annotation mt-2 space-y-0.5">
            {r.adjudication.findings.slice(0, 3).map((f) => (
              <div key={f.clause_id}>{f.clause_id}</div>
            ))}
            {r.adjudication.findings.length === 0 && <div>no findings</div>}
          </div>
        </button>
      ))}

      {finalVerdict && (
        <div className="pt-4 mt-2 border-t border-rule">
          <div className="font-data text-xs text-annotation uppercase tracking-widest mb-2">
            Final
          </div>
          <VerdictStamp verdict={finalVerdict} />
        </div>
      )}
    </div>
  );
}
