"""Deterministic + LLM semantic validator and bounded repair engine for CMSPlan."""

import json
import re
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from app.core.constants import CMSPermission, ROLE_PERMISSIONS
from app.core.exceptions import AuthorizationError
from app.prompts.cms_planning import build_cms_plan_semantic_review_prompt
from app.prompts.system_prompts import ORCHESTRATOR_SYSTEM_PROMPT
from app.schemas.cms_plan import (
    CMSPlan,
    CMSPlanValidationIssue,
    CMSPlanValidationReport,
    compute_cms_plan_hash,
)
from app.schemas.site_model import SiteModel
from app.services.llm_service import LLMService

VALID_ROUTE_RE = re.compile(r"^/[A-Za-z0-9\-_./]*$")
VALID_COLLECTION_RE = re.compile(r"^[a-z][a-z0-9_]{1,63}$")


def assert_cms_permission(user: dict[str, Any], permission: CMSPermission) -> None:
    """Enforce server-side RBAC permission checks for CMS runtime operations."""
    from app.core.constants import UserRole

    role_raw = str(user.get("role", "viewer")).lower()
    try:
        role = UserRole(role_raw)
    except ValueError as exc:
        raise AuthorizationError(f"Unrecognized user role '{role_raw}'") from exc

    allowed = ROLE_PERMISSIONS.get(role, frozenset())
    if permission not in allowed:
        raise AuthorizationError(
            f"Role '{role.value}' lacks required CMS permission '{permission.value}'"
        )


