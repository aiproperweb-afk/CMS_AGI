"""Project creation and retrieval schemas."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, model_validator

from app.core.constants import InputMode, WorkflowStatus
from app.schemas.input import DeploymentPreferences
from app.utils.validators import (
    validate_github_repo_url,
    validate_http_url,
    validate_sitemap_url,
)


class ProjectCreateRequest(BaseModel):
    """Request payload for POST /api/v1/projects."""

    name: str = Field(..., min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    website_url: str | None = Field(default=None, max_length=2048)
    sitemap_url: str | None = Field(default=None, max_length=2048)
    frontend_repository_url: str | None = Field(default=None, max_length=2048)
    backend_repository_url: str | None = Field(default=None, max_length=2048)
    deployment_preferences: DeploymentPreferences = Field(default_factory=DeploymentPreferences)

    @model_validator(mode="after")
    def validate_urls(self) -> "ProjectCreateRequest":
        if self.website_url:
            self.website_url = validate_http_url(self.website_url)
        if self.sitemap_url:
            self.sitemap_url = validate_sitemap_url(self.sitemap_url)
        if self.frontend_repository_url:
            self.frontend_repository_url = validate_github_repo_url(self.frontend_repository_url)
        if self.backend_repository_url:
            self.backend_repository_url = validate_github_repo_url(self.backend_repository_url)
        return self


class ProjectResponse(BaseModel):
    """Project representation returned by project endpoints."""

    project_id: str
    organization_id: str
    user_id: str
    name: str
    description: str | None = None
    input_mode: InputMode | None = None
    website_url: str | None = None
    sitemap_url: str | None = None
    frontend_repository_url: str | None = None
    backend_repository_url: str | None = None
    deployment_preferences: dict[str, Any] = Field(default_factory=dict)
    latest_thread_id: str | None = None
    status: WorkflowStatus = WorkflowStatus.PENDING
    created_at: datetime
    updated_at: datetime


class ProjectListResponse(BaseModel):
    """Paginated list of organization-scoped projects."""

    items: list[ProjectResponse]
    total: int
