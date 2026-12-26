"""Golden benchmark suite for measuring Scout AI accuracy, citations, and latency."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class BenchmarkCase:
    """One reproducible evaluation task with expected tools and answer checks."""

    task_id: str
    task: str
    expected_tools: list[str]
    expected_keywords: list[str] = field(default_factory=list)
    require_sources: bool = False


BENCHMARK_SUITE: list[BenchmarkCase] = [
    BenchmarkCase(
        task_id="calc_cloud_cost",
        task=(
            "Calculate the annual cost of 3 cloud servers at $24.50 per month each "
            "after applying a 15% annual discount."
        ),
        expected_tools=["calculator"],
        expected_keywords=["749.7"],
    ),
    BenchmarkCase(
        task_id="datetime_utc_deadline",
        task="Report the current UTC date and calculate the exact ISO date 30 days from today.",
        expected_tools=["get_current_datetime"],
        expected_keywords=["UTC"],
    ),
    BenchmarkCase(
        task_id="github_langgraph",
        task=(
            "Inspect the langchain-ai/langgraph repository on GitHub and report its "
            "primary programming language and star count."
        ),
        expected_tools=["github_lookup"],
        expected_keywords=["Python"],
        require_sources=True,
    ),
    BenchmarkCase(
        task_id="research_fastapi_deploy",
        task=(
            "Research the best three platforms to deploy a FastAPI application. "
            "Compare their free plans, limitations, and deployment process."
        ),
        expected_tools=["web_search"],
        expected_keywords=["FastAPI"],
        require_sources=True,
    ),
]
