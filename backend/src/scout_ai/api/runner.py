"""Background graph runner, DB synchronization, and SSE event broadcasting.

Beginner note:
    FastAPI requests should stay responsive, so we never block `POST /api/runs`
    waiting for a 30-second multi-step agent run to finish. Instead, we launch
    the LangGraph execution in an `asyncio.Task`, push real-time progress events
    to subscribed SSE listeners, and persist snapshots to the database after
    every graph node completes.
"""

from __future__ import annotations

import asyncio
import time
from collections import defaultdict
from typing import Any

from langgraph.types import Command
from sqlalchemy import select

from scout_ai.agent.graph import build_scout_graph
from scout_ai.core.config import get_settings
from scout_ai.core.logging import get_logger
from scout_ai.db.database import get_db_session, get_langgraph_checkpointer
from scout_ai.db.models import AgentRun

logger = get_logger(__name__)


class RunEventBus:
    """In-process pub/sub fanout so multiple SSE clients can watch one run."""

    def __init__(self) -> None:
        self._subscribers: dict[str, list[asyncio.Queue[dict[str, Any]]]] = defaultdict(list)

    def subscribe(self, run_id: str) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._subscribers[run_id].append(queue)
        return queue

    def unsubscribe(self, run_id: str, queue: asyncio.Queue[dict[str, Any]]) -> None:
        if run_id in self._subscribers and queue in self._subscribers[run_id]:
            self._subscribers[run_id].remove(queue)
            if not self._subscribers[run_id]:
                del self._subscribers[run_id]

    async def publish(self, run_id: str, event_type: str, data: dict[str, Any]) -> None:
        for queue in list(self._subscribers.get(run_id, [])):
            await queue.put({"event": event_type, "data": data})


event_bus = RunEventBus()
_active_tasks: dict[str, asyncio.Task[None]] = {}


async def _sync_run_snapshot(run_id: str, values: dict[str, Any], elapsed_ms: int) -> None:
    """Persist the latest LangGraph state values into `agent_runs`."""
    async with get_db_session() as session:
        result = await session.execute(select(AgentRun).where(AgentRun.id == run_id))
        run = result.scalar_one_or_none()
        if not run:
            return

        if "goal_summary" in values:
            run.goal_summary = values["goal_summary"]
        if "plan" in values:
            run.plan_json = values["plan"]
        if "sources" in values:
            run.sources_json = values["sources"]
        if "tool_traces" in values:
            run.tool_traces_json = values["tool_traces"]
        if "generated_files" in values:
            run.generated_files_json = values["generated_files"]
        if "verification" in values:
            run.verification_json = values["verification"]
        if "pending_approval" in values:
            run.pending_approval_json = values["pending_approval"]
        if "token_usage" in values:
            run.token_usage_json = values["token_usage"]
        if "final_report" in values:
            run.final_report = values["final_report"]
        if "status" in values:
            run.status = values["status"]
        run.latency_ms = elapsed_ms


async def _execute_graph(
    run_id: str,
    graph_input: Any,
    started_at: float,
) -> None:
    """Run or resume a LangGraph workflow and stream node updates to SSE + DB."""
    config = {"configurable": {"thread_id": run_id}}

    try:
        async with get_langgraph_checkpointer() as checkpointer:
            graph = build_scout_graph(checkpointer=checkpointer)

            async for chunk in graph.astream(graph_input, config=config, stream_mode="updates"):
                elapsed_ms = int((time.perf_counter() - started_at) * 1000)

                # LangGraph emits `__interrupt__` when `human_approval` pauses execution
                if "__interrupt__" in chunk:
                    interrupts = chunk["__interrupt__"]
                    payload = interrupts[0].value if interrupts else {}
                    await _sync_run_snapshot(
                        run_id,
                        {"status": "waiting_approval", "pending_approval": payload},
                        elapsed_ms,
                    )
                    await event_bus.publish(
                        run_id,
                        "approval_required",
                        {"run_id": run_id, "pending_approval": payload},
                    )
                    return

                for node_name, node_update in chunk.items():
                    if not isinstance(node_update, dict):
                        continue

                    # Exclude LangChain BaseMessage objects before sending over JSON/SSE
                    serializable = {k: v for k, v in node_update.items() if k != "messages"}
                    await _sync_run_snapshot(run_id, serializable, elapsed_ms)
                    await event_bus.publish(
                        run_id,
                        "node_update",
                        {
                            "run_id": run_id,
                            "node": node_name,
                            "latency_ms": elapsed_ms,
                            **serializable,
                        },
                    )

        final_ms = int((time.perf_counter() - started_at) * 1000)
        await _sync_run_snapshot(run_id, {"status": "completed"}, final_ms)
        await event_bus.publish(run_id, "run_completed", {"run_id": run_id, "latency_ms": final_ms})

    except Exception as exc:
        logger.exception("Agent run %s failed: %s", run_id, exc)
        elapsed_ms = int((time.perf_counter() - started_at) * 1000)
        async with get_db_session() as session:
            result = await session.execute(select(AgentRun).where(AgentRun.id == run_id))
            run = result.scalar_one_or_none()
            if run:
                run.status = "failed"
                run.error_message = str(exc)
                run.latency_ms = elapsed_ms
        await event_bus.publish(run_id, "run_failed", {"run_id": run_id, "error": str(exc)})
    finally:
        _active_tasks.pop(run_id, None)


def start_run_in_background(run_id: str, task: str, require_approval: bool) -> None:
    """Spawn a background asyncio task to start a fresh Scout AI run."""
    settings = get_settings()
    initial_state = {
        "run_id": run_id,
        "task": task,
        "require_approval": require_approval,
        "max_iterations": settings.max_agent_iterations,
        "sources": [],
        "tool_traces": [],
        "generated_files": [],
        "token_usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        "error_count": 0,
        "status": "running",
    }
    started_at = time.perf_counter()
    _active_tasks[run_id] = asyncio.create_task(_execute_graph(run_id, initial_state, started_at))


def resume_run_in_background(run_id: str, decision: dict[str, Any]) -> None:
    """Spawn a background asyncio task to resume a paused HITL checkpoint."""
    started_at = time.perf_counter()
    _active_tasks[run_id] = asyncio.create_task(
        _execute_graph(run_id, Command(resume=decision), started_at)
    )
