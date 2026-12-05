"""Organization-scoped approval listing routes."""

from typing import Any

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_approval_service, get_current_user
from app.schemas.approval import ApprovalRecordResponse
from app.schemas.response import APIResponse
from app.services.approval_service import ApprovalService

router = APIRouter(prefix="/approvals", tags=["Approvals"])


@router.get("", response_model=APIResponse[list[ApprovalRecordResponse]])
async def list_approvals(
    status: str | None = Query(default=None),
    current_user: dict[str, Any] = Depends(get_current_user),
    approval_service: ApprovalService = Depends(get_approval_service),
) -> APIResponse[list[ApprovalRecordResponse]]:
    """List human-in-the-loop approvals within the caller's organization."""
    records = await approval_service.list_approvals(
        current_user["organization_id"],
        status=status,
    )
    return APIResponse(data=records)
