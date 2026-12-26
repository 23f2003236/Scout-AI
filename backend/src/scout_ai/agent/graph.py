"""LangGraph state machine assembly connecting Planner, Executor, HITL, Verifier, and Synthesizer."""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from scout_ai.agent.approval import human_approval_node
from scout_ai.agent.executor import executor_node
from scout_ai.agent.planner import planner_node
from scout_ai.agent.state import AgentState
from scout_ai.agent.verifier import synthesizer_node, verifier_node


def _route_after_executor(state: AgentState) -> str:
    """Decide whether to pause for human approval, run the next step, or verify."""
    if state.get("pending_approval"):
        return "human_approval"

    plan = state.get("plan", [])
    step_idx = state.get("current_step_index", 0)
    iteration = state.get("iteration_count", 0)
    max_iters = state.get("max_iterations", 10)

    if step_idx < len(plan) and iteration < max_iters:
        return "executor"
    return "verifier"


def _route_after_approval(state: AgentState) -> str:
    """After HITL resolution, either finish remaining plan steps or move to verifier."""
    plan = state.get("plan", [])
    step_idx = state.get("current_step_index", 0)
    iteration = state.get("iteration_count", 0)
    max_iters = state.get("max_iterations", 10)

    if step_idx < len(plan) and iteration < max_iters:
        return "executor"
    return "verifier"


def _route_after_verifier(state: AgentState) -> str:
    """Loop back to executor once if Verifier found gaps and budget remains; else synthesize."""
    verification = state.get("verification") or {}
    passed = verification.get("passed", True)
    plan = state.get("plan", [])
    step_idx = state.get("current_step_index", 0)
    iteration = state.get("iteration_count", 0)
    max_iters = state.get("max_iterations", 10)

    if not passed and step_idx < len(plan) and iteration < max_iters:
        return "executor"
    return "synthesizer"


def build_scout_graph(checkpointer=None):
    """Compile the full Scout AI LangGraph workflow."""
    graph = StateGraph(AgentState)

    graph.add_node("planner", planner_node)
    graph.add_node("executor", executor_node)
    graph.add_node("human_approval", human_approval_node)
    graph.add_node("verifier", verifier_node)
    graph.add_node("synthesizer", synthesizer_node)

    graph.add_edge(START, "planner")
    graph.add_edge("planner", "executor")

    graph.add_conditional_edges(
        "executor",
        _route_after_executor,
        {
            "human_approval": "human_approval",
            "executor": "executor",
            "verifier": "verifier",
        },
    )
    graph.add_conditional_edges(
        "human_approval",
        _route_after_approval,
        {
            "executor": "executor",
            "verifier": "verifier",
        },
    )
    graph.add_conditional_edges(
        "verifier",
        _route_after_verifier,
        {
            "executor": "executor",
            "synthesizer": "synthesizer",
        },
    )
    graph.add_edge("synthesizer", END)

    return graph.compile(checkpointer=checkpointer)
