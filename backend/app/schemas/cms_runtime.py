"""Pydantic v2 schemas for Phase 3 CMSPlan approval and runtime CMS CRUD."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.core.constants import ContentPublishStatus


class CMSPlanApprovalRequest(BaseModel):
    """Approval decision bound strictly to exact CMSPlan version and hash."""

    decision: Literal["approve", "reject", "request_modifications"]
    plan_version: int = Field(ge=1)
    plan_hash: str = Field(..., min_length=16, max_length=128)
    comment: str | None = Field(default=None, max_length=1500)
    requested_changes: dict[str, Any] = Field(default_factory=dict)


class CMSPageCreateRequest(BaseModel):
    route: str = Field(..., min_length=1, max_length=512)
    title: str = Field(..., min_length=1, max_length=200)
    page_type: str = Field(default="custom", max_length=64)
    template_name: str = Field(default="CustomTemplate", max_length=100)
    puck_data: dict[str, Any] = Field(default_factory=lambda: {"content": [], "root": {}})
    seo_meta: dict[str, Any] = Field(default_factory=dict)


class CMSPageUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    puck_data: dict[str, Any] | None = None
    seo_meta: dict[str, Any] | None = None
    change_note: str | None = Field(default=None, max_length=300)


class CMSPageResponse(BaseModel):
    page_id: str
    project_id: str
    organization_id: str
    cms_plan_id: str
    route: str
    title: str
    page_type: str
    template_name: str
    status: ContentPublishStatus
    draft_data: dict[str, Any]
    published_data: dict[str, Any] | None = None
    seo_meta: dict[str, Any] = Field(default_factory=dict)
    current_version: int = 1
    published_version: int | None = None
    published_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class CMSPublicPageResponse(BaseModel):
    """Public-safe response returning ONLY explicitly published content (never drafts)."""

    page_id: str
    project_id: str
    route: str
    title: str
    page_type: str
    published_data: dict[str, Any]
    seo_meta: dict[str, Any] = Field(default_factory=dict)
    published_version: int
    published_at: datetime | None = None


class CMSPageVersionResponse(BaseModel):
    version_id: str
    page_id: str
    project_id: str
    version_number: int
    title: str
    puck_data: dict[str, Any]
    seo_meta: dict[str, Any] = Field(default_factory=dict)
    created_by: str
    change_note: str | None = None
    created_at: datetime


class CMSCollectionItemCreateRequest(BaseModel):
    data: dict[str, Any]
    slug: str | None = Field(default=None, max_length=200)
    publish: bool = False


class CMSCollectionItemUpdateRequest(BaseModel):
    data: dict[str, Any]
    slug: str | None = Field(default=None, max_length=200)


class CMSCollectionItemResponse(BaseModel):
    item_id: str
    project_id: str
    organization_id: str
    collection_name: str
    slug: str | None = None
    status: ContentPublishStatus
    draft_data: dict[str, Any]
    published_data: dict[str, Any] | None = None
    created_by: str
    created_at: datetime
    updated_at: datetime


class CMSMediaCreateRequest(BaseModel):
    filename: str = Field(..., min_length=1, max_length=255)
    mime_type: str = Field(..., min_length=3, max_length=128)
    byte_size: int = Field(..., ge=1)
    source_url: str | None = Field(default=None, max_length=2048)
    alt_text: str | None = Field(default=None, max_length=300)


class CMSMediaResponse(BaseModel):
    media_id: str
    project_id: str
    organization_id: str
    filename: str
    mime_type: str
    byte_size: int
    cdn_url: str | None = None
    provider: str = "hostinger_cdn"
    upload_status: str
    alt_text: str | None = None
    created_at: datetime


class CMSGlobalSettingsUpdateRequest(BaseModel):
    navigation: list[dict[str, str]] = Field(default_factory=list)
    footer_links: list[dict[str, str]] = Field(default_factory=list)
    branding: dict[str, Any] = Field(default_factory=dict)
    site_title: str | None = Field(default=None, max_length=200)


class CMSGlobalSettingsResponse(BaseModel):
    settings_id: str
    project_id: str
    organization_id: str
    navigation: list[dict[str, str]] = Field(default_factory=list)
    footer_links: list[dict[str, str]] = Field(default_factory=list)
    branding: dict[str, Any] = Field(default_factory=dict)
    site_title: str | None = None
    updated_at: datetime


class CMSWorkspaceSummary(BaseModel):
    project_id: str
    organization_id: str
    cms_plan_id: str | None = None
    plan_status: str | None = None
    plan_version: int | None = None
    total_pages: int = 0
    draft_pages: int = 0
    published_pages: int = 0
    total_collections: int = 0
    total_collection_items: int = 0
    total_media: int = 0
    media_provider_configured: bool = False
