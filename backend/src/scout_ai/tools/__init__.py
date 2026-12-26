"""Tool registry exposing all Scout AI capabilities to the LangGraph agent."""

from langchain_core.tools import BaseTool

from scout_ai.tools.calculator import calculator
from scout_ai.tools.datetime_tool import get_current_datetime
from scout_ai.tools.file_generator import make_file_generator_tool
from scout_ai.tools.github_tool import github_lookup
from scout_ai.tools.web_fetch import web_fetch
from scout_ai.tools.web_search import web_search


def get_agent_tools(run_id: str) -> list[BaseTool]:
    """Build the tool list for a single agent run (binding `run_id` for file exports)."""
    return [
        web_search,
        web_fetch,
        calculator,
        github_lookup,
        get_current_datetime,
        make_file_generator_tool(run_id),
    ]
