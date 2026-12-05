"""SSRF-safe URL validation tool."""

from typing import Any

from langchain_core.tools import tool

from app.utils.url_utils import extract_domain, normalize_url
from app.utils.validators import assert_safe_public_url


@tool
def validate_and_normalize_url(url: str) -> dict[str, Any]:
    """Validate a public HTTP/HTTPS URL against SSRF rules and return normalized metadata."""
    validated = assert_safe_public_url(url)
    normalized = normalize_url(validated)
    return {
        "validated_url": validated,
        "normalized_url": normalized,
        "domain": extract_domain(normalized),
    }
