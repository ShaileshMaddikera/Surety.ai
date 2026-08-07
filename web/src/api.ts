import type { AdviceRequest, Clause, LedgerSummary } from "./types";

export interface SSEEvent {
  event: string;
  data: unknown;
}

/** Minimal SSE parser over a POST body — EventSource only supports GET, and
 * this app streams a docket in response to a submitted request. */
export async function* streamAdjudication(request: AdviceRequest): AsyncGenerator<SSEEvent> {
  const resp = await fetch("/adjudicate", {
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
  const resp = await fetch(`/policy/clause/${encodeURIComponent(clauseId)}`);
  if (!resp.ok) throw new Error(`Clause '${clauseId}' not found`);
  return resp.json();
}

export async function getLedgerSummary(): Promise<LedgerSummary> {
  const resp = await fetch("/ledger/summary");
  return resp.json();
}

export async function reloadPolicy(): Promise<void> {
  await fetch("/policy/reload", { method: "POST" });
}
