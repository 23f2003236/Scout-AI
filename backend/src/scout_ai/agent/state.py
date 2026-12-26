"""LangGraph state definitions and Pydantic schemas for structured agent outputs.

Beginner note:
    In LangGraph, every node (Planner, Executor, Verifier, Synthesizer) reads from
    and writes updates to a shared `AgentState` dictionary. Using `TypedDict` with
    Pydantic helper models keeps the state serializable so LangGraph can checkpoint
    it to PostgreSQL/SQLite and resume cleanly after human-in-the-loop pauses.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal, TypedDict

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field


class PlanStep(BaseModel):
    """One actionable step in the agent's research/execution plan."""

    id: int
    title: str
    description: str
    suggested_tool: str = "web_search"
    status: Literal["pending", "in_progress", "done", "failed"] = "pending"


class ExecutionPlan(BaseModel):
    """Structured output returned by the Planner node."""

    goal_summary: str
    steps: list[PlanStep] = Field(min_length=1, max_length=7)


class VerificationResult(BaseModel):
    """Structured output returned by the Verifier node."""

    passed: bool
    confidence_score: float = Field(ge=0.0, le=1.0)
    gaps: list[str] = Field(default_factory=list)
    recommendation: str


class SourceCitation(BaseModel):
    """Verified external URL discovered during tool execution."""

    id: int
    title: str
    url: str
    snippet: str = ""
    source_tool: str = "web_search"


class ToolTraceEntry(BaseModel):
    """Execution telemetry recorded for every tool invocation."""

    step_index: int
    tool_name: str
    arguments: dict[str, Any]
    status: Literal["success", "retried", "failed", "rejected"]
    latency_ms: int
    output_preview: str
    error: str | None = None


class ApprovalRequest(BaseModel):
    """Payload surfaced to the user when Human-in-the-Loop pauses execution."""

    tool_name: str
    tool_call_id: str
    arguments: dict[str, Any]
    reason: str


class AgentState(TypedDict, total=False):
    """Shared graph state persisted across every LangGraph step."""

    run_id: str
    task: str
    require_approval: bool
    messages: Annotated[list[BaseMessage], add_messages]

    # Planning & progress tracking
    goal_summary: str
    plan: list[dict[str, Any]]
    current_step_index: int
    iteration_count: int
    max_iterations: int

    # Gathered evidence & telemetry
    sources: list[dict[str, Any]]
    tool_traces: list[dict[str, Any]]
    generated_files: list[dict[str, Any]]
    token_usage: dict[str, int]
    error_count: int

    # Verification & Human-in-the-Loop state
    verification: dict[str, Any] | None
    pending_approval: dict[str, Any] | None
    approval_decision: dict[str, Any] | None

    # Final output
    final_report: str
    status: Literal["running", "waiting_approval", "completed", "failed"]
