"""Prompt builders for Phase 3 CMSPlan semantic review and bounded repair guidance."""

import json
from typing import Any

from app.core.security import sanitize_for_llm


def build_cms_plan_semantic_review_prompt(
    site_model_summary: dict[str, Any],
    plan_summary: dict[str, Any],
) -> str:
    """Build a sanitized prompt for LLM semantic validation of CMSPlan against SiteModel."""
    safe_sm = sanitize_for_llm(site_model_summary)
    safe_plan = sanitize_for_llm(plan_summary)
    return (
        "You are reviewing a proposed CMSPlan derived from an analyzed website SiteModel.\n"
        "Verify:\n"
        "1. Does the CMSPlan match the actual pages and sections in the SiteModel?\n"
        "2. Are the proposed components genuinely reusable without unnecessary abstractions?\n"
        "3. Are content collections justified by repeated structures or page types in SiteModel?\n"
        "4. Are existing website SEO, routes, and frontend/backend compatibility preserved?\n\n"
        f"SiteModel Summary:\n{json.dumps(safe_sm, indent=2, default=str)}\n\n"
        f"Proposed CMSPlan Summary:\n{json.dumps(safe_plan, indent=2, default=str)}\n\n"
        'Return strict JSON: {"passed": true|false, "summary": "...", "issues": [{"code": "...", "message": "..."}]}.'
    )
