"""
Centralized LLM invocation wrapper with configurable timeout, single retry,
and safe fallback guarantees so raw exceptions or stack traces never reach users.
"""

import asyncio
import json
import logging
import re
from typing import Any, Dict, Optional, Sequence

from api.config import settings

logger = logging.getLogger("llm_client")

USER_FRIENDLY_CHAT_ERROR = (
    "We could not finish processing your request right now due to a temporary service delay. "
    "Please retry in a moment or contact HR Support directly if your matter is urgent."
)


def clean_json_response(text: str) -> str:
    """Strip markdown code fences and outer whitespace from model output."""
    cleaned = (text or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


async def invoke_llm_with_retry(
    llm: Any,
    messages: Sequence[Any],
    timeout_seconds: Optional[float] = None,
    max_retries: Optional[int] = None,
    context_label: str = "LLM",
) -> Optional[str]:
    """
    Invoke an async LangChain LLM with a strict per-attempt timeout and 1 retry.
    Returns stripped text on success, or None if unavailable / all attempts fail.
    """
    if llm is None:
        return None

    timeout = float(timeout_seconds if timeout_seconds is not None else settings.LLM_TIMEOUT_SECONDS)
    retries = int(max_retries if max_retries is not None else settings.LLM_MAX_RETRIES)
    attempts = max(1, 1 + retries)

    for attempt in range(1, attempts + 1):
        try:
            response = await asyncio.wait_for(llm.ainvoke(list(messages)), timeout=timeout)
            content = getattr(response, "content", response)
            if isinstance(content, list):
                content = "".join(
                    part.get("text", str(part)) if isinstance(part, dict) else str(part)
                    for part in content
                )
            text = str(content or "").strip()
            if text:
                return text
            logger.warning("%s attempt %d/%d returned empty content.", context_label, attempt, attempts)
        except asyncio.TimeoutError:
            logger.warning(
                "%s attempt %d/%d timed out after %.1fs.",
                context_label,
                attempt,
                attempts,
                timeout,
            )
        except Exception as exc:
            logger.warning(
                "%s attempt %d/%d failed (%s): %s",
                context_label,
                attempt,
                attempts,
                type(exc).__name__,
                exc,
            )

        if attempt < attempts:
            await asyncio.sleep(0.4)

    return None


async def invoke_llm_json_with_retry(
    llm: Any,
    messages: Sequence[Any],
    timeout_seconds: Optional[float] = None,
    max_retries: Optional[int] = None,
    context_label: str = "LLM-JSON",
) -> Optional[Dict[str, Any]]:
    """
    Invoke an async LLM expecting JSON, applying timeout + 1 retry on timeout,
    transient failure, or malformed JSON. Returns parsed dict or None.
    """
    if llm is None:
        return None

    timeout = float(timeout_seconds if timeout_seconds is not None else settings.LLM_TIMEOUT_SECONDS)
    retries = int(max_retries if max_retries is not None else settings.LLM_MAX_RETRIES)
    attempts = max(1, 1 + retries)

    for attempt in range(1, attempts + 1):
        raw_text = await invoke_llm_with_retry(
            llm,
            messages,
            timeout_seconds=timeout,
            max_retries=0,
            context_label=f"{context_label}[{attempt}/{attempts}]",
        )
        if raw_text:
            try:
                parsed = json.loads(clean_json_response(raw_text))
                if isinstance(parsed, dict):
                    return parsed
            except (json.JSONDecodeError, TypeError, ValueError) as exc:
                logger.warning(
                    "%s attempt %d/%d returned invalid JSON (%s).",
                    context_label,
                    attempt,
                    attempts,
                    exc,
                )
        if attempt < attempts:
            await asyncio.sleep(0.4)

    return None
