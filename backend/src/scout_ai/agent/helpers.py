"""Shared helper functions for Scout AI's LangGraph nodes.

Beginner note:
    Keeping source extraction, token accumulation, and safe tool execution in
    one helper module prevents duplicated code across the Planner, Executor,
    Verifier, and Synthesizer nodes.
"""

from __future__ import annotations

import json
import time
from typing import Any

from langchain_core.messages import AIMessage
from langchain_core.tools import BaseTool

from scout_ai.core.llm import extract_token_usage


def merge_token_usage(current: dict[str, int] | None, message: AIMessage) -> dict[str, int]:
    """Add tokens from a single LLM response into the running run total."""
    base = dict(current or {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0})
    delta = extract_token_usage(message)
    return {
        "prompt_tokens": base["prompt_tokens"] + delta["prompt_tokens"],
        "completion_tokens": base["completion_tokens"] + delta["completion_tokens"],
        "total_tokens": base["total_tokens"] + delta["total_tokens"],
    }


def extract_sources_from_output(
    tool_name: str,
    raw_output: str,
    existing_sources: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Parse URLs returned by search, fetch, or GitHub tools and deduplicate them."""
    sources = list(existing_sources)
    seen_urls = {src["url"] for src in sources if src.get("url")}

    try:
        data = json.loads(raw_output)
    except Exception:
        return sources

    if not isinstance(data, dict) or not data.get("ok"):
        return sources

    candidates: list[dict[str, str]] = []
    if tool_name == "web_search":
        for item in data.get("results", []):
            if item.get("url"):
                candidates.append(
                    {
                        "title": item.get("title") or item["url"],
                        "url": item["url"],
                        "snippet": item.get("snippet", "")[:240],
                    }
                )
    elif tool_name == "web_fetch" and data.get("url"):
        candidates.append(
            {
                "title": data.get("title") or data["url"],
                "url": data["url"],
                "snippet": (data.get("content") or "")[:240],
            }
        )
    elif tool_name == "github_lookup":
        if data.get("mode") == "repo" and data.get("url"):
            candidates.append(
                {
                    "title": data.get("full_name") or data["url"],
                    "url": data["url"],
                    "snippet": (data.get("description") or "")[:240],
                }
            )
        elif data.get("mode") == "search":
            for item in data.get("results", []):
                if item.get("url"):
                    candidates.append(
                        {
                            "title": item.get("full_name") or item["url"],
                            "url": item["url"],
                            "snippet": item.get("description", "")[:240],
                        }
                    )

    for cand in candidates:
        if cand["url"] not in seen_urls:
            seen_urls.add(cand["url"])
            sources.append(
                {
                    "id": len(sources) + 1,
                    "title": cand["title"],
                    "url": cand["url"],
                    "snippet": cand["snippet"],
                    "source_tool": tool_name,
                }
            )

    return sources


def extract_generated_file(
    raw_output: str, existing_files: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Record generated report files from `generate_file` tool responses."""
    files = list(existing_files)
    try:
        data = json.loads(raw_output)
    except Exception:
        return files

    if isinstance(data, dict) and data.get("ok") and data.get("filename"):
        if not any(f["filename"] == data["filename"] for f in files):
            files.append(
                {
                    "filename": data["filename"],
                    "format": data.get("format", "md"),
                    "download_url": data.get("download_url", ""),
                    "bytes": data.get("bytes", 0),
                }
            )
    return files


async def run_tool_with_recovery(
    tool_map: dict[str, BaseTool],
    tool_name: str,
    arguments: dict[str, Any],
    step_index: int,
) -> tuple[str, dict[str, Any], bool]:
    """Execute a tool safely, retrying once on transient errors, and emit a trace entry."""
    started = time.perf_counter()
    tool = tool_map.get(tool_name)
    if tool is None:
        latency_ms = int((time.perf_counter() - started) * 1000)
        msg = f"Tool '{tool_name}' is not registered. Available tools: {sorted(tool_map)}"
        trace = {
            "step_index": step_index,
            "tool_name": tool_name,
            "arguments": arguments,
            "status": "failed",
            "latency_ms": latency_ms,
            "output_preview": msg,
            "error": msg,
        }
        return msg, trace, True

    attempts = 0
    last_error: str | None = None
    output_text = ""

    while attempts < 2:
        attempts += 1
        try:
            raw = await tool.ainvoke(arguments)
            output_text = raw if isinstance(raw, str) else json.dumps(raw, ensure_ascii=False)

            # Detect soft JSON failures returned by tools (`{"ok": false, "error": ...}`)
            is_soft_error = False
            try:
                parsed = json.loads(output_text)
                if isinstance(parsed, dict) and parsed.get("ok") is False:
                    is_soft_error = True
                    last_error = str(parsed.get("error", "Tool reported failure"))
            except Exception:
                pass

            if not is_soft_error:
                latency_ms = int((time.perf_counter() - started) * 1000)
                trace = {
                    "step_index": step_index,
                    "tool_name": tool_name,
                    "arguments": arguments,
                    "status": "retried" if attempts > 1 else "success",
                    "latency_ms": latency_ms,
                    "output_preview": output_text[:300],
                    "error": None,
                }
                return output_text, trace, False

        except Exception as exc:
            last_error = str(exc)
            output_text = json.dumps({"ok": False, "error": last_error})

    latency_ms = int((time.perf_counter() - started) * 1000)
    trace = {
        "step_index": step_index,
        "tool_name": tool_name,
        "arguments": arguments,
        "status": "failed",
        "latency_ms": latency_ms,
        "output_preview": output_text[:300],
        "error": last_error or "Unknown tool error",
    }
    return output_text, trace, True
