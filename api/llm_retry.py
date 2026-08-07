"""Shared retry/backoff wrapper for Gemini calls.

Free-tier models carry real per-minute rate limits (e.g. 15 req/min for
gemini-3.5-flash-lite) on top of the daily cap — easy to hit under any
concurrency (parallel eval runs, or just a normal 3-round adjudication
firing 6 calls back to back). Google's 429 response includes a structured
RetryInfo.retryDelay hint; honor it instead of guessing a backoff.
"""

import asyncio
import random
import re

from google.genai import errors
from google.genai.types import GenerateContentResponse

MAX_RETRIES = 4
FALLBACK_BACKOFF_SECONDS = 5.0


def _retry_delay_seconds(exc: errors.ClientError) -> float | None:
    details = getattr(exc, "details", None)
    if not isinstance(details, dict):
        return None
    error = details.get("error", details)
    for d in error.get("details", []) or []:
        if d.get("@type", "").endswith("RetryInfo"):
            m = re.match(r"([\d.]+)s?", str(d.get("retryDelay", "")))
            if m:
                return float(m.group(1))
    return None


async def generate_with_retry(client, **kwargs) -> GenerateContentResponse:
    last_exc: Exception | None = None
    for attempt in range(MAX_RETRIES + 1):
        try:
            return await client.aio.models.generate_content(**kwargs)
        except errors.ClientError as e:
            if e.code != 429 or attempt == MAX_RETRIES:
                raise
            delay = _retry_delay_seconds(e) or (FALLBACK_BACKOFF_SECONDS * (attempt + 1))
            last_exc = e
            # Jitter matters here, not just margin: concurrent callers that
            # all get 429'd in the same per-minute window otherwise wake up
            # at the same instant, re-collide on the same window, and retry
            # in lockstep indefinitely (observed: a 3-way concurrent eval run
            # stalling for minutes on the same 3 stuck cases).
            await asyncio.sleep(delay + 0.5 + random.uniform(0, 3.0))
    raise last_exc  # pragma: no cover — loop always returns or raises above
