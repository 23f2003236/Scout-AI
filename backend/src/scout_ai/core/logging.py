"""Structured logging helper for Scout AI.

Beginner note:
    Using Python's standard `logging` module (instead of `print()`) lets us control
    log verbosity via `LOG_LEVEL` and gives every message a timestamp and module name,
    which makes debugging multi-step agent runs much easier.
"""

import logging
import sys

from scout_ai.core.config import get_settings


def setup_logging() -> None:
    """Configure root logging formatting once at application startup."""
    settings = get_settings()
    level = getattr(logging, settings.log_level.upper(), logging.INFO)

    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        stream=sys.stdout,
        force=True,
    )

    # Quiet down noisy third-party HTTP debug logs unless explicitly debugging
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    """Return a module-scoped logger."""
    return logging.getLogger(name)
