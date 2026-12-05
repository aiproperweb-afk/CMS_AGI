"""Conditional routing functions for the central LangGraph workflow."""

from app.core.constants import InputMode, WorkflowStatus
from app.graph.state import AgentState


def route_after_validation(state: AgentState) -> str:
    """Abort to persist_state if input validation failed."""
    if state.get("errors") or state.get("workflow_status") == WorkflowStatus.FAILED.value:
        return "persist_state"
    return "classify_input"


def route_by_input_mode(state: AgentState) -> str:
    """Route repository-bearing modes through repository access verification."""
    input_type = state.get("input_type")
    repo_modes = {
        InputMode.MODE_C_FRONTEND_REPO.value,
        InputMode.MODE_D_FRONTEND_AND_BACKEND_REPOS.value,
        InputMode.MODE_E_WEBSITE_AND_REPOS.value,
    }
    if input_type in repo_modes:
        return "check_repository_access"
    return "initialize_analysis"


def route_after_repo_check(state: AgentState) -> str:
    """Proceed to analysis initialization unless repository access failed critically."""
    if state.get("workflow_status") == WorkflowStatus.FAILED.value:
        return "persist_state"
    return "initialize_analysis"


def route_after_initialize_analysis(state: AgentState) -> str:
    """Dispatch into Phase 2 analysis_subgraph unless cancelled, failed, or disabled."""
    status = state.get("workflow_status")
    if status in (
        WorkflowStatus.FAILED.value,
        WorkflowStatus.CANCELLED.value,
        WorkflowStatus.PAUSED.value,
    ):
        return "persist_state"
    if state.get("execute_analysis", False):
        return "analysis_subgraph"
    return "persist_state"
