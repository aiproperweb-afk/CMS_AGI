"""Edge wiring helpers connecting LangGraph nodes and conditional routes."""

from langgraph.graph import END, START, StateGraph

from app.graph.routing import (
    route_after_initialize_analysis,
    route_after_repo_check,
    route_after_validation,
    route_by_input_mode,
)


def register_workflow_edges(graph: StateGraph) -> None:
    """Attach deterministic and conditional edges for Phase 1 workflow."""
    graph.add_edge(START, "validate_input")

    graph.add_conditional_edges(
        "validate_input",
        route_after_validation,
        {
            "classify_input": "classify_input",
            "persist_state": "persist_state",
        },
    )

    graph.add_edge("classify_input", "initialize_project")
    graph.add_edge("initialize_project", "initialize_thread")

    graph.add_conditional_edges(
        "initialize_thread",
        route_by_input_mode,
        {
            "check_repository_access": "check_repository_access",
            "initialize_analysis": "initialize_analysis",
        },
    )

    graph.add_conditional_edges(
        "check_repository_access",
        route_after_repo_check,
        {
            "initialize_analysis": "initialize_analysis",
            "persist_state": "persist_state",
        },
    )

    graph.add_conditional_edges(
        "initialize_analysis",
        route_after_initialize_analysis,
        {
            "analysis_subgraph": "analysis_subgraph",
            "persist_state": "persist_state",
        },
    )
    graph.add_edge("analysis_subgraph", "persist_state")
    graph.add_edge("persist_state", "workflow_complete")
    graph.add_edge("workflow_complete", END)
