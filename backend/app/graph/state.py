"""Strongly typed AgentState definition with safe reducers for LangGraph persistence."""

import operator
from typing import Annotated, Any, TypedDict


def _merge_dicts(current: dict[str, Any] | None, update: dict[str, Any] | None) -> dict[str, Any]:
    """Merge non-empty dict updates without duplicating large objects."""
    base = dict(current or {})
    if update:
        base.update(update)
    return base


def _append_unique_files(
    current: list[dict[str, Any]] | None,
    update: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    """Append generated file descriptors deduplicated by path."""
    existing = list(current or [])
    if not update:
        return existing
    by_path = {item.get("path"): item for item in existing if item.get("path")}
    for item in update:
        path = item.get("path")
        if path:
            by_path[path] = item
        else:
            existing.append(item)
    return list(by_path.values())


def _increment_counter(current: int | None, delta: int | None) -> int:
    """Increment iteration counter safely."""
    return (current or 0) + (delta or 0)


class AgentState(TypedDict, total=False):
    """Central strongly typed state persisted across LangGraph checkpoints.

    Avoids storing binary assets, raw secrets, or duplicated large payloads.
    """

    # Core identifiers & tenancy
    thread_id: str
    user_id: str
    organization_id: str
    project_id: str

    # Input classification & sanitized metadata
    input_type: str | None
    input_urls: dict[str, str | None]
    repository_metadata: Annotated[dict[str, Any], _merge_dicts]

    # Phase 2+ artifacts (kept compact in checkpoints; full records in MongoDB collections)
    analysis_id: str | None
    site_model_id: str | None
    analysis_status: str | None
    sitemap_info: dict[str, Any] | None
    crawl_stats: dict[str, Any] | None
    site_model: dict[str, Any] | None
    cms_plan_id: str | None
    cms_plan_version: int | None
    cms_plan_hash: str | None
    cms_plan_status: str | None
    cms_generation_status: str | None
    cms_repair_count: int
    cms_artifacts_manifest: Annotated[dict[str, Any], _merge_dicts]
    cms_plan: dict[str, Any] | None
    generated_files: Annotated[list[dict[str, Any]], _append_unique_files]

    # Approval, testing & deployment tracking
    approval_status: str
    test_results: dict[str, Any] | None
    deployment_status: dict[str, Any] | None
    pending_question: str | None

    # Execution diagnostics & lifecycle
    errors: Annotated[list[str], operator.add]
    iteration_count: Annotated[int, _increment_counter]
    workflow_status: str
    current_step: str
    created_at: str
    updated_at: str

    # Compact control fields (no secrets)
    project_name: str
    require_approval: bool
    execute_analysis: bool
    crawl_config: dict[str, Any] | None
    has_github_access_ref: bool
    deployment_preferences: dict[str, Any]
    analysis_manifest: Annotated[dict[str, Any], _merge_dicts]
    step_history: Annotated[list[dict[str, Any]], operator.add]
