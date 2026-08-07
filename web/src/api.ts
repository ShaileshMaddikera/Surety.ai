import type {
  AdviceRequest,
  Clause,
  Conversation,
  CreateConversationRequest,
  LedgerSummary,
  ReviewRequestResponse,
} from "./types";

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

export async function createConversation(body: CreateConversationRequest): Promise<Conversation> {
  const resp = await fetch(`${API_BASE}/conversations`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!resp.ok) throw new Error(`Create conversation failed: ${resp.status}`);
  return resp.json();
}

export async function getConversation(conversationId: string): Promise<Conversation> {
  const resp = await fetch(`${API_BASE}/conversations/${encodeURIComponent(conversationId)}`);
  if (!resp.ok) throw new Error(`Load conversation failed: ${resp.status}`);
  return resp.json();
}

export async function sendChatMessage(conversationId: string, content: string): Promise<Conversation> {
  const controller = new AbortController();
  const timeoutMs = 210000;
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const resp = await fetch(`${API_BASE}/conversations/${encodeURIComponent(conversationId)}/messages`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ content }),
      signal: controller.signal,
    });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      throw new Error((err as { detail?: string }).detail ?? `Chat failed: ${resp.status}`);
    }
    return resp.json();
  } catch (e) {
    if (e instanceof Error && e.name === "AbortError") {
      throw new Error("Advisor timed out after ~3 minutes — try again or use a shorter question.");
    }
    throw e;
  } finally {
    clearTimeout(timer);
  }
}

export async function patchConversation(
  conversationId: string,
  patch: Partial<CreateConversationRequest>,
): Promise<Conversation> {
  const resp = await fetch(`${API_BASE}/conversations/${encodeURIComponent(conversationId)}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(patch),
  });
  if (!resp.ok) throw new Error(`Update conversation failed: ${resp.status}`);
  return resp.json();
}

export async function buildReviewRequest(conversationId: string): Promise<ReviewRequestResponse> {
  const resp = await fetch(`${API_BASE}/conversations/${encodeURIComponent(conversationId)}/review-request`, {
    method: "POST",
  });
  if (!resp.ok) {
    const err = await resp.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? `Review request failed: ${resp.status}`);
  }
  return resp.json();
}