class CMSPlanValidator:
    """Validates CMSPlan deterministically and via semantic LLM review with max 2 repairs."""

    def __init__(self, llm_service: LLMService | None = None) -> None:
        self._llm = llm_service or LLMService()

    def validate_deterministic(
        self,
        plan: CMSPlan,
        site_model: SiteModel,
    ) -> tuple[bool, list[CMSPlanValidationIssue]]:
        """Run strict structural and cross-reference validation over CMSPlan."""
        issues: list[CMSPlanValidationIssue] = []

        if not plan.pages:
            issues.append(
                CMSPlanValidationIssue(
                    severity="error",
                    code="MISSING_PAGES",
                    message="CMSPlan must define at least one page architecture entry.",
                    location="pages",
                )
            )

        if not plan.components:
            issues.append(
                CMSPlanValidationIssue(
                    severity="error",
                    code="MISSING_COMPONENTS",
                    message="CMSPlan must define at least one reusable component.",
                    location="components",
                )
            )

        # Check duplicate component IDs & fields
        component_by_id: dict[str, Any] = {}
        for comp in plan.components:
            if comp.component_id in component_by_id:
                issues.append(
                    CMSPlanValidationIssue(
                        severity="error",
                        code="DUPLICATE_COMPONENT_ID",
                        message=f"Duplicate component_id '{comp.component_id}'.",
                        location=f"components.{comp.component_id}",
                    )
                )
            component_by_id[comp.component_id] = comp

            if not comp.rendering_implementation_ref:
                issues.append(
                    CMSPlanValidationIssue(
                        severity="error",
                        code="MISSING_RENDERER_REF",
                        message=f"Component '{comp.component_id}' lacks rendering_implementation_ref.",
                        location=f"components.{comp.component_id}",
                    )
                )

            seen_props: set[str] = set()
            for prop in comp.props_schema:
                if prop.name in seen_props:
                    issues.append(
                        CMSPlanValidationIssue(
                            severity="error",
                            code="DUPLICATE_PROP",
                            message=f"Duplicate prop '{prop.name}' in component '{comp.component_id}'.",
                            location=f"components.{comp.component_id}.{prop.name}",
                        )
                    )
                seen_props.add(prop.name)

        # Validate pages, routes, and component references
        seen_routes: set[str] = set()
        for page in plan.pages:
            if not VALID_ROUTE_RE.match(page.route):
                issues.append(
                    CMSPlanValidationIssue(
                        severity="error",
                        code="INVALID_ROUTE",
                        message=f"Invalid route '{page.route}'; must start with '/'.",
                        location=f"pages.{page.route}",
                    )
                )
            if page.route in seen_routes:
                issues.append(
                    CMSPlanValidationIssue(
                        severity="error",
                        code="DUPLICATE_ROUTE",
                        message=f"Duplicate page route '{page.route}'.",
                        location=f"pages.{page.route}",
                    )
                )
            seen_routes.add(page.route)

            for sec in page.sections:
                if sec.component_id not in component_by_id:
                    issues.append(
                        CMSPlanValidationIssue(
                            severity="error",
                            code="INVALID_COMPONENT_REF",
                            message=f"Page '{page.route}' references unknown component_id '{sec.component_id}'.",
                            location=f"pages.{page.route}.sections.{sec.section_id}",
                        )
                    )

        # Validate content collections & relationships
        collection_names: set[str] = set()
        for col in plan.content_models:
            if not VALID_COLLECTION_RE.match(col.collection_name):
                issues.append(
                    CMSPlanValidationIssue(
                        severity="error",
                        code="INVALID_COLLECTION_NAME",
                        message=f"Invalid collection name '{col.collection_name}'.",
                        location=f"content_models.{col.collection_name}",
                    )
                )
            if col.collection_name in collection_names:
                issues.append(
                    CMSPlanValidationIssue(
                        severity="error",
                        code="DUPLICATE_COLLECTION",
                        message=f"Duplicate collection '{col.collection_name}'.",
                        location=f"content_models.{col.collection_name}",
                    )
                )
            collection_names.add(col.collection_name)
            if not col.fields:
                issues.append(
                    CMSPlanValidationIssue(
                        severity="error",
                        code="EMPTY_COLLECTION_FIELDS",
                        message=f"Collection '{col.collection_name}' has no fields.",
                        location=f"content_models.{col.collection_name}",
                    )
                )

        for col in plan.content_models:
            for field in col.fields:
                if field.field_type == "relation" and field.relationship_target:
                    if field.relationship_target not in collection_names:
                        issues.append(
                            CMSPlanValidationIssue(
                                severity="error",
                                code="BROKEN_RELATIONSHIP",
                                message=(
                                    f"Field '{field.name}' in '{col.collection_name}' targets "
                                    f"missing collection '{field.relationship_target}'."
                                ),
                                location=f"content_models.{col.collection_name}.{field.name}",
                            )
                        )

        # Validate MongoDB architecture, APIs, permissions, and frontend requirements
        if not plan.mongodb_architecture.collections:
            issues.append(
                CMSPlanValidationIssue(
                    severity="error",
                    code="MISSING_MONGO_SCHEMA",
                    message="MongoDB architecture must specify runtime collections.",
                    location="mongodb_architecture",
                )
            )
        if not plan.api_architecture:
            issues.append(
                CMSPlanValidationIssue(
                    severity="error",
                    code="MISSING_API_SPEC",
                    message="CMSPlan must define CMS API endpoints.",
                    location="api_architecture",
                )
            )
        if not plan.auth_and_permissions.roles:
            issues.append(
                CMSPlanValidationIssue(
                    severity="error",
                    code="MISSING_PERMISSIONS",
                    message="CMSPlan must define role-based permission rules.",
                    location="auth_and_permissions",
                )
            )
        if not plan.frontend_integration.shared_component_renderer:
            issues.append(
                CMSPlanValidationIssue(
                    severity="error",
                    code="NON_SHARED_RENDERER",
                    message="Editor and public renderer must share the same component implementation.",
                    location="frontend_integration",
                )
            )
        if not plan.repository_change_plan.files:
            issues.append(
                CMSPlanValidationIssue(
                    severity="error",
                    code="MISSING_REPO_PLAN",
                    message="Repository change plan must list files to create or preserve.",
                    location="repository_change_plan",
                )
            )

        # Ensure every discovered SiteModel route is represented (if routes exist)
        for sm_route in site_model.routes:
            norm_path = sm_route.path if sm_route.path.startswith("/") else f"/{sm_route.path}"
            if norm_path not in seen_routes:
                issues.append(
                    CMSPlanValidationIssue(
                        severity="warning",
                        code="UNMAPPED_SITEMAP_ROUTE",
                        message=f"SiteModel route '{norm_path}' is not mapped in CMSPlan pages.",
                        location=f"pages.{norm_path}",
                    )
                )

        has_errors = any(i.severity == "error" for i in issues)
        return (not has_errors), issues

    async def validate_full(
        self,
        plan: CMSPlan,
        site_model: SiteModel,
        *,
        repair_iterations: int = 0,
    ) -> CMSPlanValidationReport:
        """Run deterministic validation followed by optional LLM semantic review."""
        det_ok, issues = self.validate_deterministic(plan, site_model)

        semantic_ok = True
        semantic_summary = "Deterministic validation passed; LLM semantic review skipped (mock/offline mode)."

        if det_ok and self._llm.get_chat_model() is not None:
            sm_summary = {
                "source_type": site_model.source_type.value,
                "routes": [r.path for r in site_model.routes],
                "page_classifications": site_model.page_classifications,
                "reusable_components": [c.name for c in site_model.reusable_components],
                "framework_info": site_model.framework_info,
            }
            plan_summary = {
                "pages": [p.route for p in plan.pages],
                "components": [c.puck_component_type for c in plan.components],
                "content_models": [c.collection_name for c in plan.content_models],
                "scenario": plan.repository_change_plan.scenario,
            }
            outcome = await self._llm.invoke_with_retry(
                [
                    SystemMessage(content=ORCHESTRATOR_SYSTEM_PROMPT),
                    HumanMessage(
                        content=build_cms_plan_semantic_review_prompt(sm_summary, plan_summary)
                    ),
                ],
                operation_name="cms_plan_semantic_review",
            )
            if outcome.success and outcome.content:
                try:
                    parsed = json.loads(outcome.content)
                    semantic_ok = bool(parsed.get("passed", True))
                    semantic_summary = str(parsed.get("summary", "Semantic review completed."))
                    for sem_issue in parsed.get("issues") or []:
                        issues.append(
                            CMSPlanValidationIssue(
                                severity="error" if not semantic_ok else "warning",
                                code=str(sem_issue.get("code", "SEMANTIC_ISSUE")),
                                message=str(sem_issue.get("message", "")),
                                location="semantic_review",
                            )
                        )
                except Exception:
                    semantic_summary = "LLM semantic review response unparseable; deterministic checks govern."
            elif outcome.degraded and outcome.warning:
                semantic_summary = outcome.warning
                issues.append(
                    CMSPlanValidationIssue(
                        severity="warning",
                        code="LLM_SEMANTIC_UNAVAILABLE",
                        message=outcome.warning,
                        location="semantic_review",
                    )
                )

        passed = det_ok and semantic_ok
        return CMSPlanValidationReport(
            deterministic_passed=det_ok,
            semantic_passed=semantic_ok,
            passed=passed,
            issues=issues,
            semantic_summary=semantic_summary,
            repair_iterations=repair_iterations,
        )

    def repair_plan(
        self,
        plan: CMSPlan,
        report: CMSPlanValidationReport,
        site_model: SiteModel,
    ) -> CMSPlan:
        """Deterministically repair structural issues identified during validation."""
        updated = plan.model_copy(deep=True)
        existing_comp_ids = {c.component_id for c in updated.components}

        # Repair duplicate component IDs
        deduped_components = []
        seen_cids: set[str] = set()
        for comp in updated.components:
            if comp.component_id in seen_cids:
                continue
            seen_cids.add(comp.component_id)
            if not comp.rendering_implementation_ref:
                comp.rendering_implementation_ref = f"@/features/cms/components/{comp.puck_component_type}"
            deduped_components.append(comp)
        updated.components = deduped_components
        existing_comp_ids = seen_cids

        # Ensure fallback RichTextSection exists if pages reference unknown components
        if existing_comp_ids:
            fallback_comp = updated.components[0]
            for page in updated.pages:
                if not page.route.startswith("/"):
                    page.route = f"/{page.route}"
                for sec in page.sections:
                    if sec.component_id not in existing_comp_ids:
                        sec.component_id = fallback_comp.component_id
                        sec.component_type = fallback_comp.puck_component_type

        # Repair duplicate routes
        unique_pages = []
        seen_routes: set[str] = set()
        for page in updated.pages:
            if page.route not in seen_routes:
                seen_routes.add(page.route)
                unique_pages.append(page)
        updated.pages = unique_pages

        # Repair broken collection relationships
        valid_cols = {c.collection_name for c in updated.content_models}
        for col in updated.content_models:
            for field in col.fields:
                if field.field_type == "relation" and field.relationship_target not in valid_cols:
                    field.field_type = "string"
                    field.relationship_target = None

        updated.plan_hash = compute_cms_plan_hash(updated)
        return updated
