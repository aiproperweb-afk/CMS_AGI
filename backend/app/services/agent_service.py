"""Agent orchestration service coordinating LangGraph execution and MongoDB persistence."""

import uuid
from typing import Any

from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command

from app.core.config import Settings, get_settings
from app.core.constants import ApprovalStatus, AuditAction, InputMode, WorkflowStatus
from app.core.exceptions import (
    AuthorizationError,
    ConflictError,
    ResourceNotFoundError,
)
from app.core.logging import get_logger
from app.core.security import encrypt_secret
from app.database.repositories.project_repository import ProjectRepository
from app.database.repositories.thread_repository import ThreadRepository
from app.schemas.approval import ApprovalDecisionRequest, ApprovalRecordResponse
from app.schemas.input import CMSGenerateInput
from app.schemas.workflow import (
    AgentThreadResponse,
    WorkflowArtifactsResponse,
    WorkflowGenerateResponse,
    WorkflowResumeRequest,
    WorkflowStepRecord,
)
from app.services.approval_service import ApprovalService
from app.services.llm_service import classify_inputs_deterministically
from app.utils.serializers import utc_now

logger = get_logger(__name__)


class AgentService:
    """Orchestrates stateful LangGraph workflows, checkpoints, approvals, and audit trails."""

    def __init__(
        self,
        *,
        graph: CompiledStateGraph,
        thread_repo: ThreadRepository,
        project_repo: ProjectRepository,
        approval_service: ApprovalService,
        settings: Settings | None = None,
    ) -> None:
        self._graph = graph
        self._threads = thread_repo
        self._projects = project_repo
        self._approvals = approval_service
        self._settings = settings or get_settings()

    async def start_workflow(
        self,
        payload: CMSGenerateInput,
        *,
        user: dict[str, Any],
        perform_remote_github_check: bool = False,
    ) -> WorkflowGenerateResponse:
        """Validate ownership, initialize project & thread, and execute LangGraph workflow."""
        user_id = user["user_id"]
        organization_id = user["organization_id"]

        if payload.user_id and payload.user_id != user_id:
            await self._log_auth_denial(
                organization_id=organization_id,
                user_id=user_id,
                reason="Payload user_id mismatch",
            )
            raise AuthorizationError("Payload user_id does not match authenticated user")

        if payload.organization_id and payload.organization_id != organization_id:
            await self._log_auth_denial(
                organization_id=organization_id,
                user_id=user_id,
                reason="Payload organization_id mismatch",
            )
            raise AuthorizationError("Payload organization_id does not match authenticated organization")

        input_urls = {
            "website_url": payload.website_url,
            "sitemap_url": payload.sitemap_url,
            "frontend_repository_url": payload.frontend_repository_url,
            "backend_repository_url": payload.backend_repository_url,
        }
        pre_classification = classify_inputs_deterministically(input_urls)

        if payload.project_id:
            project_doc = await self._projects.get_by_id(payload.project_id, organization_id)
            if project_doc is None:
                raise ResourceNotFoundError(f"Project '{payload.project_id}' was not found")
            project_id = project_doc["project_id"]
        else:
            project_id = f"proj_{uuid.uuid4().hex[:12]}"
            await self._projects.create(
                {
                    "project_id": project_id,
                    "organization_id": organization_id,
                    "user_id": user_id,
                    "name": payload.project_name.strip(),
                    "description": f"Agentic CMS workflow ({pre_classification.input_mode.value})",
                    "input_mode": pre_classification.input_mode.value,
                    "website_url": payload.website_url,
                    "sitemap_url": payload.sitemap_url,
                    "frontend_repository_url": payload.frontend_repository_url,
                    "backend_repository_url": payload.backend_repository_url,
                    "deployment_preferences": payload.deployment_preferences.model_dump(),
                    "latest_thread_id": None,
                    "status": WorkflowStatus.INITIALIZING.value,
                    "workflow_status": WorkflowStatus.INITIALIZING.value,
                }
            )

        thread_id = f"thr_{uuid.uuid4().hex[:12]}"
        now_iso = utc_now().isoformat()
        encrypted_github_ref = (
            encrypt_secret(payload.github_access_reference, self._settings)
            if payload.github_access_reference
            else None
        )

        await self._threads.create_thread(
            {
                "thread_id": thread_id,
                "project_id": project_id,
                "user_id": user_id,
                "organization_id": organization_id,
                "input_type": pre_classification.input_mode.value,
                "input_urls": input_urls,
                "repository_metadata": {},
                "workflow_status": WorkflowStatus.INITIALIZING.value,
                "current_step": "initialize",
                "approval_status": (
                    ApprovalStatus.PENDING.value
                    if payload.require_approval
                    else ApprovalStatus.NOT_REQUIRED.value
                ),
                "pending_question": None,
                "iteration_count": 0,
                "errors": [],
                "checkpoint_id": None,
                "step_history": [],
                "analysis_manifest": {},
                "encrypted_github_ref": encrypted_github_ref,
            }
        )

        await self._threads.append_audit_log(
            {
                "audit_id": f"aud_{uuid.uuid4().hex[:12]}",
                "organization_id": organization_id,
                "user_id": user_id,
                "project_id": project_id,
                "thread_id": thread_id,
                "action": AuditAction.WORKFLOW_STARTED.value,
                "details": {"input_mode": pre_classification.input_mode.value},
            }
        )

        initial_state = {
            "thread_id": thread_id,
            "user_id": user_id,
            "organization_id": organization_id,
            "project_id": project_id,
            "project_name": payload.project_name.strip(),
            "input_type": None,
            "input_urls": input_urls,
            "repository_metadata": {},
            "site_model": None,
            "cms_plan": None,
            "generated_files": [],
            "approval_status": (
                ApprovalStatus.PENDING.value
                if payload.require_approval
                else ApprovalStatus.NOT_REQUIRED.value
            ),
            "test_results": None,
            "deployment_status": None,
            "pending_question": None,
            "errors": [],
            "iteration_count": 0,
            "workflow_status": WorkflowStatus.RUNNING.value,
            "current_step": "start",
            "created_at": now_iso,
            "updated_at": now_iso,
            "require_approval": payload.require_approval,
            "execute_analysis": payload.execute_analysis,
            "crawl_config": payload.crawl_config.model_dump() if payload.crawl_config else None,
            "has_github_access_ref": bool(encrypted_github_ref),
            "deployment_preferences": payload.deployment_preferences.model_dump(),
            "analysis_manifest": {},
            "analysis_id": None,
            "site_model_id": None,
            "step_history": [],
        }

        run_config = self._build_run_config(
            thread_id=thread_id,
            encrypted_github_ref=encrypted_github_ref,
            perform_remote_github_check=perform_remote_github_check,
        )

        await self._graph.ainvoke(initial_state, config=run_config)
        synced = await self._sync_thread_from_checkpoint(
            thread_id=thread_id,
            project_id=project_id,
            organization_id=organization_id,
            user_id=user_id,
            run_config=run_config,
        )

        approval_id: str | None = None
        if synced["workflow_status"] == WorkflowStatus.AWAITING_APPROVAL.value:
            approval_record = await self._approvals.create_pending_approval(
                thread_id=thread_id,
                project_id=project_id,
                organization_id=organization_id,
                requested_by=user_id,
                stage="phase_1_readiness",
                title="Phase 1 Initialization & Scope Approval",
                description=synced.get("pending_question")
                or "Review classified inputs and authorize Phase 1 completion.",
                payload={
                    "input_type": synced.get("input_type"),
                    "analysis_manifest": synced.get("analysis_manifest") or {},
                },
            )
            approval_id = approval_record.approval_id

        return WorkflowGenerateResponse(
            thread_id=thread_id,
            project_id=project_id,
            input_type=InputMode(synced["input_type"] or pre_classification.input_mode.value),
            workflow_status=WorkflowStatus(synced["workflow_status"]),
            current_step=synced["current_step"],
            approval_status=ApprovalStatus(synced["approval_status"]),
            pending_question=synced.get("pending_question"),
            approval_id=approval_id,
            analysis_id=synced.get("analysis_id"),
            site_model_id=synced.get("site_model_id"),
        )

    async def get_thread_status(
        self,
        thread_id: str,
        *,
        user: dict[str, Any],
    ) -> AgentThreadResponse:
        """Return persisted status and live checkpoint snapshot for an authorized thread."""
        thread_doc = await self._authorize_thread_access(thread_id, user=user)
        run_config = self._build_run_config(thread_id=thread_id)
        snapshot = await self._graph.aget_state(run_config)

        values = dict(snapshot.values or {}) if snapshot else {}
        checkpoint_id = (
            snapshot.config.get("configurable", {}).get("checkpoint_id")
            if snapshot and snapshot.config
            else thread_doc.get("checkpoint_id")
        )

        raw_history = values.get("step_history") or thread_doc.get("step_history") or []
        step_history = [
            WorkflowStepRecord(
                step=item["step"],
                status=item["status"],
                timestamp=item["timestamp"],
                details=item.get("details") or {},
            )
            for item in raw_history
        ]

        return AgentThreadResponse(
            thread_id=thread_doc["thread_id"],
            project_id=thread_doc["project_id"],
            user_id=thread_doc["user_id"],
            organization_id=thread_doc["organization_id"],
            input_type=values.get("input_type") or thread_doc.get("input_type"),
            input_urls=values.get("input_urls") or thread_doc.get("input_urls") or {},
            repository_metadata=values.get("repository_metadata")
            or thread_doc.get("repository_metadata")
            or {},
            workflow_status=WorkflowStatus(thread_doc["workflow_status"]),
            current_step=thread_doc["current_step"],
            approval_status=ApprovalStatus(thread_doc["approval_status"]),
            pending_question=thread_doc.get("pending_question"),
            iteration_count=int(values.get("iteration_count", thread_doc.get("iteration_count", 0))),
            errors=list(values.get("errors", thread_doc.get("errors", []))),
            checkpoint_id=checkpoint_id,
            analysis_id=values.get("analysis_id") or thread_doc.get("analysis_id"),
            site_model_id=values.get("site_model_id") or thread_doc.get("site_model_id"),
            step_history=step_history,
            created_at=thread_doc["created_at"],
            updated_at=thread_doc["updated_at"],
        )

    async def list_threads(
        self,
        *,
        user: dict[str, Any],
        project_id: str | None = None,
    ) -> list[AgentThreadResponse]:
        """List workflow threads within the authenticated user's organization."""
        docs = await self._threads.list_threads_by_organization(
            user["organization_id"],
            project_id=project_id,
        )
        results: list[AgentThreadResponse] = []
        for doc in docs:
            if doc["user_id"] != user["user_id"] and user.get("role") not in ("owner", "admin"):
                continue
            results.append(
                AgentThreadResponse(
                    thread_id=doc["thread_id"],
                    project_id=doc["project_id"],
                    user_id=doc["user_id"],
                    organization_id=doc["organization_id"],
                    input_type=doc.get("input_type"),
                    input_urls=doc.get("input_urls") or {},
                    repository_metadata=doc.get("repository_metadata") or {},
                    workflow_status=WorkflowStatus(doc["workflow_status"]),
                    current_step=doc["current_step"],
                    approval_status=ApprovalStatus(doc["approval_status"]),
                    pending_question=doc.get("pending_question"),
                    iteration_count=int(doc.get("iteration_count", 0)),
                    errors=list(doc.get("errors", [])),
                    checkpoint_id=doc.get("checkpoint_id"),
                    analysis_id=doc.get("analysis_id"),
                    site_model_id=doc.get("site_model_id"),
                    step_history=[
                        WorkflowStepRecord(
                            step=s["step"],
                            status=s["status"],
                            timestamp=s["timestamp"],
                            details=s.get("details") or {},
                        )
                        for s in (doc.get("step_history") or [])
                    ],
                    created_at=doc["created_at"],
                    updated_at=doc["updated_at"],
                )
            )
        return results

    async def resume_workflow(
        self,
        thread_id: str,
        resume_req: WorkflowResumeRequest,
        *,
        user: dict[str, Any],
    ) -> AgentThreadResponse:
        """Resume a paused or interrupted LangGraph workflow from its MongoDB checkpoint."""
        thread_doc = await self._authorize_thread_access(thread_id, user=user)
        run_config = self._build_run_config(
            thread_id=thread_id,
            encrypted_github_ref=thread_doc.get("encrypted_github_ref"),
        )

        snapshot = await self._graph.aget_state(run_config)
        if snapshot is None or not snapshot.next:
            raise ConflictError(
                f"Workflow thread '{thread_id}' is not paused at a resumable checkpoint"
            )

        await self._graph.ainvoke(
            Command(
                resume={
                    "decision": "approve",
                    "action": resume_req.action,
                    "comment": resume_req.comment,
                    **resume_req.payload,
                }
            ),
            config=run_config,
        )

        await self._threads.append_audit_log(
            {
                "audit_id": f"aud_{uuid.uuid4().hex[:12]}",
                "organization_id": user["organization_id"],
                "user_id": user["user_id"],
                "project_id": thread_doc["project_id"],
                "thread_id": thread_id,
                "action": AuditAction.WORKFLOW_RESUMED.value,
                "details": {"action": resume_req.action},
            }
        )

        await self._sync_thread_from_checkpoint(
            thread_id=thread_id,
            project_id=thread_doc["project_id"],
            organization_id=user["organization_id"],
            user_id=user["user_id"],
            run_config=run_config,
        )
        return await self.get_thread_status(thread_id, user=user)

    async def submit_approval(
        self,
        thread_id: str,
        decision_req: ApprovalDecisionRequest,
        *,
        user: dict[str, Any],
    ) -> ApprovalRecordResponse:
        """Record an authorized approval decision and advance or pause the LangGraph thread."""
        thread_doc = await self._authorize_thread_access(thread_id, user=user)
        organization_id = user["organization_id"]

        approval_record = await self._approvals.record_decision(
            thread_id=thread_id,
            organization_id=organization_id,
            reviewer_user_id=user["user_id"],
            decision_req=decision_req,
        )

        run_config = self._build_run_config(
            thread_id=thread_id,
            encrypted_github_ref=thread_doc.get("encrypted_github_ref"),
        )
        snapshot = await self._graph.aget_state(run_config)

        if decision_req.decision == "request_changes":
            await self._threads.update_thread(
                thread_id,
                organization_id,
                {
                    "workflow_status": WorkflowStatus.PAUSED.value,
                    "approval_status": ApprovalStatus.CHANGES_REQUESTED.value,
                    "pending_question": decision_req.comment
                    or "Changes requested. Approve or resume workflow when ready.",
                },
            )
            await self._projects.update_by_id(
                thread_doc["project_id"],
                organization_id,
                {
                    "status": WorkflowStatus.PAUSED.value,
                    "workflow_status": WorkflowStatus.PAUSED.value,
                },
            )
            return approval_record

        if snapshot is not None and snapshot.next:
            await self._graph.ainvoke(
                Command(
                    resume={
                        "decision": decision_req.decision,
                        "comment": decision_req.comment,
                        "modifications": decision_req.modifications,
                    }
                ),
                config=run_config,
            )
            await self._sync_thread_from_checkpoint(
                thread_id=thread_id,
                project_id=thread_doc["project_id"],
                organization_id=organization_id,
                user_id=user["user_id"],
                run_config=run_config,
            )

        return approval_record

    async def get_thread_artifacts(
        self,
        thread_id: str,
        *,
        user: dict[str, Any],
    ) -> WorkflowArtifactsResponse:
        """Return Phase 1 artifacts and checkpoint history count for an authorized thread."""
        thread_doc = await self._authorize_thread_access(thread_id, user=user)
        run_config = self._build_run_config(thread_id=thread_id)

        snapshot = await self._graph.aget_state(run_config)
        values = dict(snapshot.values or {}) if snapshot else {}

        checkpoints_count = 0
        async for _ in self._graph.aget_state_history(run_config):
            checkpoints_count += 1

        return WorkflowArtifactsResponse(
            thread_id=thread_id,
            project_id=thread_doc["project_id"],
            workflow_status=WorkflowStatus(thread_doc["workflow_status"]),
            site_model=values.get("site_model"),
            cms_plan=values.get("cms_plan"),
            generated_files=list(values.get("generated_files") or []),
            repository_metadata=values.get("repository_metadata")
            or thread_doc.get("repository_metadata")
            or {},
            analysis_manifest=values.get("analysis_manifest")
            or thread_doc.get("analysis_manifest")
            or {},
            analysis_id=values.get("analysis_id") or thread_doc.get("analysis_id"),
            site_model_id=values.get("site_model_id") or thread_doc.get("site_model_id"),
            checkpoints_count=checkpoints_count,
        )

    async def _authorize_thread_access(
        self,
        thread_id: str,
        *,
        user: dict[str, Any],
    ) -> dict[str, Any]:
        organization_id = user["organization_id"]
        user_id = user["user_id"]

        thread_doc = await self._threads.get_thread(thread_id, organization_id)
        if thread_doc is None:
            exists_elsewhere = await self._threads.get_thread_unscoped(thread_id)
            if exists_elsewhere is not None:
                await self._log_auth_denial(
                    organization_id=organization_id,
                    user_id=user_id,
                    thread_id=thread_id,
                    reason="Cross-organization thread access attempted",
                )
                raise AuthorizationError("You are not authorized to access this workflow thread")
            raise ResourceNotFoundError(f"Workflow thread '{thread_id}' was not found")

        is_owner_or_admin = user.get("role") in ("owner", "admin")
        if thread_doc["user_id"] != user_id and not is_owner_or_admin:
            await self._log_auth_denial(
                organization_id=organization_id,
                user_id=user_id,
                thread_id=thread_id,
                reason="Thread belongs to a different user",
            )
            raise AuthorizationError("You do not own this workflow thread")

        return thread_doc

    async def _sync_thread_from_checkpoint(
        self,
        *,
        thread_id: str,
        project_id: str,
        organization_id: str,
        user_id: str,
        run_config: dict[str, Any],
    ) -> dict[str, Any]:
        snapshot = await self._graph.aget_state(run_config)
        values = dict(snapshot.values or {}) if snapshot else {}
        is_interrupted = bool(snapshot and snapshot.next)

        checkpoint_id = (
            snapshot.config.get("configurable", {}).get("checkpoint_id")
            if snapshot and snapshot.config
            else None
        )

        pending_question: str | None = values.get("pending_question")
        if is_interrupted:
            workflow_status = WorkflowStatus.AWAITING_APPROVAL.value
            approval_status = ApprovalStatus.PENDING.value
            if snapshot.tasks:
                for task in snapshot.tasks:
                    interrupts = getattr(task, "interrupts", None) or ()
                    if interrupts:
                        intr_val = getattr(interrupts[0], "value", None)
                        if isinstance(intr_val, dict) and intr_val.get("question"):
                            pending_question = str(intr_val["question"])
        else:
            workflow_status = values.get("workflow_status", WorkflowStatus.COMPLETED.value)
            approval_status = values.get("approval_status", ApprovalStatus.NOT_REQUIRED.value)

        step_history = list(values.get("step_history") or [])
        updates = {
            "input_type": values.get("input_type"),
            "input_urls": values.get("input_urls") or {},
            "repository_metadata": values.get("repository_metadata") or {},
            "workflow_status": workflow_status,
            "current_step": values.get("current_step", "unknown"),
            "approval_status": approval_status,
            "pending_question": pending_question,
            "iteration_count": int(values.get("iteration_count", 0)),
            "errors": list(values.get("errors") or []),
            "checkpoint_id": checkpoint_id,
            "analysis_id": values.get("analysis_id"),
            "site_model_id": values.get("site_model_id"),
            "site_model": values.get("site_model"),
            "analysis_manifest": values.get("analysis_manifest") or {},
            "step_history": step_history,
        }
        updated_thread = await self._threads.update_thread(thread_id, organization_id, updates)

        await self._projects.update_by_id(
            project_id,
            organization_id,
            {
                "latest_thread_id": thread_id,
                "status": workflow_status,
                "workflow_status": workflow_status,
                "input_mode": values.get("input_type"),
            },
        )

        if step_history:
            latest_step = step_history[-1]
            await self._threads.append_execution_log(
                {
                    "log_id": f"log_{uuid.uuid4().hex[:12]}",
                    "thread_id": thread_id,
                    "project_id": project_id,
                    "organization_id": organization_id,
                    "user_id": user_id,
                    "step": latest_step.get("step"),
                    "status": latest_step.get("status"),
                    "workflow_status": workflow_status,
                    "details": latest_step.get("details") or {},
                }
            )

        if workflow_status == WorkflowStatus.COMPLETED.value:
            await self._threads.append_audit_log(
                {
                    "audit_id": f"aud_{uuid.uuid4().hex[:12]}",
                    "organization_id": organization_id,
                    "user_id": user_id,
                    "project_id": project_id,
                    "thread_id": thread_id,
                    "action": AuditAction.WORKFLOW_COMPLETED.value,
                    "details": {"checkpoint_id": checkpoint_id},
                }
            )
        elif workflow_status == WorkflowStatus.AWAITING_APPROVAL.value:
            await self._threads.append_audit_log(
                {
                    "audit_id": f"aud_{uuid.uuid4().hex[:12]}",
                    "organization_id": organization_id,
                    "user_id": user_id,
                    "project_id": project_id,
                    "thread_id": thread_id,
                    "action": AuditAction.WORKFLOW_PAUSED.value,
                    "details": {"checkpoint_id": checkpoint_id},
                }
            )

        return updated_thread or updates

    async def _log_auth_denial(
        self,
        *,
        organization_id: str,
        user_id: str,
        reason: str,
        thread_id: str | None = None,
    ) -> None:
        await self._threads.append_audit_log(
            {
                "audit_id": f"aud_{uuid.uuid4().hex[:12]}",
                "organization_id": organization_id,
                "user_id": user_id,
                "thread_id": thread_id,
                "action": AuditAction.AUTHORIZATION_DENIED.value,
                "details": {"reason": reason},
            }
        )

    @staticmethod
    def _build_run_config(
        *,
        thread_id: str,
        encrypted_github_ref: str | None = None,
        perform_remote_github_check: bool = False,
    ) -> dict[str, Any]:
        configurable: dict[str, Any] = {
            "thread_id": thread_id,
            "perform_remote_github_check": perform_remote_github_check,
        }
        if encrypted_github_ref:
            configurable["encrypted_github_ref"] = encrypted_github_ref
        return {"configurable": configurable}
