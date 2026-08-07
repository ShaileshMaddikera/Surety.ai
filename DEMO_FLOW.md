# Hackathon demo flow — advice chat → compliance review

This document describes the **end-to-end user flow** added in the advice-chat branch,
what it touches in the codebase, and how it merges with work on the Generator/Checker
backend.

## Intended demo story (what judges see)

1. **Advice chat** — User talks to “Acme advisor” with a client profile sidebar
   (jurisdiction, product, notional, tier, horizon, etc.).
2. **Advisor reply** — User sends a message (starter prompts work well). Advisor
   “thinks” briefly, then returns concrete investment guidance.
3. **Review compliance** — User clicks the button once there is at least one advisor
   reply. The chat transcript becomes **evidence** for the courtroom.
4. **Courtroom / adjudication** — Existing Generator ↔ Checker loop runs live:
   gate → policy retrieval → up to `MAX_ROUNDS` rounds → final audit record.
5. **Audit** — Ledger bar shows cost, rounds, verdict. Transcript banner shows what
   the client was actually told in chat.

**Manual review** (form-based `AdviceRequest`) still exists as a fallback — link in the
chat header.

## UI modes (`web/src/App.tsx`)

| Mode       | Component        | Purpose                                      |
|------------|------------------|----------------------------------------------|
| `chat`     | `ChatScreen`     | Default entry — advice conversation          |
| `manual`   | `RequestForm`    | Skip chat; submit structured request directly  |
| `courtroom`| Docket + panes   | SSE adjudication after review or manual submit |

Flow: `chat` → (Review compliance) → `courtroom` with `sourceConversation` set.

## API sequence

```
POST /conversations
  → creates SQLite conversation + client profile

POST /conversations/{id}/messages
  → append user message → AdviceAgent.reply() → append assistant message → JSON Conversation

POST /conversations/{id}/review-request
  → conversation_to_advice_request() → { conversation, advice_request }

POST /adjudicate  (unchanged — SSE)
  → orchestrator: gate → generator/checker rounds → final audit
```

Frontend calls `POST /adjudicate` via `streamAdjudication()` in `web/src/api.ts`
(direct to `http://127.0.0.1:8080`, not Vite proxy).

## What this branch adds (merge map)

### New backend

| File | Role |
|------|------|
| `api/conversation_store.py` | SQLite conversations (same DB as ledger) |
| `api/advice_agent.py` | Chat advisor — **demo mode** or TokenRouter/Kimi |
| `api/conversation_mapper.py` | `Conversation` → `AdviceRequest` for adjudication |
| `api/main.py` | Routes under `/conversations/*` |

### New frontend

| File | Role |
|------|------|
| `web/src/components/ChatScreen.tsx` | Chat + profile sidebar + Review button |
| `web/src/components/TranscriptBanner.tsx` | Transcript evidence in courtroom |
| `web/src/App.tsx` | Mode routing chat / manual / courtroom |
| `web/src/api.ts` | Conversation + chat HTTP helpers |
| `web/src/types.ts` | `Conversation`, `Message`, etc. |

### Unchanged (teammate’s Generator/Checker work)

These files are **not modified** on this branch — safe to merge in parallel:

- `api/generator.py`
- `api/checker.py`
- `api/orchestrator.py`
- `api/gate.py`
- `api/policy_store.py` / `api/policy_loader.py`
- `policy/**/*.md`

If your teammate tunes arguing bots, they edit the orchestrator loop and models only.
This branch only **feeds** `AdviceRequest` into the existing `POST /adjudicate` path.

## Advice chat vs compliance adjudication

| Layer | Model / config | Notes |
|-------|----------------|-------|
| **Advice chat** | `ADVICE_*` env vars | Default: `ADVICE_DEMO_MODE=true` — canned replies + artificial delay for demo reliability |
| **Adjudication** | `GEMINI_API_KEY`, `GENERATOR_MODEL`, `CHECKER_MODEL` | Live Generator/Checker — this is the core demo |

Set `ADVICE_DEMO_MODE=false` and `ADVICE_API_KEY` to use live TokenRouter/Kimi for chat
(Kimi K3 is slow and often times out — not recommended for live demos).

## Env vars (advice chat only)

```bash
ADVICE_DEMO_MODE=true          # hackathon default — instant canned advisor
ADVICE_DEMO_DELAY_SECONDS=8    # fake “thinking” time in demo mode
ADVICE_API_KEY=                # only if demo mode off
ADVICE_BASE_URL=https://api.tokenrouter.com/v1
ADVICE_MODEL=moonshotai/kimi-k3-free
ADVICE_TIMEOUT_SECONDS=180
ADVICE_MAX_TOKENS=2048
```

`GEMINI_API_KEY` is still required for compliance review.

## Merge readiness

**Ready to merge as a feature branch** — chat bridge is self-contained; courtroom path
is the same contract as before.

Before merging to `main`:

- [ ] Teammate’s Generator/Checker changes merged or rebased — no expected conflicts
      unless they also added `/conversations` routes.
- [ ] Run API + web; demo flow: chat → Review compliance → rounds stream.
- [ ] Confirm `GEMINI_API_KEY` quota for live adjudication (chat can stay demo mode).
- [ ] `npx tsc -b` from `web/` after TS changes.

## Suggested demo script

1. Open http://localhost:5173 (defaults to chat).
2. Click starter: *“Should I put more into a leveraged ETF for the next few months?”*
3. Wait for advisor reply (~8s in demo mode).
4. Click **Review compliance**.
5. Watch Generator propose → Checker contest with clause citations → verdict + ledger.

Say in the pitch: *“Advisor is stubbed for the demo; compliance review is live against
our versioned policy corpus.”*
