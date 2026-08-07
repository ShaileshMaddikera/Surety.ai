import type { Conversation } from "../types";

export function TranscriptBanner({ conversation }: { conversation: Conversation }) {
  return (
    <div className="mb-8 border border-rule bg-record px-5 py-4">
      <div className="font-data text-xs uppercase tracking-widest text-annotation mb-3">
        Conversation transcript — evidence for this review
      </div>
      <div className="space-y-3 max-h-48 overflow-y-auto">
        {conversation.messages.map((m, i) => (
          <div key={i} className="font-body text-sm">
            <span
              className="font-data text-xs uppercase tracking-widest mr-2"
              style={{ color: m.role === "user" ? "var(--ink)" : "var(--verdigris)" }}
            >
              {m.role === "user" ? "Client" : "Advisor"}
            </span>
            <span className="text-ink/90">{m.content}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
