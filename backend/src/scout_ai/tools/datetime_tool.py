"""Timezone-aware Date & Time tool for deadlines, schedules, and recency checks.

Beginner note:
    LLMs don't have an internal clock — without a Date & Time tool, an agent
    doesn't know today's date or whether a pricing page from 2024 is outdated.
    We use Python's standard `zoneinfo` module (built-in since Python 3.9).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from langchain_core.tools import tool


@tool
def get_current_datetime(timezone: str = "UTC", add_days: int = 0) -> str:
    """Get the current date and time in an IANA timezone (e.g. 'UTC', 'Asia/Kolkata', 'America/New_York').

    Optionally add or subtract `add_days` to calculate deadlines or past windows.
    """
    try:
        tz = ZoneInfo(timezone)
    except Exception:
        return (
            f"Unknown timezone '{timezone}'. "
            "Use a standard IANA timezone such as 'UTC', 'Asia/Kolkata', or 'America/New_York'."
        )

    now = datetime.now(UTC).astimezone(tz)
    target = now + timedelta(days=add_days)

    payload = {
        "timezone": timezone,
        "current_iso": now.isoformat(timespec="seconds"),
        "current_human": now.strftime("%A, %B %d, %Y %I:%M %p %Z"),
    }
    if add_days != 0:
        payload["offset_days"] = str(add_days)
        payload["target_iso"] = target.isoformat(timespec="seconds")
        payload["target_human"] = target.strftime("%A, %B %d, %Y %I:%M %p %Z")

    return "\n".join(f"{k}: {v}" for k, v in payload.items())
