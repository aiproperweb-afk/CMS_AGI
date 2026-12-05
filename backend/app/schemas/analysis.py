"""Phase 2 analysis schemas for sitemap discovery, Playwright crawling, and repository inspection."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.core.constants import AnalysisStatus, InputMode, PageType, RouteCrawlStatus


class CrawlConfig(BaseModel):
    """Execution limits for controlled Phase 2 website and repository analysis."""

    max_pages: int = Field(default=25, ge=1, le=500)
    max_depth: int = Field(default=3, ge=0, le=10)
    timeout_ms: int = Field(default=15000, ge=1000, le=120000)
    capture_screenshots: bool = True
    max_repo_files: int = Field(default=200, ge=1, le=2000)


class SitemapInfo(BaseModel):
    """Discovered robots.txt and XML sitemap metadata."""

    robots_txt_url: str | None = None
    robots_txt_found: bool = False
    disallowed_paths: list[str] = Field(default_factory=list)
    declared_sitemaps: list[str] = Field(default_factory=list)
    parsed_sitemaps: list[str] = Field(default_factory=list)
    sitemap_index_detected: bool = False
    discovered_url_count: int = 0
    errors: list[str] = Field(default_factory=list)


class DiscoveredRoute(BaseModel):
    """Single URL/route entry stored in site_routes."""

    route_id: str
    analysis_id: str
    project_id: str
    organization_id: str
    url: str
    canonical_url: str
    path: str
    source: str  # sitemap | crawl | manual_seed
    depth: int = 0
    crawl_status: RouteCrawlStatus = RouteCrawlStatus.PENDING
    http_status: int | None = None
    error_message: str | None = None
    retry_count: int = 0
    last_crawled_at: datetime | None = None


class PageHeading(BaseModel):
    level: int = Field(ge=1, le=6)
    text: str


class PageFormField(BaseModel):
    name: str | None = None
    field_type: str = "text"
    label: str | None = None
    required: bool = False


class PageForm(BaseModel):
    action: str | None = None
    method: str = "get"
    fields: list[PageFormField] = Field(default_factory=list)


class PageSection(BaseModel):
    """Meaningful extracted content block from a crawled page."""

    section_type: str  # hero | navigation | content | cards_grid | product_list | service_list | blog_list | form | table | footer | cta | custom
    heading: str | None = None
    summary: str | None = None
    item_count: int = 0
    repeated_pattern: bool = False
    cta_labels: list[str] = Field(default_factory=list)


class PageMediaRef(BaseModel):
    """External media asset reference recorded for future Hostinger CDN migration."""

    src: str
    alt: str | None = None
    media_type: str = "image"
    hostinger_cdn_ready: bool = True


class PageAnalysis(BaseModel):
    """Per-page structural extraction and AI-assisted classification stored in site_pages."""

    page_id: str
    analysis_id: str
    project_id: str
    organization_id: str
    url: str
    canonical_url: str
    route_path: str
    title: str | None = None
    meta_description: str | None = None
    headings: list[PageHeading] = Field(default_factory=list)
    navigation_links: list[dict[str, str]] = Field(default_factory=list)
    header_summary: dict[str, Any] = Field(default_factory=dict)
    footer_summary: dict[str, Any] = Field(default_factory=dict)
    sections: list[PageSection] = Field(default_factory=list)
    forms: list[PageForm] = Field(default_factory=list)
    tables_count: int = 0
    media: list[PageMediaRef] = Field(default_factory=list)
    buttons_and_ctas: list[str] = Field(default_factory=list)
    internal_links: list[str] = Field(default_factory=list)
    responsive_signals: dict[str, Any] = Field(default_factory=dict)
    page_type: PageType = PageType.CUSTOM
    classification_confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    classification_evidence: list[str] = Field(default_factory=list)
    screenshot_artifact_id: str | None = None
    created_at: datetime | None = None


class RepositoryAnalysis(BaseModel):
    """Sanitized frontend or backend GitHub repository inspection stored in repository_analyses."""

    repo_analysis_id: str
    analysis_id: str
    project_id: str
    organization_id: str
    role: str  # frontend | backend
    repository_url: str
    default_branch: str | None = None
    language: str | None = None
    framework: str | None = None
    framework_version: str | None = None
    entry_points: list[str] = Field(default_factory=list)
    routing_architecture: str | None = None
    page_components: list[str] = Field(default_factory=list)
    reusable_components: list[dict[str, Any]] = Field(default_factory=list)
    styling_system: str | None = None
    design_tokens: dict[str, Any] = Field(default_factory=dict)
    content_sources: list[str] = Field(default_factory=list)
    api_services: list[str] = Field(default_factory=list)
    discovered_endpoints: list[dict[str, Any]] = Field(default_factory=list)
    data_models: list[dict[str, Any]] = Field(default_factory=list)
    database_technology: str | None = None
    auth_implementation: dict[str, Any] = Field(default_factory=dict)
    user_roles: list[str] = Field(default_factory=list)
    existing_cms_integrations: list[str] = Field(default_factory=list)
    storage_integrations: list[str] = Field(default_factory=list)
    asset_directories: list[str] = Field(default_factory=list)
    build_configuration: dict[str, Any] = Field(default_factory=dict)
    env_variables_detected: list[str] = Field(default_factory=list)
    files_inspected_count: int = 0
    evidence_paths: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    created_at: datetime | None = None


class AnalysisArtifact(BaseModel):
    """Reference to screenshot or analysis report stored in analysis_artifacts."""

    artifact_id: str
    analysis_id: str
    project_id: str
    organization_id: str
    artifact_type: str  # screenshot | analysis_report
    route_path: str | None = None
    storage_path: str | None = None
    byte_size: int = 0
    mime_type: str = "application/json"
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime | None = None


class AnalysisProgressResponse(BaseModel):
    """Status and counters returned by GET /api/v1/analyses/{analysis_id}."""

    analysis_id: str
    project_id: str
    thread_id: str
    organization_id: str
    input_mode: InputMode
    status: AnalysisStatus
    current_stage: str
    sitemap_info: SitemapInfo | None = None
    total_routes_discovered: int = 0
    routes_crawled: int = 0
    routes_failed: int = 0
    pages_classified: int = 0
    frontend_repo_analyzed: bool = False
    backend_repo_analyzed: bool = False
    site_model_id: str | None = None
    analysis_confidence: float = 0.0
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    retry_count: int = 0
    created_at: datetime
    updated_at: datetime
