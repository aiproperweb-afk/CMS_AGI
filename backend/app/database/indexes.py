"""MongoDB Atlas index definitions for Phase 1 and Phase 2 collections."""

from typing import Any

from pymongo import ASCENDING, DESCENDING, IndexModel

from app.core.constants import CollectionName
from app.core.logging import get_logger

logger = get_logger(__name__)


def get_phase1_index_specs() -> dict[CollectionName, list[IndexModel]]:
    """Return IndexModel specifications for Phase 1 collections."""
    return {
        CollectionName.USERS: [
            IndexModel([("user_id", ASCENDING)], unique=True, name="uq_users_user_id"),
            IndexModel([("email", ASCENDING)], unique=True, name="uq_users_email"),
            IndexModel([("organization_id", ASCENDING)], name="idx_users_organization_id"),
            IndexModel([("created_at", DESCENDING)], name="idx_users_created_at"),
        ],
        CollectionName.ORGANIZATIONS: [
            IndexModel(
                [("organization_id", ASCENDING)],
                unique=True,
                name="uq_orgs_organization_id",
            ),
            IndexModel([("slug", ASCENDING)], unique=True, name="uq_orgs_slug"),
            IndexModel([("created_at", DESCENDING)], name="idx_orgs_created_at"),
        ],
        CollectionName.PROJECTS: [
            IndexModel([("project_id", ASCENDING)], unique=True, name="uq_projects_project_id"),
            IndexModel(
                [("organization_id", ASCENDING), ("created_at", DESCENDING)],
                name="idx_projects_org_created",
            ),
            IndexModel(
                [("organization_id", ASCENDING), ("user_id", ASCENDING)],
                name="idx_projects_org_user",
            ),
            IndexModel([("workflow_status", ASCENDING)], name="idx_projects_workflow_status"),
        ],
        CollectionName.AGENT_THREADS: [
            IndexModel([("thread_id", ASCENDING)], unique=True, name="uq_threads_thread_id"),
            IndexModel(
                [("organization_id", ASCENDING), ("user_id", ASCENDING)],
                name="idx_threads_org_user",
            ),
            IndexModel([("project_id", ASCENDING)], name="idx_threads_project_id"),
            IndexModel([("workflow_status", ASCENDING)], name="idx_threads_workflow_status"),
            IndexModel([("created_at", DESCENDING)], name="idx_threads_created_at"),
        ],
        CollectionName.AGENT_CHECKPOINTS: [
            IndexModel([("thread_id", ASCENDING)], name="idx_checkpoints_thread_id"),
            IndexModel(
                [("thread_id", ASCENDING), ("checkpoint_ns", ASCENDING), ("checkpoint_id", DESCENDING)],
                unique=True,
                name="uq_checkpoints_thread_ns_id",
            ),
        ],
        CollectionName.APPROVALS: [
            IndexModel([("approval_id", ASCENDING)], unique=True, name="uq_approvals_approval_id"),
            IndexModel(
                [("organization_id", ASCENDING), ("thread_id", ASCENDING)],
                name="idx_approvals_org_thread",
            ),
            IndexModel([("project_id", ASCENDING)], name="idx_approvals_project_id"),
            IndexModel([("created_at", DESCENDING)], name="idx_approvals_created_at"),
        ],
        CollectionName.EXECUTION_LOGS: [
            IndexModel([("thread_id", ASCENDING), ("created_at", ASCENDING)], name="idx_exec_thread_created"),
            IndexModel([("organization_id", ASCENDING)], name="idx_exec_organization_id"),
            IndexModel([("project_id", ASCENDING)], name="idx_exec_project_id"),
        ],
        CollectionName.AUDIT_LOGS: [
            IndexModel([("organization_id", ASCENDING), ("created_at", DESCENDING)], name="idx_audit_org_created"),
            IndexModel([("user_id", ASCENDING)], name="idx_audit_user_id"),
            IndexModel([("thread_id", ASCENDING)], name="idx_audit_thread_id"),
            IndexModel([("created_at", DESCENDING)], name="idx_audit_created_at"),
        ],
    }


