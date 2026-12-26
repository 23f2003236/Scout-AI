"""SSRF-protected web page fetcher and clean text extractor.

Beginner note:
    If an agent blindly fetches any URL, a malicious page could trick it into
    fetching `http://127.0.0.1:8000` or cloud metadata `http://169.254.169.254`.
    This is called Server-Side Request Forgery (SSRF). We resolve the target
    hostname first and reject private, loopback, or link-local IP addresses.
"""

from __future__ import annotations

import ipaddress
import json
import socket
from urllib.parse import urlparse

import httpx
import trafilatura
from bs4 import BeautifulSoup
from langchain_core.tools import tool

MAX_EXTRACTED_CHARS = 6500
REQUEST_TIMEOUT_SECONDS = 15.0
USER_AGENT = "ScoutAI-ResearchBot/0.1 (+https://github.com/23f2003236/Scout-AI)"


def validate_public_url(url: str) -> tuple[bool, str]:
    """Ensure the URL uses http(s) and does not point to private/internal networks."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False, "Invalid URL: only public http:// and https:// URLs are allowed."

    hostname = parsed.hostname.lower()
    if hostname in {"localhost", "localhost.localdomain"}:
        return False, "Blocked URL: localhost targets are disallowed for SSRF protection."

    try:
        addr_infos = socket.getaddrinfo(hostname, None)
        for info in addr_infos:
            ip_str = info[4][0]
            ip_obj = ipaddress.ip_address(ip_str)
            if (
                ip_obj.is_private
                or ip_obj.is_loopback
                or ip_obj.is_link_local
                or ip_obj.is_multicast
                or ip_obj.is_reserved
            ):
                return False, f"Blocked URL: {hostname} resolves to non-public IP ({ip_str})."
    except socket.gaierror:
        return False, f"DNS resolution failed for host '{hostname}'."

    return True, ""


def extract_clean_text(html: str, url: str) -> tuple[str, str]:
    """Extract page title and readable body text from raw HTML."""
    soup = BeautifulSoup(html, "html.parser")
    title = (soup.title.string or "").strip() if soup.title and soup.title.string else url

    # `trafilatura` strips navbars, footers, and ads far better than raw `.get_text()`
    extracted = trafilatura.extract(
        html,
        include_links=False,
        include_tables=True,
        no_fallback=False,
    )

    if not extracted:
        for tag in soup(["script", "style", "noscript", "svg", "nav", "footer"]):
            tag.decompose()
        lines = [line.strip() for line in soup.get_text("\n").splitlines() if line.strip()]
        extracted = "\n".join(lines)

    if len(extracted) > MAX_EXTRACTED_CHARS:
        extracted = extracted[:MAX_EXTRACTED_CHARS] + "\n\n[...content truncated for token budget...]"

    return title, extracted


@tool
async def web_fetch(url: str) -> str:
    """Fetch a public webpage and extract its clean readable text for research verification."""
    allowed, reason = validate_public_url(url)
    if not allowed:
        return json.dumps({"ok": False, "url": url, "error": reason})

    headers = {"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml,text/plain"}
    try:
        async with httpx.AsyncClient(
            timeout=REQUEST_TIMEOUT_SECONDS,
            follow_redirects=True,
            max_redirects=5,
        ) as client:
            response = await client.get(url, headers=headers)
            response.raise_for_status()

            content_type = response.headers.get("content-type", "").lower()
            if "html" not in content_type and "text" not in content_type and "json" not in content_type:
                return json.dumps(
                    {
                        "ok": False,
                        "url": str(response.url),
                        "error": (
                            f"Unsupported content type '{content_type}'. "
                            "Only text/HTML pages are supported."
                        ),
                    }
                )

            if "json" in content_type or "text/plain" in content_type:
                text = response.text[:MAX_EXTRACTED_CHARS]
                return json.dumps(
                    {"ok": True, "url": str(response.url), "title": str(response.url), "content": text},
                    ensure_ascii=False,
                )

            title, clean_text = extract_clean_text(response.text, str(response.url))
            return json.dumps(
                {
                    "ok": True,
                    "url": str(response.url),
                    "title": title,
                    "content": clean_text,
                },
                ensure_ascii=False,
            )
    except httpx.HTTPStatusError as exc:
        return json.dumps(
            {
                "ok": False,
                "url": url,
                "error": f"HTTP {exc.response.status_code} when fetching {url}. Try another source.",
            }
        )
    except Exception as exc:
        return json.dumps({"ok": False, "url": url, "error": f"Failed to fetch {url}: {exc}"})
