"""Domain constants, RBAC permissions, and enumerations for LGPSM - Agentic CMS Generator."""

from enum import StrEnum


class InputMode(StrEnum):
    """Supported input workflow modes (Modes A through E)."""

    MODE_A_SITEMAP_URL = "MODE_A_SITEMAP_URL"
    MODE_B_WEBSITE_URL = "MODE_B_WEBSITE_URL"
    MODE_C_FRONTEND_REPO = "MODE_C_FRONTEND_REPO"
    MODE_D_FRONTEND_AND_BACKEND_REPOS = "MODE_D_FRONTEND_AND_BACKEND_REPOS"
    MODE_E_WEBSITE_AND_REPOS = "MODE_E_WEBSITE_AND_REPOS"


class WorkflowStatus(StrEnum):
    """Lifecycle states of a LangGraph agent workflow."""

    PENDING = "pending"
    INITIALIZING = "initializing"
    RUNNING = "running"
    PAUSED = "paused"
    AWAITING_APPROVAL = "awaiting_approval"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ApprovalStatus(StrEnum):
    """Human-in-the-loop approval statuses."""

    NOT_REQUIRED = "not_required"
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    CHANGES_REQUESTED = "changes_requested"


class AnalysisStatus(StrEnum):
    """Phase 2 analysis execution lifecycle statuses."""

    PENDING = "pending"
    RUNNING = "running"
    PARTIAL = "partial"
    COMPLETED = "completed"
    FAILED = "failed"


class RouteCrawlStatus(StrEnum):
    """Per-route crawl states in site_routes."""

    PENDING = "pending"
    CRAWLED = "crawled"
    FAILED = "failed"
    SKIPPED = "skipped"


class PageType(StrEnum):
    """Evidence-based page classifications supported in Phase 2."""

    HOME = "home"
    ABOUT = "about"
    CONTACT = "contact"
    PRODUCT = "product"
    SERVICE = "service"
    CATEGORY = "category"
    BLOG_LISTING = "blog_listing"
    BLOG_DETAIL = "blog_detail"
    LANDING = "landing"
    PORTFOLIO = "portfolio"
    PRICING = "pricing"
    FAQ = "faq"
    CUSTOM = "custom"


class CMSPlanStatus(StrEnum):
    """Phase 3 CMSPlan lifecycle statuses."""

    DRAFT = "draft"
    VALIDATING = "validating"
    AWAITING_APPROVAL = "awaiting_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    CHANGES_REQUESTED = "changes_requested"
    FAILED = "failed"


class CMSGenerationStatus(StrEnum):
    """Phase 3 CMS generation workflow statuses."""

    PENDING = "pending"
    RUNNING = "running"
    AWAITING_APPROVAL = "awaiting_approval"
    COMPLETED = "completed"
    REJECTED = "rejected"
    FAILED = "failed"


class ContentPublishStatus(StrEnum):
    """Draft vs published separation for generated CMS pages and collection items."""

    DRAFT = "draft"
    PUBLISHED = "published"
    ARCHIVED = "archived"


class UserRole(StrEnum):
    """Organization-scoped RBAC roles."""

    OWNER = "owner"
    ADMIN = "admin"
    PUBLISHER = "publisher"
    EDITOR = "editor"
    MEMBER = "member"
    VIEWER = "viewer"


class CMSPermission(StrEnum):
    """Granular CMS runtime permissions."""

    VIEW_CONTENT = "view_content"
    CREATE_CONTENT = "create_content"
    EDIT_CONTENT = "edit_content"
    DELETE_CONTENT = "delete_content"
    PUBLISH_CONTENT = "publish_content"
    MANAGE_MEDIA = "manage_media"
    MANAGE_USERS = "manage_users"
    MANAGE_CMS_CONFIG = "manage_cms_config"


ROLE_PERMISSIONS: dict[UserRole, frozenset[CMSPermission]] = {
    UserRole.OWNER: frozenset(CMSPermission),
    UserRole.ADMIN: frozenset(CMSPermission),
    UserRole.PUBLISHER: frozenset(
        {
            CMSPermission.VIEW_CONTENT,
            CMSPermission.CREATE_CONTENT,
            CMSPermission.EDIT_CONTENT,
            CMSPermission.DELETE_CONTENT,
            CMSPermission.PUBLISH_CONTENT,
            CMSPermission.MANAGE_MEDIA,
        }
    ),
    UserRole.EDITOR: frozenset(
        {
            CMSPermission.VIEW_CONTENT,
            CMSPermission.CREATE_CONTENT,
            CMSPermission.EDIT_CONTENT,
            CMSPermission.MANAGE_MEDIA,
        }
    ),
    UserRole.MEMBER: frozenset(
        {
            CMSPermission.VIEW_CONTENT,
            CMSPermission.CREATE_CONTENT,
            CMSPermission.EDIT_CONTENT,
            CMSPermission.MANAGE_MEDIA,
        }
    ),
    UserRole.VIEWER: frozenset({CMSPermission.VIEW_CONTENT}),
}


