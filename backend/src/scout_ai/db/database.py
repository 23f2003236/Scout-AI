"""Async SQLAlchemy engine setup and LangGraph checkpointer factory.

Beginner note:
    We support PostgreSQL as the primary production database and SQLite as a
    zero-setup local fallback. Both use the exact same SQLAlchemy models and
    LangGraph checkpointer interface.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from scout_ai.core.config import get_settings
from scout_ai.db.models import Base

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def to_async_sqlalchemy_url(raw_url: str) -> str:
    """Convert standard Postgres/SQLite URLs into async driver URLs for SQLAlchemy."""
    if raw_url.startswith("postgresql://"):
        return raw_url.replace("postgresql://", "postgresql+psycopg://", 1)
    if raw_url.startswith("postgres://"):
        return raw_url.replace("postgres://", "postgresql+psycopg://", 1)
    if raw_url.startswith("sqlite:///"):
        return raw_url.replace("sqlite:///", "sqlite+aiosqlite:///", 1)
    return raw_url


def get_engine() -> AsyncEngine:
    """Return a lazily initialized async SQLAlchemy engine."""
    global _engine, _session_factory
    if _engine is None:
        url = to_async_sqlalchemy_url(get_settings().database_url)
        _engine = create_async_engine(url, echo=False, future=True)
        _session_factory = async_sessionmaker(_engine, expire_on_commit=False)
    return _engine


def reset_engine_cache() -> None:
    """Clear cached engine/session factory (useful in tests with temp databases)."""
    global _engine, _session_factory
    _engine = None
    _session_factory = None


async def init_db() -> None:
    """Create database tables if they do not already exist."""
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


@asynccontextmanager
async def get_db_session() -> AsyncIterator[AsyncSession]:
    """Yield an async database session with automatic rollback on error."""
    if _session_factory is None:
        get_engine()
    assert _session_factory is not None
    async with _session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


@asynccontextmanager
async def get_langgraph_checkpointer():
    """Provide an async LangGraph checkpointer backed by PostgreSQL or SQLite."""
    settings = get_settings()
    raw_url = settings.database_url

    if settings.is_postgres:
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

        pg_url = raw_url.replace("postgresql+psycopg://", "postgresql://", 1)
        async with AsyncPostgresSaver.from_conn_string(pg_url) as saver:
            await saver.setup()
            yield saver
    else:
        sqlite_path = raw_url.replace("sqlite+aiosqlite:///", "", 1).replace("sqlite:///", "", 1)
        checkpoint_path = f"{sqlite_path}.checkpoints" if sqlite_path != ":memory:" else ":memory:"
        async with AsyncSqliteSaver.from_conn_string(checkpoint_path) as saver:
            yield saver
