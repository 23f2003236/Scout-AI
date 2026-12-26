"""FastAPI application entrypoint with startup DB initialization and CORS."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from scout_ai.api.routes import router
from scout_ai.core.config import get_settings
from scout_ai.core.logging import get_logger, setup_logging
from scout_ai.db.database import init_db

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize logging and ensure database tables exist before serving requests."""
    setup_logging()
    await init_db()
    settings = get_settings()
    logger.info(
        "Scout AI started | reasoning=%s | fast=%s | db=%s",
        settings.reasoning_model,
        settings.fast_model,
        "postgresql" if settings.is_postgres else "sqlite",
    )
    yield


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title="Scout AI",
        description="Autonomous Research & Workflow Agent powered by LangGraph and NVIDIA NIM.",
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(router)
    return app


app = create_app()
