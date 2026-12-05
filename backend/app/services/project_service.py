"""Project lifecycle service enforcing organization-level isolation."""

import uuid
from typing import Any

from app.core.constants import AuditAction, WorkflowStatus
from app.core.exceptions import ResourceNotFoundError
from app.database.repositories.project_repository import ProjectRepository
from app.database.repositories.thread_repository import ThreadRepository
from app.schemas.project import ProjectCreateRequest, ProjectListResponse, ProjectResponse
from app.services.llm_service import classify_inputs_deterministically


class ProjectService:
    """Manages CMS generation projects scoped strictly to an organization."""

    def __init__(
        self,
        project_repo: ProjectRepository,
        thread_repo: ThreadRepository | None = None,
    ) -> None:
        self._projects = project_repo
        self._threads = thread_repo

    async def create_project(
        self,
        payload: ProjectCreateRequest,
        *,
        user_id: str,
        organization_id: str,
    ) -> ProjectResponse:
        project_id = f"proj_{uuid.uuid4().hex[:12]}"

        input_mode = None
        if any(
            [
                payload.website_url,
                payload.sitemap_url,
                payload.frontend_repository_url,
                payload.backend_repository_url,
            ]
        ):
            classified = classify_inputs_deterministically(
                {
                    "website_url": payload.website_url,
                    "sitemap_url": payload.sitemap_url,
                    "frontend_repository_url": payload.frontend_repository_url,
                    "backend_repository_url": payload.backend_repository_url,
                }
            )
            input_mode = classified.input_mode.value

        doc = await self._projects.create(
            {
                "project_id": project_id,
                "organization_id": organization_id,
                "user_id": user_id,
                "name": payload.name.strip(),
                "description": payload.description,
                "input_mode": input_mode,
                "website_url": payload.website_url,
                "sitemap_url": payload.sitemap_url,
                "frontend_repository_url": payload.frontend_repository_url,
                "backend_repository_url": payload.backend_repository_url,
                "deployment_preferences": payload.deployment_preferences.model_dump(),
                "latest_thread_id": None,
                "status": WorkflowStatus.PENDING.value,
                "workflow_status": WorkflowStatus.PENDING.value,
            }
        )

        if self._threads is not None:
            await self._threads.append_audit_log(
                {
                    "audit_id": f"aud_{uuid.uuid4().hex[:12]}",
                    "organization_id": organization_id,
                    "user_id": user_id,
                    "project_id": project_id,
                    "action": AuditAction.PROJECT_CREATED.value,
                    "details": {"name": payload.name.strip(), "input_mode": input_mode},
                }
            )

        return self._to_response(doc)

    async def list_projects(
        self,
        *,
        organization_id: str,
        limit: int = 50,
        skip: int = 0,
    ) -> ProjectListResponse:
        docs, total = await self._projects.list_by_organization(
            organization_id, limit=limit, skip=skip
        )
        return ProjectListResponse(
            items=[self._to_response(d) for d in docs],
            total=total,
        )

    async def get_project(
        self,
        project_id: str,
        *,
        organization_id: str,
    ) -> ProjectResponse:
        doc = await self._projects.get_by_id(project_id, organization_id)
        if doc is None:
            raise ResourceNotFoundError(f"Project '{project_id}' was not found")
        return self._to_response(doc)

    @staticmethod
    def _to_response(doc: dict[str, Any]) -> ProjectResponse:
        return ProjectResponse(
            project_id=doc["project_id"],
            organization_id=doc["organization_id"],
            user_id=doc["user_id"],
            name=doc["name"],
            description=doc.get("description"),
            input_mode=doc.get("input_mode"),
            website_url=doc.get("website_url"),
            sitemap_url=doc.get("sitemap_url"),
            frontend_repository_url=doc.get("frontend_repository_url"),
            backend_repository_url=doc.get("backend_repository_url"),
            deployment_preferences=doc.get("deployment_preferences") or {},
            latest_thread_id=doc.get("latest_thread_id"),
            status=WorkflowStatus(doc.get("status", WorkflowStatus.PENDING.value)),
            created_at=doc["created_at"],
            updated_at=doc["updated_at"],
        )
