"""Pydantic request and response schemas for Scout AI's REST API."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class CreateRunRequest(BaseModel):
    """Payload to start a new autonomous research or workflow run."""

    task: str = Field(min_length=3, max_length=4000)
    require_approval: bool = True


class ApprovalActionRequest(BaseModel):
    """User's decision for a paused Human-in-the-Loop checkpoint."""

    approved: bool
    comment: str = ""
    edited_args: dict[str, Any] | None = None


class RunSummaryResponse(BaseModel):
    """Lightweight run summary returned by list endpoints."""

    id: str
    task: str
    goal_summary: str
    status: str
    latency_ms: int
    created_at: str | None
