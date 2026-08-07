import type { FinalVerdict, Verdict } from "../types";

const COLORS: Record<string, string> = {
  cleared: "var(--verdigris)",
  cleared_with_conditions: "var(--brass)",
  conditional: "var(--brass)",
  blocked: "var(--oxblood)",
  escalated: "var(--oxblood)",
};

const LABELS: Record<string, string> = {
  cleared: "Cleared",
  cleared_with_conditions: "Cleared — Conditions",
  conditional: "Conditional",
  blocked: "Blocked",
  escalated: "Escalated",
};

export function VerdictStamp({
  verdict,
  animate = true,
}: {
  verdict: Verdict | FinalVerdict;
  animate?: boolean;
}) {
  const color = COLORS[verdict] ?? "var(--annotation)";
  const label = LABELS[verdict] ?? verdict;

  return (
    <div className={`inline-flex flex-col ${animate ? "animate-stamp" : ""}`}>
      <span
        className="font-data text-xs font-medium uppercase tracking-widest px-2 py-1 border rounded-none"
        style={{ color, borderColor: color }}
      >
        {label}
      </span>
      <span className="h-px bg-current animate-rule mt-1" style={{ color }} />
    </div>
  );
}
