"""Approved CMS code, Puck configuration, and runtime seed generator (Phase 3)."""

import json
import uuid
from typing import Any

from pymongo.errors import DuplicateKeyError

from app.core.constants import CMSPlanStatus, ContentPublishStatus
from app.core.exceptions import AuthorizationError, ExternalServiceError
from app.database.repositories.cms_plan_repository import CMSPlanRepository
from app.database.repositories.cms_runtime_repository import CMSRuntimeRepository
from app.database.repositories.site_model_repository import SiteModelRepository
from app.schemas.cms_plan import CMSPlan, ComponentSpec, compute_cms_plan_hash
from app.schemas.site_model import SiteModel
from app.services.github_writer_service import GitHubWriterService
from app.utils.serializers import utc_now


def _escape_ts_string(value: str) -> str:
    return json.dumps(value)


def _render_puck_config_tsx(plan: CMSPlan) -> str:
    """Generate a real @puckeditor/core Config file tailored strictly to approved CMSPlan components."""
    component_entries: list[str] = []
    for comp in plan.components:
        fields_lines: list[str] = []
        for field in comp.props_schema:
            puck_type = field.puck_field_type if field.puck_field_type in {"text", "textarea", "number", "select", "radio"} else "textarea"
            options = field.options
            if puck_type == "radio" and not options:
                options = [{"label": "Yes", "value": "true"}, {"label": "No", "value": "false"}]
            if puck_type == "select" and not options:
                puck_type = "text"
            options_ts = f", options: {json.dumps(options)}" if puck_type in {"select", "radio"} else ""
            name_ts = _escape_ts_string(field.name)
            fields_lines.append(
                f"        {name_ts}: {{ type: '{puck_type}', label: {name_ts}{options_ts} }},"
            )
        fields_block = "\n".join(fields_lines)
        defaults_json = json.dumps(comp.default_props, indent=8)
        entry = f"""    {_escape_ts_string(comp.puck_component_type)}: {{
      label: {_escape_ts_string(comp.name)},
      fields: {{
{fields_block}
      }},
      defaultProps: {defaults_json},
      render: (props: Record<string, unknown>) => (
        <SharedCmsBlockRenderer componentType={{{_escape_ts_string(comp.puck_component_type)}}} props={{props}} />
      ),
    }}"""
        component_entries.append(entry)

    joined_components = ",\n".join(component_entries)
    return f"""// Auto-generated from approved CMSPlan {plan.cms_plan_id} v{plan.plan_version} ({plan.plan_hash[:12]})
import type {{ Config }} from "@puckeditor/core";
import {{ SharedCmsBlockRenderer }} from "./SharedCmsBlockRenderer";

export const cmsPuckConfig: Config = {{
  root: {{
    fields: {{
      title: {{ type: "text", label: "Page Title" }},
      seoDescription: {{ type: "textarea", label: "Meta Description" }},
    }},
  }},
  components: {{
{joined_components}
  }},
}};
"""


def _render_shared_block_tsx(components: list[ComponentSpec]) -> str:
    """Generate shared TSX block renderer used identically by Puck editor and public pages."""
    known = ", ".join(json.dumps(c.puck_component_type) for c in components)
    return f"""// Unified Shared CMS Block Renderer — identical rendering in Puck editor, draft preview, and public view
import React from "react";

export const APPROVED_CMS_COMPONENTS = [{known}] as const;

export function SharedCmsBlockRenderer({{
  componentType,
  props,
}}: {{
  componentType: string;
  props: Record<string, unknown>;
}}) {{
  const heading = String(props.heading || props.title || componentType);
  const body = String(props.body || props.subtitle || props.description || "");
  const ctaLabel = props.ctaLabel ? String(props.ctaLabel) : null;
  const ctaHref =
    typeof props.ctaHref === "string" && (props.ctaHref.startsWith("/") || props.ctaHref.startsWith("https://"))
      ? props.ctaHref
      : "#";
  const image =
    typeof props.backgroundImage === "string" &&
    (props.backgroundImage.startsWith("/") || props.backgroundImage.startsWith("https://"))
      ? props.backgroundImage
      : null;
  let items: Array<Record<string, unknown>> = [];
  try {{
    const parsed: unknown = JSON.parse(String(props.itemsJson || "[]"));
    if (Array.isArray(parsed)) {{
      items = parsed.filter((item) => item && typeof item === "object");
    }}
  }} catch {{
    items = [];
  }}
  const columns = props.columns === "2" ? 2 : 3;

  return (
    <section data-cms-component={{componentType}} className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
      {{image && <img src={{image}} alt="" style={{{{ width: "100%", height: "auto" }}}} />}}
      <h2 className="text-xl font-bold text-slate-900">{{heading}}</h2>
      {{body && <p className="mt-2 whitespace-pre-line text-sm text-slate-600">{{body}}</p>}}
      {{items.length > 0 && (
        <ul
          style={{{{
            display: "grid",
            gap: "0.75rem",
            gridTemplateColumns: `repeat(auto-fit, minmax(min(100%, ${{Math.floor(60 / columns)}}rem), 1fr))`,
          }}}}
        >
          {{items.map((item, index) => (
            <li key={{index}}>
              <strong>{{String(item.title || item.name || item.question || "")}}</strong>
              <p>{{String(item.description || item.summary || item.answer || "")}}</p>
            </li>
          ))}}
        </ul>
      )}}
      {{ctaLabel && (
        <a
          href={{ctaHref}}
          className="mt-4 inline-block rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white"
        >
          {{ctaLabel}}
        </a>
      )}}
    </section>
  );
}}
"""


