"""Unified SiteModel synthesis and MongoDB persistence service."""

import uuid
from collections import Counter
from typing import Any

from app.core.constants import InputMode, PageType
from app.database.repositories.analysis_repository import AnalysisRepository
from app.database.repositories.site_model_repository import SiteModelRepository
from app.schemas.analysis import SitemapInfo
from app.schemas.site_model import (
    ApiEndpointDescriptor,
    AssetReference,
    ComponentDescriptor,
    DataModelDescriptor,
    EvidenceRef,
    PageSummary,
    RouteSummary,
    SiteModel,
)


class SiteModelService:
    """Merges Phase 2 crawl and repository findings into a validated Pydantic v2 SiteModel."""

    def __init__(
        self,
        *,
        analysis_repo: AnalysisRepository,
        site_model_repo: SiteModelRepository,
    ) -> None:
        self._analysis_repo = analysis_repo
        self._site_model_repo = site_model_repo

    async def build_and_persist(
        self,
        *,
        analysis_id: str,
        project_id: str,
        project_name: str,
        thread_id: str,
        organization_id: str,
        source_type: InputMode,
        website_url: str | None,
        sitemap_info: SitemapInfo | None,
        repository_metadata: dict[str, Any],
    ) -> SiteModel:
        """Load persisted routes, pages, and repo analyses and build a validated SiteModel."""
        routes_docs, _ = await self._analysis_repo.list_routes(
            analysis_id, organization_id, limit=500
        )
        pages_docs, _ = await self._analysis_repo.list_pages(
            analysis_id, organization_id, limit=500
        )
        repo_docs = await self._analysis_repo.list_repo_analyses(analysis_id, organization_id)

        pages_by_url = {p["canonical_url"]: p for p in pages_docs}

        route_summaries: list[RouteSummary] = []
        for r in routes_docs:
            page_doc = pages_by_url.get(r["canonical_url"])
            pt = PageType(page_doc["page_type"]) if page_doc else PageType.CUSTOM
            route_summaries.append(
                RouteSummary(
                    route_id=r["route_id"],
                    path=r["path"],
                    canonical_url=r["canonical_url"],
                    crawl_status=r["crawl_status"],
                    page_type=pt,
                )
            )

        page_summaries: list[PageSummary] = []
        classification_counts: Counter[str] = Counter()
        page_sections: list[dict[str, Any]] = []
        asset_references: list[AssetReference] = []
        seen_assets: set[str] = set()
        nav_items: list[dict[str, str]] = []
        seen_nav: set[str] = set()
        source_evidence: list[EvidenceRef] = []

        for p in pages_docs:
            pt = PageType(p.get("page_type", PageType.CUSTOM.value))
            classification_counts[pt.value] += 1
            sections = p.get("sections") or []
            section_types = [str(s.get("section_type", "content")) for s in sections]
            page_summaries.append(
                PageSummary(
                    page_id=p["page_id"],
                    route_path=p["route_path"],
                    title=p.get("title"),
                    page_type=pt,
                    confidence=float(p.get("classification_confidence", 0.5)),
                    section_types=section_types,
                    has_forms=bool(p.get("forms")),
                )
            )
            for s in sections[:10]:
                page_sections.append(
                    {
                        "route_path": p["route_path"],
                        "page_type": pt.value,
                        **s,
                    }
                )
            for media in (p.get("media") or [])[:25]:
                src = str(media.get("src") or "")
                if src and src not in seen_assets:
                    seen_assets.add(src)
                    asset_references.append(
                        AssetReference(
                            url=src,
                            asset_type=str(media.get("media_type", "image")),
                            alt=media.get("alt"),
                            found_on_route=p["route_path"],
                        )
                    )
            for nav in p.get("navigation_links") or []:
                href = str(nav.get("href") or "")
                if href and href not in seen_nav:
                    seen_nav.add(href)
                    nav_items.append({"label": str(nav.get("label") or ""), "href": href})

            source_evidence.append(
                EvidenceRef(
                    source_kind="webpage",
                    location=p["canonical_url"],
                    summary=f"Crawled {p['route_path']} classified as {pt.value}",
                )
            )

        fe_repo = next((r for r in repo_docs if r.get("role") == "frontend"), None)
        be_repo = next((r for r in repo_docs if r.get("role") == "backend"), None)

        framework_info: dict[str, Any] = {}
        reusable_components: list[ComponentDescriptor] = []
        component_properties: dict[str, list[dict[str, Any]]] = {}
        design_tokens: dict[str, Any] = {}
        existing_apis: list[ApiEndpointDescriptor] = []
        existing_data_models: list[DataModelDescriptor] = []
        auth_metadata: dict[str, Any] = {}
        integration_constraints: list[str] = []

        if fe_repo:
            framework_info["frontend"] = {
                "language": fe_repo.get("language"),
                "framework": fe_repo.get("framework"),
                "framework_version": fe_repo.get("framework_version"),
                "routing_architecture": fe_repo.get("routing_architecture"),
                "styling_system": fe_repo.get("styling_system"),
            }
            design_tokens = fe_repo.get("design_tokens") or {}
            for comp in fe_repo.get("reusable_components") or []:
                name = str(comp.get("name") or "")
                if not name:
                    continue
                props = list(comp.get("props") or [])
                reusable_components.append(
                    ComponentDescriptor(
                        name=name,
                        source_path=comp.get("source_path"),
                        props=props,
                        detected_from="repository",
                    )
                )
                component_properties[name] = props
            if fe_repo.get("existing_cms_integrations"):
                integration_constraints.append(
                    f"Existing frontend CMS dependencies: {', '.join(fe_repo['existing_cms_integrations'])}"
                )
            if fe_repo.get("auth_implementation"):
                auth_metadata["frontend"] = fe_repo["auth_implementation"]
            for ev_path in (fe_repo.get("evidence_paths") or [])[:10]:
                source_evidence.append(
                    EvidenceRef(
                        source_kind="frontend_repo",
                        location=ev_path,
                        summary="Inspected frontend source artifact",
                    )
                )

        if be_repo:
            framework_info["backend"] = {
                "language": be_repo.get("language"),
                "framework": be_repo.get("framework"),
                "database_technology": be_repo.get("database_technology"),
            }
            for ep in be_repo.get("discovered_endpoints") or []:
                existing_apis.append(
                    ApiEndpointDescriptor(
                        method=str(ep.get("method", "GET")),
                        path=str(ep.get("path", "/")),
                        source_file=str(ep.get("source_file", "unknown")),
                    )
                )
            for dm in be_repo.get("data_models") or []:
                existing_data_models.append(
                    DataModelDescriptor(
                        name=str(dm.get("name", "Model")),
                        source_file=str(dm.get("source_file", "unknown")),
                        fields=list(dm.get("fields") or []),
                        database_tech=be_repo.get("database_technology"),
                    )
                )
            if be_repo.get("auth_implementation") or be_repo.get("user_roles"):
                auth_metadata["backend"] = {
                    **(be_repo.get("auth_implementation") or {}),
                    "roles": be_repo.get("user_roles") or [],
                }
            for ev_path in (be_repo.get("evidence_paths") or [])[:10]:
                source_evidence.append(
                    EvidenceRef(
                        source_kind="backend_repo",
                        location=ev_path,
                        summary="Inspected backend source artifact",
                    )
                )

        missing_information: list[str] = []
        if source_type in (InputMode.MODE_A_SITEMAP_URL, InputMode.MODE_B_WEBSITE_URL) and not fe_repo:
            missing_information.append("No frontend source repository provided; component tree inferred from DOM only.")
        if not be_repo:
            missing_information.append("No backend repository provided; CMS API endpoints must be generated or mapped in Phase 3.")
        if source_type in (InputMode.MODE_A_SITEMAP_URL, InputMode.MODE_B_WEBSITE_URL, InputMode.MODE_E_WEBSITE_AND_REPOS) and not pages_docs:
            missing_information.append("No live webpage DOM snapshots were successfully extracted.")

        confidence = self._compute_confidence(
            source_type=source_type,
            pages_docs=pages_docs,
            fe_repo=fe_repo,
            be_repo=be_repo,
            sitemap_info=sitemap_info,
        )

        cms_requirements = {
            "editable_page_types": sorted(classification_counts.keys()),
            "requires_media_cdn": len(asset_references) > 0,
            "media_cdn_provider": "hostinger_cdn",
            "requires_form_handling": any(p.has_forms for p in page_summaries),
            "requires_component_mapping": len(reusable_components) > 0,
        }

        existing_model = await self._site_model_repo.get_by_analysis(analysis_id, organization_id)
        site_model_id = (
            existing_model["site_model_id"]
            if existing_model
            else f"sm_{uuid.uuid4().hex[:12]}"
        )

        model = SiteModel(
            site_model_id=site_model_id,
            analysis_id=analysis_id,
            project_id=project_id,
            project_name=project_name,
            thread_id=thread_id,
            organization_id=organization_id,
            source_type=source_type,
            website_url=website_url,
            sitemap_info=sitemap_info,
            framework_info=framework_info,
            repository_metadata=repository_metadata,
            routes=route_summaries,
            pages=page_summaries,
            page_classifications=dict(classification_counts),
            page_sections=page_sections[:120],
            reusable_components=reusable_components,
            component_properties=component_properties,
            design_tokens=design_tokens,
            asset_references=asset_references,
            navigation_structure={"primary_nav": nav_items},
            existing_apis=existing_apis,
            existing_data_models=existing_data_models,
            authentication_metadata=auth_metadata,
            cms_requirements=cms_requirements,
            integration_constraints=integration_constraints,
            analysis_confidence=confidence,
            missing_information=missing_information,
            source_evidence=source_evidence[:100],
        )

        saved = await self._site_model_repo.upsert_site_model(model.model_dump(mode="python"))
        return SiteModel(**saved)

    @staticmethod
    def _compute_confidence(
        *,
        source_type: InputMode,
        pages_docs: list[dict[str, Any]],
        fe_repo: dict[str, Any] | None,
        be_repo: dict[str, Any] | None,
        sitemap_info: SitemapInfo | None,
    ) -> float:
        score = 0.25
        if pages_docs:
            avg_page_conf = sum(
                float(p.get("classification_confidence", 0.5)) for p in pages_docs
            ) / len(pages_docs)
            score += 0.35 * avg_page_conf
        if sitemap_info and sitemap_info.parsed_sitemaps:
            score += 0.1
        if fe_repo and fe_repo.get("files_inspected_count", 0) > 0:
            score += 0.2
        if be_repo and be_repo.get("files_inspected_count", 0) > 0:
            score += 0.1
        if source_type in (InputMode.MODE_C_FRONTEND_REPO, InputMode.MODE_D_FRONTEND_AND_BACKEND_REPOS):
            score += 0.15 if fe_repo else 0.0
        return round(min(1.0, score), 3)
