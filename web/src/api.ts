import { parseSSE, type SSEEvent } from "./sse";
import type { AdviceRequest, Clause, LedgerSummary } from "./types";

// The Vite dev-server proxy buffers long-lived streaming responses (SSE
// rounds can each take 15-45s against a real model), so requests go straight
// to the API instead of through /adjudicate etc. CORS on the API already
// allows localhost:5173.
const API_BASE = "http://127.0.0.1:8080";

export type { SSEEvent };

/** POST the request and stream the adjudication back as SSE events. EventSource
 * only supports GET, so the body is read and parsed by hand (see sse.ts). */
export async function* streamAdjudication(request: AdviceRequest): AsyncGenerator<SSEEvent> {
  const resp = await fetch(`${API_BASE}/adjudicate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request),
  });
  if (!resp.ok || !resp.body) {
    throw new Error(`Adjudicate request failed: ${resp.status}`);
  }

  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const { events, rest } = parseSSE(buffer);
    buffer = rest;
    yield* events;
  }
  // A final event with no trailing blank line still counts.
  buffer += decoder.decode();
  if (buffer.trim()) yield* parseSSE(buffer + "\n\n").events;
}

export async function getClause(clauseId: string): Promise<Clause> {
  const resp = await fetch(`${API_BASE}/policy/clause/${encodeURIComponent(clauseId)}`);
  if (!resp.ok) throw new Error(`Clause '${clauseId}' not found`);
  return resp.json();
}

export async function getLedgerSummary(): Promise<LedgerSummary> {
  const resp = await fetch(`${API_BASE}/ledger/summary`);
  return resp.json();
}

export async function reloadPolicy(): Promise<void> {
  await fetch(`${API_BASE}/policy/reload`, { method: "POST" });
}
