"""Strongly typed Pydantic v2 CMSPlan and validation schemas derived from SiteModel."""

import hashlib
import json
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.core.constants import CMSPlanStatus, PageType


class PageSectionBlueprint(BaseModel):
    """Section binding inside a planned CMS page template."""

    section_id: str
    component_id: str
    component_type: str
    heading: str | None = None
    order: int = Field(ge=0)
    editable: bool = True
    locked_fields: list[str] = Field(default_factory=list)
    default_props: dict[str, Any] = Field(default_factory=dict)


class PageArchitectureSpec(BaseModel):
    """Section A: Website-derived page, route, template, and section blueprint."""

    route: str
    title: str
    page_type: PageType = PageType.CUSTOM
    template_name: str
    sections: list[PageSectionBlueprint] = Field(default_factory=list)
    global_components: list[str] = Field(default_factory=list)
    editable_sections_count: int = 0
    locked_sections_count: int = 0
    dynamic_collections: list[str] = Field(default_factory=list)
    seo_preserved: bool = True


class ComponentPropField(BaseModel):
    """Typed prop and Puck field definition for a CMS component."""

    name: str
    prop_type: Literal["string", "text", "number", "boolean", "url", "image", "select", "array", "object"]
    puck_field_type: Literal["text", "textarea", "number", "radio", "select", "array", "object"]
    editable: bool = True
    required: bool = False
    default_value: Any = None
    options: list[dict[str, str]] = Field(default_factory=list)
    validation: dict[str, Any] = Field(default_factory=dict)


class ComponentSpec(BaseModel):
    """Section B: Website-specific reusable component definition for Puck + public renderer."""

    component_id: str
    name: str
    description: str
    puck_component_type: str
    props_schema: list[ComponentPropField] = Field(default_factory=list)
    editable_fields: list[str] = Field(default_factory=list)
    locked_fields: list[str] = Field(default_factory=list)
    default_props: dict[str, Any] = Field(default_factory=dict)
    validation_rules: list[str] = Field(default_factory=list)
    responsive_behavior: str = "Fluid responsive grid/stack across mobile, tablet, and desktop"
    allowed_nesting: list[str] = Field(default_factory=list)
    rendering_implementation_ref: str
    evidence_sources: list[str] = Field(default_factory=list)


class CollectionFieldSpec(BaseModel):
    """Typed field inside a derived CMS content collection."""

    name: str
    field_type: Literal["string", "text", "richtext", "number", "boolean", "url", "image", "slug", "date", "array", "relation"]
    required: bool = False
    unique: bool = False
    validation: dict[str, Any] = Field(default_factory=dict)
    relationship_target: str | None = None
    default_value: Any = None


class ContentCollectionSpec(BaseModel):
    """Section C: Content collection derived strictly from repeated SiteModel structures."""

    collection_name: str
    display_name: str
    description: str
    fields: list[CollectionFieldSpec] = Field(default_factory=list)
    slug_required: bool = False
    indexes: list[str] = Field(default_factory=list)
    derived_from_evidence: list[str] = Field(default_factory=list)


class MongoIndexSpec(BaseModel):
    keys: list[str]
    unique: bool = False
    name: str


class MongoCollectionSpec(BaseModel):
    """Section D: MongoDB Atlas collection contract for the CMS."""

    collection_name: str
    purpose: str
    storage_strategy: Literal["referenced", "embedded_snapshot"] = "referenced"
    relationships: list[str] = Field(default_factory=list)
    indexes: list[MongoIndexSpec] = Field(default_factory=list)
    tenant_scoped: bool = True
    supports_draft_published_split: bool = True
    supports_version_history: bool = False


class MongoArchitectureSpec(BaseModel):
    """Section D: Complete MongoDB Atlas layout separating checkpoints from CMS content."""

    database_name: str = "lgpsm_agentic_cms"
    checkpoint_isolation_note: str = (
        "LangGraph agent_checkpoints remain logically isolated from runtime CMS collections."
    )
    collections: list[MongoCollectionSpec] = Field(default_factory=list)
    migration_notes: list[str] = Field(default_factory=list)


class CMSApiEndpointSpec(BaseModel):
    """Section E: Runtime CMS API contract."""

    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE"]
    path: str
    summary: str
    auth_required: bool = True
    required_permission: str | None = None
    request_schema: str | None = None
    response_schema: str
    ownership_check: str = "organization_id + project_id scoped"


class RolePermissionRule(BaseModel):
    """Section F: Explicit role-to-permission assignment."""

    role: str
    permissions: list[str]
    description: str


