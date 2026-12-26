"""Human-in-the-Loop (HITL) approval node using LangGraph `interrupt()`.

Beginner note:
    When an agent wants to perform a sensitive or external action (like writing
    files or modifying external systems), we should NOT blindly execute it.
    Calling LangGraph's `interrupt(payload)` freezes the graph state cleanly into
    the database checkpointer and waits until the user approves or rejects via API.
"""

from __future__ import annotations

import copy
from typing import Any

from langchain_core.messages import ToolMessage
from langgraph.types import interrupt

from scout_ai.agent.helpers import extract_generated_file, run_tool_with_recovery
from scout_ai.agent.state import AgentState
from scout_ai.tools import get_agent_tools


async def human_approval_node(state: AgentState) -> dict:
    """Pause execution for user confirmation, then execute or reject the pending tool."""
    pending = state.get("pending_approval")
    if not pending:
        return {"pending_approval": None, "status": "running"}

    # Freeze execution here until resumed with `Command(resume={...})`
    decision: dict[str, Any] = interrupt(pending)

    approved = bool(decision.get("approved", False))
    tool_name = pending["tool_name"]
    tool_call_id = pending["tool_call_id"]
    args = decision.get("edited_args") or pending["arguments"]

    plan = copy.deepcopy(state.get("plan", []))
    step_idx = state.get("current_step_index", 0)
    traces = list(state.get("tool_traces", []))
    files = list(state.get("generated_files", []))

    if approved:
        tools = get_agent_tools(state["run_id"])
        tool_map = {t.name: t for t in tools}
        output_text, trace, _failed = await run_tool_with_recovery(
            tool_map, tool_name, args, step_idx
        )
        traces.append(trace)
        if tool_name == "generate_file":
            files = extract_generated_file(output_text, files)
    else:
        reason = decision.get("comment") or "Action rejected by user."
        output_text = f"Tool '{tool_name}' was rejected by the user: {reason}"
        traces.append(
            {
                "step_index": step_idx,
                "tool_name": tool_name,
                "arguments": args,
                "status": "rejected",
                "latency_ms": 0,
                "output_preview": output_text,
                "error": reason,
            }
        )

    if step_idx < len(plan):
        plan[step_idx]["status"] = "done"
    next_idx = step_idx + 1
    if next_idx < len(plan):
        plan[next_idx]["status"] = "in_progress"

    return {
        "plan": plan,
        "current_step_index": next_idx,
        "iteration_count": state.get("iteration_count", 0) + 1,
        "messages": [ToolMessage(content=output_text, tool_call_id=tool_call_id, name=tool_name)],
        "tool_traces": traces,
        "generated_files": files,
        "pending_approval": None,
        "approval_decision": decision,
        "status": "running",
    }
