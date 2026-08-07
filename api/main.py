import json

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sse_starlette.sse import EventSourceResponse

load_dotenv()

from .advice_agent import AdviceAgent, AdviceAgentError
from .conversation_mapper import conversation_to_advice_request
from .conversation_store import (
    append_message,
    create_conversation,
    get_conversation,
    init_conversations_db,
    update_conversation,
)
from .ledger import all_audit_records, get_ledger_summary, init_db
from .models import AdviceRequest, CreateConversationRequest, SendMessageRequest, UpdateConversationRequest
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
    init_conversations_db()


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
def ledger_records() -> list[dict]:
    return all_audit_records()


@app.post("/conversations")
def start_conversation(body: CreateConversationRequest) -> dict:
    conv = create_conversation(body)
    return conv.model_dump(mode="json")


@app.get("/conversations/{conversation_id}")
def read_conversation(conversation_id: str) -> dict:
    conv = get_conversation(conversation_id)
    if conv is None:
        raise HTTPException(status_code=404, detail=f"No conversation '{conversation_id}'")
    return conv.model_dump(mode="json")


@app.patch("/conversations/{conversation_id}")
def patch_conversation(conversation_id: str, body: UpdateConversationRequest) -> dict:
    conv = update_conversation(conversation_id, body)
    if conv is None:
        raise HTTPException(status_code=404, detail=f"No conversation '{conversation_id}'")
    return conv.model_dump(mode="json")


@app.post("/conversations/{conversation_id}/messages")
async def send_message(conversation_id: str, body: SendMessageRequest) -> dict:
    content = body.content.strip()
    if not content:
        raise HTTPException(status_code=400, detail="Message content is required")

    conv = append_message(conversation_id, "user", content)
    if conv is None:
        raise HTTPException(status_code=404, detail=f"No conversation '{conversation_id}'")

    try:
        agent = AdviceAgent(get_policy_store())
        reply_text, _, _ = await agent.reply(conv)
    except AdviceAgentError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e

    final = append_message(conversation_id, "assistant", reply_text)
    if final is None:
        raise HTTPException(status_code=500, detail="Failed to save assistant reply")
    return final.model_dump(mode="json")


@app.post("/conversations/{conversation_id}/review-request")
def build_review_request(conversation_id: str) -> dict:
    conv = get_conversation(conversation_id)
    if conv is None:
        raise HTTPException(status_code=404, detail=f"No conversation '{conversation_id}'")
    if not conv.messages:
        raise HTTPException(status_code=400, detail="Conversation has no messages to review")
    request = conversation_to_advice_request(conv)
    return {
        "conversation": conv.model_dump(mode="json"),
        "advice_request": request.model_dump(mode="json"),
    }
