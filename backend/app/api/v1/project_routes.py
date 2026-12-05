"""Organization-scoped project management routes."""

from typing import Any

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import enforce_rate_limit, get_current_user, get_project_service
from app.schemas.project import ProjectCreateRequest, ProjectListResponse, ProjectResponse
from app.schemas.response import APIResponse
from app.services.project_service import ProjectService

router = APIRouter(prefix="/projects", tags=["Projects"])


@router.post(
    "",
    response_model=APIResponse[ProjectResponse],
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_rate_limit)],
)
async def create_project(
    payload: ProjectCreateRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    project_service: ProjectService = Depends(get_project_service),
) -> APIResponse[ProjectResponse]:
    """Create a CMS generation project within the caller's organization."""
    project = await project_service.create_project(
        payload,
        user_id=current_user["user_id"],
        organization_id=current_user["organization_id"],
    )
    return APIResponse(message="Project created", data=project)


@router.get("", response_model=APIResponse[ProjectListResponse])
async def list_projects(
    limit: int = Query(default=50, ge=1, le=100),
    skip: int = Query(default=0, ge=0),
    current_user: dict[str, Any] = Depends(get_current_user),
    project_service: ProjectService = Depends(get_project_service),
) -> APIResponse[ProjectListResponse]:
    """List projects belonging to the caller's organization."""
    result = await project_service.list_projects(
        organization_id=current_user["organization_id"],
        limit=limit,
        skip=skip,
    )
    return APIResponse(data=result)


@router.get("/{project_id}", response_model=APIResponse[ProjectResponse])
async def get_project(
    project_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    project_service: ProjectService = Depends(get_project_service),
) -> APIResponse[ProjectResponse]:
    """Retrieve a single authorized project by project_id."""
    project = await project_service.get_project(
        project_id,
        organization_id=current_user["organization_id"],
    )
    return APIResponse(data=project)
