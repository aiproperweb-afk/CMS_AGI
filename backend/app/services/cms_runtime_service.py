"""Runtime CMS service: pages, drafts, publishing, versions, collections, and global settings."""

import copy
import re
import uuid
from typing import Any

from pymongo.errors import DuplicateKeyError

from app.core.constants import AuditAction, CMSPermission, ContentPublishStatus
from app.core.exceptions import (
    AuthorizationError,
    ConflictError,
    ResourceNotFoundError,
    ValidationError,
)
from app.database.repositories.cms_plan_repository import CMSPlanRepository
from app.database.repositories.cms_runtime_repository import CMSRuntimeRepository
from app.database.repositories.project_repository import ProjectRepository
from app.database.repositories.thread_repository import ThreadRepository
from app.schemas.cms_plan import CMSPlan
from app.schemas.cms_runtime import (
    CMSCollectionItemCreateRequest,
    CMSCollectionItemResponse,
    CMSCollectionItemUpdateRequest,
    CMSGlobalSettingsResponse,
    CMSGlobalSettingsUpdateRequest,
    CMSPageCreateRequest,
    CMSPageResponse,
    CMSPageUpdateRequest,
    CMSPageVersionResponse,
    CMSPublicPageResponse,
    CMSWorkspaceSummary,
)
from app.services.cms_plan_validator import assert_cms_permission
from app.services.media_service import MediaService
from app.utils.serializers import utc_now

ROUTE_RE = re.compile(r"^/[A-Za-z0-9\-_./]*$")


