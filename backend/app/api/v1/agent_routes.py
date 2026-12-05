"""LangGraph agent workflow routes for generation, status, pause/resume, approvals, and artifacts."""

from typing import Any

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import enforce_rate_limit, get_agent_service, get_current_user
from app.schemas.approval import ApprovalDecisionRequest, ApprovalRecordResponse
from app.schemas.input import CMSGenerateInput
from app.schemas.response import APIResponse
from app.schemas.workflow import (
    AgentThreadResponse,
    WorkflowArtifactsResponse,
    WorkflowGenerateResponse,
    WorkflowResumeRequest,
)
from app.services.agent_service import AgentService

router = APIRouter(prefix="/agent", tags=["Agent Workflows"])


@router.post(
    "/cms/generate",
    response_model=APIResponse[WorkflowGenerateResponse],
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(enforce_rate_limit)],
)
async def generate_cms_workflow(
    payload: CMSGenerateInput,
    current_user: dict[str, Any] = Depends(get_current_user),
    agent_service: AgentService = Depends(get_agent_service),
) -> APIResponse[WorkflowGenerateResponse]:
    """Validate inputs, classify Modes A-E, initialize LangGraph thread, and persist checkpoint."""
    result = await agent_service.start_workflow(payload, user=current_user)
    return APIResponse(message="Workflow initialized", data=result)


@router.get("/threads", response_model=APIResponse[list[AgentThreadResponse]])
async def list_threads(
    project_id: str | None = Query(default=None),
    current_user: dict[str, Any] = Depends(get_current_user),
    agent_service: AgentService = Depends(get_agent_service),
) -> APIResponse[list[AgentThreadResponse]]:
    """List authorized workflow threads for the caller's organization."""
    threads = await agent_service.list_threads(user=current_user, project_id=project_id)
    return APIResponse(data=threads)


@router.get("/threads/{thread_id}", response_model=APIResponse[AgentThreadResponse])
async def get_thread_status(
    thread_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    agent_service: AgentService = Depends(get_agent_service),
) -> APIResponse[AgentThreadResponse]:
    """Return execution status, current step, and checkpoint metadata for a thread."""
    thread = await agent_service.get_thread_status(thread_id, user=current_user)
    return APIResponse(data=thread)


@router.post(
    "/threads/{thread_id}/resume",
    response_model=APIResponse[AgentThreadResponse],
    dependencies=[Depends(enforce_rate_limit)],
)
async def resume_thread(
    thread_id: str,
    payload: WorkflowResumeRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    agent_service: AgentService = Depends(get_agent_service),
) -> APIResponse[AgentThreadResponse]:
    """Resume a paused or interrupted LangGraph workflow from its persisted checkpoint."""
    thread = await agent_service.resume_workflow(thread_id, payload, user=current_user)
    return APIResponse(message="Workflow resumed", data=thread)


@router.post(
    "/threads/{thread_id}/approval",
    response_model=APIResponse[ApprovalRecordResponse],
    dependencies=[Depends(enforce_rate_limit)],
)
async def submit_thread_approval(
    thread_id: str,
    payload: ApprovalDecisionRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    agent_service: AgentService = Depends(get_agent_service),
) -> APIResponse[ApprovalRecordResponse]:
    """Handle authorized human-in-the-loop approval decisions and advance the workflow."""
    record = await agent_service.submit_approval(thread_id, payload, user=current_user)
    return APIResponse(message="Approval decision recorded", data=record)


@router.get("/threads/{thread_id}/artifacts", response_model=APIResponse[WorkflowArtifactsResponse])
async def get_thread_artifacts(
    thread_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    agent_service: AgentService = Depends(get_agent_service),
) -> APIResponse[WorkflowArtifactsResponse]:
    """Return workflow artifacts and checkpoint history metadata for a thread."""
    artifacts = await agent_service.get_thread_artifacts(thread_id, user=current_user)
    return APIResponse(data=artifacts)
