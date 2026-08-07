import type { AdviceRequest, Clause, LedgerSummary } from "./types";

// The Vite dev-server proxy buffers long-lived streaming responses (SSE
// rounds can each take 15-45s against a real model), so requests go straight
// to the API instead of through /adjudicate etc. CORS on the API already
// allows localhost:5173.
const API_BASE = "http://127.0.0.1:8080";

export interface SSEEvent {
  event: string;
  data: unknown;
}

/** Minimal SSE parser over a POST body — EventSource only supports GET, and
 * this app streams a docket in response to a submitted request. */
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
    // sse-starlette terminates frames with \r\n\r\n, not bare \n\n — without
    // normalizing here, indexOf("\n\n") never matches and every event sits
    // in the buffer forever, invisible, until the stream closes. curl's
    // terminal output renders \r\n identically to \n, which is why this
    // looked fine under manual curl testing but silently broke the browser.
    buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");

    let sepIndex: number;
    while ((sepIndex = buffer.indexOf("\n\n")) !== -1) {
      const rawEvent = buffer.slice(0, sepIndex);
      buffer = buffer.slice(sepIndex + 2);
      const lines = rawEvent.split("\n");
      let eventType = "message";
      let dataStr = "";
      for (const line of lines) {
        if (line.startsWith("event:")) eventType = line.slice(6).trim();
        else if (line.startsWith("data:")) dataStr += line.slice(5).trim();
      }
      if (dataStr) {
        yield { event: eventType, data: JSON.parse(dataStr) };
      }
    }
  }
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
