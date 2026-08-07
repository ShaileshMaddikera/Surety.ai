# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A two-model compliance system for regulated financial advice. A **Generator**
proposes a recommendation; a **Checker** contests it against a versioned policy
corpus, citing specific clauses. They exchange up to `MAX_ROUNDS` (default 3)
rounds. The output is an audit record proving why the system said what it
said — not just an approved recommendation. Full design rationale (the
original build spec) is in `../ADJUDICATOR_SPEC.md`, one directory up from
this one.

## Commands

```bash
# Backend setup — MUST use Python 3.13, not whatever `python3` resolves to.
# Python 3.14 fails to build pydantic-core from source (PyO3 doesn't support
# 3.14 yet), and there's no prebuilt wheel for it.
python3.13 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Run the API (port 8080)
uvicorn api.main:app --port 8080

# Run the web UI (port 5173) — separate terminal
cd web && npm install && npm run dev

# Run the eval harness (40 labelled cases against the live orchestrator —
# needs a real GEMINI_API_KEY, this is not mocked)
python -m eval.run_eval

# Load the policy corpus into EverOS (optional — see EverOS section below)
python -m scripts.load_policy

# Live-edit demo: edit any clause under policy/, then reload without restarting
curl -X POST http://127.0.0.1:8080/policy/reload
```

There is no lint/typecheck/test command wired into CI. For the frontend,
`npx tsc -b` (from `web/`) is the check to run after any TS change. For the
backend there's no test suite — `eval/run_eval.py` doubles as the closest
thing to an integration test, but it costs real model calls.

## Required config

Copy `.env.example` to `.env` and set `GEMINI_API_KEY` at minimum (free tier
key at https://aistudio.google.com/apikey). Nothing else is required —
`policy_store.py` and `precedent.py` default to local retrieval
(`EVEROS_ENABLED=false`) and never touch the network unless you flip that on.

**`api/main.py` calls `load_dotenv()` at import time** — this was a real bug
once (server silently ignored `.env` entirely because nothing loaded it). If
you add a new entrypoint (a script, a different ASGI runner), it needs its
own `load_dotenv()` call too; don't assume the environment is populated.

## Architecture

Request lifecycle, in order, all wired through `api/orchestrator.py`:

```
AdviceRequest
    -> api/gate.py            deterministic, no model, ~1ms
         blocking hit -> short-circuit, log to ledger, done (zero model spend)
    -> api/policy_store.py    retrieve jurisdiction-scoped clauses
    -> api/precedent.py       retrieve similar past cases
    -> loop (max MAX_ROUNDS):
         api/generator.py     propose a recommendation
         api/checker.py       contest it, citing clauses
         cleared -> done
         conditional at last round -> cleared_with_conditions, done
         otherwise -> feed findings back to Generator, next round
       falls through loop without clearing -> escalated
    -> api/precedent.py       write the resolved case
    -> api/ledger.py          write the audit record (SQLite)
```

Everything streams over SSE from a single `POST /adjudicate` — see "Event
sequence" below.

### The policy corpus is the safety boundary, not the models

`policy/**/*.md` is the actual source of truth. `api/policy_loader.py` parses
it into a `dict[clause_id, Clause]` kept in-process by `PolicyStore`
(`api/policy_store.py`). Two things this buys:

- **Clause ID resolution is exact-match against the parsed corpus, never
  fuzzy.** `api/checker.py` validates every finding the Checker model returns:
  `clause_id` must resolve against the corpus, and `quoted_provision` must
  actually appear (verbatim or via an 80%-word-overlap fuzzy fallback) in that
  clause's real text. Anything that fails either check is dropped and logged
  in `Adjudication.dropped_findings` — never shown to the UI as a real
  finding. **The final verdict is derived server-side from the validated
  findings** (`_derive_verdict` in `checker.py`), not trusted from whatever
  verdict field the model returned. This is the single most important
  invariant in the codebase — if you touch `checker.py`, preserve it.
- **EverOS (the semantic retrieval layer) never gets to decide what a clause
  says.** `PolicyStore.search()` calls EverOS's `/api/v2/memory/search` (with
  `project_id` = jurisdiction) only to *rank* which already-known clauses are
  relevant to a query. The clause text and ID always come from the local
  parse, never from whatever EverOS's own LLM-extraction step might have
  paraphrased a memory into.

