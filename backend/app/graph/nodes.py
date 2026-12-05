"""Phase 1 LangGraph node implementations."""

from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.types import interrupt

from app.core.constants import ApprovalStatus, WorkflowStatus
from app.core.exceptions import AppException
from app.graph.state import AgentState
from app.services.github_service import GitHubService
from app.services.llm_service import LLMService
from app.utils.serializers import utc_now
from app.utils.url_utils import extract_domain, normalize_url
from app.utils.validators import (
    validate_github_repo_url,
    validate_http_url,
    validate_sitemap_url,
)


def _step_record(step: str, status: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "step": step,
        "status": status,
        "timestamp": utc_now().isoformat(),
        "details": details or {},
    }


def make_nodes(
    *,
    llm_service: LLMService,
    github_service: GitHubService,
) -> dict[str, Any]:
    """Build Phase 1 LangGraph node callables with injected services."""

    async def validate_input(state: AgentState) -> dict[str, Any]:
        now = utc_now().isoformat()
        urls = dict(state.get("input_urls") or {})
        errors: list[str] = []
        normalized: dict[str, str | None] = {
            "website_url": None,
            "sitemap_url": None,
            "frontend_repository_url": None,
            "backend_repository_url": None,
        }

        try:
            if urls.get("website_url"):
                normalized["website_url"] = normalize_url(validate_http_url(str(urls["website_url"])))
            if urls.get("sitemap_url"):
                normalized["sitemap_url"] = normalize_url(validate_sitemap_url(str(urls["sitemap_url"])))
            if urls.get("frontend_repository_url"):
                normalized["frontend_repository_url"] = validate_github_repo_url(
                    str(urls["frontend_repository_url"])
                )
            if urls.get("backend_repository_url"):
                normalized["backend_repository_url"] = validate_github_repo_url(
                    str(urls["backend_repository_url"])
                )
            if not any(normalized.values()):
                errors.append("No valid website, sitemap, or repository URL provided.")
        except AppException as exc:
            errors.append(exc.message)

        status = WorkflowStatus.FAILED.value if errors else WorkflowStatus.RUNNING.value
        return {
            "input_urls": normalized,
            "errors": errors,
            "workflow_status": status,
            "current_step": "validate_input",
            "iteration_count": 1,
            "updated_at": now,
            "step_history": [
                _step_record(
                    "validate_input",
                    "failed" if errors else "completed",
                    {"validated_keys": [k for k, v in normalized.items() if v]},
                )
            ],
        }

    async def classify_input(state: AgentState) -> dict[str, Any]:
        now = utc_now().isoformat()
        urls = state.get("input_urls") or {}
        classification = await llm_service.classify_input(
            {
                "project_name": state.get("project_name"),
                **urls,
            }
        )
        return {
            "input_type": classification.input_mode.value,
            "current_step": "classify_input",
            "iteration_count": 1,
            "updated_at": now,
            "analysis_manifest": {
                "classification": classification.model_dump(mode="json"),
            },
            "step_history": [
                _step_record(
                    "classify_input",
                    "completed",
                    {
                        "input_type": classification.input_mode.value,
                        "planned_subgraphs": classification.planned_subgraphs,
                    },
                )
            ],
        }

    async def initialize_project(state: AgentState) -> dict[str, Any]:
        now = utc_now().isoformat()
        return {
            "current_step": "initialize_project",
            "iteration_count": 1,
            "updated_at": now,
            "step_history": [
                _step_record(
                    "initialize_project",
                    "completed",
                    {
                        "project_id": state.get("project_id"),
                        "organization_id": state.get("organization_id"),
                    },
                )
            ],
        }

    async def initialize_thread(state: AgentState) -> dict[str, Any]:
        now = utc_now().isoformat()
        return {
            "current_step": "initialize_thread",
            "iteration_count": 1,
            "updated_at": now,
            "step_history": [
                _step_record(
                    "initialize_thread",
                    "completed",
                    {"thread_id": state.get("thread_id")},
                )
            ],
        }

    async def check_repository_access(
        state: AgentState,
        config: RunnableConfig,
    ) -> dict[str, Any]:
        now = utc_now().isoformat()
        urls = state.get("input_urls") or {}
        configurable = config.get("configurable", {})
        encrypted_ref = configurable.get("encrypted_github_ref")
        perform_remote = bool(configurable.get("perform_remote_github_check", False))

        repo_check = await github_service.verify_repositories(
            frontend_repository_url=urls.get("frontend_repository_url"),
            backend_repository_url=urls.get("backend_repository_url"),
            encrypted_access_reference=encrypted_ref,
            perform_remote_check=perform_remote,
        )

        errors: list[str] = []
        status = state.get("workflow_status", WorkflowStatus.RUNNING.value)
        if not repo_check.get("all_accessible", True):
            errors.append("One or more GitHub repositories could not be accessed with provided permissions.")
            status = WorkflowStatus.FAILED.value

        return {
            "repository_metadata": repo_check,
            "errors": errors,
            "workflow_status": status,
            "current_step": "check_repository_access",
            "iteration_count": 1,
            "updated_at": now,
            "step_history": [
                _step_record(
                    "check_repository_access",
                    "failed" if errors else "completed",
                    {"repositories": list((repo_check.get("repositories") or {}).keys())},
                )
            ],
        }

    async def initialize_analysis(state: AgentState) -> dict[str, Any]:
        now = utc_now().isoformat()
        urls = state.get("input_urls") or {}
        domains = [
            extract_domain(u)
            for key in ("website_url", "sitemap_url")
            if (u := urls.get(key))
        ]
        manifest = {
            "phase": "phase_1_foundation",
            "input_type": state.get("input_type"),
            "target_domains": domains,
            "deployment_preferences": state.get("deployment_preferences") or {},
            "ready_for_phase_2": True,
        }

        approval_status = state.get("approval_status", ApprovalStatus.NOT_REQUIRED.value)
        pending_question: str | None = None
        workflow_status = state.get("workflow_status", WorkflowStatus.RUNNING.value)

        if state.get("require_approval", True):
            pending_question = (
                "Confirm Phase 1 setup and authorize readiness for downstream CMS analysis."
            )
            # LangGraph official Human-in-the-Loop interrupt; suspends and checkpoints state.
            resume_payload = interrupt(
                {
                    "stage": "phase_1_readiness",
                    "title": "Phase 1 Initialization & Scope Approval",
                    "question": pending_question,
                    "input_type": state.get("input_type"),
                    "manifest": manifest,
                }
            )
            decision = "approve"
            if isinstance(resume_payload, dict):
                decision = str(resume_payload.get("decision", "approve")).lower()

            if decision == "reject":
                approval_status = ApprovalStatus.REJECTED.value
                workflow_status = WorkflowStatus.CANCELLED.value
                pending_question = None
            elif decision == "request_changes":
                approval_status = ApprovalStatus.CHANGES_REQUESTED.value
                workflow_status = WorkflowStatus.PAUSED.value
            else:
                approval_status = ApprovalStatus.APPROVED.value
                workflow_status = WorkflowStatus.RUNNING.value
                pending_question = None

        return {
            "analysis_manifest": manifest,
            "approval_status": approval_status,
            "pending_question": pending_question,
            "workflow_status": workflow_status,
            "current_step": "initialize_analysis",
            "iteration_count": 1,
            "updated_at": now,
            "step_history": [
                _step_record(
                    "initialize_analysis",
                    "completed",
                    {"approval_status": approval_status, "domains": domains},
                )
            ],
        }

    async def persist_state(state: AgentState) -> dict[str, Any]:
        now = utc_now().isoformat()
        return {
            "current_step": "persist_state",
            "iteration_count": 1,
            "updated_at": now,
            "step_history": [
                _step_record(
                    "persist_state",
                    "completed",
                    {"workflow_status": state.get("workflow_status")},
                )
            ],
        }

    async def workflow_complete(state: AgentState) -> dict[str, Any]:
        now = utc_now().isoformat()
        current_status = state.get("workflow_status", WorkflowStatus.RUNNING.value)
        if state.get("errors") or current_status == WorkflowStatus.FAILED.value:
            final_status = WorkflowStatus.FAILED.value
        elif current_status == WorkflowStatus.CANCELLED.value:
            final_status = WorkflowStatus.CANCELLED.value
        elif current_status == WorkflowStatus.PAUSED.value:
            final_status = WorkflowStatus.PAUSED.value
        else:
            final_status = WorkflowStatus.COMPLETED.value

        return {
            "workflow_status": final_status,
            "current_step": "workflow_complete",
            "iteration_count": 1,
            "updated_at": now,
            "step_history": [
                _step_record(
                    "workflow_complete",
                    final_status,
                    {"final_status": final_status},
                )
            ],
        }

    return {
        "validate_input": validate_input,
        "classify_input": classify_input,
        "initialize_project": initialize_project,
        "initialize_thread": initialize_thread,
        "check_repository_access": check_repository_access,
        "initialize_analysis": initialize_analysis,
        "persist_state": persist_state,
        "workflow_complete": workflow_complete,
    }
