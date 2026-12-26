"""Automated evaluation runner measuring tool accuracy, citation grounding, and latency.

Usage:
    python -m scout_ai.evals.run_evals
"""

from __future__ import annotations

import asyncio
import re
import time
import uuid
from typing import Any
from urllib.parse import urlparse

from scout_ai.agent.graph import build_scout_graph
from scout_ai.core.config import get_settings
from scout_ai.core.logging import setup_logging
from scout_ai.db.database import get_db_session, init_db
from scout_ai.db.models import EvalRecord
from scout_ai.evals.benchmarks import BENCHMARK_SUITE, BenchmarkCase

URL_REGEX = re.compile(r"https?://[^\s\)\]>\"']+")


def compute_tool_accuracy(expected_tools: list[str], traces: list[dict[str, Any]]) -> float:
    """Measure fraction of expected tools that were successfully invoked."""
    if not expected_tools:
        return 1.0
    used = {t["tool_name"] for t in traces if t.get("status") in {"success", "retried"}}
    hits = sum(1 for tool in expected_tools if tool in used)
    return round(hits / len(expected_tools), 3)


def check_citations_grounded(
    final_report: str,
    sources: list[dict[str, Any]],
    require_sources: bool = False,
) -> bool:
    """Verify every URL cited in `final_report` came from discovered `sources` (anti-hallucination)."""
    if require_sources and not sources:
        return False

    known_domains = {urlparse(s["url"]).netloc.lower() for s in sources if s.get("url")}
    cited_urls = URL_REGEX.findall(final_report or "")
    for url in cited_urls:
        domain = urlparse(url.rstrip(".,;:")).netloc.lower()
        if domain and domain not in known_domains:
            return False
    return True


async def evaluate_case(case: BenchmarkCase) -> dict[str, Any]:
    """Run one benchmark task end-to-end without HITL pause and score it."""
    settings = get_settings()
    run_id = f"eval_{case.task_id}_{uuid.uuid4().hex[:6]}"
    graph = build_scout_graph()
    started = time.perf_counter()

    initial_state = {
        "run_id": run_id,
        "task": case.task,
        "require_approval": False,
        "max_iterations": settings.max_agent_iterations,
        "sources": [],
        "tool_traces": [],
        "generated_files": [],
        "token_usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        "error_count": 0,
        "status": "running",
    }

    final_state = await graph.ainvoke(initial_state)
    latency_ms = int((time.perf_counter() - started) * 1000)

    traces = final_state.get("tool_traces", [])
    sources = final_state.get("sources", [])
    report = final_state.get("final_report", "")
    tokens = (final_state.get("token_usage") or {}).get("total_tokens", 0)

    tool_acc = compute_tool_accuracy(case.expected_tools, traces)
    citation_ok = check_citations_grounded(report, sources, case.require_sources)
    keyword_ok = all(kw.lower() in report.lower() for kw in case.expected_keywords)
    passed = (
        final_state.get("status") == "completed"
        and tool_acc >= 1.0
        and citation_ok
        and keyword_ok
    )

    async with get_db_session() as session:
        session.add(
            EvalRecord(
                suite_name="core_v1",
                task_id=case.task_id,
                task=case.task,
                passed=passed,
                tool_accuracy=tool_acc,
                citation_valid=citation_ok,
                latency_ms=latency_ms,
                total_tokens=tokens,
                details_json={
                    "tools_used": [t["tool_name"] for t in traces],
                    "sources_count": len(sources),
                    "keyword_ok": keyword_ok,
                },
            )
        )

    return {
        "task_id": case.task_id,
        "passed": passed,
        "tool_accuracy": tool_acc,
        "citation_valid": citation_ok,
        "latency_ms": latency_ms,
        "total_tokens": tokens,
    }


async def run_all_benchmarks() -> list[dict[str, Any]]:
    """Initialize DB and execute every benchmark case sequentially."""
    setup_logging()
    await init_db()
    results = []
    for case in BENCHMARK_SUITE:
        print(f"Running eval: {case.task_id}...")
        res = await evaluate_case(case)
        print(f"  -> {res}")
        results.append(res)
    return results


if __name__ == "__main__":
    asyncio.run(run_all_benchmarks())