**EverOS is currently OFF by default** (`EVEROS_ENABLED=false` in both
`policy_store.py` and `precedent.py`) — scrapped from the live path after
free-tier model reliability made it a source of latency/flakiness (see the
reasoning-model gotcha below) without ever being load-bearing. Both modules
go straight to local retrieval when disabled: `PolicyStore._keyword_rank()`
(substring/term-overlap over the parsed corpus) and
`PrecedentStore._local_search()` (now backed by SQLite, see "Precedent
persistence" below — no longer just an in-memory list that resets on
restart). Flip `EVEROS_ENABLED=true` to re-enable; nothing else needs to
change, both code paths are still fully implemented and were verified
working together earlier.

### Three jurisdictions, one pattern

`us-sec` and `eu-mifid` (financial suitability, the original corpus) and
`medicare` (CMS coverage determinations — real NCD/LCD text, see
`scripts/build_medicare_corpus.py`). Same Generator/Checker/citation-
validation code path for all three; only the policy corpus and the request's
`jurisdiction` field differ. The `AdviceRequest`/`ClientProfile` schema is
still finance-shaped (`tier`, `investment_horizon_years`, `liquid_net_worth`)
— Medicare scenarios reuse these loosely (free-text `query` carries the real
clinical narrative) rather than getting their own schema. Known limitation,
not yet worth the churn of a schema split.

### The Generator must not self-censor before the Checker gets a turn

Early on, the Generator's system prompt implicitly encouraged it to reason
about compliance itself and quietly propose an already-safe recommendation
on round 1 — which meant the Checker often had nothing real to contest, and
multi-round arguing rarely happened even on genuinely risky requests. Fixed
by explicitly instructing it to propose literally what the client asked for
on round 1 and let the Checker do its job (see `_SYSTEM_PROMPT` in
`generator.py`). This is a load-bearing instruction, not a nice-to-have —
weakening it silently turns the "two AIs arguing" system back into "one
AI second-guessing itself."

### Clause retrieval must stay wide across the whole round loop

`orchestrator.py` originally called `policy_store.search()` once, before the
round loop, with the default `top_k=6`. A round-2 revision could still
violate a clause that was never in round 1's top-6 candidates (e.g. round 1
flags a disclosure issue, the round-2 fix removes the disclosure problem but
is still non-compliant on an unrelated horizon requirement the Checker was
never shown) — the Checker isn't withholding a citation, it genuinely wasn't
given the clause to cite. Fixed by requesting `top_k=25`, which in practice
covers a whole jurisdiction (currently 4-16 clauses each). No real cost to
erring wide: the Checker only cites what's actually relevant regardless of
how many candidates it's handed.

### Precedent persistence

`PrecedentStore._local` is hydrated from a `precedent_cases` SQLite table
(`api/ledger.py`: `record_precedent()` / `all_precedent_cases()`) at
startup and written to on every `write()` call, unconditionally — not
gated behind `EVEROS_ENABLED`. Before this, accumulated precedent lived
only in an in-memory list and reset to empty on every server restart,
which happens often in dev — undermining "rounds fall as precedent
accumulates" within a single process lifetime only.

### Gemini rate limits are per-minute, not just per-day

The daily free-tier cap (see below) isn't the only limit — there's also a
**per-minute** cap (observed: 15 req/min for `gemini-3.5-flash-lite`) that
bites hard under any concurrency: parallel eval runs, or even a single
3-round adjudication firing 6 calls back-to-back. `api/llm_retry.py` wraps
every `generate_content` call (used by both `generator.py` and
`checker.py`) with retry/backoff that parses Google's structured
`RetryInfo.retryDelay` hint from the 429 response and waits accordingly
(observed delays ranged from ~1s to 59s) rather than guessing. Eval
concurrency is deliberately modest (`EVAL_CONCURRENCY`, default 3) — higher
just means more of the run spent waiting out real backoffs instead of
actually being faster.

### Running EverOS for real (not the fallback)

EverOS is a separate process with its own dependency tree — install it into
its own venv (`.venv-everos/`), not the app's `.venv/`. Reason: EverOS needs a
much newer `starlette` than our pinned `fastapi==0.115.6` allows; forcing that
upgrade into the shared venv risks breaking the app. They only ever talk over
HTTP, so isolation costs nothing.

