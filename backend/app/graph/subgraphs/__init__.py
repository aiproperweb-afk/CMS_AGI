"""LangGraph subgraph modules for Phase 2 and Phase 3."""

from app.graph.subgraphs.analysis_subgraph import build_analysis_subgraph
from app.graph.subgraphs.cms_planning_subgraph import build_cms_planning_subgraph

PLANNED_SUBGRAPHS: tuple[str, ...] = (
    "website_analysis",
    "repository_analysis",
    "cms_planning",
    "code_generation",
    "testing",
    "deployment",
)

__all__ = [
    "PLANNED_SUBGRAPHS",
    "build_analysis_subgraph",
    "build_cms_planning_subgraph",
]
