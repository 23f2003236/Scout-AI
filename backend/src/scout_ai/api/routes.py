"""REST and Server-Sent Events (SSE) endpoints for Scout AI."""

from __future__ import annotations

import asyncio
import json
import re
import uuid
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import desc, select
from sse_starlette.sse import EventSourceResponse

from scout_ai.api.runner import event_bus, resume_run_in_background, start_run_in_background
from scout_ai.api.schemas import ApprovalActionRequest, CreateRunRequest
from scout_ai.core.config import get_settings
from scout_ai.db.database import get_db_session
from scout_ai.db.models import AgentRun, EvalRecord

router = APIRouter(prefix="/api", tags=["scout-ai"])


@router.get("/health")
async def health_check() -> dict[str, Any]:
    """Liveness check exposing configured provider and database mode."""
    settings = get_settings()
    return {
        "status": "ok",
        "service": "scout-ai",
        "reasoning_model": settings.reasoning_model,
        "fast_model": settings.fast_model,
        "database": "postgresql" if settings.is_postgres else "sqlite",
        "api_key_configured": bool(settings.nvidia_api_key),
    }


@router.post("/runs")
async def create_run(payload: CreateRunRequest) -> dict[str, Any]:
    """Create a persistent run record and start autonomous execution in the background."""
    run_id = uuid.uuid4().hex[:12]
    async with get_db_session() as session:
        run = AgentRun(
            id=run_id,
            task=payload.task.strip(),
            status="running",
            require_approval=payload.require_approval,
            token_usage_json={"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        )
        session.add(run)

    start_run_in_background(run_id, payload.task.strip(), payload.require_approval)
    return {"run_id": run_id, "status": "running"}


@router.get("/runs")
async def list_runs(limit: int = 25) -> dict[str, Any]:
    """List recent Scout AI runs ordered from newest to oldest."""
    clamped = max(1, min(limit, 100))
    async with get_db_session() as session:
        result = await session.execute(
            select(AgentRun).order_by(desc(AgentRun.created_at)).limit(clamped)
        )
        runs = result.scalars().all()
        return {"runs": [r.to_dict() for r in runs]}


@router.get("/runs/{run_id}")
async def get_run(run_id: str) -> dict[str, Any]:
    """Fetch complete details, traces, sources, and report for one run."""
    async with get_db_session() as session:
        result = await session.execute(select(AgentRun).where(AgentRun.id == run_id))
        run = result.scalar_one_or_none()
        if not run:
            raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found.")
        return run.to_dict()


@router.post("/runs/{run_id}/approve")
async def approve_run_action(run_id: str, payload: ApprovalActionRequest) -> dict[str, Any]:
    """Resume a paused Human-in-the-Loop run with approval or rejection."""
    async with get_db_session() as session:
        result = await session.execute(select(AgentRun).where(AgentRun.id == run_id))
        run = result.scalar_one_or_none()
        if not run:
            raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found.")
        if run.status != "waiting_approval":
            raise HTTPException(
                status_code=409,
                detail=f"Run '{run_id}' is currently '{run.status}', not waiting for approval.",
            )
        run.status = "running"
        run.pending_approval_json = None

    resume_run_in_background(
        run_id,
        {
            "approved": payload.approved,
            "comment": payload.comment,
            "edited_args": payload.edited_args,
        },
    )
    return {"run_id": run_id, "status": "running"}


@router.get("/runs/{run_id}/stream")
async def stream_run_events(run_id: str) -> EventSourceResponse:
    """Stream real-time execution updates for a run via Server-Sent Events (SSE)."""
    async with get_db_session() as session:
        result = await session.execute(select(AgentRun).where(AgentRun.id == run_id))
        run = result.scalar_one_or_none()
        if not run:
            raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found.")
        initial_snapshot = run.to_dict()

    queue = event_bus.subscribe(run_id)

    async def event_generator():
        try:
            # Always push the current DB snapshot first so reconnects never miss state
            yield {
                "event": "snapshot",
                "data": json.dumps(initial_snapshot, ensure_ascii=False),
            }

            if initial_snapshot["status"] in {"completed", "failed"}:
                return

            while True:
                try:
                    msg = await asyncio.wait_for(queue.get(), timeout=20.0)
                    yield {
                        "event": msg["event"],
                        "data": json.dumps(msg["data"], ensure_ascii=False),
                    }
                    if msg["event"] in {"run_completed", "run_failed"}:
                        break
                except TimeoutError:
                    # Keepalive heartbeat prevents proxies from closing idle SSE streams
                    yield {"event": "ping", "data": "{}"}
        finally:
            event_bus.unsubscribe(run_id, queue)

    return EventSourceResponse(event_generator())


@router.get("/runs/{run_id}/files/{filename}")
async def download_generated_file(run_id: str, filename: str) -> FileResponse:
    """Safely serve a generated `.md`, `.csv`, or `.pdf` artifact for a run."""
    safe_run = re.sub(r"[^A-Za-z0-9_-]", "", run_id)
    run_dir = (get_settings().output_dir / safe_run).resolve()
    target = (run_dir / filename).resolve()

    if not target.is_relative_to(run_dir) or not target.is_file():
        raise HTTPException(status_code=404, detail="Requested file not found.")

    return FileResponse(path=str(target), filename=target.name)


@router.get("/evals")
async def get_eval_summary() -> dict[str, Any]:
    """Return aggregate evaluation metrics and individual benchmark results."""
    async with get_db_session() as session:
        result = await session.execute(
            select(EvalRecord).order_by(desc(EvalRecord.created_at)).limit(50)
        )
        records = result.scalars().all()

    total = len(records)
    passed_count = sum(1 for r in records if r.passed)
    avg_tool_acc = round(sum(r.tool_accuracy for r in records) / total, 3) if total else 0.0
    avg_latency = int(sum(r.latency_ms for r in records) / total) if total else 0
    citation_rate = (
        round(sum(1 for r in records if r.citation_valid) / total, 3) if total else 0.0
    )

    return {
        "summary": {
            "total_evals": total,
            "pass_rate": round(passed_count / total, 3) if total else 0.0,
            "avg_tool_accuracy": avg_tool_acc,
            "citation_validity_rate": citation_rate,
            "avg_latency_ms": avg_latency,
        },
        "records": [
            {
                "id": r.id,
                "suite_name": r.suite_name,
                "task_id": r.task_id,
                "task": r.task,
                "passed": r.passed,
                "tool_accuracy": r.tool_accuracy,
                "citation_valid": r.citation_valid,
                "latency_ms": r.latency_ms,
                "total_tokens": r.total_tokens,
                "details": r.details_json,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in records
        ],
    }
