"""Human-in-the-loop approval management service."""

import uuid
from typing import Any

from app.core.constants import ApprovalStatus, AuditAction
from app.core.exceptions import ConflictError, ResourceNotFoundError
from app.database.repositories.approval_repository import ApprovalRepository
from app.database.repositories.thread_repository import ThreadRepository
from app.schemas.approval import ApprovalDecisionRequest, ApprovalRecordResponse


class ApprovalService:
    """Creates, queries, and updates workflow approval records."""

    def __init__(
        self,
        approval_repo: ApprovalRepository,
        thread_repo: ThreadRepository | None = None,
    ) -> None:
        self._approvals = approval_repo
        self._threads = thread_repo

    async def create_pending_approval(
        self,
        *,
        thread_id: str,
        project_id: str,
        organization_id: str,
        requested_by: str,
        stage: str,
        title: str,
        description: str,
        payload: dict[str, Any] | None = None,
    ) -> ApprovalRecordResponse:
        approval_id = f"apr_{uuid.uuid4().hex[:12]}"
        doc = await self._approvals.create(
            {
                "approval_id": approval_id,
                "thread_id": thread_id,
                "project_id": project_id,
                "organization_id": organization_id,
                "requested_by": requested_by,
                "reviewed_by": None,
                "stage": stage,
                "title": title,
                "description": description,
                "status": ApprovalStatus.PENDING.value,
                "decision_comment": None,
                "payload": payload or {},
                "decided_at": None,
            }
        )
        if self._threads is not None:
            await self._threads.append_audit_log(
                {
                    "audit_id": f"aud_{uuid.uuid4().hex[:12]}",
                    "organization_id": organization_id,
                    "user_id": requested_by,
                    "project_id": project_id,
                    "thread_id": thread_id,
                    "action": AuditAction.APPROVAL_REQUESTED.value,
                    "details": {"approval_id": approval_id, "stage": stage},
                }
            )
        return self._to_response(doc)

    async def get_latest_for_thread(
        self,
        thread_id: str,
        organization_id: str,
    ) -> ApprovalRecordResponse | None:
        doc = await self._approvals.get_latest_for_thread(thread_id, organization_id)
        return self._to_response(doc) if doc is not None else None

    async def list_approvals(
        self,
        organization_id: str,
        *,
        status: str | None = None,
    ) -> list[ApprovalRecordResponse]:
        docs = await self._approvals.list_for_organization(organization_id, status=status)
        return [self._to_response(d) for d in docs]

    async def record_decision(
        self,
        *,
        thread_id: str,
        organization_id: str,
        reviewer_user_id: str,
        decision_req: ApprovalDecisionRequest,
    ) -> ApprovalRecordResponse:
        latest = await self._approvals.get_latest_for_thread(thread_id, organization_id)
        if latest is None:
            raise ResourceNotFoundError(
                f"No pending approval found for thread '{thread_id}'"
            )

        if latest["status"] not in (
            ApprovalStatus.PENDING.value,
            ApprovalStatus.CHANGES_REQUESTED.value,
        ):
            raise ConflictError(
                f"Approval '{latest['approval_id']}' is already finalized with status '{latest['status']}'"
            )

        status_map = {
            "approve": ApprovalStatus.APPROVED.value,
            "reject": ApprovalStatus.REJECTED.value,
            "request_changes": ApprovalStatus.CHANGES_REQUESTED.value,
        }
        new_status = status_map[decision_req.decision]

        updated = await self._approvals.update_decision(
            latest["approval_id"],
            organization_id,
            {
                "status": new_status,
                "reviewed_by": reviewer_user_id,
                "decision_comment": decision_req.comment,
                "modifications": decision_req.modifications,
            },
        )
        assert updated is not None

        if self._threads is not None:
            await self._threads.append_audit_log(
                {
                    "audit_id": f"aud_{uuid.uuid4().hex[:12]}",
                    "organization_id": organization_id,
                    "user_id": reviewer_user_id,
                    "project_id": updated["project_id"],
                    "thread_id": thread_id,
                    "action": AuditAction.APPROVAL_DECISION.value,
                    "details": {
                        "approval_id": updated["approval_id"],
                        "decision": decision_req.decision,
                    },
                }
            )

        return self._to_response(updated)

    @staticmethod
    def _to_response(doc: dict[str, Any]) -> ApprovalRecordResponse:
        return ApprovalRecordResponse(
            approval_id=doc["approval_id"],
            thread_id=doc["thread_id"],
            project_id=doc["project_id"],
            organization_id=doc["organization_id"],
            requested_by=doc["requested_by"],
            reviewed_by=doc.get("reviewed_by"),
            stage=doc["stage"],
            title=doc["title"],
            description=doc["description"],
            status=ApprovalStatus(doc["status"]),
            decision_comment=doc.get("decision_comment"),
            payload=doc.get("payload") or {},
            created_at=doc["created_at"],
            updated_at=doc["updated_at"],
            decided_at=doc.get("decided_at"),
        )
