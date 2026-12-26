"""SQLAlchemy ORM models for persistent run history, traces, and evaluation logs.

Beginner note:
    While LangGraph's checkpointer stores internal graph state snapshots for
    resuming paused runs, storing structured run summaries in `agent_runs` makes
    listing history, replaying traces, and querying eval metrics instant.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utc_now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    """Declarative base for all Scout AI database tables."""


class AgentRun(Base):
    """Persistent record of one autonomous research/workflow execution."""

    __tablename__ = "agent_runs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    task: Mapped[str] = mapped_column(Text, nullable=False)
    goal_summary: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(32), default="running", index=True)
    require_approval: Mapped[bool] = mapped_column(Boolean, default=True)

    plan_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    sources_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    tool_traces_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    generated_files_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    verification_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    pending_approval_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    token_usage_json: Mapped[dict[str, int]] = mapped_column(JSON, default=dict)

    final_report: Mapped[str] = mapped_column(Text, default="")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )

    def to_dict(self) -> dict[str, Any]:
        """Serialize run record to a JSON-friendly API response dictionary."""
        return {
            "id": self.id,
            "task": self.task,
            "goal_summary": self.goal_summary,
            "status": self.status,
            "require_approval": self.require_approval,
            "plan": self.plan_json or [],
            "sources": self.sources_json or [],
            "tool_traces": self.tool_traces_json or [],
            "generated_files": self.generated_files_json or [],
            "verification": self.verification_json,
            "pending_approval": self.pending_approval_json,
            "token_usage": self.token_usage_json
            or {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            "final_report": self.final_report or "",
            "error_message": self.error_message,
            "latency_ms": self.latency_ms,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class EvalRecord(Base):
    """Stores automated evaluation benchmark runs for the dashboard."""

    __tablename__ = "eval_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    suite_name: Mapped[str] = mapped_column(String(64), default="default")
    task_id: Mapped[str] = mapped_column(String(64), index=True)
    task: Mapped[str] = mapped_column(Text)
    passed: Mapped[bool] = mapped_column(Boolean, default=False)
    tool_accuracy: Mapped[float] = mapped_column(Float, default=0.0)
    citation_valid: Mapped[bool] = mapped_column(Boolean, default=True)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0)
    details_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