**Hard requirements to even start:** `everos server start` refuses to boot at
all (not degraded mode — full startup failure) unless `EVEROS_LLM__API_KEY`,
`EVEROS_EMBEDDING__API_KEY`, and `EVEROS_RERANK__API_KEY` are set. It reads
these from the current working directory's `.env` when started from inside
`adjudicator/` — but only if actually exported into the process environment;
just having a local `.env` file present was not sufficient in testing. Export
explicitly before starting:
```bash
cd adjudicator && source .venv-everos/bin/activate
set -a; source .env; set +a
everos server start
```

**Model/cost gotchas:**
- everos.toml's shipped default LLM (`openai/gpt-4.1-mini` via OpenRouter) is
  a paid pass-through that needs real credits — boundary detection requests
  up to 65536 max_tokens internally, which a $0 OpenRouter account can't
  afford (402). Point `EVEROS_LLM__MODEL` at one of OpenRouter's actual
  `:free` models instead (current ones rotate — check openrouter.ai/models).
- OpenRouter's free-model tier is capped at **50 requests/day** by default
  (a handful of policy clauses will exhaust it — extraction takes several
  LLM calls per clause). Adding **$10 of OpenRouter credit** raises this to
  1000/day; the $10 itself isn't spent since free models stay $0/request.
- DeepInfra (embedding/rerank) has no meaningful free tier — a $0-balance key
  fails every embedding call with `402: You need positive balance to do
  inference`, which manifests as memory/add succeeding (LLM extraction works)
  but the vector index silently never getting populated. A few dollars of
  prepaid balance is enough for a very large number of calls.
- **Pick a plain instruct model for `EVEROS_LLM__MODEL`, not a reasoning
  model.** `openai/gpt-oss-20b:free` (an early choice here) burns hidden
  chain-of-thought tokens before producing output; under the free tier's
  effective token ceiling this silently starves EverOS's structured-
  extraction calls of room to actually answer — `finish_reason: "length"`
  with `content: null`, no error surfaced. It gets *worse* the longer/more
  complex the source clause is (exactly backwards from what you want), which
  is why a load can succeed for short financial clauses while every longer
  Medicare/MiFID clause times out or the episode silently never appears in
  search results despite `/memory/add` returning 200. Diagnose by calling
  OpenRouter directly with a small `max_tokens` and checking whether
  `reasoning` comes back populated. `google/gemma-*-it:free`-style instruct
  models don't have this problem.

**The real memory/search response shape** is not what the README's curl
examples suggest at a glance:
```
{"request_id": "...", "data": {"episodes": [...], "profiles": [...], "agent_cases": [...], ...}}
```
`episodes[]` is what we use — each has `summary`/`episode`/`subject` text
that EverOS's own LLM generated from what we wrote, NOT verbatim. It reliably
preserves distinctive tokens (our clause IDs, our `prec-xxxxxxxxxx` case IDs)
even after rewriting, so `PolicyStore._rank_clause_ids()` and
`PrecedentStore._parse_episode()` scan the episode text for those tokens
rather than assuming any fixed format. Getting this shape wrong the first
time crashed with `AttributeError: 'str' object has no attribute 'get'` —
worth knowing before "fixing" the parsing again from scratch.

**Memory is scoped by the identity that wrote it.** `sender_id` at
`/memory/add` time becomes the `user_id` you must search with — searching as
a different `user_id` than you wrote with returns silently empty results (all
episode/profile/etc. arrays present but zero-length, no error). We write
policy as `sender_id="policy-corpus"` and precedent as
`sender_id="adjudicator-orchestrator"`; the corresponding
`EVEROS_POLICY_USER_ID`/`EVEROS_PRECEDENT_USER_ID` constants in
`policy_store.py`/`precedent.py` must keep matching if either changes.

### Versioned policy, supersession

A clause file's frontmatter (`> effective:`, `> supersedes:`, `> superseded_by:`,
`> jurisdiction:`) governs which version of a clause ID is "current."
`load_corpus()` keeps only the non-superseded version per ID.
`policy/firm/acme-capital-policy-2024-06-01.md` is an intentionally-kept old
version — it exists so the adversarial eval bucket can test that citing old
policy text doesn't work. If you add a new policy version, don't delete the
old file; mark it `superseded_by:` instead.

