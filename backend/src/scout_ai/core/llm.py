"""NVIDIA NIM LLM client factory, retry wrapper, and token tracking.

Beginner note:
    NVIDIA NIM exposes an OpenAI-compatible REST API (`/v1/chat/completions`),
    which means we can use LangChain's `ChatOpenAI` client just by changing
    `base_url` and `api_key`. We also wrap calls with `tenacity` retries and
    dual-model routing so temporary rate limits don't crash multi-step runs.
"""

from __future__ import annotations

import json
import re
from typing import Any, Literal, TypeVar

from langchain_core.messages import AIMessage, BaseMessage
from langchain_openai import ChatOpenAI
from openai import APIConnectionError, APITimeoutError, RateLimitError
from pydantic import BaseModel, SecretStr
from tenacity import (
    before_sleep_log,
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from scout_ai.core.config import get_settings
from scout_ai.core.logging import get_logger

logger = get_logger(__name__)
T = TypeVar("T", bound=BaseModel)

ModelRole = Literal["reasoning", "fast"]


def get_llm(role: ModelRole = "reasoning", temperature: float = 0.2) -> ChatOpenAI:
    """Create a `ChatOpenAI` instance configured for NVIDIA NIM.

    Args:
        role: `"reasoning"` picks the larger 120B planner/verifier model;
              `"fast"` picks the lightweight 30B MoE model for quick tool steps.
        temperature: Lower values keep tool arguments and JSON outputs deterministic.
    """
    settings = get_settings()
    if not settings.nvidia_api_key:
        raise RuntimeError("NVIDIA_API_KEY is missing. Copy `.env.example` to `.env` and add your key.")

    model_name = settings.reasoning_model if role == "reasoning" else settings.fast_model
    return ChatOpenAI(
        model=model_name,
        api_key=SecretStr(settings.nvidia_api_key),
        base_url=settings.nvidia_base_url,
        temperature=temperature,
        timeout=45,
        max_retries=0,  # We handle retries explicitly with tenacity below for visibility
    )


@retry(
    retry=retry_if_exception_type(
        (RateLimitError, APIConnectionError, APITimeoutError, TimeoutError)
    ),
    stop=stop_after_attempt(2),
    wait=wait_exponential(multiplier=1.5, min=2, max=8),
    before_sleep=before_sleep_log(logger, 30),  # 30 == logging.WARNING
    reraise=True,
)
async def invoke_llm_with_retry(
    llm: ChatOpenAI,
    messages: list[BaseMessage],
    tools: list[Any] | None = None,
) -> AIMessage:
    """Invoke an LLM asynchronously with automatic backoff on rate limits/timeouts."""
    runnable = llm.bind_tools(tools) if tools else llm
    response = await runnable.ainvoke(messages)
    if not isinstance(response, AIMessage):
        return AIMessage(content=str(response))
    return response


async def stream_llm_to_message(llm: ChatOpenAI, messages: list[BaseMessage]) -> AIMessage:
    """Stream tokens over SSE/chunked HTTP so long reports never hit ReadTimeout."""
    chunks: list[str] = []
    usage_meta: dict[str, Any] = {}
    async for chunk in llm.astream(messages):
        if getattr(chunk, "content", None):
            chunks.append(str(chunk.content))
        if getattr(chunk, "usage_metadata", None):
            usage_meta = dict(chunk.usage_metadata)
    return AIMessage(content="".join(chunks), usage_metadata=usage_meta or None)


async def invoke_with_model_fallback(
    messages: list[BaseMessage],
    primary_role: ModelRole = "reasoning",
    fallback_role: ModelRole = "fast",
    temperature: float = 0.2,
    tools: list[Any] | None = None,
) -> AIMessage:
    """Try primary model first; gracefully fall back to secondary model on timeout/rate limit."""
    primary_llm = get_llm(role=primary_role, temperature=temperature)
    try:
        return await invoke_llm_with_retry(primary_llm, messages, tools=tools)
    except Exception as exc:
        if primary_role == fallback_role:
            raise
        logger.warning(
            "Primary model (%s) failed (%s); falling back to %s model.",
            primary_role,
            exc,
            fallback_role,
        )
        fallback_llm = get_llm(role=fallback_role, temperature=temperature)
        return await invoke_llm_with_retry(fallback_llm, messages, tools=tools)


def strip_reasoning_tags(text: str) -> str:
    """Remove `<think>...</think>` blocks or markdown code fences from model text."""
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
    # Unwrap ```json ... ``` fences if the model wrapped its JSON output
    fence_match = re.search(r"```(?:json)?\s*(.*?)```", cleaned, flags=re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    return cleaned


def parse_json_model(raw_text: str, schema: type[T]) -> T:
    """Parse raw model text into a strict Pydantic schema, tolerating fences/chatter."""
    cleaned = strip_reasoning_tags(raw_text)
    try:
        return schema.model_validate_json(cleaned)
    except Exception:
        # Fallback: locate the first top-level JSON object in the text
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end > start:
            payload = json.loads(cleaned[start : end + 1])
            return schema.model_validate(payload)
        raise


def extract_token_usage(message: AIMessage) -> dict[str, int]:
    """Safely extract prompt/completion token counts across LangChain versions."""
    usage = getattr(message, "usage_metadata", None) or {}
    if usage:
        return {
            "prompt_tokens": int(usage.get("input_tokens", 0)),
            "completion_tokens": int(usage.get("output_tokens", 0)),
            "total_tokens": int(usage.get("total_tokens", 0)),
        }

    meta = (getattr(message, "response_metadata", None) or {}).get("token_usage", {})
    return {
        "prompt_tokens": int(meta.get("prompt_tokens", 0)),
        "completion_tokens": int(meta.get("completion_tokens", 0)),
        "total_tokens": int(meta.get("total_tokens", 0)),
    }
