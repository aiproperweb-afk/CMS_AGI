"""Input validation and classification schemas for Modes A-E."""

from typing import Any

from pydantic import BaseModel, Field, model_validator

from app.core.constants import InputMode
from app.schemas.analysis import CrawlConfig
from app.utils.validators import (
    validate_github_repo_url,
    validate_http_url,
    validate_sitemap_url,
)


class DeploymentPreferences(BaseModel):
    """Optional deployment configuration supplied by the user."""

    target_platform: str = Field(default="hostinger", max_length=64)
    region: str | None = Field(default=None, max_length=64)
    custom_domain: str | None = Field(default=None, max_length=255)
    use_hostinger_cdn: bool = True


class CMSGenerateInput(BaseModel):
    """Input payload for POST /api/v1/agent/cms/generate supporting Modes A-E."""

    project_id: str | None = Field(default=None, max_length=64)
    project_name: str = Field(..., min_length=2, max_length=120)
    website_url: str | None = Field(default=None, max_length=2048)
    sitemap_url: str | None = Field(default=None, max_length=2048)
    frontend_repository_url: str | None = Field(default=None, max_length=2048)
    backend_repository_url: str | None = Field(default=None, max_length=2048)
    github_access_reference: str | None = Field(default=None, max_length=512, repr=False)
    deployment_preferences: DeploymentPreferences = Field(default_factory=DeploymentPreferences)

    # Optional caller-supplied context; always verified against JWT authenticated user
    user_id: str | None = Field(default=None, max_length=64)
    organization_id: str | None = Field(default=None, max_length=64)

    # Phase 1 HITL pause/resume control
    require_approval: bool = Field(
        default=True,
        description="When true, pauses workflow via LangGraph interrupt before final completion for human approval.",
    )

    # Phase 2 intelligent analysis controls
    execute_analysis: bool = Field(
        default=True,
        description="When true, runs Phase 2 sitemap discovery, Playwright crawling, repository inspection, and SiteModel synthesis.",
    )
    crawl_config: CrawlConfig | None = Field(
        default=None,
        description="Optional Phase 2 crawl limits overriding workspace defaults.",
    )

    @model_validator(mode="after")
    def validate_urls_and_mode_presence(self) -> "CMSGenerateInput":
        has_any_source = any(
            [
                self.sitemap_url,
                self.website_url,
                self.frontend_repository_url,
                self.backend_repository_url,
            ]
        )
        if not has_any_source:
            raise ValueError(
                "At least one input source must be provided: sitemap_url, website_url, "
                "frontend_repository_url, or backend_repository_url."
            )

        if self.website_url:
            self.website_url = validate_http_url(self.website_url)
        if self.sitemap_url:
            self.sitemap_url = validate_sitemap_url(self.sitemap_url)
        if self.frontend_repository_url:
            self.frontend_repository_url = validate_github_repo_url(self.frontend_repository_url)
        if self.backend_repository_url:
            self.backend_repository_url = validate_github_repo_url(self.backend_repository_url)

        if self.backend_repository_url and not self.frontend_repository_url:
            raise ValueError(
                "backend_repository_url requires frontend_repository_url to be provided."
            )

        return self


class InputClassificationResult(BaseModel):
    """Structured output from input classification (deterministic + optional LLM enrichment)."""

    input_mode: InputMode
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    rationale: str
    planned_subgraphs: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
