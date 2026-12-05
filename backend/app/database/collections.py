"""MongoDB collection definitions and active Phase 1 + Phase 2 collection initialization."""

from typing import Any

from app.core.constants import ACTIVE_COLLECTIONS, PHASE_1_COLLECTIONS, CollectionName
from app.core.logging import get_logger

logger = get_logger(__name__)

COLLECTION_PURPOSES: dict[CollectionName, str] = {
    CollectionName.USERS: "Registered platform users with organization membership and role.",
    CollectionName.ORGANIZATIONS: "Multi-tenant organizations enforcing data isolation.",
    CollectionName.PROJECTS: "CMS generation projects scoped to an organization.",
    CollectionName.AGENT_THREADS: "LangGraph workflow execution threads and metadata.",
    CollectionName.AGENT_CHECKPOINTS: "LangGraph MongoDB checkpointer state snapshots.",
    CollectionName.SITE_ANALYSES: "Phase 2 website and repository analysis orchestration runs.",
    CollectionName.SITE_MODELS: "Phase 2 unified semantic SiteModel documents consumed by Phase 3.",
    CollectionName.SITE_ROUTES: "Phase 2 discovered/canonicalized website routes and crawl states.",
    CollectionName.SITE_PAGES: "Phase 2 per-page extracted DOM structure and AI classifications.",
    CollectionName.REPOSITORY_ANALYSES: "Phase 2 frontend & backend repository inspection findings.",
    CollectionName.ANALYSIS_ARTIFACTS: "Phase 2 screenshot and report artifact metadata.",
    CollectionName.CMS_PLANS: "Phase 3 validated website-specific CMS architecture plans.",
    CollectionName.CMS_PAGES: "Phase 3 draft and published Puck page documents.",
    CollectionName.CMS_PAGE_VERSIONS: "Phase 3 immutable page version snapshots for restoration.",
    CollectionName.CMS_COLLECTION_ITEMS: "Phase 3 dynamic content collection items (draft & published).",
    CollectionName.CMS_MEDIA: "Phase 3 media metadata and Hostinger CDN references.",
    CollectionName.CMS_SETTINGS: "Phase 3 website-specific navigation, footer, and global branding settings.",
    CollectionName.CMS_GENERATION_RUNS: "Phase 3 generated Puck/backend/repo artifact manifests and audit trail.",
    CollectionName.APPROVALS: "Human-in-the-loop approval requests and decisions.",
    CollectionName.EXECUTION_LOGS: "Structured per-node agent execution logs.",
    CollectionName.AUDIT_LOGS: "Immutable security, authorization, and lifecycle audit trail.",
}


async def initialize_active_collections(
    db: Any,
    collections: tuple[CollectionName, ...] = ACTIVE_COLLECTIONS,
) -> list[str]:
    """Ensure all active Phase 1 + Phase 2 collections exist in MongoDB Atlas."""
    existing = set(await db.list_collection_names())
    created: list[str] = []

    for collection_enum in collections:
        name = collection_enum.value
        if name not in existing:
            await db.create_collection(name)
            created.append(name)
            logger.info("Created MongoDB collection", extra={"extra_fields": {"collection": name}})

    return created


async def initialize_phase1_collections(db: Any) -> list[str]:
    """Ensure Phase 1 collections exist (retained for backward compatibility)."""
    return await initialize_active_collections(db, collections=PHASE_1_COLLECTIONS)
