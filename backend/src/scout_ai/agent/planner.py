"""Planner node: decomposes a user task into a structured step-by-step plan."""

from __future__ import annotations

from langchain_core.messages import HumanMessage, SystemMessage

from scout_ai.agent.helpers import merge_token_usage
from scout_ai.agent.prompts import PLANNER_SYSTEM_PROMPT
from scout_ai.agent.state import AgentState, ExecutionPlan, PlanStep
from scout_ai.core.llm import get_llm, invoke_llm_with_retry, parse_json_model
from scout_ai.core.logging import get_logger

logger = get_logger(__name__)


async def planner_node(state: AgentState) -> dict:
    """Analyze the user's task and create a structured 2-5 step execution plan."""
    task = state["task"]
    llm = get_llm(role="reasoning", temperature=0.1)

    messages = [
        SystemMessage(content=PLANNER_SYSTEM_PROMPT),
        HumanMessage(content=f"User task:\n{task}"),
    ]

    response = await invoke_llm_with_retry(llm, messages)
    token_usage = merge_token_usage(state.get("token_usage"), response)

    try:
        plan_obj = parse_json_model(str(response.content), ExecutionPlan)
        steps = [step.model_dump() for step in plan_obj.steps]
        goal_summary = plan_obj.goal_summary
    except Exception as exc:
        # Graceful fallback plan so a formatting hiccup never crashes the run
        logger.warning("Planner JSON parse failed (%s); using fallback plan.", exc)
        goal_summary = f"Research and complete: {task[:120]}"
        steps = [
            PlanStep(
                id=1,
                title="Gather primary information",
                description=f"Use the best tools to research and answer: {task}",
                suggested_tool="web_search",
            ).model_dump(),
            PlanStep(
                id=2,
                title="Verify and inspect key details",
                description="Cross-check details from top sources or run calculations.",
                suggested_tool="web_fetch",
            ).model_dump(),
        ]

    if steps:
        steps[0]["status"] = "in_progress"

    return {
        "goal_summary": goal_summary,
        "plan": steps,
        "current_step_index": 0,
        "iteration_count": 0,
        "token_usage": token_usage,
        "status": "running",
    }
