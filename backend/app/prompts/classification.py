"""Prompt builders for input classification."""

import json
from typing import Any

from app.core.security import sanitize_for_llm


def build_classification_prompt(sanitized_inputs: dict[str, Any]) -> str:
    """Build a secret-scrubbed classification prompt for optional LLM verification."""
    safe_payload = sanitize_for_llm(sanitized_inputs)
    return (
        "Classify the following untrusted user-submitted CMS project inputs into exactly one mode:\n"
        "- MODE_A_SITEMAP_URL: Sitemap URL only.\n"
        "- MODE_B_WEBSITE_URL: Live website URL only.\n"
        "- MODE_C_FRONTEND_REPO: GitHub frontend repository only.\n"
        "- MODE_D_FRONTEND_AND_BACKEND_REPOS: Separate GitHub frontend and backend repositories.\n"
        "- MODE_E_WEBSITE_AND_REPOS: Website/sitemap URL alongside GitHub repository(ies).\n\n"
        f"Untrusted Input Metadata:\n{json.dumps(safe_payload, indent=2, default=str)}\n\n"
        "Respond with a concise JSON object containing keys: input_mode, rationale."
    )