def get_phase2_index_specs() -> dict[CollectionName, list[IndexModel]]:
    """Return IndexModel specifications for Phase 2 analysis and SiteModel collections."""
    return {
        CollectionName.SITE_ANALYSES: [
            IndexModel([("analysis_id", ASCENDING)], unique=True, name="uq_site_analyses_analysis_id"),
            IndexModel(
                [("organization_id", ASCENDING), ("thread_id", ASCENDING)],
                name="idx_site_analyses_org_thread",
            ),
            IndexModel(
                [("organization_id", ASCENDING), ("project_id", ASCENDING)],
                name="idx_site_analyses_org_project",
            ),
            IndexModel([("created_at", DESCENDING)], name="idx_site_analyses_created_at"),
        ],
        CollectionName.SITE_MODELS: [
            IndexModel([("site_model_id", ASCENDING)], unique=True, name="uq_site_models_site_model_id"),
            IndexModel(
                [("organization_id", ASCENDING), ("analysis_id", ASCENDING)],
                unique=True,
                name="uq_site_models_org_analysis",
            ),
            IndexModel(
                [("organization_id", ASCENDING), ("project_id", ASCENDING)],
                name="idx_site_models_org_project",
            ),
            IndexModel([("created_at", DESCENDING)], name="idx_site_models_created_at"),
        ],
        CollectionName.SITE_ROUTES: [
            IndexModel([("route_id", ASCENDING)], unique=True, name="uq_site_routes_route_id"),
            IndexModel(
                [("analysis_id", ASCENDING), ("canonical_url", ASCENDING)],
                unique=True,
                name="uq_site_routes_analysis_url",
            ),
            IndexModel(
                [("organization_id", ASCENDING), ("analysis_id", ASCENDING), ("crawl_status", ASCENDING)],
                name="idx_site_routes_org_analysis_status",
            ),
        ],
        CollectionName.SITE_PAGES: [
            IndexModel([("page_id", ASCENDING)], unique=True, name="uq_site_pages_page_id"),
            IndexModel(
                [("analysis_id", ASCENDING), ("canonical_url", ASCENDING)],
                unique=True,
                name="uq_site_pages_analysis_url",
            ),
            IndexModel(
                [("organization_id", ASCENDING), ("analysis_id", ASCENDING), ("page_type", ASCENDING)],
                name="idx_site_pages_org_analysis_type",
            ),
        ],
        CollectionName.REPOSITORY_ANALYSES: [
            IndexModel(
                [("repo_analysis_id", ASCENDING)],
                unique=True,
                name="uq_repo_analyses_id",
            ),
            IndexModel(
                [("organization_id", ASCENDING), ("analysis_id", ASCENDING), ("role", ASCENDING)],
                unique=True,
                name="uq_repo_analyses_org_analysis_role",
            ),
        ],
        CollectionName.ANALYSIS_ARTIFACTS: [
            IndexModel([("artifact_id", ASCENDING)], unique=True, name="uq_analysis_artifacts_id"),
            IndexModel(
                [("organization_id", ASCENDING), ("analysis_id", ASCENDING)],
                name="idx_analysis_artifacts_org_analysis",
            ),
            IndexModel(
                [("expires_at", ASCENDING)],
                expireAfterSeconds=0,
                name="ttl_analysis_artifacts_expires_at",
            ),
        ],
    }


def get_phase3_index_specs() -> dict[CollectionName, list[IndexModel]]:
    """Return IndexModel specifications for Phase 3 CMSPlan and CMS runtime collections."""
    return {
        CollectionName.CMS_PLANS: [
            IndexModel([("cms_plan_id", ASCENDING)], unique=True, name="uq_cms_plans_plan_id"),
            IndexModel(
                [("organization_id", ASCENDING), ("project_id", ASCENDING), ("plan_version", DESCENDING)],
                name="idx_cms_plans_org_project_ver",
            ),
            IndexModel([("thread_id", ASCENDING)], name="idx_cms_plans_thread_id"),
        ],
        CollectionName.CMS_PAGES: [
            IndexModel([("page_id", ASCENDING)], unique=True, name="uq_cms_pages_page_id"),
            IndexModel(
                [("organization_id", ASCENDING), ("project_id", ASCENDING), ("route", ASCENDING)],
                unique=True,
                name="uq_cms_pages_org_project_route",
            ),
            IndexModel([("status", ASCENDING)], name="idx_cms_pages_status"),
        ],
        CollectionName.CMS_PAGE_VERSIONS: [
            IndexModel([("version_id", ASCENDING)], unique=True, name="uq_cms_page_versions_id"),
            IndexModel(
                [("organization_id", ASCENDING), ("page_id", ASCENDING), ("version_number", DESCENDING)],
                unique=True,
                name="uq_cms_page_versions_page_ver",
            ),
        ],
        CollectionName.CMS_COLLECTION_ITEMS: [
            IndexModel([("item_id", ASCENDING)], unique=True, name="uq_cms_collection_items_id"),
            IndexModel(
                [("organization_id", ASCENDING), ("project_id", ASCENDING), ("collection_name", ASCENDING)],
                name="idx_cms_items_org_project_col",
            ),
            IndexModel([("status", ASCENDING)], name="idx_cms_items_status"),
        ],
        CollectionName.CMS_MEDIA: [
            IndexModel([("media_id", ASCENDING)], unique=True, name="uq_cms_media_id"),
            IndexModel(
                [("organization_id", ASCENDING), ("project_id", ASCENDING), ("created_at", DESCENDING)],
                name="idx_cms_media_org_project",
            ),
        ],
        CollectionName.CMS_SETTINGS: [
            IndexModel([("settings_id", ASCENDING)], unique=True, name="uq_cms_settings_id"),
            IndexModel(
                [("organization_id", ASCENDING), ("project_id", ASCENDING)],
                unique=True,
                name="uq_cms_settings_org_project",
            ),
        ],
        CollectionName.CMS_GENERATION_RUNS: [
            IndexModel([("generation_id", ASCENDING)], unique=True, name="uq_cms_gen_runs_id"),
            IndexModel(
                [("organization_id", ASCENDING), ("project_id", ASCENDING), ("created_at", DESCENDING)],
                name="idx_cms_gen_runs_org_project",
            ),
        ],
    }


async def ensure_active_indexes(
    db: Any,
    specs: dict[CollectionName, list[IndexModel]] | None = None,
) -> dict[str, list[str]]:
    """Create Phase 1 + Phase 2 + Phase 3 indexes idempotently."""
    target_specs = specs or {
        **get_phase1_index_specs(),
        **get_phase2_index_specs(),
        **get_phase3_index_specs(),
    }
    results: dict[str, list[str]] = {}

    for collection_enum, indexes in target_specs.items():
        collection = db[collection_enum.value]
        created_names = await collection.create_indexes(indexes)
        results[collection_enum.value] = list(created_names)
        logger.info(
            "Ensured MongoDB indexes",
            extra={"extra_fields": {"collection": collection_enum.value, "indexes": created_names}},
        )

    return results


async def ensure_phase1_indexes(db: Any) -> dict[str, list[str]]:
    """Create Phase 1 indexes (retained for backward compatibility)."""
    return await ensure_active_indexes(db, specs=get_phase1_index_specs())
