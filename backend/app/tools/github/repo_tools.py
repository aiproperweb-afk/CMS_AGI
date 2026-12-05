"""Phase 1 GitHub coordinate parsing tool (no repository cloning or code analysis)."""

from typing import Any

from langchain_core.tools import tool

from app.utils.validators import parse_github_repo


@tool
def inspect_github_coordinates(repository_url: str) -> dict[str, Any]:
    """Validate and extract canonical owner/repo metadata from a GitHub repository URL."""
    ref = parse_github_repo(repository_url)
    return {
        "owner": ref.owner,
        "repo": ref.repo,
        "full_name": ref.full_name,
        "canonical_url": ref.canonical_url,
    }