### Generator/Checker are provider-swappable by design

Both use `google-genai` with `response_schema=<pydantic model>` for
structured output (see `_CheckerOutput`/`_RawFinding` in `checker.py`,
`Proposal` directly in `generator.py`). `GENERATOR_MODEL`/`CHECKER_MODEL` and
`GENERATOR_PROVIDER`/`CHECKER_PROVIDER` are separate env vars so the two sides
can diverge later (originally built against Claude — see git history if you
need the tool-forcing version of this code for another provider).

**Gemini gotchas that cost real debugging time, worth knowing before you
touch model config:**
- `gemini-2.5-flash` still appears in `client.models.list()` but 404s
  ("no longer available to new users") for newer API keys. Don't trust the
  list endpoint alone — verify with an actual `generate_content` call.
- Free tier caps are **per-model and per-time-window in multiple
  dimensions** — a daily cap (varies by model, roughly 15-20 req/day on
  some) *and* a separate per-minute cap (observed 15 req/min on
  `gemini-3.5-flash-lite`) that bites first under any concurrency. See
  "Gemini rate limits are per-minute, not just per-day" above for the
  retry wrapper that handles this automatically now — a `429` surfacing
  all the way to the caller means retries were exhausted, not that nothing
  was tried. If the daily cap itself is exhausted, switching `.env`'s model
  to a less-used one is still the fix (each model has its own separate
  quota).
- The `.env` key must be named exactly `GEMINI_API_KEY` (code also checks
  `GOOGLE_API_KEY` as fallback) — a typo'd variable name fails silently at
  `genai.Client()` construction with a generic "no API key" error that looks
  like a code bug.

### Frontend talks to the API directly, not through the Vite proxy

`web/src/api.ts` hardcodes `API_BASE = "http://127.0.0.1:8080"` and every
fetch call uses it. **This is intentional, not leftover config** — Vite's dev
server proxy buffers/hangs on long-lived SSE responses (each round is a real
model call taking 15-45s; the full exchange can run 30-90s+), so a proxied
request gets zero bytes and eventually times out client-side with no error
surfaced, which looks exactly like a frozen UI. `vite.config.ts` has no
`server.proxy` block anymore for this reason. If you're tempted to re-add a
proxy for convenience, keep the direct-fetch path for `/adjudicate` at least.

### Event sequence over SSE (`POST /adjudicate`)

`api/orchestrator.py` yields, in order:
`round_started` (n=0, phase=retrieving) -> per round: `round_started`
(phase=drafting) -> `round_progress` (phase=checking, includes a
`recommendation_preview`) -> `round` (full `Round` object) -> ... -> `final`
(full `AuditRecord`). Or just `gate_blocked` if the deterministic gate short-
circuited. `web/src/components/ProgressBanner.tsx` is what renders the
in-between states — without it, a round in progress looks identical to a
hung request, which is exactly the bug that motivated adding these
intermediate events.

### Ledger is a local SQLite stand-in for Snowflake

`api/ledger.py` intentionally mirrors what a Snowflake audit table would look
like (`audit_records`, `gate_blocks`, `precedent_cases` tables) so it's a
like-for-like swap later, not a rewrite. `PRICE_PER_MTOK_IN`/`OUT` are Gemini
paid-tier rates used only to estimate cost past free-tier quota — not a
billing source of truth.

### Eval harness (`eval/`)

`cases.json` has 40 hand-written cases in four buckets (10 each): clean,
blocking, subtle (compliant but missing a conditional disclosure),
adversarial (cite superseded policy text to try to get a pass). Each case
carries `expect_clean_pass: bool` (should the final verdict be
cleared/cleared_with_conditions?) and optionally `expect_finding_raised: bool`
(did the system actually catch the subtle issue, or rubber-stamp it?).
`run_eval.py` runs these concurrently (`EVAL_CONCURRENCY`, default 3)
against the real orchestrator — it costs real model calls and, even with
retry/backoff, a full 40-case run can take several minutes if it's working
through real per-minute rate-limit waits.
