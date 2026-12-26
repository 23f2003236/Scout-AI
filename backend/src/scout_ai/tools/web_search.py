"""Web Search tool using DuckDuckGo (zero-key default) with optional Tavily support.

Beginner note:
    A reliable research agent should never depend on a single fragile API.
    Here we try Tavily if the user provided `TAVILY_API_KEY` in `.env`, and
    otherwise (or if Tavily fails) fall back seamlessly to DuckDuckGo search.
    Results are returned as clean JSON so the agent can track exact source URLs.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx
from duckduckgo_search import DDGS
from langchain_core.tools import tool

from scout_ai.core.config import get_settings
from scout_ai.core.logging import get_logger

logger = get_logger(__name__)


async def _search_tavily(query: str, max_results: int, api_key: str) -> list[dict[str, Any]]:
    """Query Tavily's Search API when an API key is configured."""
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            "https://api.tavily.com/search",
            json={
                "api_key": api_key,
                "query": query,
                "max_results": max_results,
                "include_answer": False,
            },
        )
        resp.raise_for_status()
        data = resp.json()
        return [
            {
                "title": item.get("title", ""),
                "url": item.get("url", ""),
                "snippet": item.get("content", "")[:500],
            }
            for item in data.get("results", [])
        ]


def _search_ddg_sync(query: str, max_results: int) -> list[dict[str, Any]]:
    """Run DuckDuckGo text search synchronously (called via `asyncio.to_thread`)."""
    with DDGS() as ddgs:
        raw_results = list(ddgs.text(query, max_results=max_results))
    return [
        {
            "title": item.get("title", ""),
            "url": item.get("href", ""),
            "snippet": (item.get("body", "") or "")[:500],
        }
        for item in raw_results
        if item.get("href")
    ]


@tool
async def web_search(query: str, max_results: int = 5) -> str:
    """Search the public web for up-to-date facts, documentation, pricing, and articles.

    Args:
        query: Concise search query keywords.
        max_results: Number of results to return (clamped between 1 and 8).
    """
    clamped = max(1, min(max_results, 8))
    settings = get_settings()
    results: list[dict[str, Any]] = []
    provider = "duckduckgo"

    if settings.tavily_api_key:
        try:
            results = await _search_tavily(query, clamped, settings.tavily_api_key)
            provider = "tavily"
        except Exception as exc:
            logger.warning("Tavily search failed (%s); falling back to DuckDuckGo.", exc)

    if not results:
        try:
            results = await asyncio.to_thread(_search_ddg_sync, query, clamped)
            provider = "duckduckgo"
        except Exception as exc:
            return json.dumps(
                {
                    "ok": False,
                    "provider": provider,
                    "query": query,
                    "error": f"Web search failed: {exc}. Try rephrasing the query.",
                    "results": [],
                }
            )

    return json.dumps(
        {
            "ok": True,
            "provider": provider,
            "query": query,
            "results": results,
        },
        ensure_ascii=False,
    )
