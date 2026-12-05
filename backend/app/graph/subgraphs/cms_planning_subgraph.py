"""Phase 3 LangGraph subgraph: CMSPlan generation, validation, human approval, and generation."""

import uuid
from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import interrupt

from app.core.config import Settings, get_settings
from app.core.constants import ApprovalStatus, AuditAction, CMSGenerationStatus, CMSPlanStatus
from app.core.exceptions import ResourceNotFoundError
from app.database.repositories.cms_plan_repository import CMSPlanRepository
from app.database.repositories.site_model_repository import SiteModelRepository
from app.database.repositories.thread_repository import ThreadRepository
from app.graph.state import AgentState
from app.schemas.cms_plan import CMSPlan, compute_cms_plan_hash
from app.schemas.site_model import SiteModel
from app.services.approval_service import ApprovalService
from app.services.cms_generator_service import CMSGeneratorService
from app.services.cms_plan_validator import CMSPlanValidator
from app.services.cms_planner_service import CMSPlannerService
from app.services.github_writer_service import GitHubWriterService
from app.utils.serializers import utc_now


def _step(step: str, status: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "step": step,
        "status": status,
        "timestamp": utc_now().isoformat(),
        "details": details or {},
    }


def build_cms_planning_subgraph(
    *,
    site_model_repo: SiteModelRepository,
    plan_repo: CMSPlanRepository,
    thread_repo: ThreadRepository,
    planner_service: CMSPlannerService,
    validator_service: CMSPlanValidator,
    generator_service: CMSGeneratorService,
    approval_service: ApprovalService,
    github_writer_service: GitHubWriterService,
    settings: Settings | None = None,
) -> CompiledStateGraph:
    """Build and compile the Phase 3 LangGraph CMS planning & generation subgraph."""
    cfg = settings or get_settings()

    async def load_and_validate_site_model(state: AgentState) -> dict[str, Any]:
        org_id = str(state["organization_id"])
        site_model_id = state.get("site_model_id")
        project_id = str(state["project_id"])

        sm_doc = (
            await site_model_repo.get_by_id(str(site_model_id), org_id)
            if site_model_id
            else await site_model_repo.get_latest_for_project(project_id, org_id)
        )
        if sm_doc is None:
            raise ResourceNotFoundError(
                "Persisted SiteModel not found; Phase 2 analysis must complete before Phase 3."
            )
        sm = SiteModel(**sm_doc)
        return {
            "site_model_id": sm.site_model_id,
            "cms_generation_status": CMSGenerationStatus.RUNNING.value,
            "cms_repair_count": 0,
            "current_step": "load_and_validate_site_model",
            "iteration_count": 1,
            "updated_at": utc_now().isoformat(),
            "step_history": [
                _step("load_and_validate_site_model", "completed", {"site_model_id": sm.site_model_id})
            ],
        }

    async def generate_and_validate_cms_plan(state: AgentState) -> dict[str, Any]:
        org_id = str(state["organization_id"])
        sm_doc = await site_model_repo.get_by_id(str(state["site_model_id"]), org_id)
        assert sm_doc is not None
        site_model = SiteModel(**sm_doc)

        previous = await plan_repo.get_latest_plan_for_project(site_model.project_id, org_id)
        plan = await planner_service.generate_plan(
            site_model=site_model,
            plan_version=int(previous["plan_version"]) + 1 if previous else 1,
        )
        # Bind the plan to this run before hashing so the stored hash matches stored content.
        plan.thread_id = str(state["thread_id"])
        report = await validator_service.validate_full(plan, site_model, repair_iterations=0)

        repairs = 0
        max_repairs = min(2, cfg.cms_max_plan_repairs)
        while not report.passed and repairs < max_repairs:
            repairs += 1
            plan = validator_service.repair_plan(plan, report, site_model)
            report = await validator_service.validate_full(
                plan, site_model, repair_iterations=repairs
            )

        plan.validation_report = report
        plan.status = (
            CMSPlanStatus.AWAITING_APPROVAL if report.passed else CMSPlanStatus.FAILED
        )
        plan.plan_hash = compute_cms_plan_hash(plan)

        await plan_repo.create_plan(plan.model_dump(mode="python"))
        await thread_repo.append_audit_log(
            {
                "audit_id": f"aud_{uuid.uuid4().hex[:12]}",
                "organization_id": org_id,
                "user_id": state.get("user_id"),
                "project_id": state.get("project_id"),
                "thread_id": state.get("thread_id"),
                "action": AuditAction.CMS_PLAN_GENERATED.value,
                "details": {
                    "cms_plan_id": plan.cms_plan_id,
                    "plan_version": plan.plan_version,
                    "plan_hash": plan.plan_hash,
                    "passed": report.passed,
                    "repair_iterations": repairs,
                },
            }
        )

        return {
            "cms_plan_id": plan.cms_plan_id,
            "cms_plan_version": plan.plan_version,
            "cms_plan_hash": plan.plan_hash,
            "cms_plan_status": plan.status.value,
            "cms_repair_count": repairs,
            "cms_plan": {
                "cms_plan_id": plan.cms_plan_id,
                "plan_version": plan.plan_version,
                "plan_hash": plan.plan_hash,
                "pages_count": len(plan.pages),
                "components_count": len(plan.components),
                "collections_count": len(plan.content_models),
                "scenario": plan.repository_change_plan.scenario,
            },
            "current_step": "generate_and_validate_cms_plan",
            "iteration_count": 1,
            "updated_at": utc_now().isoformat(),
            "step_history": [
                _step(
                    "generate_and_validate_cms_plan",
                    "completed" if report.passed else "failed",
                    {
                        "cms_plan_id": plan.cms_plan_id,
                        "plan_version": plan.plan_version,
                        "repairs": repairs,
                        "passed": report.passed,
                    },
                )
            ],
        }

    async def await_human_plan_approval(state: AgentState) -> dict[str, Any]:
        org_id = str(state["organization_id"])
        plan_id = str(state["cms_plan_id"])
        plan_doc = await plan_repo.get_plan(plan_id, org_id)
        assert plan_doc is not None
        plan = CMSPlan(**plan_doc)

        if not plan.validation_report or not plan.validation_report.passed:
            return {
                "cms_generation_status": CMSGenerationStatus.FAILED.value,
                "cms_plan_status": CMSPlanStatus.FAILED.value,
                "current_step": "await_human_plan_approval",
                "iteration_count": 1,
                "step_history": [_step("await_human_plan_approval", "failed")],
            }

        # Mandatory human approval gate bound to exact plan_version and plan_hash
        resume_val = interrupt(
            {
                "stage": "cms_plan_approval",
                "title": "Approve Website-Specific CMSPlan",
                "question": "Review pages, components, content models, MongoDB schema, and repo changes before generation.",
                "cms_plan_id": plan.cms_plan_id,
                "plan_version": plan.plan_version,
                "plan_hash": plan.plan_hash,
            }
        )

        decision = "reject"
        reviewer_id = str(state.get("user_id") or "")
        comment = None
        if isinstance(resume_val, dict):
            decision = str(resume_val.get("decision", "reject")).lower()
            reviewer_id = str(resume_val.get("reviewer_id") or reviewer_id)
            comment = resume_val.get("comment")
            supplied_hash = resume_val.get("plan_hash")
            supplied_ver = resume_val.get("plan_version")
            if supplied_hash and supplied_hash != plan.plan_hash:
                decision = "reject"
                comment = "Plan hash mismatch; approval invalidated."
            if supplied_ver is not None and int(supplied_ver) != plan.plan_version:
                decision = "reject"
                comment = "Plan version mismatch; approval invalidated."

        if decision == "approve":
            await plan_repo.update_plan(
                plan.cms_plan_id,
                org_id,
                {"status": CMSPlanStatus.APPROVED.value},
            )
            await thread_repo.append_audit_log(
                {
                    "audit_id": f"aud_{uuid.uuid4().hex[:12]}",
                    "organization_id": org_id,
                    "user_id": reviewer_id,
                    "project_id": plan.project_id,
                    "thread_id": plan.thread_id,
                    "action": AuditAction.CMS_PLAN_APPROVED.value,
                    "details": {
                        "cms_plan_id": plan.cms_plan_id,
                        "plan_version": plan.plan_version,
                        "plan_hash": plan.plan_hash,
                        "comment": comment,
                    },
                }
            )
            return {
                "cms_plan_status": CMSPlanStatus.APPROVED.value,
                "approval_status": ApprovalStatus.APPROVED.value,
                "cms_generation_status": CMSGenerationStatus.RUNNING.value,
                "current_step": "await_human_plan_approval",
                "iteration_count": 1,
                "updated_at": utc_now().isoformat(),
                "step_history": [_step("await_human_plan_approval", "approved")],
            }

        await plan_repo.update_plan(
            plan.cms_plan_id,
            org_id,
            {"status": CMSPlanStatus.REJECTED.value},
        )
        await thread_repo.append_audit_log(
            {
                "audit_id": f"aud_{uuid.uuid4().hex[:12]}",
                "organization_id": org_id,
                "user_id": reviewer_id,
                "project_id": plan.project_id,
                "thread_id": plan.thread_id,
                "action": AuditAction.CMS_PLAN_REJECTED.value,
                "details": {
                    "cms_plan_id": plan.cms_plan_id,
                    "plan_version": plan.plan_version,
                    "plan_hash": plan.plan_hash,
                    "comment": comment,
                },
            }
        )
        return {
            "cms_plan_status": CMSPlanStatus.REJECTED.value,
            "approval_status": ApprovalStatus.REJECTED.value,
            "cms_generation_status": CMSGenerationStatus.REJECTED.value,
            "current_step": "await_human_plan_approval",
            "iteration_count": 1,
            "updated_at": utc_now().isoformat(),
            "step_history": [_step("await_human_plan_approval", "rejected")],
        }

    async def generate_cms_implementation(
        state: AgentState,
        config: RunnableConfig,
    ) -> dict[str, Any]:
        org_id = str(state["organization_id"])
        plan_doc = await plan_repo.get_plan(str(state["cms_plan_id"]), org_id)
        assert plan_doc is not None
        plan = CMSPlan(**plan_doc)

        urls = state.get("input_urls") or {}
        gen_result = await generator_service.generate_and_apply(
            plan=plan,
            user_id=str(state.get("user_id") or "system"),
            github_writer=github_writer_service,
            repository_url=urls.get("frontend_repository_url"),
            encrypted_access_reference=config.get("configurable", {}).get("encrypted_github_ref"),
        )
        gh_result = gen_result["github"]

        await thread_repo.append_audit_log(
            {
                "audit_id": f"aud_{uuid.uuid4().hex[:12]}",
                "organization_id": org_id,
                "user_id": state.get("user_id"),
                "project_id": plan.project_id,
                "thread_id": plan.thread_id,
                "action": AuditAction.CMS_GENERATION_COMPLETED.value,
                "details": {
                    "generation_id": gen_result["generation_id"],
                    "seeded_pages": gen_result["seeded_pages_count"],
                    "github_status": gh_result["status"],
                },
            }
        )

        file_descriptors = [
            {
                "path": f["path"],
                "language": f["language"],
                "purpose": f["purpose"],
            }
            for f in gen_result["generated_files"]
        ]
        return {
            "cms_generation_status": CMSGenerationStatus.COMPLETED.value,
            "generated_files": file_descriptors,
            "cms_artifacts_manifest": {
                "generation_id": gen_result["generation_id"],
                "seeded_pages_count": gen_result["seeded_pages_count"],
                "github_integration": gh_result,
            },
            "current_step": "generate_cms_implementation",
            "iteration_count": 1,
            "updated_at": utc_now().isoformat(),
            "step_history": [
                _step(
                    "generate_cms_implementation",
                    "completed",
                    {
                        "generation_id": gen_result["generation_id"],
                        "files": len(file_descriptors),
                    },
                )
            ],
        }

    def route_after_approval(state: AgentState) -> str:
        if state.get("cms_plan_status") == CMSPlanStatus.APPROVED.value:
            return "generate_cms_implementation"
        return END

    graph = StateGraph(AgentState)
    graph.add_node("load_and_validate_site_model", load_and_validate_site_model)
    graph.add_node("generate_and_validate_cms_plan", generate_and_validate_cms_plan)
    graph.add_node("await_human_plan_approval", await_human_plan_approval)
    graph.add_node("generate_cms_implementation", generate_cms_implementation)

    graph.add_edge(START, "load_and_validate_site_model")
    graph.add_edge("load_and_validate_site_model", "generate_and_validate_cms_plan")
    graph.add_edge("generate_and_validate_cms_plan", "await_human_plan_approval")
    graph.add_conditional_edges(
        "await_human_plan_approval",
        route_after_approval,
        {
            "generate_cms_implementation": "generate_cms_implementation",
            END: END,
        },
    )
    graph.add_edge("generate_cms_implementation", END)

    return graph.compile()