class AuthAndPermissionsSpec(BaseModel):
    """Section F: Reused JWT + RBAC authorization specification."""

    auth_strategy: str = "Reuses LGPSM JWT Bearer authentication with organization/project isolation"
    roles: list[RolePermissionRule] = Field(default_factory=list)


class MediaArchitectureSpec(BaseModel):
    """Section G: Hostinger CDN media provider specification."""

    provider: str = "hostinger_cdn"
    configured: bool = False
    cdn_base_url: str | None = None
    upload_mode: Literal["hostinger_api", "metadata_only_unconfigured"] = "metadata_only_unconfigured"
    max_file_size_bytes: int = 10 * 1024 * 1024
    allowed_mime_types: list[str] = Field(
        default_factory=lambda: ["image/jpeg", "image/png", "image/webp", "image/svg+xml"]
    )
    status_note: str = ""


class FrontendIntegrationSpec(BaseModel):
    """Section H: Puck visual editor + shared public renderer + admin dashboard plan."""

    puck_package: str = "@puckeditor/core"
    shared_component_renderer: bool = True
    editor_route: str = "/cms/editor"
    public_preview_supported: bool = True
    admin_sections: list[str] = Field(
        default_factory=lambda: [
            "overview",
            "pages",
            "visual_editor",
            "collections",
            "media",
            "navigation_settings",
            "users_roles",
        ]
    )


class RepoFileChange(BaseModel):
    """Single file planned for creation or modification."""

    path: str
    action: Literal["create", "modify", "preserve"]
    purpose: str
    target_scope: Literal["lgpsm_workspace", "client_repo_branch"] = "client_repo_branch"


class RepoChangePlan(BaseModel):
    """Section I: Repository integration plan respecting Scenario A-E."""

    scenario: Literal[
        "SCENARIO_A_EXISTING_CMS",
        "SCENARIO_B_EXISTING_BACKEND_NO_CMS",
        "SCENARIO_C_FRONTEND_ONLY",
        "SCENARIO_D_DOCUMENTED_APIS",
        "SCENARIO_E_NO_EXISTING_BACKEND",
    ]
    existing_cms_detected: list[str] = Field(default_factory=list)
    files: list[RepoFileChange] = Field(default_factory=list)
    new_dependencies: list[str] = Field(default_factory=list)
    required_env_vars: list[str] = Field(default_factory=list)
    build_and_test_commands: list[str] = Field(default_factory=list)


class CMSPlanValidationIssue(BaseModel):
    severity: Literal["error", "warning"]
    code: str
    message: str
    location: str | None = None


class CMSPlanValidationReport(BaseModel):
    """Combined deterministic + semantic validation result."""

    deterministic_passed: bool
    semantic_passed: bool = True
    passed: bool
    issues: list[CMSPlanValidationIssue] = Field(default_factory=list)
    semantic_summary: str | None = None
    repair_iterations: int = 0


class CMSPlan(BaseModel):
    """Complete website-specific CMS architecture plan derived from SiteModel."""

    cms_plan_id: str
    project_id: str
    project_name: str
    organization_id: str
    thread_id: str
    analysis_id: str
    site_model_id: str
    plan_version: int = 1
    plan_hash: str = ""
    status: CMSPlanStatus = CMSPlanStatus.DRAFT

    website_url: str | None = None
    existing_cms_strategy: str = "greenfield_puck_mongodb"

    pages: list[PageArchitectureSpec] = Field(default_factory=list)
    components: list[ComponentSpec] = Field(default_factory=list)
    content_models: list[ContentCollectionSpec] = Field(default_factory=list)
    mongodb_architecture: MongoArchitectureSpec = Field(default_factory=MongoArchitectureSpec)
    api_architecture: list[CMSApiEndpointSpec] = Field(default_factory=list)
    auth_and_permissions: AuthAndPermissionsSpec = Field(default_factory=AuthAndPermissionsSpec)
    media_architecture: MediaArchitectureSpec = Field(default_factory=MediaArchitectureSpec)
    frontend_integration: FrontendIntegrationSpec = Field(default_factory=FrontendIntegrationSpec)
    repository_change_plan: RepoChangePlan

    risks_and_assumptions: list[str] = Field(default_factory=list)
    validation_report: CMSPlanValidationReport | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


def compute_cms_plan_hash(plan: CMSPlan) -> str:
    """Compute a deterministic SHA-256 hash tying human approval to exact plan contents."""
    payload = plan.model_dump(
        mode="json",
        exclude={"plan_hash", "status", "created_at", "updated_at", "validation_report"},
    )
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
