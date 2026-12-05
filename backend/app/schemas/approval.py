"""Human-in-the-loop approval schemas."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.core.constants import ApprovalStatus


class ApprovalDecisionRequest(BaseModel):
    """Decision submitted to POST /api/v1/agent/threads/{thread_id}/approval."""

    decision: Literal["approve", "reject", "request_changes"]
    comment: str | None = Field(default=None, max_length=1000)
    modifications: dict[str, Any] = Field(default_factory=dict)


class ApprovalRecordResponse(BaseModel):
    """Persisted approval document returned to clients."""

    approval_id: str
    thread_id: str
    project_id: str
    organization_id: str
    requested_by: str
    reviewed_by: str | None = None
    stage: str
    title: str
    description: str
    status: ApprovalStatus
    decision_comment: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime
    decided_at: datetime | None = None
