"""Prompt builder for synthesizing CMS requirements from sanitized website and repository findings."""

import json
from typing import Any

from app.core.security import sanitize_for_llm


def build_site_synthesis_prompt(summary: dict[str, Any]) -> str:
    """Build a secret-scrubbed prompt for optional CMS requirement enrichment."""
    safe = sanitize_for_llm(summary)
    return (
        "Summarize CMS requirements and integration constraints from the following analyzed site evidence.\n"
        "Rules:\n"
        "- Only reference components, pages, APIs, or models present in the evidence.\n"
        "- Do not invent endpoints, database fields, or integrations.\n\n"
        f"Evidence Summary:\n{json.dumps(safe, indent=2, default=str)}\n\n"
        "Return JSON with keys: editable_content_types (list[str]), integration_constraints (list[str])."
    )
