import { useEffect, useState } from "react";

export interface ProgressState {
  n: number;
  phase: "retrieving" | "drafting" | "checking";
  preview?: string;
}

const PHASE_LABEL: Record<ProgressState["phase"], string> = {
  retrieving: "Retrieving policy corpus and precedent…",
  drafting: "Generator drafting a proposal…",
  checking: "Checker reviewing against policy…",
};

export function ProgressBanner({ progress, startedAt }: { progress: ProgressState; startedAt: number }) {
  const [elapsedMs, setElapsedMs] = useState(0);

  useEffect(() => {
    const id = setInterval(() => setElapsedMs(Date.now() - startedAt), 200);
    return () => clearInterval(id);
  }, [startedAt]);

  const elapsedS = (elapsedMs / 1000).toFixed(1);

  return (
    <div className="max-w-2xl border border-rule bg-record px-5 py-4">
      <div className="flex items-center gap-2">
        <span className="relative flex h-2 w-2">
          <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-brass opacity-75" />
          <span className="relative inline-flex rounded-full h-2 w-2 bg-brass" />
        </span>
        <span className="font-data text-xs uppercase tracking-widest text-annotation">
          {progress.n > 0 ? `Round ${String(progress.n).padStart(2, "0")}` : "Setup"} — {PHASE_LABEL[progress.phase]}
        </span>
        <span className="font-data text-xs text-annotation ml-auto">{elapsedS}s</span>
      </div>
      {progress.preview && (
        <p className="font-body text-sm text-ink/70 mt-3 italic">&ldquo;{progress.preview}…&rdquo;</p>
      )}
      <p className="font-data text-[11px] text-annotation mt-3">
        Each round calls a real model twice (propose, then contest) — this can take 15-45s per round.
      </p>
    </div>
  );
}
