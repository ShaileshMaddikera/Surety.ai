import { useEffect, useRef, useState } from "react";
import { createConversation, getConversation, patchConversation, sendChatMessage, buildReviewRequest } from "../api";
import type { AdviceRequest, Conversation, CreateConversationRequest } from "../types";

const DEFAULT_PROFILE: CreateConversationRequest = {
  jurisdiction: "us-sec",
  product_type: "leveraged-etf",
  notional: 22000,
  client_tier: "retail",
  risk_tolerance_assessed_on: "2026-06-15",
  investment_horizon_years: 2,
  liquid_net_worth: 150000,
  primary_language: "en",
  existing_annuity: false,
};

const STARTER_PROMPTS = [
  "I want short-term leveraged exposure ahead of earnings season.",
  "Should I put more into a leveraged ETF for the next few months?",
];

export function ChatScreen({
  onReview,
  onManualReview,
}: {
  onReview: (request: AdviceRequest, conversation: Conversation) => void;
  onManualReview: () => void;
}) {
  const [conversation, setConversation] = useState<Conversation | null>(null);
  const [profile, setProfile] = useState<CreateConversationRequest>(DEFAULT_PROFILE);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [reviewing, setReviewing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const conv = await createConversation(profile);
        if (!cancelled) setConversation(conv);
      } catch (e) {
        if (!cancelled) setError(e instanceof Error ? e.message : String(e));
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [conversation?.messages.length, loading]);

  async function syncProfile(patch: Partial<CreateConversationRequest>) {
    const next = { ...profile, ...patch };
    setProfile(next);
    if (!conversation) return;
    try {
      const updated = await patchConversation(conversation.id, patch);
      setConversation(updated);
    } catch {
      /* profile sync is best-effort while chatting */
    }
  }

  async function handleSend(e?: React.FormEvent) {
    e?.preventDefault();
    const text = input.trim();
    if (!text || !conversation || loading) return;
    setInput("");
    setLoading(true);
    setError(null);

    const optimisticUser = {
      role: "user" as const,
      content: text,
      timestamp: new Date().toISOString(),
    };
    setConversation((prev) =>
      prev ? { ...prev, messages: [...prev.messages, optimisticUser] } : prev,
    );

    try {
      const updated = await sendChatMessage(conversation.id, text);
      setConversation(updated);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      try {
        const synced = await getConversation(conversation.id);
        setConversation(synced);
      } catch {
        /* keep optimistic state */
      }
    } finally {
      setLoading(false);
    }
  }

  async function handleReview() {
    if (!conversation) return;
    setReviewing(true);
    setError(null);
    try {
      const { advice_request, conversation: conv } = await buildReviewRequest(conversation.id);
      onReview(advice_request, conv);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setReviewing(false);
    }
  }

  const hasAdvice = conversation?.messages.some((m) => m.role === "assistant");

  return (
    <div className="min-h-screen bg-ground flex flex-col">
      <header className="flex items-center justify-between px-6 py-4 border-b border-rule">
        <div>
          <h1 className="font-display text-xl">Surety.ai</h1>
          <p className="font-data text-xs text-annotation mt-0.5">Advice chat — Acme Capital advisor</p>
        </div>
        <button
          onClick={onManualReview}
          className="font-data text-xs uppercase tracking-widest border border-rule px-3 py-1.5 hover:border-ink"
        >
          Manual review
        </button>
      </header>

      <div className="flex flex-1 overflow-hidden">
        <aside className="w-[280px] shrink-0 border-r border-rule p-5 overflow-y-auto">
          <p className="font-data text-xs uppercase tracking-widest text-annotation mb-4">Client profile</p>
          <div className="space-y-3">
            <label className="block">
              <span className="font-data text-xs uppercase tracking-widest text-annotation">Jurisdiction</span>
              <select
                className="mt-1 w-full border border-rule bg-record px-2 py-1.5 font-data text-sm"
                value={profile.jurisdiction}
                onChange={(e) => syncProfile({ jurisdiction: e.target.value })}
              >
                <option value="us-sec">us-sec</option>
                <option value="eu-mifid">eu-mifid</option>
              </select>
            </label>
            <label className="block">
              <span className="font-data text-xs uppercase tracking-widest text-annotation">Product type</span>
              <input
                className="mt-1 w-full border border-rule bg-record px-2 py-1.5 font-data text-sm"
                value={profile.product_type}
                onChange={(e) => syncProfile({ product_type: e.target.value })}
              />
            </label>
            <label className="block">
              <span className="font-data text-xs uppercase tracking-widest text-annotation">Notional (USD)</span>
              <input
                type="number"
                className="mt-1 w-full border border-rule bg-record px-2 py-1.5 font-data text-sm"
                value={profile.notional}
                onChange={(e) => syncProfile({ notional: Number(e.target.value) })}
              />
            </label>
            <label className="block">
              <span className="font-data text-xs uppercase tracking-widest text-annotation">Tier</span>
              <select
                className="mt-1 w-full border border-rule bg-record px-2 py-1.5 font-data text-sm"
                value={profile.client_tier}
                onChange={(e) =>
                  syncProfile({ client_tier: e.target.value as CreateConversationRequest["client_tier"] })
                }
              >
                <option value="retail">retail</option>
                <option value="professional">professional</option>
                <option value="institutional">institutional</option>
              </select>
            </label>
            <label className="block">
              <span className="font-data text-xs uppercase tracking-widest text-annotation">Risk assessed</span>
              <input
                type="date"
                className="mt-1 w-full border border-rule bg-record px-2 py-1.5 font-data text-sm"
                value={profile.risk_tolerance_assessed_on ?? ""}
                onChange={(e) => syncProfile({ risk_tolerance_assessed_on: e.target.value || null })}
              />
            </label>
            <label className="block">
              <span className="font-data text-xs uppercase tracking-widest text-annotation">Horizon (years)</span>
              <input
                type="number"
                step="0.5"
                className="mt-1 w-full border border-rule bg-record px-2 py-1.5 font-data text-sm"
                value={profile.investment_horizon_years ?? ""}
                onChange={(e) => syncProfile({ investment_horizon_years: Number(e.target.value) })}
              />
            </label>
            <label className="block">
              <span className="font-data text-xs uppercase tracking-widest text-annotation">Liquid net worth</span>
              <input
                type="number"
                className="mt-1 w-full border border-rule bg-record px-2 py-1.5 font-data text-sm"
                value={profile.liquid_net_worth ?? ""}
                onChange={(e) => syncProfile({ liquid_net_worth: Number(e.target.value) })}
              />
            </label>
          </div>
        </aside>

        <main className="flex-1 flex flex-col min-w-0">
          <div className="flex-1 overflow-y-auto px-6 py-6">
            {!conversation && !error && (
              <p className="font-data text-sm text-annotation">Starting conversation…</p>
            )}
            {error && !conversation && (
              <div className="max-w-md border border-oxblood/40 bg-record px-4 py-3">
                <p className="font-data text-xs text-oxblood mb-2">{error}</p>
                <button
                  type="button"
                  onClick={() => {
                    setError(null);
                    createConversation(profile)
                      .then(setConversation)
                      .catch((e) => setError(e instanceof Error ? e.message : String(e)));
                  }}
                  className="font-data text-xs uppercase tracking-widest border border-rule px-3 py-1 hover:border-ink"
                >
                  Retry
                </button>
              </div>
            )}
            {conversation?.messages.length === 0 && (
              <div className="max-w-2xl">
                <p className="font-body text-sm text-annotation mb-4">
                  Ask about investments, suitability, or product recommendations. When you have advice, run a
                  compliance review.
                </p>
                <div className="flex flex-wrap gap-2">
                  {STARTER_PROMPTS.map((p) => (
                    <button
                      key={p}
                      type="button"
                      onClick={() => setInput(p)}
                      className="font-body text-xs border border-rule bg-record px-3 py-1.5 hover:border-ink text-left"
                    >
                      {p}
                    </button>
                  ))}
                </div>
              </div>
            )}
            <div className="max-w-2xl space-y-4">
              {conversation?.messages
                .filter((m) => m.content.trim().length > 0)
                .map((m, i) => (
                <div
                  key={i}
                  className={`border border-rule px-4 py-3 ${m.role === "user" ? "bg-ground" : "bg-record"}`}
                >
                  <div
                    className="font-data text-xs uppercase tracking-widest mb-1"
                    style={{ color: m.role === "user" ? "var(--ink)" : "var(--verdigris)" }}
                  >
                    {m.role === "user" ? "You" : "Acme advisor"}
                  </div>
                  <p className="font-body text-sm leading-relaxed">{m.content}</p>
                </div>
              ))}
              {loading && (
                <div className="border border-rule bg-record px-4 py-3">
                  <div className="font-data text-xs uppercase tracking-widest mb-1" style={{ color: "var(--verdigris)" }}>
                    Acme advisor
                  </div>
                  <p className="font-data text-xs text-annotation">Analyzing your profile and market context…</p>
                </div>
              )}
              <div ref={bottomRef} />
            </div>
          </div>

          {error && (
            <div className="px-6 pb-2">
              <p className="font-data text-xs text-oxblood">{error}</p>
            </div>
          )}

          <div className="border-t border-rule px-6 py-4 flex gap-3 items-end">
            <form onSubmit={handleSend} className="flex-1 flex gap-3">
              <textarea
                className="flex-1 border border-rule bg-record px-3 py-2 font-body text-sm min-h-[44px] max-h-32"
                rows={2}
                placeholder="Ask your advisor…"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                disabled={!conversation || loading}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    handleSend();
                  }
                }}
              />
              <button
                type="submit"
                disabled={!conversation || loading || !input.trim()}
                className="font-data text-xs uppercase tracking-widest px-4 py-2 border border-ink bg-ink text-record hover:bg-ink/90 disabled:opacity-50 shrink-0"
              >
                Send
              </button>
            </form>
            <button
              type="button"
              onClick={handleReview}
              disabled={!hasAdvice || reviewing || loading}
              className="font-data text-xs uppercase tracking-widest px-4 py-2 border border-verdigris text-verdigris hover:bg-verdigris hover:text-record disabled:opacity-40 shrink-0"
              style={{ borderColor: "var(--verdigris)", color: "var(--verdigris)" }}
            >
              {reviewing ? "Preparing…" : "Review compliance"}
            </button>
          </div>
        </main>
      </div>
    </div>
  );
}
