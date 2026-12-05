"""Domain constants and enumerations for LGPSM - Agentic CMS Generator."""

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


class UserRole(StrEnum):
    """Organization-scoped RBAC roles."""

    OWNER = "owner"
    ADMIN = "admin"
    MEMBER = "member"
    VIEWER = "viewer"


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
    APPROVAL_REQUESTED = "approval.requested"
    APPROVAL_DECISION = "approval.decision"
    SSRF_BLOCKED = "security.ssrf_blocked"
    AUTHORIZATION_DENIED = "security.authorization_denied"
    RATE_LIMIT_EXCEEDED = "security.rate_limit_exceeded"


class CollectionName(StrEnum):
    """All MongoDB Atlas collections across Phase 1, Phase 2, and future phases."""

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

# Active collections initialized at startup (cms_plans remains reserved for Phase 3+).
ACTIVE_COLLECTIONS: tuple[CollectionName, ...] = (
    *PHASE_1_COLLECTIONS,
    *PHASE_2_COLLECTIONS,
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
