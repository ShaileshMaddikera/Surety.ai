# Adjudicator

A two-model compliance system for regulated financial advice. A **Generator**
proposes a recommendation; a **Checker** contests it against a versioned policy
corpus, citing specific clauses. They exchange up to 3 rounds. The output is an
audit record proving why the system said what it said — not just an approved
recommendation.

Full design rationale in [`ADJUDICATOR_SPEC.md`](../ADJUDICATOR_SPEC.md).

**Hackathon demo flow** (advice chat → compliance review): see [`DEMO_FLOW.md`](DEMO_FLOW.md).

## Stack

- **API**: FastAPI + SSE (`api/`)
- **Web**: React + Vite + TypeScript + Tailwind (`web/`)
- **Policy + precedent store**: [EverOS](https://github.com/EverMind-AI/EverOS) — a local-first
  memory runtime, used here with `project_id` as the jurisdiction scope key.
  Clause-ID resolution and quoted text always come from a local parse of
  `policy/**/*.md` (never from EverOS's own paraphrase), so a fabricated
  citation can never slip through even if the memory layer drifts.
- **Ledger**: local SQLite (`api/ledger.py`) standing in for Snowflake — same
  audit-record schema, swap the module later.

## Setup

```bash
cd adjudicator
python3.13 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# Fill in GEMINI_API_KEY at minimum — free tier key at https://aistudio.google.com/apikey.
# EverOS's own OPENROUTER/DEEPINFRA keys are optional — policy_store.py and
# precedent.py fall back to local keyword search when EverOS is unreachable
# or unconfigured, so the system runs end-to-end on just the Gemini key.
```

### Run EverOS (optional but recommended)

```bash
pip install everos
everos init      # paste OpenRouter + DeepInfra keys if you have them
everos server start   # keep running in its own terminal
python -m scripts.load_policy    # loads policy/**/*.md into EverOS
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