def _render_public_renderer_tsx(plan: CMSPlan) -> str:
    return f"""// Public page renderer consuming the identical SharedCmsBlockRenderer & cmsPuckConfig
import {{ Render, type Data }} from "@puckeditor/core";
import {{ cmsPuckConfig }} from "./puck-config";

export function CmsPublishedPageView({{ data }}: {{ data: Data }}) {{
  return <Render config={{cmsPuckConfig}} data={{data}} />;
}}
// Plan Hash: {plan.plan_hash}
"""


class CMSGeneratorService:
    """Generates Puck configs, shared TSX components, and initial draft pages from approved CMSPlan."""

    def __init__(
        self,
        *,
        plan_repo: CMSPlanRepository,
        runtime_repo: CMSRuntimeRepository,
        site_model_repo: SiteModelRepository,
    ) -> None:
        self._plan_repo = plan_repo
        self._runtime_repo = runtime_repo
        self._site_model_repo = site_model_repo

    async def generate_and_apply(
        self,
        *,
        plan: CMSPlan,
        user_id: str,
        github_writer: GitHubWriterService,
        repository_url: str | None,
        encrypted_access_reference: str | None,
    ) -> dict[str, Any]:
        """Generate, push to the isolated branch, and record the true outcome."""
        generation_id = f"gen_{plan.cms_plan_id}_v{plan.plan_version}"
        try:
            result = await self.generate_from_approved_plan(plan=plan, user_id=user_id)
            github = await github_writer.apply_to_isolated_branch(
                plan=plan,
                repository_url=repository_url,
                generated_files=result["generated_files"],
                encrypted_access_reference=encrypted_access_reference,
            )
        except Exception as exc:
            await self._plan_repo.update_generation_run(
                generation_id,
                plan.organization_id,
                {"status": "failed", "error": type(exc).__name__},
            )
            raise

        if github["applied"] or github["status"] == "skipped_no_repository":
            status = "completed"
        elif github["status"] == "skipped_no_write_token":
            status = "not_pushed"
        else:
            status = "failed"
        await self._plan_repo.update_generation_run(
            generation_id,
            plan.organization_id,
            {"status": status, "github_integration": github, "error": None},
        )
        if status == "failed":
            raise ExternalServiceError(
                f"CMS files were not committed to GitHub ({github['status']}). Approve again to retry."
            )
        return {**result, "github": github}

    async def generate_from_approved_plan(
        self,
        *,
        plan: CMSPlan,
        user_id: str,
    ) -> dict[str, Any]:
        """Verify explicit plan approval, generate artifacts, and seed initial CMS draft pages."""
        if plan.status != CMSPlanStatus.APPROVED:
            raise AuthorizationError(
                "CMS implementation generation requires an explicitly APPROVED CMSPlan."
            )
        if compute_cms_plan_hash(plan) != plan.plan_hash:
            raise AuthorizationError("CMSPlan content does not match the approved plan hash.")

        sm_doc = await self._site_model_repo.get_by_id(plan.site_model_id, plan.organization_id)
        site_model = SiteModel(**sm_doc) if sm_doc else None

        puck_config_code = _render_puck_config_tsx(plan)
        shared_renderer_code = _render_shared_block_tsx(plan.components)
        public_renderer_code = _render_public_renderer_tsx(plan)
        manifest_json = json.dumps(
            {
                "cms_plan_id": plan.cms_plan_id,
                "plan_version": plan.plan_version,
                "plan_hash": plan.plan_hash,
                "project_id": plan.project_id,
                "pages": [p.model_dump(mode="json") for p in plan.pages],
                "components": [c.puck_component_type for c in plan.components],
                "collections": [m.collection_name for m in plan.content_models],
                "media_architecture": plan.media_architecture.model_dump(mode="json"),
            },
            indent=2,
        )

        generated_files = [
            {
                "path": "src/cms/generated/SharedCmsBlockRenderer.tsx",
                "language": "tsx",
                "purpose": "Unified shared React renderer used identically in Puck editor and public renderer",
                "content": shared_renderer_code,
            },
            {
                "path": "src/cms/generated/puck-config.tsx",
                "language": "tsx",
                "purpose": "Dynamic @puckeditor/core Config generated from approved CMSPlan components",
                "content": puck_config_code,
            },
            {
                "path": "src/cms/generated/CmsPublishedPageView.tsx",
                "language": "tsx",
                "purpose": "Public Puck Render wrapper for published page payloads",
                "content": public_renderer_code,
            },
            {
                "path": "src/cms/generated/cms-manifest.json",
                "language": "json",
                "purpose": "SiteModel-derived CMS architecture manifest bound to approved plan hash",
                "content": manifest_json,
            },
        ]

        # Seed draft pages for every planned route (NEVER auto-published; human publishes explicitly)
        seeded_pages_count = 0
        comp_by_id = {c.component_id: c for c in plan.components}
        for page_spec in plan.pages:
            existing = await self._runtime_repo.get_page_by_route(
                page_spec.route, plan.project_id, plan.organization_id
            )
            if existing is not None:
                continue

            content_blocks: list[dict[str, Any]] = []
            for idx, sec in enumerate(sorted(page_spec.sections, key=lambda s: s.order)):
                comp = comp_by_id.get(sec.component_id)
                merged_props = dict(comp.default_props if comp else {})
                merged_props.update(sec.default_props)
                if sec.heading and "heading" in merged_props:
                    merged_props["heading"] = sec.heading
                content_blocks.append(
                    {
                        "type": sec.component_type,
                        "props": {
                            "id": f"{sec.section_id}_{idx}_{uuid.uuid4().hex[:6]}",
                            **merged_props,
                        },
                    }
                )

            puck_data = {
                "root": {"props": {"title": page_spec.title, "route": page_spec.route}},
                "content": content_blocks,
                "zones": {},
            }
            page_id = f"pg_{uuid.uuid4().hex[:12]}"
            try:
                await self._runtime_repo.insert_page(
                    {
                        "page_id": page_id,
                        "project_id": plan.project_id,
                        "organization_id": plan.organization_id,
                        "cms_plan_id": plan.cms_plan_id,
                        "route": page_spec.route,
                        "title": page_spec.title,
                        "page_type": page_spec.page_type.value,
                        "template_name": page_spec.template_name,
                        "status": ContentPublishStatus.DRAFT.value,
                        "draft_data": puck_data,
                        "published_data": None,
                        "seo_meta": {"title": page_spec.title},
                        "current_version": 1,
                        "published_version": None,
                        "published_at": None,
                    }
                )
            except DuplicateKeyError:
                continue  # another run seeded this route first
            await self._runtime_repo.create_page_version(
                {
                    "version_id": f"ver_{uuid.uuid4().hex[:12]}",
                    "page_id": page_id,
                    "project_id": plan.project_id,
                    "organization_id": plan.organization_id,
                    "version_number": 1,
                    "title": page_spec.title,
                    "puck_data": puck_data,
                    "seo_meta": {"title": page_spec.title},
                    "created_by": user_id,
                    "change_note": f"Initial draft seeded from approved CMSPlan v{plan.plan_version}",
                }
            )
            seeded_pages_count += 1

        # Seed default global navigation & branding if absent
        existing_settings = await self._runtime_repo.get_settings(
            plan.project_id, plan.organization_id
        )
        if existing_settings is None:
            raw_nav = (
                (site_model.navigation_structure or {}).get("primary_nav")
                if site_model
                else []
            )
            nav_links = [
                {"label": str(item.get("label") or item.get("text") or item.get("route") or "Home"), "href": str(item.get("route") or item.get("href") or "/")}
                for item in (raw_nav or [])
                if isinstance(item, dict)
            ]
            if not nav_links:
                nav_links = [{"label": p.title, "href": p.route} for p in plan.pages[:6]]
            await self._runtime_repo.upsert_settings(
                {
                    "settings_id": f"set_{uuid.uuid4().hex[:12]}",
                    "project_id": plan.project_id,
                    "organization_id": plan.organization_id,
                    "navigation": nav_links,
                    "footer_links": [],
                    "branding": {"primary_color": "#0f172a"},
                    "site_title": plan.project_name,
                }
            )

        # Stable per plan version, so a retry updates the same run instead of adding another.
        generation_id = f"gen_{plan.cms_plan_id}_v{plan.plan_version}"
        await self._plan_repo.upsert_generation_run(
            {
                "generation_id": generation_id,
                "organization_id": plan.organization_id,
                "project_id": plan.project_id,
                "cms_plan_id": plan.cms_plan_id,
                "plan_version": plan.plan_version,
                "plan_hash": plan.plan_hash,
                "status": "generating",
                "generated_files": generated_files,
                "seeded_pages_count": seeded_pages_count,
                "created_by": user_id,
                "generated_at": utc_now(),
            }
        )

        return {
            "generation_id": generation_id,
            "seeded_pages_count": seeded_pages_count,
            "generated_files": generated_files,
        }
