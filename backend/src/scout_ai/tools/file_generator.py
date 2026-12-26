"""Report & artifact file generator supporting Markdown, CSV, and PDF.

Beginner note:
    Allowing an LLM to choose file paths freely is dangerous (`../../.env`).
    We sanitize every filename to safe alphanumeric characters and isolate all
    generated files inside `outputs/<run_id>/`.
"""

from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path
from typing import Literal

from fpdf import FPDF
from langchain_core.tools import BaseTool, tool

from scout_ai.core.config import get_settings

ALLOWED_FORMATS = {"md", "csv", "pdf"}


def sanitize_filename(name: str, ext: str) -> str:
    """Strip unsafe path characters and ensure the requested file extension."""
    stem = Path(name).stem
    safe_stem = re.sub(r"[^A-Za-z0-9_-]+", "_", stem).strip("_") or "scout_report"
    return f"{safe_stem[:64]}.{ext}"


def _ascii_safe_text(text: str) -> str:
    """Normalize punctuation/emojis so built-in PDF Helvetica font never throws encoding errors."""
    replacements = {
        "—": "--",
        "–": "-",
        "’": "'",
        "‘": "'",
        "“": '"',
        "”": '"',
        "•": "-",
        "→": "->",
    }
    for src, dst in replacements.items():
        text = text.replace(src, dst)
    return text.encode("latin-1", errors="replace").decode("latin-1")


def write_report_file(
    run_id: str,
    filename: str,
    file_format: Literal["md", "csv", "pdf"],
    content: str,
) -> Path:
    """Write a validated report file into `outputs/<run_id>/` and return its Path."""
    fmt = file_format.lower().strip()
    if fmt not in ALLOWED_FORMATS:
        raise ValueError(f"Unsupported format '{file_format}'. Choose md, csv, or pdf.")

    settings = get_settings()
    run_dir = settings.output_dir / re.sub(r"[^A-Za-z0-9_-]", "", run_id)
    run_dir.mkdir(parents=True, exist_ok=True)

    safe_name = sanitize_filename(filename, fmt)
    target_path = run_dir / safe_name

    if fmt == "md":
        target_path.write_text(content, encoding="utf-8")
    elif fmt == "csv":
        # Accept either raw CSV text or JSON list-of-dicts for convenience
        stripped = content.strip()
        if stripped.startswith("["):
            rows = json.loads(stripped)
            if rows and isinstance(rows, list) and isinstance(rows[0], dict):
                buf = io.StringIO()
                fieldnames = list(rows[0].keys())
                writer = csv.DictWriter(buf, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(rows)
                target_path.write_text(buf.getvalue(), encoding="utf-8")
            else:
                target_path.write_text(content, encoding="utf-8")
        else:
            target_path.write_text(content, encoding="utf-8")
    elif fmt == "pdf":
        pdf = FPDF()
        pdf.set_auto_page_break(auto=True, margin=15)
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 15)
        pdf.cell(0, 10, "Scout AI Research Report", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)
        pdf.set_font("Helvetica", size=10)
        for line in _ascii_safe_text(content).splitlines():
            pdf.set_x(pdf.l_margin)
            if line.startswith("# "):
                pdf.set_font("Helvetica", "B", 13)
                pdf.multi_cell(
                    pdf.epw, 7, line[2:].strip(), new_x="LMARGIN", new_y="NEXT", wrapmode="CHAR"
                )
                pdf.set_font("Helvetica", size=10)
            elif line.startswith("## "):
                pdf.set_font("Helvetica", "B", 11)
                pdf.multi_cell(
                    pdf.epw, 6, line[3:].strip(), new_x="LMARGIN", new_y="NEXT", wrapmode="CHAR"
                )
                pdf.set_font("Helvetica", size=10)
            else:
                pdf.multi_cell(
                    pdf.epw,
                    5.5,
                    line if line.strip() else " ",
                    new_x="LMARGIN",
                    new_y="NEXT",
                    wrapmode="CHAR",
                )
        pdf.output(str(target_path))

    return target_path


def make_file_generator_tool(run_id: str) -> BaseTool:
    """Create a `generate_file` tool bound to a specific agent `run_id`."""

    @tool
    def generate_file(
        filename: str,
        file_format: Literal["md", "csv", "pdf"],
        content: str,
    ) -> str:
        """Save a final research report or comparison table to disk (.md, .csv, or .pdf).

        Args:
            filename: Base file name (e.g. 'fastapi_hosting_comparison').
            file_format: One of 'md', 'csv', or 'pdf'.
            content: Full Markdown/CSV text (or JSON array of objects for CSV).
        """
        try:
            path = write_report_file(run_id, filename, file_format, content)
            return json.dumps(
                {
                    "ok": True,
                    "filename": path.name,
                    "format": file_format,
                    "download_url": f"/api/runs/{run_id}/files/{path.name}",
                    "bytes": path.stat().st_size,
                }
            )
        except Exception as exc:
            return json.dumps({"ok": False, "error": f"Failed to generate file: {exc}"})

    return generate_file
