# Adjudicator

A two-model compliance system for regulated advice. A **Generator** proposes
a recommendation, taking the client/query at face value; a **Checker**
contests it against a versioned policy corpus, citing specific clauses —
server-side validation means a hallucinated citation can never reach the UI.
They exchange up to 3 rounds. The output is an audit record proving why the
system said what it said — not just an approved recommendation.

Three jurisdictions ship today: `us-sec` and `eu-mifid` (financial
suitability) and `medicare` (CMS coverage determinations — real NCD/LCD
text). Same Generator/Checker pattern for all three.

Full design rationale in [`ADJUDICATOR_SPEC.md`](../ADJUDICATOR_SPEC.md).

## Stack

- **API**: FastAPI + SSE (`api/`)
- **Web**: React + Vite + TypeScript + Tailwind (`web/`)
- **Policy + precedent store**: local by default (`EVEROS_ENABLED=false`) —
  clause retrieval is a keyword ranker over `policy/**/*.md`, precedent is
  SQLite-backed and survives restarts. Clause-ID resolution and quoted text
  always come from the local parse either way, never from a paraphrase, so a
  fabricated citation can't slip through regardless of retrieval backend.
  [EverOS](https://github.com/EverMind-AI/EverOS) integration is fully built
  and was verified working, just disabled for now — see CLAUDE.md if you
  want to re-enable it (`EVEROS_ENABLED=true`).
- **Ledger**: local SQLite (`api/ledger.py`) standing in for Snowflake — same
  audit-record schema, swap the module later.

## Setup

```bash
cd adjudicator
python3.13 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# Fill in GEMINI_API_KEY at minimum — free tier key at https://aistudio.google.com/apikey.
# That's the only required key. Everything else (EverOS's own provider keys)
# is only needed if you flip EVEROS_ENABLED=true.
```

### Run the API

```bash
uvicorn api.main:app --port 8080
```

### Run the web UI

```bash
cd web
npm install
npm run dev   # http://localhost:5173, talks to the API directly at :8080 (see CLAUDE.md — no dev-server proxy, it can't handle long SSE streams)
```

## Evaluate

```bash
python -m eval.run_eval
```

Runs the 40 labelled cases in `eval/cases.json` (10 clean / 10 blocking / 10
subtle / 10 adversarial) against the live orchestrator and reports false
negative rate, false positive rate, mean rounds to resolve, cost per review,
and hallucinated citations dropped.

## The live-edit demo

Edit any clause under `policy/`, then:

```bash
curl -X POST http://127.0.0.1:8080/policy/reload
```

Re-run the same request — the outcome changes because a text file changed,
not because a model was retrained.

## Design notes

- **The gate runs first.** `api/gate.py` is plain `if` statements — prohibited
  products, position limits — and costs nothing. It short-circuits before any
  model is called; the ledger tracks what fraction of requests never reach a
  model.
- **The Checker cites or it approves.** `api/checker.py` validates every
  finding's `clause_id` against the real corpus and checks the quoted text
  actually appears in that clause, server-side — not by trusting the model's
  own output. Dropped (hallucinated) citations are logged, not hidden.
- **Superseded policy is never served.** `api/policy_loader.py` only keeps the
  current version of each clause ID; `policy/firm/acme-capital-policy-2024-06-01.md`
  is kept on disk for audit trail and adversarial eval fixtures, but is
  excluded from live retrieval.
- **Bounded rounds.** `api/orchestrator.py` caps at `MAX_ROUNDS` (default 3) in
  code. No resolution within the cap escalates to human review.
- **The Generator proposes literally, on purpose.** It's instructed not to
  pre-filter or substitute a "safer" product on round 1 — that's the
  Checker's job. A Generator that self-censors before the Checker gets a
  turn means the compliance system was never actually tested.
- **Retrieval stays wide across the whole round loop** (`top_k=25`, in
  practice a whole jurisdiction), not just round 1 — a round-2 revision can
  still violate a clause the Checker was never shown otherwise.
- **Precedent persists.** `api/ledger.py`'s `precedent_cases` table survives
  restarts, so "rounds fall as precedent accumulates" is true across runs,
  not just within one process's lifetime.
- **Free-tier rate limits are handled, not just hoped around.**
  `api/llm_retry.py` retries on 429 using Google's own `retryDelay` hint
  (with jitter, so concurrent callers don't retry in lockstep) rather than
  guessing a backoff.

Adding more Medicare clauses: `scripts/build_medicare_corpus.py` converts a
curated slice of real CMS NCD/LCD records (from
`context/medicare-coverage-database/`) into the standard clause format —
extend its `CURATED_NCD`/`CURATED_LCD` lists and re-run.
