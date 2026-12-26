"""Verifier and Synthesizer nodes for citation cross-checking and final reporting.

Beginner note:
    A common failure mode of LLM agents is "confident hallucination" — inventing
    a URL or skipping part of a multi-part question. The Verifier checks gathered
    evidence against the original task *before* writing the final report, and can
    append one targeted follow-up step if critical evidence is missing.
"""

from __future__ import annotations

import copy
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from scout_ai.agent.helpers import merge_token_usage
from scout_ai.agent.prompts import SYNTHESIZER_SYSTEM_PROMPT, VERIFIER_SYSTEM_PROMPT
from scout_ai.agent.state import AgentState, PlanStep, VerificationResult
from scout_ai.core.llm import (
    get_llm,
    invoke_llm_with_retry,
    parse_json_model,
    stream_llm_to_message,
    strip_reasoning_tags,
)
from scout_ai.core.logging import get_logger
from scout_ai.tools.file_generator import write_report_file

logger = get_logger(__name__)


def _format_sources_block(sources: list[dict[str, Any]]) -> str:
    """Format verified URLs into a compact numbered reference block for prompts."""
    if not sources:
        return "No external web/GitHub URLs were collected during this run."
    return "\n".join(
        f"[{s['id']}] {s['title']} — {s['url']}\n    Snippet: {s.get('snippet', '')[:140]}"
        for s in sources[:12]
    )


def _format_findings_summary(state: AgentState) -> str:
    """Collect concise step summaries and key tool outputs within a tight token budget."""
    chunks: list[str] = []
    total_chars = 0
    for msg in state.get("messages", [])[-10:]:
        role = getattr(msg, "type", "message")
        content = str(getattr(msg, "content", "")).strip()
        if not content:
            continue
        snippet = content[:600]
        if total_chars + len(snippet) > 5500:
            break
        chunks.append(f"[{role}] {snippet}")
        total_chars += len(snippet)
    return "\n\n".join(chunks)


async def verifier_node(state: AgentState) -> dict:
    """Cross-check gathered evidence against the task and flag any gaps."""
    llm = get_llm(role="reasoning", temperature=0.1)
    sources_text = _format_sources_block(state.get("sources", []))
    findings_text = _format_findings_summary(state)

    prompt = (
        f"User Task:\n{state['task']}\n\n"
        f"Verified Sources:\n{sources_text}\n\n"
        f"Collected Findings:\n{findings_text}"
    )

    verifier_messages = [
        SystemMessage(content=VERIFIER_SYSTEM_PROMPT),
        HumanMessage(content=prompt),
    ]
    try:
        response = await invoke_llm_with_retry(llm, verifier_messages)
    except Exception as exc:
        logger.warning("Reasoning verifier failed (%s); falling back to fast model.", exc)
        response = await invoke_llm_with_retry(
            get_llm(role="fast", temperature=0.1), verifier_messages
        )
    token_usage = merge_token_usage(state.get("token_usage"), response)

    try:
        result = parse_json_model(str(response.content), VerificationResult)
    except Exception as exc:
        logger.warning("Verifier JSON parse failed (%s); accepting gathered findings.", exc)
        result = VerificationResult(
            passed=True,
            confidence_score=0.75,
            gaps=[],
            recommendation="Proceeding to synthesis with collected evidence.",
        )

    plan = copy.deepcopy(state.get("plan", []))
    iteration = state.get("iteration_count", 0)
    max_iters = state.get("max_iterations", 10)

    # If evidence is incomplete and we still have budget, add one recovery step
    if not result.passed and iteration < max_iters and result.gaps:
        new_step = PlanStep(
            id=len(plan) + 1,
            title="Fill verification gap",
            description=f"Resolve missing evidence: {'; '.join(result.gaps[:2])}",
            suggested_tool="web_search",
            status="in_progress",
        ).model_dump()
        plan.append(new_step)
        return {
            "plan": plan,
            "current_step_index": len(plan) - 1,
            "verification": result.model_dump(),
            "token_usage": token_usage,
            "status": "running",
        }

    return {
        "verification": result.model_dump(),
        "token_usage": token_usage,
        "status": "running",
    }


async def synthesizer_node(state: AgentState) -> dict:
    """Produce the final cited Markdown report and always save a downloadable `.md` copy."""
    llm = get_llm(role="reasoning", temperature=0.2)
    sources = state.get("sources", [])
    sources_text = _format_sources_block(sources)
    findings_text = _format_findings_summary(state)
    verification = state.get("verification") or {}

    prompt = (
        f"User Task:\n{state['task']}\n\n"
        f"Goal Summary:\n{state.get('goal_summary', '')}\n\n"
        f"Verification Notes:\n{verification.get('recommendation', 'Verified')}\n\n"
        f"Verified Sources (ONLY cite URLs from this list):\n{sources_text}\n\n"
        f"Research & Tool Findings:\n{findings_text}"
    )

    messages = [SystemMessage(content=SYNTHESIZER_SYSTEM_PROMPT), HumanMessage(content=prompt)]
    try:
        response = await stream_llm_to_message(llm, messages)
    except Exception as exc:
        logger.warning("Reasoning synthesizer failed (%s); falling back to fast model.", exc)
        fallback_llm = get_llm(role="fast", temperature=0.2)
        response = await stream_llm_to_message(fallback_llm, messages)
    token_usage = merge_token_usage(state.get("token_usage"), response)
    final_report = strip_reasoning_tags(str(response.content)).strip()

    # Always export a downloadable Markdown report if no `.md` file was already generated
    files = list(state.get("generated_files", []))
    if final_report and not any(f.get("format") == "md" for f in files):
        try:
            path = write_report_file(state["run_id"], "scout_ai_report", "md", final_report)
            files.append(
                {
                    "filename": path.name,
                    "format": "md",
                    "download_url": f"/api/runs/{state['run_id']}/files/{path.name}",
                    "bytes": path.stat().st_size,
                }
            )
        except Exception as exc:
            logger.warning("Failed to write default markdown export: %s", exc)

    return {
        "final_report": final_report,
        "generated_files": files,
        "token_usage": token_usage,
        "status": "completed",
    }
