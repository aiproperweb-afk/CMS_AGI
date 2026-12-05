"""Unified Pydantic v2 SiteModel schema consumed by Phase 3+ CMS planning."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.core.constants import InputMode, PageType
from app.schemas.analysis import SitemapInfo


class EvidenceRef(BaseModel):
    """Verifiable provenance link tying a SiteModel claim to crawl or repository evidence."""

    source_kind: str  # webpage | sitemap | frontend_repo | backend_repo
    location: str
    summary: str


class RouteSummary(BaseModel):
    route_id: str
    path: str
    canonical_url: str
    crawl_status: str
    page_type: PageType = PageType.CUSTOM


class PageSummary(BaseModel):
    page_id: str
    route_path: str
    title: str | None = None
    page_type: PageType = PageType.CUSTOM
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    section_types: list[str] = Field(default_factory=list)
    has_forms: bool = False


class ComponentDescriptor(BaseModel):
    name: str
    source_path: str | None = None
    props: list[dict[str, Any]] = Field(default_factory=list)
    detected_from: str = "repository"  # repository | webpage | merged


class AssetReference(BaseModel):
    url: str
    asset_type: str = "image"
    alt: str | None = None
    found_on_route: str | None = None
    hostinger_cdn_target: str = "pending_phase_4_upload"


class ApiEndpointDescriptor(BaseModel):
    method: str
    path: str
    source_file: str
    auth_required: bool | None = None
    request_schema: str | None = None
    response_schema: str | None = None


class DataModelDescriptor(BaseModel):
    name: str
    source_file: str
    fields: list[str] = Field(default_factory=list)
    database_tech: str | None = None


class SiteModel(BaseModel):
    """Canonical unified representation of an analyzed website and its repositories."""

    site_model_id: str
    analysis_id: str
    project_id: str
    project_name: str
    thread_id: str
    organization_id: str
    schema_version: str = "2.0.0"

    source_type: InputMode
    website_url: str | None = None
    sitemap_info: SitemapInfo | None = None

    framework_info: dict[str, Any] = Field(default_factory=dict)
    repository_metadata: dict[str, Any] = Field(default_factory=dict)

    routes: list[RouteSummary] = Field(default_factory=list)
    pages: list[PageSummary] = Field(default_factory=list)
    page_classifications: dict[str, int] = Field(default_factory=dict)
    page_sections: list[dict[str, Any]] = Field(default_factory=list)

    reusable_components: list[ComponentDescriptor] = Field(default_factory=list)
    component_properties: dict[str, list[dict[str, Any]]] = Field(default_factory=dict)
    design_tokens: dict[str, Any] = Field(default_factory=dict)
    asset_references: list[AssetReference] = Field(default_factory=list)
    navigation_structure: dict[str, Any] = Field(default_factory=dict)

    existing_apis: list[ApiEndpointDescriptor] = Field(default_factory=list)
    existing_data_models: list[DataModelDescriptor] = Field(default_factory=list)
    authentication_metadata: dict[str, Any] = Field(default_factory=dict)

    cms_requirements: dict[str, Any] = Field(default_factory=dict)
    integration_constraints: list[str] = Field(default_factory=list)

    analysis_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    missing_information: list[str] = Field(default_factory=list)
    source_evidence: list[EvidenceRef] = Field(default_factory=list)

    created_at: datetime | None = None
    updated_at: datetime | None = None
