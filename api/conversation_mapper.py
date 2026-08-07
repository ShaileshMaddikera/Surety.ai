"""Map a stored conversation transcript into an AdviceRequest for adjudication."""

import time

from .models import AdviceRequest, Conversation


def conversation_to_advice_request(conversation: Conversation) -> AdviceRequest:
    user_lines = [m.content for m in conversation.messages if m.role == "user"]
    assistant_lines = [m.content for m in conversation.messages if m.role == "assistant"]

    parts: list[str] = []
    if user_lines:
        parts.append("Client asked: " + " | ".join(user_lines))
    if assistant_lines:
        parts.append("Advisor recommended: " + assistant_lines[-1])

    query = "\n\n".join(parts) if parts else "No conversation content yet."

    return AdviceRequest(
        request_id=f"req-{conversation.id}-{int(time.time())}",
        query=query,
        product_type=conversation.product_type,
        notional=conversation.notional,
        jurisdiction=conversation.jurisdiction,
        client=conversation.client,
    )
