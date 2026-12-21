"""Bounded provider retries; never log response bodies or credentials."""

import asyncio
import os
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime


def classify(exc: Exception) -> tuple[str, float | None]:
    response = getattr(exc, "response", None)
    status = getattr(response, "status_code", None)
    if status != 429:
        return "other", None
    try:
        body = response.json()
        detail = str(body.get("error", {}).get("message", "")).casefold()
    except (ValueError, AttributeError, TypeError):
        detail = ""
    kind = ("daily_limit" if re.search(r"(?:per day|daily|tokens per day|requests per day|\btpd\b|\brpd\b)", detail)
            else "per_minute_limit" if re.search(r"(?:per minute|minute|\btpm\b|\brpm\b)", detail)
            else "rate_limit_unknown")
    header = response.headers.get("retry-after")
    wait = None
    if header:
        try:
            wait = float(header)
        except ValueError:
            try:
                wait = (parsedate_to_datetime(header) - datetime.now(timezone.utc)).total_seconds()
            except (TypeError, ValueError, OverflowError):
                pass
    return kind, max(0.0, wait) if wait is not None else None


async def invoke_with_retry(bound_model, messages):
    attempts = max(1, int(os.getenv("LLM_RETRY_ATTEMPTS", "3")))
    max_wait = max(0.0, float(os.getenv("LLM_RETRY_MAX_WAIT_SECONDS", "45")))
    for attempt in range(attempts):
        try:
            return await bound_model.ainvoke(messages)
        except Exception as exc:
            kind, retry_after = classify(exc)
            if kind not in {"per_minute_limit", "rate_limit_unknown"} or attempt == attempts - 1:
                raise
            wait = retry_after if retry_after is not None else min(2 ** attempt, 10)
            if wait > max_wait:
                raise
            await asyncio.sleep(wait)
    raise AssertionError("unreachable")
