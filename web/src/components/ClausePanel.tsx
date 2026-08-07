import type { Clause } from "../types";

function renderWithUnderline(text: string, quoted: string | undefined) {
  if (!quoted) return <p className="whitespace-pre-line">{text}</p>;
  const idx = text.toLowerCase().indexOf(quoted.trim().toLowerCase());
  if (idx === -1) return <p className="whitespace-pre-line">{text}</p>;
  const before = text.slice(0, idx);
  const match = text.slice(idx, idx + quoted.trim().length);
  const after = text.slice(idx + quoted.trim().length);
  return (
    <p className="whitespace-pre-line">
      {before}
      <span className="underline decoration-2 decoration-oxblood underline-offset-2 bg-oxblood/5">
        {match}
      </span>
      {after}
    </p>
  );
}

export function ClausePanel({
  clause,
  quotedProvision,
  onClose,
}: {
  clause: Clause | null;
  quotedProvision?: string;
  onClose: () => void;
}) {
  return (
    <aside
      className={`fixed right-0 top-0 h-full w-full sm:w-[420px] bg-record border-l border-rule
        shadow-[-8px_0_24px_rgba(0,0,0,0.08)] transition-transform duration-200 ease-out z-20
        ${clause ? "translate-x-0" : "translate-x-full"}`}
      aria-hidden={!clause}
    >
      {clause && (
        <div className="h-full flex flex-col">
          <div className="flex items-start justify-between px-6 pt-6 pb-4 border-b border-rule">
            <div>
              <div className="font-data text-xs text-annotation uppercase tracking-widest">
                {clause.jurisdiction}
              </div>
              <h2 className="font-display text-2xl mt-1">{clause.section}</h2>
              <div className="font-body text-sm text-annotation mt-1">{clause.title}</div>
            </div>
            <button
              onClick={onClose}
              className="font-data text-xs text-annotation hover:text-ink px-2 py-1 border border-rule"
              aria-label="Close provision panel"
            >
              close
            </button>
          </div>

          <div className="px-6 py-5 overflow-y-auto flex-1 font-body text-[15px] leading-relaxed">
            <div className="font-data text-xs text-annotation mb-4">
              source: {clause.source}
            </div>
            {renderWithUnderline(clause.text, quotedProvision)}
          </div>

          <div className="px-6 py-4 border-t border-rule font-data text-xs text-annotation flex justify-between">
            <span>effective {clause.effective_from}</span>
            <span
              className="uppercase"
              style={{
                color:
                  clause.severity === "blocking"
                    ? "var(--oxblood)"
                    : clause.severity === "conditional"
                    ? "var(--brass)"
                    : "var(--annotation)",
              }}
            >
              {clause.severity}
            </span>
          </div>
        </div>
      )}
    </aside>
  );
}
