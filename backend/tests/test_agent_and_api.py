"""Integration tests for LangGraph routing, persistence, HITL pause/resume, and FastAPI."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from scout_ai.agent.graph import build_scout_graph
from scout_ai.core.config import get_settings
from scout_ai.db.database import reset_engine_cache
from scout_ai.main import create_app


@pytest.fixture
def isolated_env(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "test_scout.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "outputs"))
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-test-key")
    get_settings.cache_clear()
    reset_engine_cache()
    yield tmp_path
    get_settings.cache_clear()
    reset_engine_cache()


def test_api_health_and_runs_lifecycle(isolated_env):
    app = create_app()
    with TestClient(app) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        body = health.json()
        assert body["status"] == "ok"
        assert body["database"] == "sqlite"

        empty_runs = client.get("/api/runs")
        assert empty_runs.status_code == 200
        assert empty_runs.json()["runs"] == []

        missing = client.get("/api/runs/nonexistent")
        assert missing.status_code == 404


def test_langgraph_mocked_end_to_end_and_hitl(isolated_env, monkeypatch):
    """Verify full Planner -> Executor -> HITL interrupt -> Resume -> Verifier -> Synthesizer flow."""
    from langgraph.checkpoint.memory import MemorySaver
    from langgraph.types import Command

    call_counter = {"executor_llm": 0}

    async def fake_invoke(llm, messages, tools=None):
        sys_text = str(messages[0].content)
        if "Strategic Planner" in sys_text:
            return AIMessage(
                content=(
                    '{"goal_summary": "Compare math and save report", "steps": ['
                    '{"id": 1, "title": "Compute value", "description": "Calculate 12 * 12", '
                    '"suggested_tool": "calculator", "status": "pending"},'
                    '{"id": 2, "title": "Save report", "description": "Save markdown file", '
                    '"suggested_tool": "generate_file", "status": "pending"}'
                    "]}"
                )
            )
        if "Autonomous Tool Executor" in sys_text:
            call_counter["executor_llm"] += 1
            if call_counter["executor_llm"] == 1:
                return AIMessage(
                    content="",
                    tool_calls=[
                        {"id": "tc_calc", "name": "calculator", "args": {"expression": "12 * 12"}}
                    ],
                )
            if call_counter["executor_llm"] == 2:
                return AIMessage(content="Calculation complete: 144.")
            if call_counter["executor_llm"] == 3:
                return AIMessage(
                    content="",
                    tool_calls=[
                        {
                            "id": "tc_file",
                            "name": "generate_file",
                            "args": {"filename": "math_report", "file_format": "md", "content": "# 144"},
                        }
                    ],
                )
            return AIMessage(content="Report saved.")
        if "Fact-Checking Verifier" in sys_text:
            return AIMessage(
                content=(
                    '{"passed": true, "confidence_score": 0.95, '
                    '"gaps": [], "recommendation": "Looks solid."}'
                )
            )
        return AIMessage(content="# Final Report\n\n12 * 12 = 144.")

    monkeypatch.setattr("scout_ai.agent.planner.invoke_llm_with_retry", fake_invoke)
    monkeypatch.setattr("scout_ai.agent.executor.invoke_llm_with_retry", fake_invoke)
    monkeypatch.setattr("scout_ai.agent.verifier.invoke_llm_with_retry", fake_invoke)
    monkeypatch.setattr("scout_ai.agent.verifier.stream_llm_to_message", fake_invoke)

    async def run_flow():
        saver = MemorySaver()
        graph = build_scout_graph(checkpointer=saver)
        config = {"configurable": {"thread_id": "test-hitl-run"}}

        initial = {
            "run_id": "test-hitl-run",
            "task": "Multiply 12 by 12 and save a report",
            "require_approval": True,
            "max_iterations": 8,
            "sources": [],
            "tool_traces": [],
            "generated_files": [],
            "token_usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            "error_count": 0,
            "status": "running",
        }

        paused = await graph.ainvoke(initial, config=config)
        assert "__interrupt__" in paused
        assert paused["pending_approval"]["tool_name"] == "generate_file"

        completed = await graph.ainvoke(Command(resume={"approved": True}), config=config)
        assert completed["status"] == "completed"
        assert "144" in completed["final_report"]
        assert any(f["filename"] == "math_report.md" for f in completed["generated_files"])
        assert len(completed["tool_traces"]) == 2

    asyncio.run(run_flow())
