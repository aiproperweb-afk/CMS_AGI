"""Orchestrates Phase 3 LangGraph CMSPlan generation, version/hash-bound human approval, and codegen."""

import uuid
from typing import Any

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command

from app.core.config import Settings, get_settings
from app.core.constants import ApprovalStatus, AuditAction, CMSPlanStatus
from app.core.exceptions import AuthorizationError, ConflictError, ResourceNotFoundError
from app.database.mongodb import MongoDBManager
from app.database.repositories.analysis_repository import AnalysisRepository
from app.database.repositories.approval_repository import ApprovalRepository
from app.database.repositories.cms_plan_repository import CMSPlanRepository
from app.database.repositories.cms_runtime_repository import CMSRuntimeRepository
from app.database.repositories.project_repository import ProjectRepository
from app.database.repositories.site_model_repository import SiteModelRepository
from app.database.repositories.thread_repository import ThreadRepository
from app.graph.subgraphs.cms_planning_subgraph import build_cms_planning_subgraph
from app.schemas.cms_plan import CMSPlan, compute_cms_plan_hash
from app.schemas.cms_runtime import CMSPlanApprovalRequest
from app.schemas.site_model import SiteModel
from app.services.approval_service import ApprovalService
from app.services.cms_generator_service import CMSGeneratorService
from app.services.cms_plan_validator import CMSPlanValidator, assert_cms_permission
from app.services.cms_planner_service import CMSPlannerService
from app.services.github_writer_service import GitHubWriterService
from app.services.llm_service import LLMService
from app.services.media_service import MediaService
from app.core.constants import CMSPermission


