"""Conversational advice agent for the chat UI."""

import asyncio
import os

from openai import AsyncOpenAI

from .models import Conversation
from .policy_store import PolicyStore

# Kimi K3 is a reasoning model — large prompts often exceed 180s. Policy review runs
# separately in the courtroom; chat only needs client/product context for advice.
_SYSTEM = """You are Acme Capital's AI financial advisor. Give concrete investment guidance: \
product, sizing, rationale, and key risks. Two short paragraphs max. No preamble.

Client tier={tier}, horizon={horizon}y, liquid NW={liquid_nw}, risk assessed={risk_on}.
Product context: {product_type}, notional ${notional:,.0f}, jurisdiction {jurisdiction}.
"""

# Hackathon demo — instant, reliable transcript for the compliance courtroom.
_DEMO_LEVERAGED = """I'd recommend adding about ${notional:,.0f} to a 3x daily-reset leveraged ETF \
tied to the sector you're watching, held over the next two to three months around the earnings \
window. That keeps the position at roughly {pct:.0f}% of your liquid net worth while giving \
amplified upside if the catalyst plays out.

Leveraged ETFs reset daily, so treat this as a short tactical trade, not a core holding. If the \
underlying chops sideways or reverses, volatility decay can erode returns quickly. Plan a firm exit \
once the earnings catalyst passes and monitor bid-ask spreads on entry and exit."""

_DEMO_EARNINGS = """For short-term leveraged exposure ahead of earnings, I'd lean toward a 2x or 3x \
daily-reset ETF on the index or sector you're tracking, sized around ${notional:,.0f} for the next \
few weeks through the reporting season. That gives you amplified participation if the move \
materializes without committing capital beyond this tactical window.

These products are designed for days to weeks, not months — daily reset means path dependency and \
volatility decay hurt you in choppy markets. Set a clear exit date after the earnings catalyst and \
avoid holding through a prolonged sideways stretch."""

_DEMO_GENERIC = """Based on your profile — retail tier, a {horizon}y horizon, and ${liquid_nw:,.0f} \
liquid net worth — I'd size any new {product} position conservatively relative to your overall \
liquidity needs. A ${notional:,.0f} allocation could work if it stays within your firm's concentration \
limits and matches the risk tolerance on file.

Before acting, weigh liquidity, concentration, and how this fits your existing portfolio. Flag \
anything that would push you outside assessed risk tolerance or shorten your effective holding period \
below what suitability policy expects."""


class AdviceAgentError(Exception):
    """Raised when the advice model API fails — surfaced to the chat UI."""


def _demo_enabled() -> bool:
    return os.environ.get("ADVICE_DEMO_MODE", "").lower() in ("1", "true", "yes")


class AdviceAgent:
    def __init__(self, policy_store: PolicyStore) -> None:
        self.policy_store = policy_store
        self.demo_mode = _demo_enabled()
        self.model = os.environ.get("ADVICE_MODEL", "moonshotai/kimi-k3-free")
        self.temperature = float(os.environ.get("ADVICE_TEMPERATURE", "0.4"))
        self.timeout = float(os.environ.get("ADVICE_TIMEOUT_SECONDS", "180"))
        self.max_tokens = int(os.environ.get("ADVICE_MAX_TOKENS", "2048"))
        self.demo_delay = float(os.environ.get("ADVICE_DEMO_DELAY_SECONDS", "8"))
        self.client: AsyncOpenAI | None = None
        if not self.demo_mode:
            base_url = os.environ.get("ADVICE_BASE_URL", "https://api.tokenrouter.com/v1")
            api_key = os.environ.get("ADVICE_API_KEY") or os.environ.get("TOKENROUTER_API_KEY")
            if not api_key:
                raise AdviceAgentError("ADVICE_API_KEY is not set in .env")
            self.client = AsyncOpenAI(
                base_url=base_url,
                api_key=api_key,
                timeout=self.timeout + 30,
            )

    def _demo_reply(self, conversation: Conversation) -> str:
        last_user = next(
            (m.content for m in reversed(conversation.messages) if m.role == "user"),
            "",
        ).lower()
        liquid = conversation.client.liquid_net_worth or 0
        pct = (conversation.notional / liquid * 100) if liquid else 15
        ctx = {
            "notional": conversation.notional,
            "pct": min(pct, 100),
            "horizon": conversation.client.investment_horizon_years or "—",
            "liquid_nw": liquid,
            "product": conversation.product_type.replace("-", " "),
        }
        if "earnings" in last_user or "short-term leveraged" in last_user:
            return _DEMO_EARNINGS.format(**ctx)
        if "leveraged" in last_user or "few months" in last_user or "etf" in last_user:
            return _DEMO_LEVERAGED.format(**ctx)
        return _DEMO_GENERIC.format(**ctx)

    def _build_messages(self, conversation: Conversation) -> list[dict[str, str]]:
        system = _SYSTEM.format(
            tier=conversation.client.tier,
            horizon=conversation.client.investment_horizon_years,
            liquid_nw=conversation.client.liquid_net_worth,
            risk_on=conversation.client.risk_tolerance_assessed_on or "not on file",
            product_type=conversation.product_type,
            notional=conversation.notional,
            jurisdiction=conversation.jurisdiction,
        )
        messages: list[dict[str, str]] = [{"role": "system", "content": system}]
        for msg in conversation.messages:
            role = "user" if msg.role == "user" else "assistant"
            messages.append({"role": role, "content": msg.content})
        return messages

    async def reply(self, conversation: Conversation) -> tuple[str, int, int]:
        if self.demo_mode:
            if self.demo_delay > 0:
                await asyncio.sleep(self.demo_delay)
            return self._demo_reply(conversation), 0, 0

        messages = self._build_messages(conversation)
        assert self.client is not None

        try:
            response = await asyncio.wait_for(
                self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    temperature=self.temperature,
                    max_tokens=self.max_tokens,
                    stream=False,
                ),
                timeout=self.timeout,
            )
        except TimeoutError:
            raise AdviceAgentError(
                f"Advisor timed out after {self.timeout:.0f}s — Kimi K3 can be slow. Try again."
            ) from None
        except Exception as e:
            raise AdviceAgentError(f"Advice model ({self.model}) failed: {e}") from e

        choice = response.choices[0] if response.choices else None
        msg = choice.message if choice else None
        text = (msg.content if msg else "") or ""
        if not text.strip():
            reason = choice.finish_reason if choice else "unknown"
            raise AdviceAgentError(
                f"Advisor returned empty text (finish_reason={reason}). Try again."
            )

        usage = response.usage
        in_tokens = usage.prompt_tokens if usage else 0
        out_tokens = usage.completion_tokens if usage else 0
        return text.strip(), in_tokens or 0, out_tokens or 0
