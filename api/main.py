import json

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sse_starlette.sse import EventSourceResponse

load_dotenv()

from .ledger import all_audit_records, get_ledger_summary, init_db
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
        # Browsers (Chrome in particular) hold back small early chunks of a
        # streamed fetch response until enough bytes accumulate, so the first
        # real event — often under 100 bytes — can sit invisible client-side
        # for a while even though the server sent it immediately. Padding the
        # very first frame past that threshold forces an immediate flush.
        yield {"event": "connected", "data": json.dumps({"_pad": "0" * 2200})}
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
def ledger_records() -> list[dict]:
    return all_audit_records()
