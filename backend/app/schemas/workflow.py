"""Workflow execution, thread status, resume, and artifact schemas."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.core.constants import ApprovalStatus, InputMode, WorkflowStatus


class WorkflowStepRecord(BaseModel):
    """Single step execution record for thread observability."""

    step: str
    status: str
    timestamp: datetime
    details: dict[str, Any] = Field(default_factory=dict)


class AgentThreadResponse(BaseModel):
    """Detailed execution status for an agent workflow thread."""

    thread_id: str
    project_id: str
    user_id: str
    organization_id: str
    input_type: InputMode | None = None
    input_urls: dict[str, str | None] = Field(default_factory=dict)
    repository_metadata: dict[str, Any] = Field(default_factory=dict)
    workflow_status: WorkflowStatus
    current_step: str
    approval_status: ApprovalStatus
    pending_question: str | None = None
    iteration_count: int = 0
    errors: list[str] = Field(default_factory=list)
    checkpoint_id: str | None = None
    analysis_id: str | None = None
    site_model_id: str | None = None
    step_history: list[WorkflowStepRecord] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class WorkflowGenerateResponse(BaseModel):
    """Response returned from POST /api/v1/agent/cms/generate."""

    thread_id: str
    project_id: str
    input_type: InputMode
    workflow_status: WorkflowStatus
    current_step: str
    approval_status: ApprovalStatus
    pending_question: str | None = None
    approval_id: str | None = None
    analysis_id: str | None = None
    site_model_id: str | None = None


class WorkflowResumeRequest(BaseModel):
    """Request payload to resume a paused or interrupted workflow."""

    comment: str | None = Field(default=None, max_length=1000)
    action: str = Field(default="continue", max_length=64)
    payload: dict[str, Any] = Field(default_factory=dict)


class WorkflowArtifactsResponse(BaseModel):
    """Artifacts generated or initialized during workflow execution."""

    thread_id: str
    project_id: str
    workflow_status: WorkflowStatus
    site_model: dict[str, Any] | None = None
    cms_plan: dict[str, Any] | None = None
    generated_files: list[dict[str, Any]] = Field(default_factory=list)
    repository_metadata: dict[str, Any] = Field(default_factory=dict)
    analysis_manifest: dict[str, Any] = Field(default_factory=dict)
    analysis_id: str | None = None
    site_model_id: str | None = None
    checkpoints_count: int = 0