class AuditAction(StrEnum):
    """Auditable security and workflow events."""

    USER_REGISTERED = "user.registered"
    USER_LOGIN = "user.login"
    USER_LOGIN_FAILED = "user.login_failed"
    PROJECT_CREATED = "project.created"
    PROJECT_ACCESSED = "project.accessed"
    WORKFLOW_STARTED = "workflow.started"
    WORKFLOW_RESUMED = "workflow.resumed"
    WORKFLOW_PAUSED = "workflow.paused"
    WORKFLOW_COMPLETED = "workflow.completed"
    WORKFLOW_FAILED = "workflow.failed"
    ANALYSIS_STARTED = "analysis.started"
    ANALYSIS_COMPLETED = "analysis.completed"
    ANALYSIS_FAILED = "analysis.failed"
    ANALYSIS_RETRIED = "analysis.retried"
    CMS_PLAN_GENERATED = "cms.plan_generated"
    CMS_PLAN_APPROVED = "cms.plan_approved"
    CMS_PLAN_REJECTED = "cms.plan_rejected"
    CMS_GENERATION_COMPLETED = "cms.generation_completed"
    CMS_PAGE_CREATED = "cms.page_created"
    CMS_PAGE_UPDATED = "cms.page_updated"
    CMS_PAGE_PUBLISHED = "cms.page_published"
    CMS_PAGE_UNPUBLISHED = "cms.page_unpublished"
    CMS_PAGE_RESTORED = "cms.page_restored"
    CMS_COLLECTION_ITEM_MUTATED = "cms.collection_item_mutated"
    CMS_GITHUB_APPLIED = "cms.github_applied"
    APPROVAL_REQUESTED = "approval.requested"
    APPROVAL_DECISION = "approval.decision"
    SSRF_BLOCKED = "security.ssrf_blocked"
    AUTHORIZATION_DENIED = "security.authorization_denied"
    RATE_LIMIT_EXCEEDED = "security.rate_limit_exceeded"


class CollectionName(StrEnum):
    """All MongoDB Atlas collections across Phases 1, 2, and 3."""

    USERS = "users"
    ORGANIZATIONS = "organizations"
    PROJECTS = "projects"
    AGENT_THREADS = "agent_threads"
    AGENT_CHECKPOINTS = "agent_checkpoints"
    SITE_ANALYSES = "site_analyses"
    SITE_MODELS = "site_models"
    SITE_ROUTES = "site_routes"
    SITE_PAGES = "site_pages"
    REPOSITORY_ANALYSES = "repository_analyses"
    ANALYSIS_ARTIFACTS = "analysis_artifacts"
    CMS_PLANS = "cms_plans"
    CMS_PAGES = "cms_pages"
    CMS_PAGE_VERSIONS = "cms_page_versions"
    CMS_COLLECTION_ITEMS = "cms_collection_items"
    CMS_MEDIA = "cms_media"
    CMS_SETTINGS = "cms_settings"
    CMS_GENERATION_RUNS = "cms_generation_runs"
    APPROVALS = "approvals"
    EXECUTION_LOGS = "execution_logs"
    AUDIT_LOGS = "audit_logs"


PHASE_1_COLLECTIONS: tuple[CollectionName, ...] = (
    CollectionName.USERS,
    CollectionName.ORGANIZATIONS,
    CollectionName.PROJECTS,
    CollectionName.AGENT_THREADS,
    CollectionName.AGENT_CHECKPOINTS,
    CollectionName.APPROVALS,
    CollectionName.EXECUTION_LOGS,
    CollectionName.AUDIT_LOGS,
)

PHASE_2_COLLECTIONS: tuple[CollectionName, ...] = (
    CollectionName.SITE_ANALYSES,
    CollectionName.SITE_MODELS,
    CollectionName.SITE_ROUTES,
    CollectionName.SITE_PAGES,
    CollectionName.REPOSITORY_ANALYSES,
    CollectionName.ANALYSIS_ARTIFACTS,
)

PHASE_3_COLLECTIONS: tuple[CollectionName, ...] = (
    CollectionName.CMS_PLANS,
    CollectionName.CMS_PAGES,
    CollectionName.CMS_PAGE_VERSIONS,
    CollectionName.CMS_COLLECTION_ITEMS,
    CollectionName.CMS_MEDIA,
    CollectionName.CMS_SETTINGS,
    CollectionName.CMS_GENERATION_RUNS,
)

# Active collections initialized at startup.
ACTIVE_COLLECTIONS: tuple[CollectionName, ...] = (
    *PHASE_1_COLLECTIONS,
    *PHASE_2_COLLECTIONS,
    *PHASE_3_COLLECTIONS,
)

ALLOWED_URL_SCHEMES: frozenset[str] = frozenset({"http", "https"})
GITHUB_ALLOWED_HOSTS: frozenset[str] = frozenset({"github.com", "www.github.com"})
SENSITIVE_FIELD_MARKERS: frozenset[str] = frozenset(
    {
        "api_key",
        "llm_api_key",
        "token",
        "access_token",
        "refresh_token",
        "github_access_reference",
        "github_private_key",
        "jwt_secret",
        "password",
        "password_hash",
        "mongodb_uri",
        "secret",
    }
)
