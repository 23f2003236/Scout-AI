"""Executor node: dynamically selects and runs tools for the active plan step.

Beginner note:
    Instead of running one monolithic loop where the LLM easily loses track
    of what it already did, Scout AI executes one `PlanStep` at a time. Each step
    has a small tool-calling budget (`MAX_TOOL_TURNS = 3`) and records full
    latency/status telemetry for the dashboard's Execution Trace Inspector.
"""

from __future__ import annotations

import copy
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from scout_ai.agent.helpers import (
    extract_generated_file,
    extract_sources_from_output,
    merge_token_usage,
    run_tool_with_recovery,
)
from scout_ai.agent.prompts import EXECUTOR_SYSTEM_PROMPT
from scout_ai.agent.state import AgentState
from scout_ai.core.llm import get_llm, invoke_llm_with_retry
from scout_ai.tools import get_agent_tools

# Tools that create external files or side effects and can trigger HITL approval
SENSITIVE_TOOLS = {"generate_file"}
MAX_TOOL_TURNS_PER_STEP = 3


def _build_step_context(state: AgentState, step: dict[str, Any], step_idx: int) -> list[Any]:
    """Assemble focused prompt context for the current plan step."""
    plan = state.get("plan", [])
    system_msg = SystemMessage(
        content=EXECUTOR_SYSTEM_PROMPT.format(
            step_number=step_idx + 1,
            total_steps=len(plan),
            step_title=step["title"],
            step_description=step["description"],
            task=state["task"],
        )
    )

    # Give the executor awareness of recent findings without overflowing context
    recent_msgs = list(state.get("messages", []))[-8:]
    sources = state.get("sources", [])
    source_summary = ""
    if sources:
        top_urls = "\n".join(f"- [{s['id']}] {s['title']}: {s['url']}" for s in sources[:12])
        source_summary = f"\n\nSources discovered so far:\n{top_urls}"

    step_prompt = HumanMessage(
        content=(
            f"Execute step {step_idx + 1}: {step['title']}\n"
            f"Details: {step['description']}\n"
            f"Suggested tool: {step.get('suggested_tool', 'web_search')}"
            f"{source_summary}"
        )
    )
    return [system_msg, *recent_msgs, step_prompt]


async def executor_node(state: AgentState) -> dict:
    """Run dynamic tool calls for the current plan step with retry & HITL checks."""
    plan = copy.deepcopy(state.get("plan", []))
    step_idx = state.get("current_step_index", 0)
    if step_idx >= len(plan):
        return {}

    step = plan[step_idx]
    step["status"] = "in_progress"

    tools = get_agent_tools(state["run_id"])
    tool_map = {t.name: t for t in tools}
    llm = get_llm(role="fast", temperature=0.1)

    working_messages = _build_step_context(state, step, step_idx)
    new_messages: list[Any] = []
    sources = list(state.get("sources", []))
    traces = list(state.get("tool_traces", []))
    files = list(state.get("generated_files", []))
    token_usage = dict(state.get("token_usage") or {})
    error_count = state.get("error_count", 0)
    require_approval = state.get("require_approval", True)

    step_failed = False

    for _ in range(MAX_TOOL_TURNS_PER_STEP):
        ai_msg: AIMessage = await invoke_llm_with_retry(llm, working_messages, tools=tools)
        token_usage = merge_token_usage(token_usage, ai_msg)
        working_messages.append(ai_msg)
        new_messages.append(ai_msg)

        tool_calls = getattr(ai_msg, "tool_calls", None) or []
        if not tool_calls:
            # The model finished gathering info for this step and returned a summary
            break

        for tc in tool_calls:
            tool_name = tc["name"]
            tool_args = tc.get("args", {})
            tool_call_id = tc.get("id", f"call_{step_idx}_{tool_name}")

            # Pause for human confirmation before executing sensitive external actions
            if require_approval and tool_name in SENSITIVE_TOOLS:
                return {
                    "plan": plan,
                    "messages": new_messages,
                    "sources": sources,
                    "tool_traces": traces,
                    "generated_files": files,
                    "token_usage": token_usage,
                    "error_count": error_count,
                    "pending_approval": {
                        "tool_name": tool_name,
                        "tool_call_id": tool_call_id,
                        "arguments": tool_args,
                        "reason": f"Agent wants to execute '{tool_name}' to write an output artifact.",
                    },
                    "status": "waiting_approval",
                }

            output_text, trace, failed = await run_tool_with_recovery(
                tool_map, tool_name, tool_args, step_idx
            )
            traces.append(trace)
            if failed:
                error_count += 1
                step_failed = True
            else:
                step_failed = False
                sources = extract_sources_from_output(tool_name, output_text, sources)
                if tool_name == "generate_file":
                    files = extract_generated_file(output_text, files)

            tool_msg = ToolMessage(content=output_text, tool_call_id=tool_call_id, name=tool_name)
            working_messages.append(tool_msg)
            new_messages.append(tool_msg)

    # Mark step done (or failed only if the last tool call failed with no recovery)
    step["status"] = "failed" if step_failed and not traces else "done"
    next_idx = step_idx + 1
    if next_idx < len(plan):
        plan[next_idx]["status"] = "in_progress"

    return {
        "plan": plan,
        "current_step_index": next_idx,
        "iteration_count": state.get("iteration_count", 0) + 1,
        "messages": new_messages,
        "sources": sources,
        "tool_traces": traces,
        "generated_files": files,
        "token_usage": token_usage,
        "error_count": error_count,
        "pending_approval": None,
        "status": "running",
    }
