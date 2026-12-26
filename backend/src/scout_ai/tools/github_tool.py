"""GitHub REST API tool for inspecting repositories, issues, and releases.

Beginner note:
    Public GitHub API endpoints work without authentication (up to 60 requests/hr).
    If the user sets `GITHUB_TOKEN` in `.env`, we automatically attach it as a
    Bearer header to unlock 5,000 requests/hr.
"""

from __future__ import annotations

import json
import re

import httpx
from langchain_core.tools import tool

from scout_ai.core.config import get_settings

REPO_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


def _github_headers() -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "ScoutAI-Agent/0.1",
    }
    token = get_settings().github_token
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


@tool
async def github_lookup(repo_or_query: str, include_issues: bool = True) -> str:
    """Inspect a GitHub repository ('owner/repo') or search GitHub repositories by keyword.

    Returns stars, description, language, license, latest release, and recent open issues.
    """
    target = repo_or_query.strip()
    headers = _github_headers()

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            # If input isn't `owner/repo`, treat it as a repository search query
            if not REPO_PATTERN.match(target):
                resp = await client.get(
                    "https://api.github.com/search/repositories",
                    params={"q": target, "sort": "stars", "per_page": 5},
                    headers=headers,
                )
                resp.raise_for_status()
                items = [
                    {
                        "full_name": r["full_name"],
                        "stars": r["stargazers_count"],
                        "language": r["language"],
                        "url": r["html_url"],
                        "description": (r.get("description") or "")[:200],
                    }
                    for r in resp.json().get("items", [])
                ]
                return json.dumps({"ok": True, "mode": "search", "results": items}, ensure_ascii=False)

            repo_resp = await client.get(
                f"https://api.github.com/repos/{target}",
                headers=headers,
            )
            repo_resp.raise_for_status()
            repo = repo_resp.json()

            summary: dict[str, object] = {
                "ok": True,
                "mode": "repo",
                "full_name": repo["full_name"],
                "url": repo["html_url"],
                "description": repo.get("description"),
                "stars": repo["stargazers_count"],
                "forks": repo["forks_count"],
                "open_issues": repo["open_issues_count"],
                "primary_language": repo.get("language"),
                "license": (repo.get("license") or {}).get("spdx_id"),
                "updated_at": repo.get("pushed_at"),
            }

            if include_issues:
                issues_resp = await client.get(
                    f"https://api.github.com/repos/{target}/issues",
                    params={"state": "open", "per_page": 5},
                    headers=headers,
                )
                if issues_resp.status_code == 200:
                    summary["recent_issues"] = [
                        {
                            "number": i["number"],
                            "title": i["title"],
                            "url": i["html_url"],
                            "is_pr": "pull_request" in i,
                        }
                        for i in issues_resp.json()
                    ]

            return json.dumps(summary, ensure_ascii=False)
    except httpx.HTTPStatusError as exc:
        return json.dumps(
            {
                "ok": False,
                "target": target,
                "error": f"GitHub API returned HTTP {exc.response.status_code}.",
            }
        )
    except Exception as exc:
        return json.dumps({"ok": False, "target": target, "error": f"GitHub lookup error: {exc}"})
