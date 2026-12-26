"""Unit tests for Scout AI's core tools (calculator, SSRF guard, file generator, datetime)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scout_ai.core.config import get_settings
from scout_ai.tools.calculator import calculator, safe_evaluate_math
from scout_ai.tools.datetime_tool import get_current_datetime
from scout_ai.tools.file_generator import sanitize_filename, write_report_file
from scout_ai.tools.web_fetch import extract_clean_text, validate_public_url


def test_calculator_safe_arithmetic():
    assert safe_evaluate_math("(15 * 4) + sqrt(144)") == 72.0
    assert "42" in calculator.invoke({"expression": "6 * 7"})


def test_calculator_blocks_code_injection():
    with pytest.raises(ValueError):
        safe_evaluate_math("__import__('os').system('echo hacked')")

    with pytest.raises(ValueError):
        safe_evaluate_math("2 ** 5000")


def test_web_fetch_ssrf_protection():
    ok_local, reason_local = validate_public_url("http://127.0.0.1:8000/secret")
    assert not ok_local
    assert "localhost" in reason_local.lower() or "non-public" in reason_local.lower()

    ok_meta, _ = validate_public_url("http://169.254.169.254/latest/meta-data/")
    assert not ok_meta

    ok_scheme, _ = validate_public_url("file:///etc/passwd")
    assert not ok_scheme


def test_extract_clean_text_strips_scripts():
    html = """
    <html>
      <head><title>FastAPI Hosting</title><script>alert(1)</script></head>
      <body><main><h1>Deploy FastAPI</h1><p>Render offers a free web service tier.</p></main></body>
    </html>
    """
    title, text = extract_clean_text(html, "https://example.com")
    assert title == "FastAPI Hosting"
    assert "Render offers a free web service tier" in text
    assert "alert(1)" not in text


def test_datetime_tool_handles_valid_and_invalid_timezones():
    valid = get_current_datetime.invoke({"timezone": "Asia/Kolkata", "add_days": 5})
    assert "Asia/Kolkata" in valid
    assert "target_iso" in valid

    invalid = get_current_datetime.invoke({"timezone": "Mars/Olympus"})
    assert "Unknown timezone" in invalid


def test_file_generator_md_csv_pdf(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path))
    get_settings.cache_clear()

    md_path = write_report_file("run123", "../evil_path", "md", "# Hello\nWorld")
    assert md_path.parent == tmp_path / "run123"
    assert md_path.name == "evil_path.md"
    assert md_path.read_text(encoding="utf-8") == "# Hello\nWorld"

    csv_payload = json.dumps([{"platform": "Render", "free_tier": "Yes"}])
    csv_path = write_report_file("run123", "platforms", "csv", csv_payload)
    assert "platform,free_tier" in csv_path.read_text(encoding="utf-8")

    pdf_path = write_report_file("run123", "summary", "pdf", "# Report\nLine 1 — with unicode")
    assert pdf_path.exists()
    assert pdf_path.stat().st_size > 200
    assert sanitize_filename("../../secret.txt", "md") == "secret.md"
    get_settings.cache_clear()
