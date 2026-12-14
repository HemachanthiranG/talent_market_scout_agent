"""Central Gemini task configuration, bounded output, and safe call telemetry."""

from __future__ import annotations

import logging
from enum import StrEnum
from time import perf_counter
from typing import Any, Callable, TypeVar

from langchain_google_genai import ChatGoogleGenerativeAI

from app.config import Settings

logger = logging.getLogger(__name__)
Result = TypeVar("Result")


class GeminiTask(StrEnum):
    EXTRACTION = "extraction"
    INTERPRETATION = "interpretation"


def model_for_task(settings: Settings, task: GeminiTask, *, use_fallback: bool = False) -> ChatGoogleGenerativeAI:
    model = settings.gemini_fallback_model if use_fallback else settings.gemini_model
    if task is GeminiTask.EXTRACTION:
        thinking_level, max_output_tokens = settings.gemini_extraction_thinking_level, settings.gemini_extraction_max_output_tokens
    else:
        thinking_level, max_output_tokens = settings.gemini_interpretation_thinking_level, settings.gemini_interpretation_max_output_tokens
    return ChatGoogleGenerativeAI(model=model, google_api_key=settings.gemini_api_key.get_secret_value(), temperature=0, thinking_level=thinking_level, max_output_tokens=max_output_tokens, max_retries=0, timeout=45)


def invoke_with_metrics(*, model: ChatGoogleGenerativeAI, task: GeminiTask, invoke: Callable[[], Result]) -> Result:
    """Log model ID, latency, and provider usage metadata without prompt, key, or source text."""

    started = perf_counter()
    try:
        result = invoke()
    except Exception:
        logger.exception("gemini_call_failed", extra={"model_id": model.model, "task": task.value, "latency_ms": round((perf_counter() - started) * 1000)})
        raise
    usage = getattr(result, "usage_metadata", None) or {}
    logger.info("gemini_call_completed", extra={"model_id": model.model, "task": task.value, "latency_ms": round((perf_counter() - started) * 1000), "input_tokens": usage.get("input_tokens"), "output_tokens": usage.get("output_tokens"), "total_tokens": usage.get("total_tokens")})
    return result