class CMSRuntimeService:
    """Organization- & project-isolated CMS runtime backend enforcing RBAC and draft/publish separation."""

    def __init__(
        self,
        *,
        runtime_repo: CMSRuntimeRepository,
        plan_repo: CMSPlanRepository,
        project_repo: ProjectRepository,
        thread_repo: ThreadRepository,
        media_service: MediaService,
    ) -> None:
        self._runtime = runtime_repo
        self._plans = plan_repo
        self._projects = project_repo
        self._threads = thread_repo
        self._media = media_service

    async def _require_project(self, project_id: str, organization_id: str) -> dict[str, Any]:
        project = await self._projects.get_by_id(project_id, organization_id)
        if project is None:
            unscoped = await self._projects.collection.find_one({"project_id": project_id})
            if unscoped is not None:
                raise AuthorizationError("You do not have access to this organization's project")
            raise ResourceNotFoundError(f"Project '{project_id}' was not found")
        return project

    async def _runtime_plan(self, project_id: str, organization_id: str) -> CMSPlan | None:
        """The plan that governs runtime validation: the approved one when there is one."""
        doc = await self._plans.get_latest_approved_plan_for_project(
            project_id, organization_id
        ) or await self._plans.get_latest_plan_for_project(project_id, organization_id)
        return CMSPlan(**doc) if doc else None

    async def _audit(
        self,
        *,
        action: AuditAction,
        organization_id: str,
        user_id: str,
        project_id: str,
        details: dict[str, Any],
    ) -> None:
        await self._threads.append_audit_log(
            {
                "audit_id": f"aud_{uuid.uuid4().hex[:12]}",
                "organization_id": organization_id,
                "user_id": user_id,
                "project_id": project_id,
                "action": action.value,
                "details": details,
            }
        )

    async def get_workspace_summary(
        self, *, project_id: str, user: dict[str, Any]
    ) -> CMSWorkspaceSummary:
        assert_cms_permission(user, CMSPermission.VIEW_CONTENT)
        org_id = user["organization_id"]
        await self._require_project(project_id, org_id)

        plan_doc = await self._plans.get_latest_plan_for_project(project_id, org_id)
        pages = await self._runtime.list_pages(project_id, org_id, limit=500)
        media_items = await self._runtime.list_media(project_id, org_id, limit=500)

        collections = plan_doc.get("content_models", []) if plan_doc else []
        total_items = 0
        for col in collections:
            cname = col.get("collection_name")
            if cname:
                items = await self._runtime.list_collection_items(
                    project_id, org_id, cname, limit=500
                )
                total_items += len(items)

        published_pages = sum(
            1 for p in pages if p.get("status") == ContentPublishStatus.PUBLISHED.value
        )
        draft_pages = len(pages) - published_pages

        return CMSWorkspaceSummary(
            project_id=project_id,
            organization_id=org_id,
            cms_plan_id=plan_doc.get("cms_plan_id") if plan_doc else None,
            plan_status=plan_doc.get("status") if plan_doc else None,
            plan_version=plan_doc.get("plan_version") if plan_doc else None,
            total_pages=len(pages),
            draft_pages=draft_pages,
            published_pages=published_pages,
            total_collections=len(collections),
            total_collection_items=total_items,
            total_media=len(media_items),
        )

    async def list_pages(self, *, project_id: str, user: dict[str, Any]) -> list[CMSPageResponse]:
        assert_cms_permission(user, CMSPermission.VIEW_CONTENT)
        org_id = user["organization_id"]
        await self._require_project(project_id, org_id)
        docs = await self._runtime.list_pages(project_id, org_id)
        return [CMSPageResponse(**d) for d in docs]

    def _validate_puck_data(
        self,
        puck_data: dict[str, Any],
        plan: CMSPlan | None,
    ) -> dict[str, Any]:
        if not isinstance(puck_data, dict):
            raise ValidationError("puck_data must be a JSON object")
        content = puck_data.get("content", [])
        if not isinstance(content, list):
            raise ValidationError("puck_data.content must be an array of blocks")

        allowed_types = (
            {c.puck_component_type for c in plan.components}
            if plan and plan.components
            else None
        )
        for idx, block in enumerate(content):
            if not isinstance(block, dict):
                raise ValidationError(f"puck_data.content[{idx}] must be an object")
            btype = block.get("type")
            if not isinstance(btype, str) or not btype.strip():
                raise ValidationError(f"puck_data.content[{idx}].type is required")
            if allowed_types is not None and btype not in allowed_types:
                raise ValidationError(
                    f"Component type '{btype}' is not in the approved CMSPlan components"
                )
        normalized = copy.deepcopy(puck_data)
        normalized.setdefault("root", {})
        normalized.setdefault("zones", {})
        return normalized

    async def create_page(
        self,
        *,
        project_id: str,
        payload: CMSPageCreateRequest,
        user: dict[str, Any],
    ) -> CMSPageResponse:
        assert_cms_permission(user, CMSPermission.CREATE_CONTENT)
        org_id = user["organization_id"]
        await self._require_project(project_id, org_id)

        route = payload.route.strip()
        if not ROUTE_RE.match(route):
            raise ValidationError(f"Invalid CMS route '{payload.route}'")

        existing = await self._runtime.get_page_by_route(route, project_id, org_id)
        if existing is not None:
            raise ConflictError(f"A CMS page for route '{route}' already exists")

        plan = await self._runtime_plan(project_id, org_id)
        validated_puck = self._validate_puck_data(payload.puck_data, plan)

        page_id = f"pg_{uuid.uuid4().hex[:12]}"
        cms_plan_id = plan.cms_plan_id if plan else "manual"
        page_doc = (
            {
                "page_id": page_id,
                "project_id": project_id,
                "organization_id": org_id,
                "cms_plan_id": cms_plan_id,
                "route": route,
                "title": payload.title.strip(),
                "page_type": payload.page_type,
                "template_name": payload.template_name,
                "status": ContentPublishStatus.DRAFT.value,
                "draft_data": validated_puck,
                "published_data": None,
                "seo_meta": payload.seo_meta,
                "current_version": 1,
                "published_version": None,
                "published_at": None,
            }
        )
        try:
            doc = await self._runtime.insert_page(page_doc)
        except DuplicateKeyError as exc:
            raise ConflictError(f"A CMS page for route '{route}' already exists") from exc
        await self._runtime.create_page_version(
            {
                "version_id": f"ver_{uuid.uuid4().hex[:12]}",
                "page_id": page_id,
                "project_id": project_id,
                "organization_id": org_id,
                "version_number": 1,
                "title": payload.title.strip(),
                "puck_data": validated_puck,
                "seo_meta": payload.seo_meta,
                "created_by": user["user_id"],
                "change_note": "Created draft page",
            }
        )
        await self._audit(
            action=AuditAction.CMS_PAGE_CREATED,
            organization_id=org_id,
            user_id=user["user_id"],
            project_id=project_id,
            details={"page_id": page_id, "route": route},
        )
        return CMSPageResponse(**doc)

    async def get_page(
        self, *, project_id: str, page_id: str, user: dict[str, Any]
    ) -> CMSPageResponse:
        assert_cms_permission(user, CMSPermission.VIEW_CONTENT)
        org_id = user["organization_id"]
        await self._require_project(project_id, org_id)
        doc = await self._runtime.get_page(page_id, project_id, org_id)
        if doc is None:
            raise ResourceNotFoundError(f"CMS page '{page_id}' was not found")
        return CMSPageResponse(**doc)

    async def update_page_draft(
        self,
        *,
        project_id: str,
        page_id: str,
        payload: CMSPageUpdateRequest,
        user: dict[str, Any],
    ) -> CMSPageResponse:
        """Save draft edits cleanly without altering published_data."""
        assert_cms_permission(user, CMSPermission.EDIT_CONTENT)
        org_id = user["organization_id"]
        await self._require_project(project_id, org_id)

        existing = await self._runtime.get_page(page_id, project_id, org_id)
        if existing is None:
            raise ResourceNotFoundError(f"CMS page '{page_id}' was not found")

        plan = await self._runtime_plan(project_id, org_id)

        next_title = payload.title.strip() if payload.title else existing["title"]
        next_draft = (
            self._validate_puck_data(payload.puck_data, plan)
            if payload.puck_data is not None
            else existing["draft_data"]
        )
        next_seo = payload.seo_meta if payload.seo_meta is not None else existing.get("seo_meta", {})
        next_version = int(existing.get("current_version", 1)) + 1

        # Note: published_data & published_version stay UNCHANGED until explicit publish!
        updated = await self._runtime.update_page(
            page_id,
            project_id,
            org_id,
            {
                "title": next_title,
                "draft_data": next_draft,
                "seo_meta": next_seo,
                "current_version": next_version,
            },
            expected_version=int(existing.get("current_version", 1)),
        )
        if updated is None:
            raise ConflictError("The page was changed by someone else; reload it and try again.")
        await self._runtime.create_page_version(
            {
                "version_id": f"ver_{uuid.uuid4().hex[:12]}",
                "page_id": page_id,
                "project_id": project_id,
                "organization_id": org_id,
                "version_number": next_version,
                "title": next_title,
                "puck_data": next_draft,
                "seo_meta": next_seo,
                "created_by": user["user_id"],
                "change_note": payload.change_note or f"Draft update v{next_version}",
            }
        )
        await self._audit(
            action=AuditAction.CMS_PAGE_UPDATED,
            organization_id=org_id,
            user_id=user["user_id"],
            project_id=project_id,
            details={"page_id": page_id, "version": next_version},
        )
        return CMSPageResponse(**updated)

    async def publish_page(
        self, *, project_id: str, page_id: str, user: dict[str, Any]
    ) -> CMSPageResponse:
        assert_cms_permission(user, CMSPermission.PUBLISH_CONTENT)
        org_id = user["organization_id"]
        await self._require_project(project_id, org_id)

        existing = await self._runtime.get_page(page_id, project_id, org_id)
        if existing is None:
            raise ResourceNotFoundError(f"CMS page '{page_id}' was not found")

        updated = await self._runtime.update_page(
            page_id,
            project_id,
            org_id,
            {
                "status": ContentPublishStatus.PUBLISHED.value,
                "published_data": copy.deepcopy(existing["draft_data"]),
                "published_title": existing["title"],
                "published_seo_meta": copy.deepcopy(existing.get("seo_meta", {})),
                "published_version": existing["current_version"],
                "published_at": utc_now(),
            },
            expected_version=int(existing.get("current_version", 1)),
        )
        if updated is None:
            raise ConflictError("The page was changed by someone else; reload it and try again.")
        await self._audit(
            action=AuditAction.CMS_PAGE_PUBLISHED,
            organization_id=org_id,
            user_id=user["user_id"],
            project_id=project_id,
            details={"page_id": page_id, "published_version": existing["current_version"]},
        )
        return CMSPageResponse(**updated)

    async def unpublish_page(
        self, *, project_id: str, page_id: str, user: dict[str, Any]
    ) -> CMSPageResponse:
        assert_cms_permission(user, CMSPermission.PUBLISH_CONTENT)
        org_id = user["organization_id"]
        await self._require_project(project_id, org_id)

        existing = await self._runtime.get_page(page_id, project_id, org_id)
        if existing is None:
            raise ResourceNotFoundError(f"CMS page '{page_id}' was not found")

        updated = await self._runtime.update_page(
            page_id,
            project_id,
            org_id,
            {
                "status": ContentPublishStatus.DRAFT.value,
                "published_data": None,
                "published_title": None,
                "published_seo_meta": None,
                "published_version": None,
                "published_at": None,
            },
        )
        assert updated is not None
        await self._audit(
            action=AuditAction.CMS_PAGE_UNPUBLISHED,
            organization_id=org_id,
            user_id=user["user_id"],
            project_id=project_id,
            details={"page_id": page_id},
        )
        return CMSPageResponse(**updated)

    async def list_page_versions(
        self, *, project_id: str, page_id: str, user: dict[str, Any]
    ) -> list[CMSPageVersionResponse]:
        assert_cms_permission(user, CMSPermission.VIEW_CONTENT)
        org_id = user["organization_id"]
        await self._require_project(project_id, org_id)
        docs = await self._runtime.list_page_versions(page_id, project_id, org_id)
        return [CMSPageVersionResponse(**d) for d in docs]

    async def restore_page_version(
        self,
        *,
        project_id: str,
        page_id: str,
        version_number: int,
        user: dict[str, Any],
    ) -> CMSPageResponse:
        assert_cms_permission(user, CMSPermission.EDIT_CONTENT)
        org_id = user["organization_id"]
        await self._require_project(project_id, org_id)

        existing = await self._runtime.get_page(page_id, project_id, org_id)
        if existing is None:
            raise ResourceNotFoundError(f"CMS page '{page_id}' was not found")

        snapshot = await self._runtime.get_page_version(
            page_id, version_number, project_id, org_id
        )
        if snapshot is None:
            raise ResourceNotFoundError(
                f"Version {version_number} for page '{page_id}' was not found"
            )

        next_version = int(existing.get("current_version", 1)) + 1
        updated = await self._runtime.update_page(
            page_id,
            project_id,
            org_id,
            {
                "title": snapshot["title"],
                "draft_data": copy.deepcopy(snapshot["puck_data"]),
                "seo_meta": copy.deepcopy(snapshot.get("seo_meta", {})),
                "current_version": next_version,
            },
            expected_version=int(existing.get("current_version", 1)),
        )
        if updated is None:
            raise ConflictError("The page was changed by someone else; reload it and try again.")
        await self._runtime.create_page_version(
            {
                "version_id": f"ver_{uuid.uuid4().hex[:12]}",
                "page_id": page_id,
                "project_id": project_id,
                "organization_id": org_id,
                "version_number": next_version,
                "title": snapshot["title"],
                "puck_data": copy.deepcopy(snapshot["puck_data"]),
                "seo_meta": copy.deepcopy(snapshot.get("seo_meta", {})),
                "created_by": user["user_id"],
                "change_note": f"Restored draft from version {version_number}",
            }
        )
        await self._audit(
            action=AuditAction.CMS_PAGE_RESTORED,
            organization_id=org_id,
            user_id=user["user_id"],
            project_id=project_id,
            details={"page_id": page_id, "restored_from": version_number, "new_version": next_version},
        )
        return CMSPageResponse(**updated)

    async def get_public_page(
        self,
        *,
        project_id: str,
        route: str,
        organization_id: str,
    ) -> CMSPublicPageResponse:
        """Strictly return ONLY published page payloads; drafts never leak publicly."""
        doc = await self._runtime.get_published_page_by_route(route, project_id, organization_id)
        if doc is None or not doc.get("published_data"):
            raise ResourceNotFoundError(f"Published page for route '{route}' was not found")

        title = doc.get("published_title")
        seo_meta = doc.get("published_seo_meta")
        if title is None:
            # Published before title/SEO were snapshotted: read them from the published version.
            snapshot = await self._runtime.get_page_version(
                doc["page_id"], int(doc.get("published_version") or 1), project_id, organization_id
            )
            if snapshot is None:
                raise ResourceNotFoundError(f"Published page for route '{route}' was not found")
            title, seo_meta = snapshot["title"], snapshot.get("seo_meta", {})

        return CMSPublicPageResponse(
            page_id=doc["page_id"],
            project_id=doc["project_id"],
            route=doc["route"],
            title=title,
            page_type=doc["page_type"],
            published_data=doc["published_data"],
            seo_meta=seo_meta or {},
            published_version=int(doc.get("published_version") or 1),
            published_at=doc.get("published_at"),
        )

    async def _validate_collection_item_data(
        self,
        *,
        project_id: str,
        organization_id: str,
        collection_name: str,
        data: dict[str, Any],
        slug: str | None,
    ) -> None:
        plan = await self._runtime_plan(project_id, organization_id)
        if plan is None:
            return
        model_spec = next(
            (m for m in plan.content_models if m.collection_name == collection_name),
            None,
        )
        if model_spec is None:
            raise ValidationError(
                f"Collection '{collection_name}' is not defined in this project's CMSPlan"
            )
        if model_spec.slug_required and not (slug or data.get("slug")):
            raise ValidationError(f"Collection '{collection_name}' requires a slug")
        for field in model_spec.fields:
            val = slug if field.name == "slug" and data.get("slug") in (None, "") else data.get(field.name)
            if field.required and (val is None or val == ""):
                raise ValidationError(
                    f"Required field '{field.name}' is missing for collection '{collection_name}'"
                )
            if val is not None:
                if field.field_type == "boolean" and not isinstance(val, bool):
                    raise ValidationError(f"Field '{field.name}' must be a boolean")
                if field.field_type == "number" and not isinstance(val, (int, float)):
                    raise ValidationError(f"Field '{field.name}' must be numeric")
                if field.field_type == "array" and not isinstance(val, list):
                    raise ValidationError(f"Field '{field.name}' must be an array")

    async def list_collection_items(
        self,
        *,
        project_id: str,
        collection_name: str,
        user: dict[str, Any],
    ) -> list[CMSCollectionItemResponse]:
        assert_cms_permission(user, CMSPermission.VIEW_CONTENT)
        org_id = user["organization_id"]
        await self._require_project(project_id, org_id)
        docs = await self._runtime.list_collection_items(project_id, org_id, collection_name)
        return [CMSCollectionItemResponse(**d) for d in docs]

    async def create_collection_item(
        self,
        *,
        project_id: str,
        collection_name: str,
        payload: CMSCollectionItemCreateRequest,
        user: dict[str, Any],
    ) -> CMSCollectionItemResponse:
        assert_cms_permission(user, CMSPermission.CREATE_CONTENT)
        if payload.publish:
            assert_cms_permission(user, CMSPermission.PUBLISH_CONTENT)
        org_id = user["organization_id"]
        await self._require_project(project_id, org_id)
        await self._validate_collection_item_data(
            project_id=project_id,
            organization_id=org_id,
            collection_name=collection_name,
            data=payload.data,
            slug=payload.slug,
        )

        item_id = f"itm_{uuid.uuid4().hex[:12]}"
        status_val = (
            ContentPublishStatus.PUBLISHED.value
            if payload.publish
            else ContentPublishStatus.DRAFT.value
        )
        doc = await self._runtime.create_collection_item(
            {
                "item_id": item_id,
                "project_id": project_id,
                "organization_id": org_id,
                "collection_name": collection_name,
                "slug": payload.slug or payload.data.get("slug"),
                "status": status_val,
                "draft_data": payload.data,
                "published_data": copy.deepcopy(payload.data) if payload.publish else None,
                "created_by": user["user_id"],
            }
        )
        await self._audit(
            action=AuditAction.CMS_COLLECTION_ITEM_MUTATED,
            organization_id=org_id,
            user_id=user["user_id"],
            project_id=project_id,
            details={"operation": "create", "collection": collection_name, "item_id": item_id},
        )
        return CMSCollectionItemResponse(**doc)

    async def update_collection_item(
        self,
        *,
        project_id: str,
        collection_name: str,
        item_id: str,
        payload: CMSCollectionItemUpdateRequest,
        user: dict[str, Any],
    ) -> CMSCollectionItemResponse:
        assert_cms_permission(user, CMSPermission.EDIT_CONTENT)
        org_id = user["organization_id"]
        await self._require_project(project_id, org_id)
        existing = await self._runtime.get_collection_item(item_id, project_id, org_id)
        if existing is None or existing.get("collection_name") != collection_name:
            raise ResourceNotFoundError(f"Collection item '{item_id}' was not found")

        await self._validate_collection_item_data(
            project_id=project_id,
            organization_id=org_id,
            collection_name=collection_name,
            data=payload.data,
            slug=payload.slug or existing.get("slug"),
        )
        updated = await self._runtime.update_collection_item(
            item_id,
            project_id,
            org_id,
            {
                "draft_data": payload.data,
                "slug": payload.slug if payload.slug is not None else existing.get("slug"),
            },
        )
        assert updated is not None
        await self._audit(
            action=AuditAction.CMS_COLLECTION_ITEM_MUTATED,
            organization_id=org_id,
            user_id=user["user_id"],
            project_id=project_id,
            details={"operation": "update", "collection": collection_name, "item_id": item_id},
        )
        return CMSCollectionItemResponse(**updated)

    async def publish_collection_item(
        self,
        *,
        project_id: str,
        collection_name: str,
        item_id: str,
        user: dict[str, Any],
    ) -> CMSCollectionItemResponse:
        assert_cms_permission(user, CMSPermission.PUBLISH_CONTENT)
        org_id = user["organization_id"]
        await self._require_project(project_id, org_id)
        existing = await self._runtime.get_collection_item(item_id, project_id, org_id)
        if existing is None or existing.get("collection_name") != collection_name:
            raise ResourceNotFoundError(f"Collection item '{item_id}' was not found")

        updated = await self._runtime.update_collection_item(
            item_id,
            project_id,
            org_id,
            {
                "status": ContentPublishStatus.PUBLISHED.value,
                "published_data": copy.deepcopy(existing["draft_data"]),
            },
        )
        assert updated is not None
        await self._audit(
            action=AuditAction.CMS_COLLECTION_ITEM_MUTATED,
            organization_id=org_id,
            user_id=user["user_id"],
            project_id=project_id,
            details={"operation": "publish", "collection": collection_name, "item_id": item_id},
        )
        return CMSCollectionItemResponse(**updated)

    async def delete_collection_item(
        self,
        *,
        project_id: str,
        collection_name: str,
        item_id: str,
        user: dict[str, Any],
    ) -> None:
        assert_cms_permission(user, CMSPermission.DELETE_CONTENT)
        org_id = user["organization_id"]
        await self._require_project(project_id, org_id)
        existing = await self._runtime.get_collection_item(item_id, project_id, org_id)
        if existing is None or existing.get("collection_name") != collection_name:
            raise ResourceNotFoundError(f"Collection item '{item_id}' was not found")
        await self._runtime.delete_collection_item(item_id, project_id, org_id)
        await self._audit(
            action=AuditAction.CMS_COLLECTION_ITEM_MUTATED,
            organization_id=org_id,
            user_id=user["user_id"],
            project_id=project_id,
            details={"operation": "delete", "collection": collection_name, "item_id": item_id},
        )

    async def get_global_settings(
        self, *, project_id: str, user: dict[str, Any]
    ) -> CMSGlobalSettingsResponse:
        assert_cms_permission(user, CMSPermission.VIEW_CONTENT)
        org_id = user["organization_id"]
        project = await self._require_project(project_id, org_id)
        doc = await self._runtime.get_settings(project_id, org_id)
        if doc is None:
            return CMSGlobalSettingsResponse(
                settings_id="pending",
                project_id=project_id,
                organization_id=org_id,
                navigation=[],
                footer_links=[],
                branding={},
                site_title=project.get("name"),
                updated_at=utc_now(),
            )
        return CMSGlobalSettingsResponse(**doc)

    async def update_global_settings(
        self,
        *,
        project_id: str,
        payload: CMSGlobalSettingsUpdateRequest,
        user: dict[str, Any],
    ) -> CMSGlobalSettingsResponse:
        assert_cms_permission(user, CMSPermission.MANAGE_CMS_CONFIG)
        org_id = user["organization_id"]
        await self._require_project(project_id, org_id)
        existing = await self._runtime.get_settings(project_id, org_id)
        doc = await self._runtime.upsert_settings(
            {
                "settings_id": (existing or {}).get("settings_id") or f"set_{uuid.uuid4().hex[:12]}",
                "project_id": project_id,
                "organization_id": org_id,
                "navigation": payload.navigation,
                "footer_links": payload.footer_links,
                "branding": payload.branding,
                "site_title": payload.site_title,
            }
        )
        return CMSGlobalSettingsResponse(**doc)
