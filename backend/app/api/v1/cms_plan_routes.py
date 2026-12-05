"""Phase 3 CMSPlan generation, validation, human approval, and artifact endpoints."""

from typing import Any

from fastapi import APIRouter, Depends, status

from app.api.deps import enforce_rate_limit, get_cms_plan_orchestrator, get_current_user
from app.schemas.cms_plan import CMSPlan
from app.schemas.cms_runtime import CMSPlanApprovalRequest
from app.schemas.response import APIResponse
from app.services.cms_plan_orchestrator import CMSPlanOrchestratorService

router = APIRouter(prefix="/cms", tags=["Phase 3 CMS Planning"])


@router.post(
    "/projects/{project_id}/plan",
    response_model=APIResponse[CMSPlan],
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_rate_limit)],
)
async def generate_cms_plan(
    project_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    orchestrator: CMSPlanOrchestratorService = Depends(get_cms_plan_orchestrator),
) -> APIResponse[CMSPlan]:
    """Derive and validate a website-specific CMSPlan from the project's SiteModel."""
    plan = await orchestrator.start_planning(project_id=project_id, user=current_user)
    return APIResponse(message="CMSPlan generated and awaiting human approval", data=plan)


@router.get("/projects/{project_id}/plan", response_model=APIResponse[CMSPlan])
async def get_latest_cms_plan(
    project_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    orchestrator: CMSPlanOrchestratorService = Depends(get_cms_plan_orchestrator),
) -> APIResponse[CMSPlan]:
    """Retrieve the latest CMSPlan for a project."""
    plan = await orchestrator.get_latest_plan(project_id=project_id, user=current_user)
    return APIResponse(data=plan)


@router.post(
    "/plans/{cms_plan_id}/approval",
    response_model=APIResponse[dict[str, Any]],
    dependencies=[Depends(enforce_rate_limit)],
)
async def approve_or_reject_cms_plan(
    cms_plan_id: str,
    payload: CMSPlanApprovalRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    orchestrator: CMSPlanOrchestratorService = Depends(get_cms_plan_orchestrator),
) -> APIResponse[dict[str, Any]]:
    """Approve, reject, or request modifications on an exact CMSPlan version & hash."""
    result = await orchestrator.submit_plan_approval(
        cms_plan_id=cms_plan_id, payload=payload, user=current_user
    )
    return APIResponse(message="CMSPlan decision recorded", data=result)


@router.get(
    "/projects/{project_id}/generated-artifacts",
    response_model=APIResponse[dict[str, Any] | None],
)
async def get_generated_cms_artifacts(
    project_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    orchestrator: CMSPlanOrchestratorService = Depends(get_cms_plan_orchestrator),
) -> APIResponse[dict[str, Any] | None]:
    """Retrieve generated Puck config, shared TSX components, and GitHub branch status."""
    data = await orchestrator.get_generated_artifacts(project_id=project_id, user=current_user)
    return APIResponse(data=data)