class CMSPlanOrchestratorService:
    """Manages Phase 3 CMSPlan lifecycle, human approval gates, and artifact generation."""

    def __init__(
        self,
        *,
        db_manager: MongoDBManager,
        checkpointer: BaseCheckpointSaver | None = None,
        settings: Settings | None = None,
        llm_service: LLMService | None = None,
        github_writer: GitHubWriterService | None = None,
    ) -> None:
        self._db = db_manager
        self._settings = settings or get_settings()
        self._checkpointer = checkpointer
        self._llm = llm_service or LLMService(settings=self._settings)

        self._analysis_repo = AnalysisRepository(db_manager)
        self._site_model_repo = SiteModelRepository(db_manager)
        self._plan_repo = CMSPlanRepository(db_manager)
        self._runtime_repo = CMSRuntimeRepository(db_manager)
        self._project_repo = ProjectRepository(db_manager)
        self._thread_repo = ThreadRepository(db_manager)
        self._approval_service = ApprovalService(
            approval_repo=ApprovalRepository(db_manager),
            thread_repo=self._thread_repo,
        )
        self._media_service = MediaService(
            runtime_repo=self._runtime_repo,
            thread_repo=self._thread_repo,
            settings=self._settings,
        )
        self._planner = CMSPlannerService(
            analysis_repo=self._analysis_repo,
            media_service=self._media_service,
        )
        self._validator = CMSPlanValidator(llm_service=self._llm)
        self._generator = CMSGeneratorService(
            plan_repo=self._plan_repo,
            runtime_repo=self._runtime_repo,
            site_model_repo=self._site_model_repo,
        )
        self._github_writer = github_writer or GitHubWriterService(settings=self._settings)

    def _compile_subgraph(self) -> CompiledStateGraph:
        raw_graph = build_cms_planning_subgraph(
            site_model_repo=self._site_model_repo,
            plan_repo=self._plan_repo,
            thread_repo=self._thread_repo,
            planner_service=self._planner,
            validator_service=self._validator,
            generator_service=self._generator,
            approval_service=self._approval_service,
            github_writer_service=self._github_writer,
            settings=self._settings,
        )
        # Re-compile with checkpointer if needed; build_cms_planning_subgraph returns compiled graph,
        # so attach checkpointer directly via graph builder when checkpointer is present.
        if self._checkpointer is not None:
            from langgraph.graph import END, START, StateGraph
            from app.graph.state import AgentState

            # Build directly with checkpointer on parent builder wrapper
            wrapper = StateGraph(AgentState)
            wrapper.add_node("cms_phase3", raw_graph)
            wrapper.add_edge(START, "cms_phase3")
            wrapper.add_edge("cms_phase3", END)
            return wrapper.compile(checkpointer=self._checkpointer)
        return raw_graph

    async def start_planning(
        self,
        *,
        project_id: str,
        user: dict[str, Any],
    ) -> CMSPlan:
        """Load persisted SiteModel, generate & validate CMSPlan, and pause at human approval."""
        assert_cms_permission(user, CMSPermission.MANAGE_CMS_CONFIG)
        org_id = user["organization_id"]

        project = await self._project_repo.get_by_id(project_id, org_id)
        if project is None:
            raise ResourceNotFoundError(f"Project '{project_id}' was not found")

        sm_doc = await self._site_model_repo.get_latest_for_project(project_id, org_id)
        if sm_doc is None:
            raise ResourceNotFoundError(
                f"No SiteModel found for project '{project_id}'. Run Phase 2 analysis first."
            )

        plan_thread_id = f"thr_cms_{uuid.uuid4().hex[:12]}"
        graph = self._compile_subgraph()
        run_config = {"configurable": {"thread_id": plan_thread_id}}

        initial_state = {
            "thread_id": plan_thread_id,
            "user_id": user["user_id"],
            "organization_id": org_id,
            "project_id": project_id,
            "project_name": project["name"],
            "site_model_id": sm_doc["site_model_id"],
            "input_urls": {
                "website_url": project.get("website_url"),
                "sitemap_url": project.get("sitemap_url"),
                "frontend_repository_url": project.get("frontend_repository_url"),
                "backend_repository_url": project.get("backend_repository_url"),
            },
            "step_history": [],
            "errors": [],
        }
        await graph.ainvoke(initial_state, config=run_config)

        plan_doc = await self._plan_repo.get_latest_plan_for_project(project_id, org_id)
        assert plan_doc is not None
        plan = CMSPlan(**plan_doc)

        await self._plan_repo.update_plan(
            plan.cms_plan_id,
            org_id,
            {"thread_id": plan_thread_id},
        )
        plan.thread_id = plan_thread_id

        if plan.status == CMSPlanStatus.AWAITING_APPROVAL:
            await self._approval_service.create_pending_approval(
                thread_id=plan_thread_id,
                project_id=project_id,
                organization_id=org_id,
                requested_by=user["user_id"],
                stage="cms_plan_approval",
                title=f"CMSPlan v{plan.plan_version} Approval ({project['name']})",
                description="Review generated pages, components, collections, and repository plan.",
                payload={
                    "cms_plan_id": plan.cms_plan_id,
                    "plan_version": plan.plan_version,
                    "plan_hash": plan.plan_hash,
                },
            )

        return plan

    async def get_latest_plan(self, *, project_id: str, user: dict[str, Any]) -> CMSPlan:
        assert_cms_permission(user, CMSPermission.VIEW_CONTENT)
        doc = await self._plan_repo.get_latest_plan_for_project(
            project_id, user["organization_id"]
        )
        if doc is None:
            raise ResourceNotFoundError(f"No CMSPlan found for project '{project_id}'")
        return CMSPlan(**doc)

    async def submit_plan_approval(
        self,
        *,
        cms_plan_id: str,
        payload: CMSPlanApprovalRequest,
        user: dict[str, Any],
    ) -> dict[str, Any]:
        """Enforce version/hash-bound human approval before generating or modifying any code."""
        assert_cms_permission(user, CMSPermission.MANAGE_CMS_CONFIG)
        org_id = user["organization_id"]

        plan_doc = await self._plan_repo.get_plan(cms_plan_id, org_id)
        if plan_doc is None:
            if await self._plan_repo.get_plan_unscoped(cms_plan_id) is not None:
                raise AuthorizationError("You are not authorized to approve this CMSPlan")
            raise ResourceNotFoundError(f"CMSPlan '{cms_plan_id}' was not found")

        plan = CMSPlan(**plan_doc)
        if plan.status not in (
            CMSPlanStatus.AWAITING_APPROVAL,
            CMSPlanStatus.CHANGES_REQUESTED,
        ):
            raise ConflictError(f"CMSPlan is in status '{plan.status.value}' and cannot be decided")

        if payload.plan_version != plan.plan_version or payload.plan_hash != plan.plan_hash:
            raise ConflictError(
                "CMSPlan version or hash mismatch; reload the latest plan before approving."
            )

        if payload.decision == "request_modifications":
            revised = self._planner.apply_modifications(
                plan,
                {
                    **payload.requested_changes,
                    **({"reviewer_note": payload.comment} if payload.comment else {}),
                },
            )
            sm_doc = await self._site_model_repo.get_by_id(plan.site_model_id, org_id)
            assert sm_doc is not None
            sm = SiteModel(**sm_doc)
            report = await self._validator.validate_full(revised, sm, repair_iterations=0)
            revised.validation_report = report
            revised.status = (
                CMSPlanStatus.AWAITING_APPROVAL if report.passed else CMSPlanStatus.FAILED
            )
            revised.plan_hash = compute_cms_plan_hash(revised)
            await self._plan_repo.update_plan(
                plan.cms_plan_id, org_id, revised.model_dump(mode="python")
            )
            return {
                "decision": "request_modifications",
                "plan": revised.model_dump(mode="json"),
                "generated": None,
            }

        # Record human approval / rejection in approvals collection
        from app.schemas.approval import ApprovalDecisionRequest

        await self._approval_service.record_decision(
            thread_id=plan.thread_id,
            organization_id=org_id,
            reviewer_user_id=user["user_id"],
            decision_req=ApprovalDecisionRequest(
                decision=payload.decision,
                comment=payload.comment,
                modifications={
                    "plan_version": payload.plan_version,
                    "plan_hash": payload.plan_hash,
                },
            ),
        )

        graph = self._compile_subgraph()
        thread_doc = await self._thread_repo.get_thread(plan.thread_id, org_id)
        run_config: dict[str, Any] = {
            "configurable": {
                "thread_id": plan.thread_id,
                **({"encrypted_github_ref": thread_doc["encrypted_github_ref"]} if thread_doc and thread_doc.get("encrypted_github_ref") else {}),
            }
        }

        if self._checkpointer is not None:
            snapshot = await graph.aget_state(run_config)
            if snapshot and snapshot.next:
                await graph.ainvoke(
                    Command(
                        resume={
                            "decision": payload.decision,
                            "plan_version": payload.plan_version,
                            "plan_hash": payload.plan_hash,
                            "reviewer_id": user["user_id"],
                            "comment": payload.comment,
                        }
                    ),
                    config=run_config,
                )

        updated_plan_doc = await self._plan_repo.get_plan(cms_plan_id, org_id)
        assert updated_plan_doc is not None
        updated_plan = CMSPlan(**updated_plan_doc)
        gen_doc = await self._plan_repo.get_latest_generation_for_project(
            plan.project_id, org_id
        )
        return {
            "decision": payload.decision,
            "plan": updated_plan.model_dump(mode="json"),
            "generated": gen_doc,
        }

    async def get_generated_artifacts(
        self,
        *,
        project_id: str,
        user: dict[str, Any],
    ) -> dict[str, Any] | None:
        assert_cms_permission(user, CMSPermission.VIEW_CONTENT)
        return await self._plan_repo.get_latest_generation_for_project(
            project_id, user["organization_id"]
        )
