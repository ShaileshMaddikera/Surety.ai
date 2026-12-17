import json

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sse_starlette.sse import EventSourceResponse

load_dotenv()

from .ledger import MAX_PAGE_SIZE, all_audit_records, get_audit_record, get_gate_block, get_ledger_summary, init_db
from .models import AdviceRequest
from .orchestrator import adjudicate_stream
from .policy_store import get_policy_store

app = FastAPI(title="Adjudicator API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def _startup() -> None:
    init_db()


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/adjudicate")
async def adjudicate(request: AdviceRequest):
    async def event_gen():
        async for event in adjudicate_stream(request):
            yield {"event": event.type, "data": json.dumps(event.data)}

    return EventSourceResponse(event_gen())


@app.get("/policy/{jurisdiction}")
def list_clauses(jurisdiction: str) -> list[dict]:
    store = get_policy_store()
    return [c.model_dump(mode="json") for c in store.all_for(jurisdiction)]


@app.get("/policy/clause/{clause_id}")
def get_clause(clause_id: str) -> dict:
    store = get_policy_store()
    clause = store.resolve(clause_id)
    if clause is None:
        raise HTTPException(status_code=404, detail=f"No current clause '{clause_id}'")
    return clause.model_dump(mode="json")


@app.post("/policy/reload")
def reload_policy() -> dict:
    """Re-parse policy/**/*.md from disk. This is the live-edit demo moment —
    compliance behavior changes because a text file changed, not a model.
    """
    store = get_policy_store()
    store.reload()
    return {"status": "reloaded", "clause_count": len(store._corpus)}


@app.get("/ledger/summary")
def ledger_summary() -> dict:
    return get_ledger_summary()


@app.get("/ledger/records")
def ledger_records(
    limit: int | None = Query(None, ge=1, le=MAX_PAGE_SIZE),
    offset: int = Query(0, ge=0),
    newest_first: bool = False,
) -> list[dict]:
    """All audit records by default; pass limit/offset to page."""
    return all_audit_records(limit=limit, offset=offset, newest_first=newest_first)


@app.get("/ledger/records/{request_id}")
def ledger_record(request_id: str) -> dict:
    """Look up one request: its full audit record if a model adjudicated it,
    or its gate result if the deterministic gate blocked it first."""
    record = get_audit_record(request_id)
    if record is not None:
        return {"kind": "audit_record", "record": record}
    block = get_gate_block(request_id)
    if block is not None:
        return {"kind": "gate_block", "record": block}
    raise HTTPException(status_code=404, detail=f"No ledger entry for request '{request_id}'")
