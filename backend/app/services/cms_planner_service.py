"""Website-specific CMSPlan generator deriving pages, components, collections, and repo plans from SiteModel."""

import uuid
from typing import Any

from app.core.constants import (
    CMSPermission,
    CMSPlanStatus,
    InputMode,
    PageType,
    ROLE_PERMISSIONS,
    UserRole,
)
from app.database.repositories.analysis_repository import AnalysisRepository
from app.schemas.cms_plan import (
    AuthAndPermissionsSpec,
    CMSApiEndpointSpec,
    CMSPlan,
    CollectionFieldSpec,
    ComponentPropField,
    ComponentSpec,
    ContentCollectionSpec,
    FrontendIntegrationSpec,
    MongoArchitectureSpec,
    MongoCollectionSpec,
    MongoIndexSpec,
    PageArchitectureSpec,
    PageSectionBlueprint,
    RepoChangePlan,
    RepoFileChange,
    RolePermissionRule,
    compute_cms_plan_hash,
)
from app.schemas.site_model import SiteModel
from app.services.media_service import MediaService


SECTION_TO_COMPONENT: dict[str, tuple[str, str, str]] = {
    "hero": ("comp_hero", "HeroSection", "Primary hero banner with headline, subtitle, and CTA."),
    "service_list": ("comp_service_grid", "ServiceGrid", "Structured grid of offered services."),
    "product_list": ("comp_product_grid", "ProductGrid", "Structured catalogue grid of products."),
    "blog_list": ("comp_blog_list", "BlogListSection", "Listing of published blog/news articles."),
    "pricing_grid": ("comp_pricing_grid", "PricingGrid", "Pricing tiers and comparison cards."),
    "cards_grid": ("comp_feature_grid", "FeatureCardGrid", "Reusable multi-column card grid."),
    "form": ("comp_contact_form", "ContactFormSection", "Structured lead/contact form block."),
    "table": ("comp_data_table", "DataTableSection", "Structured tabular specification block."),
    "content": ("comp_rich_text", "RichTextSection", "Editable rich-text content section."),
}


class CMSPlannerService:
    """Derives a validated, website-specific CMSPlan strictly from a persisted SiteModel."""

    def __init__(
        self,
        *,
        analysis_repo: AnalysisRepository,
        media_service: MediaService,
    ) -> None:
        self._analysis_repo = analysis_repo
        self._media = media_service

    async def generate_plan(
        self,
        *,
        site_model: SiteModel,
        plan_version: int = 1,
        cms_plan_id: str | None = None,
    ) -> CMSPlan:
        """Build a website-specific CMSPlan solely from observed SiteModel & Phase 2 evidence."""
        pages_docs, _ = await self._analysis_repo.list_pages(
            site_model.analysis_id, site_model.organization_id, limit=200
        )
        repo_docs = await self._analysis_repo.list_repo_analyses(
            site_model.analysis_id, site_model.organization_id
        )

        components_map: dict[str, ComponentSpec] = {}
        page_specs: list[PageArchitectureSpec] = []

        global_components: list[str] = []
        nav_items = (site_model.navigation_structure or {}).get("primary_nav") or []
        if nav_items:
            global_components.append("Navigation")
        if any(p.get("footer_summary", {}).get("present") for p in pages_docs):
            global_components.append("Footer")

        pages_by_url = {p.get("canonical_url"): p for p in pages_docs}

        # Build PageArchitectureSpec & evidenced ComponentSpecs from actual crawled pages
        if pages_docs:
            for page_doc in pages_docs:
                route = str(page_doc.get("route_path") or "/")
                if not route.startswith("/"):
                    route = f"/{route}"
                page_type = PageType(page_doc.get("page_type", PageType.CUSTOM.value))
                title = str(page_doc.get("title") or route)
                sections = page_doc.get("sections") or []

                section_blueprints: list[PageSectionBlueprint] = []
                for idx, sec in enumerate(sections):
                    sec_type = str(sec.get("section_type") or "content")
                    comp_spec = self._ensure_component_for_section(
                        sec_type, sec, components_map
                    )
                    section_blueprints.append(
                        PageSectionBlueprint(
                            section_id=f"sec_{idx + 1}",
                            component_id=comp_spec.component_id,
                            component_type=comp_spec.puck_component_type,
                            heading=sec.get("heading"),
                            order=idx,
                            editable=True,
                            locked_fields=["id", "section_type"],
                            default_props={
                                **comp_spec.default_props,
                                **({"heading": sec["heading"]} if sec.get("heading") else {}),
                            },
                        )
                    )

                if page_type == PageType.FAQ and "comp_faq" not in components_map:
                    faq_comp = self._build_faq_component()
                    components_map[faq_comp.component_id] = faq_comp
                    section_blueprints.append(
                        PageSectionBlueprint(
                            section_id=f"sec_{len(section_blueprints) + 1}",
                            component_id=faq_comp.component_id,
                            component_type=faq_comp.puck_component_type,
                            heading="Frequently Asked Questions",
                            order=len(section_blueprints),
                            editable=True,
                            locked_fields=["id"],
                            default_props=faq_comp.default_props,
                        )
                    )

                if not section_blueprints:
                    fallback = self._ensure_component_for_section("content", {}, components_map)
                    section_blueprints.append(
                        PageSectionBlueprint(
                            section_id="sec_1",
                            component_id=fallback.component_id,
                            component_type=fallback.puck_component_type,
                            heading=title,
                            order=0,
                            editable=True,
                            locked_fields=["id"],
                            default_props={**fallback.default_props, "heading": title},
                        )
                    )

                dyn_cols = self._page_dynamic_collections(page_type, sections)
                page_specs.append(
                    PageArchitectureSpec(
                        route=route,
                        title=title,
                        page_type=page_type,
                        template_name=self._template_name_for_type(page_type),
                        sections=section_blueprints,
                        global_components=list(global_components),
                        editable_sections_count=sum(1 for s in section_blueprints if s.editable),
                        locked_sections_count=sum(1 for s in section_blueprints if not s.editable),
                        dynamic_collections=dyn_cols,
                        seo_preserved=True,
                    )
                )
        else:
            # Repository-only or zero-crawled-pages path: derive routes from SiteModel.routes & repo components
            fe_repo = next((r for r in repo_docs if r.get("role") == "frontend"), None)
            repo_routes = [r.path for r in site_model.routes]
            if not repo_routes and fe_repo:
                for comp_path in fe_repo.get("page_components") or []:
                    derived_route = self._route_from_page_file(comp_path)
                    if derived_route not in repo_routes:
                        repo_routes.append(derived_route)
            if not repo_routes:
                repo_routes = ["/"]

            for route in repo_routes:
                norm_route = route if route.startswith("/") else f"/{route}"
                fallback = self._ensure_component_for_section("content", {}, components_map)
                page_specs.append(
                    PageArchitectureSpec(
                        route=norm_route,
                        title=f"Page {norm_route}",
                        page_type=PageType.HOME if norm_route == "/" else PageType.CUSTOM,
                        template_name="HomeTemplate" if norm_route == "/" else "CustomTemplate",
                        sections=[
                            PageSectionBlueprint(
                                section_id="sec_1",
                                component_id=fallback.component_id,
                                component_type=fallback.puck_component_type,
                                heading=f"Section for {norm_route}",
                                order=0,
                                editable=True,
                                locked_fields=["id"],
                                default_props=fallback.default_props,
                            )
                        ],
                        global_components=list(global_components),
                        editable_sections_count=1,
                        locked_sections_count=0,
                        dynamic_collections=[],
                        seo_preserved=True,
                    )
                )

        # Merge reusable components evidenced in frontend repository
        for repo_comp in site_model.reusable_components:
            comp_id = f"comp_repo_{repo_comp.name.lower()}"
            if comp_id in components_map:
                continue
            prop_fields = [
                ComponentPropField(
                    name=str(p.get("name", "value")),
                    prop_type=self._map_ts_type_to_prop(str(p.get("type", "string"))),
                    puck_field_type=self._map_ts_type_to_puck(str(p.get("type", "string"))),
                    editable=True,
                    required=not bool(p.get("optional", False)),
                    default_value="",
                )
                for p in (repo_comp.props or [])
                if p.get("name")
            ] or [
                ComponentPropField(
                    name="heading",
                    prop_type="string",
                    puck_field_type="text",
                    editable=True,
                    required=False,
                    default_value=repo_comp.name,
                )
            ]
            components_map[comp_id] = ComponentSpec(
                component_id=comp_id,
                name=repo_comp.name,
                description=f"Repository component derived from {repo_comp.source_path or 'frontend repo'}.",
                puck_component_type=repo_comp.name,
                props_schema=prop_fields,
                editable_fields=[f.name for f in prop_fields if f.editable],
                locked_fields=["id"],
                default_props={f.name: f.default_value for f in prop_fields if f.default_value is not None},
                rendering_implementation_ref=f"@/features/cms/components/{repo_comp.name}",
                evidence_sources=[repo_comp.source_path or "frontend_repository"],
            )

        # Derive content collections strictly from observed SiteModel evidence
        content_models = self._derive_content_collections(site_model, pages_docs)
        mongo_arch = self._build_mongo_architecture(content_models)
        api_specs = self._build_cms_api_architecture(content_models)
        auth_spec = self._build_auth_spec()
        media_spec = self._media.get_architecture_spec()
        repo_plan = self._build_repo_change_plan(
            site_model=site_model,
            repo_docs=repo_docs,
            components=list(components_map.values()),
            pages=page_specs,
        )

        risks = list(site_model.missing_information)
        if not media_spec.configured:
            risks.append(media_spec.status_note)
        if not pages_by_url and site_model.source_type in (
            InputMode.MODE_A_SITEMAP_URL,
            InputMode.MODE_B_WEBSITE_URL,
        ):
            risks.append("No live DOM pages were crawled; template sections use baseline RichTextSection.")

        plan = CMSPlan(
            cms_plan_id=cms_plan_id or f"plan_{uuid.uuid4().hex[:12]}",
            project_id=site_model.project_id,
            project_name=site_model.project_name,
            organization_id=site_model.organization_id,
            thread_id=site_model.thread_id,
            analysis_id=site_model.analysis_id,
            site_model_id=site_model.site_model_id,
            plan_version=plan_version,
            status=CMSPlanStatus.DRAFT,
            website_url=site_model.website_url,
            existing_cms_strategy=repo_plan.scenario,
            pages=page_specs,
            components=list(components_map.values()),
            content_models=content_models,
            mongodb_architecture=mongo_arch,
            api_architecture=api_specs,
            auth_and_permissions=auth_spec,
            media_architecture=media_spec,
            frontend_integration=FrontendIntegrationSpec(),
            repository_change_plan=repo_plan,
            risks_and_assumptions=risks,
        )
        plan.plan_hash = compute_cms_plan_hash(plan)
        return plan

    def apply_modifications(
        self,
        plan: CMSPlan,
        modifications: dict[str, Any],
    ) -> CMSPlan:
        """Apply human-requested modifications and bump plan_version + plan_hash."""
        updated = plan.model_copy(deep=True)
        updated.plan_version += 1
        updated.status = CMSPlanStatus.DRAFT

        exclude_collections = set(modifications.get("exclude_collections") or [])
        if exclude_collections:
            updated.content_models = [
                c for c in updated.content_models if c.collection_name not in exclude_collections
            ]

        add_risk = modifications.get("reviewer_note")
        if add_risk:
            updated.risks_and_assumptions.append(f"Reviewer requested: {add_risk}")

        updated.plan_hash = compute_cms_plan_hash(updated)
        return updated

    def _ensure_component_for_section(
        self,
        section_type: str,
        section_data: dict[str, Any],
        components_map: dict[str, ComponentSpec],
    ) -> ComponentSpec:
        comp_id, comp_type, desc = SECTION_TO_COMPONENT.get(
            section_type,
            ("comp_rich_text", "RichTextSection", "Editable rich-text content section."),
        )
        if comp_id in components_map:
            return components_map[comp_id]

        props_schema = self._default_props_for_component(comp_type, section_data)
        spec = ComponentSpec(
            component_id=comp_id,
            name=comp_type,
            description=desc,
            puck_component_type=comp_type,
            props_schema=props_schema,
            editable_fields=[p.name for p in props_schema if p.editable],
            locked_fields=["id", "section_type"],
            default_props={p.name: p.default_value for p in props_schema if p.default_value is not None},
            validation_rules=["All URLs must use http/https or relative paths."],
            rendering_implementation_ref=f"@/features/cms/components/{comp_type}",
            evidence_sources=[f"webpage_section:{section_type}"],
        )
        components_map[comp_id] = spec
        return spec

    @staticmethod
    def _default_props_for_component(
        comp_type: str,
        section_data: dict[str, Any],
    ) -> list[ComponentPropField]:
        heading_default = str(section_data.get("heading") or "Section Heading")
        if comp_type == "HeroSection":
            return [
                ComponentPropField(name="heading", prop_type="string", puck_field_type="text", required=True, default_value=heading_default),
                ComponentPropField(name="subtitle", prop_type="text", puck_field_type="textarea", default_value=str(section_data.get("summary") or "")),
                ComponentPropField(name="ctaLabel", prop_type="string", puck_field_type="text", default_value="Learn More"),
                ComponentPropField(name="ctaHref", prop_type="url", puck_field_type="text", default_value="/contact"),
                ComponentPropField(name="backgroundImage", prop_type="image", puck_field_type="text", default_value=""),
            ]
        if comp_type in ("ServiceGrid", "ProductGrid", "FeatureCardGrid", "PricingGrid", "BlogListSection"):
            return [
                ComponentPropField(name="heading", prop_type="string", puck_field_type="text", required=True, default_value=heading_default),
                ComponentPropField(
                    name="columns",
                    prop_type="select",
                    puck_field_type="select",
                    default_value="3",
                    options=[{"label": "2 Columns", "value": "2"}, {"label": "3 Columns", "value": "3"}],
                ),
                ComponentPropField(name="itemsJson", prop_type="text", puck_field_type="textarea", default_value="[]"),
            ]
        if comp_type == "ContactFormSection":
            return [
                ComponentPropField(name="heading", prop_type="string", puck_field_type="text", required=True, default_value=heading_default),
                ComponentPropField(name="submitLabel", prop_type="string", puck_field_type="text", default_value="Send Message"),
                ComponentPropField(name="successMessage", prop_type="string", puck_field_type="text", default_value="Thank you for reaching out."),
            ]
        return [
            ComponentPropField(name="heading", prop_type="string", puck_field_type="text", default_value=heading_default),
            ComponentPropField(name="body", prop_type="text", puck_field_type="textarea", required=True, default_value=str(section_data.get("summary") or "")),
        ]

    @staticmethod
    def _build_faq_component() -> ComponentSpec:
        props = [
            ComponentPropField(name="heading", prop_type="string", puck_field_type="text", required=True, default_value="Frequently Asked Questions"),
            ComponentPropField(name="itemsJson", prop_type="text", puck_field_type="textarea", default_value="[]"),
        ]
        return ComponentSpec(
            component_id="comp_faq",
            name="FAQSection",
            description="Expandable question and answer list derived from FAQ page.",
            puck_component_type="FAQSection",
            props_schema=props,
            editable_fields=["heading", "itemsJson"],
            locked_fields=["id"],
            default_props={"heading": "Frequently Asked Questions", "itemsJson": "[]"},
            rendering_implementation_ref="@/features/cms/components/FAQSection",
            evidence_sources=["page_type:faq"],
        )

    def _derive_content_collections(
        self,
        site_model: SiteModel,
        pages_docs: list[dict[str, Any]],
    ) -> list[ContentCollectionSpec]:
        collections: list[ContentCollectionSpec] = []
        classifications = site_model.page_classifications or {}
        section_types = {str(s.get("section_type") or "") for s in (site_model.page_sections or [])}
        corpus = " ".join(
            f"{p.get('route_path', '')} {p.get('title', '')}".lower() for p in pages_docs
        )

        # Blog Posts ONLY if blog evidence exists
        if (
            classifications.get(PageType.BLOG_LISTING.value, 0) > 0
            or classifications.get(PageType.BLOG_DETAIL.value, 0) > 0
            or "blog_list" in section_types
        ):
            collections.append(
                ContentCollectionSpec(
                    collection_name="blog_posts",
                    display_name="Blog Posts",
                    description="Editorial articles derived from blog listing/detail pages.",
                    slug_required=True,
                    indexes=["slug", "published_at"],
                    derived_from_evidence=["page_type:blog_listing/blog_detail"],
                    fields=[
                        CollectionFieldSpec(name="title", field_type="string", required=True),
                        CollectionFieldSpec(name="slug", field_type="slug", required=True, unique=True),
                        CollectionFieldSpec(name="excerpt", field_type="text"),
                        CollectionFieldSpec(name="body", field_type="richtext", required=True),
                        CollectionFieldSpec(name="cover_image", field_type="image"),
                        CollectionFieldSpec(name="published_at", field_type="date"),
                    ],
                )
            )

        # Products ONLY if product evidence exists
        if (
            classifications.get(PageType.PRODUCT.value, 0) > 0
            or classifications.get(PageType.CATEGORY.value, 0) > 0
            or "product_list" in section_types
        ):
            collections.append(
                ContentCollectionSpec(
                    collection_name="products",
                    display_name="Products",
                    description="Product catalogue items derived from product pages/lists.",
                    slug_required=True,
                    indexes=["slug", "sku"],
                    derived_from_evidence=["page_type:product or section:product_list"],
                    fields=[
                        CollectionFieldSpec(name="name", field_type="string", required=True),
                        CollectionFieldSpec(name="slug", field_type="slug", required=True, unique=True),
                        CollectionFieldSpec(name="summary", field_type="text"),
                        CollectionFieldSpec(name="price", field_type="number", required=True),
                        CollectionFieldSpec(name="image_url", field_type="image"),
                        CollectionFieldSpec(name="in_stock", field_type="boolean", default_value=True),
                    ],
                )
            )

        # Services ONLY if service evidence exists
        if classifications.get(PageType.SERVICE.value, 0) > 0 or "service_list" in section_types:
            collections.append(
                ContentCollectionSpec(
                    collection_name="services",
                    display_name="Services",
                    description="Service offerings derived from service pages/grids.",
                    slug_required=True,
                    indexes=["slug"],
                    derived_from_evidence=["page_type:service or section:service_list"],
                    fields=[
                        CollectionFieldSpec(name="title", field_type="string", required=True),
                        CollectionFieldSpec(name="slug", field_type="slug", required=True, unique=True),
                        CollectionFieldSpec(name="description", field_type="richtext", required=True),
                        CollectionFieldSpec(name="icon_or_image", field_type="image"),
                    ],
                )
            )

        # FAQ ONLY if FAQ evidence exists
        if classifications.get(PageType.FAQ.value, 0) > 0 or "faq" in corpus:
            collections.append(
                ContentCollectionSpec(
                    collection_name="faq_items",
                    display_name="FAQ Items",
                    description="Question & answer entries derived from FAQ page.",
                    slug_required=False,
                    indexes=["order"],
                    derived_from_evidence=["page_type:faq"],
                    fields=[
                        CollectionFieldSpec(name="question", field_type="string", required=True),
                        CollectionFieldSpec(name="answer", field_type="richtext", required=True),
                        CollectionFieldSpec(name="order", field_type="number", default_value=0),
                    ],
                )
            )

        # Portfolio / Case studies ONLY if portfolio evidence exists
        if classifications.get(PageType.PORTFOLIO.value, 0) > 0:
            collections.append(
                ContentCollectionSpec(
                    collection_name="portfolio_projects",
                    display_name="Portfolio Projects",
                    description="Portfolio/case study records derived from portfolio pages.",
                    slug_required=True,
                    indexes=["slug"],
                    derived_from_evidence=["page_type:portfolio"],
                    fields=[
                        CollectionFieldSpec(name="title", field_type="string", required=True),
                        CollectionFieldSpec(name="slug", field_type="slug", required=True, unique=True),
                        CollectionFieldSpec(name="summary", field_type="text"),
                        CollectionFieldSpec(name="cover_image", field_type="image"),
                    ],
                )
            )

        # Team members ONLY if repeated cards on /about or /team
        if any("/team" in str(p.get("route_path", "")).lower() for p in pages_docs) or (
            classifications.get(PageType.ABOUT.value, 0) > 0 and "cards_grid" in section_types
        ):
            collections.append(
                ContentCollectionSpec(
                    collection_name="team_members",
                    display_name="Team Members",
                    description="Team profiles derived from repeated card structures on About/Team pages.",
                    slug_required=False,
                    indexes=["name"],
                    derived_from_evidence=["about/team cards_grid"],
                    fields=[
                        CollectionFieldSpec(name="name", field_type="string", required=True),
                        CollectionFieldSpec(name="role_title", field_type="string", required=True),
                        CollectionFieldSpec(name="bio", field_type="text"),
                        CollectionFieldSpec(name="avatar_url", field_type="image"),
                    ],
                )
            )

        return collections

    @staticmethod
    def _build_mongo_architecture(content_models: list[ContentCollectionSpec]) -> MongoArchitectureSpec:
        collections = [
            MongoCollectionSpec(
                collection_name="cms_pages",
                purpose="Stores draft and published Puck JSON trees per website route.",
                storage_strategy="referenced",
                relationships=["project_id -> projects", "cms_plan_id -> cms_plans"],
                indexes=[
                    MongoIndexSpec(keys=["page_id"], unique=True, name="uq_cms_pages_page_id"),
                    MongoIndexSpec(
                        keys=["organization_id", "project_id", "route"],
                        unique=True,
                        name="uq_cms_pages_org_project_route",
                    ),
                ],
                supports_draft_published_split=True,
                supports_version_history=True,
            ),
            MongoCollectionSpec(
                collection_name="cms_page_versions",
                purpose="Immutable per-edit snapshots enabling version comparison & restoration.",
                storage_strategy="referenced",
                relationships=["page_id -> cms_pages"],
                indexes=[
                    MongoIndexSpec(
                        keys=["organization_id", "page_id", "version_number"],
                        unique=True,
                        name="uq_cms_page_versions_page_ver",
                    )
                ],
                supports_draft_published_split=False,
                supports_version_history=True,
            ),
            MongoCollectionSpec(
                collection_name="cms_settings",
                purpose="Project-scoped navigation, footer links, and branding tokens.",
                storage_strategy="embedded_snapshot",
                indexes=[
                    MongoIndexSpec(
                        keys=["organization_id", "project_id"],
                        unique=True,
                        name="uq_cms_settings_org_project",
                    )
                ],
                supports_draft_published_split=False,
            ),
        ]
        if content_models:
            collections.append(
                MongoCollectionSpec(
                    collection_name="cms_collection_items",
                    purpose=(
                        "Unified tenant-isolated storage for derived dynamic collections: "
                        + ", ".join(c.collection_name for c in content_models)
                    ),
                    storage_strategy="referenced",
                    relationships=["project_id -> projects"],
                    indexes=[
                        MongoIndexSpec(
                            keys=["organization_id", "project_id", "collection_name"],
                            name="idx_cms_items_org_project_col",
                        )
                    ],
                    supports_draft_published_split=True,
                )
            )
        return MongoArchitectureSpec(collections=collections)

    @staticmethod
    def _build_cms_api_architecture(
        content_models: list[ContentCollectionSpec],
    ) -> list[CMSApiEndpointSpec]:
        endpoints = [
            CMSApiEndpointSpec(
                method="GET",
                path="/api/v1/cms/{project_id}/workspace",
                summary="Retrieve CMS config, plan, and page/collection counts.",
                required_permission=CMSPermission.VIEW_CONTENT.value,
                response_schema="CMSWorkspaceSummary",
            ),
            CMSApiEndpointSpec(
                method="GET",
                path="/api/v1/cms/{project_id}/pages",
                summary="List CMS pages with draft & published metadata.",
                required_permission=CMSPermission.VIEW_CONTENT.value,
                response_schema="list[CMSPageResponse]",
            ),
            CMSApiEndpointSpec(
                method="POST",
                path="/api/v1/cms/{project_id}/pages",
                summary="Create a new draft CMS page.",
                required_permission=CMSPermission.CREATE_CONTENT.value,
                request_schema="CMSPageCreateRequest",
                response_schema="CMSPageResponse",
            ),
            CMSApiEndpointSpec(
                method="PUT",
                path="/api/v1/cms/{project_id}/pages/{page_id}",
                summary="Save draft Puck JSON changes and record version snapshot.",
                required_permission=CMSPermission.EDIT_CONTENT.value,
                request_schema="CMSPageUpdateRequest",
                response_schema="CMSPageResponse",
            ),
            CMSApiEndpointSpec(
                method="POST",
                path="/api/v1/cms/{project_id}/pages/{page_id}/publish",
                summary="Explicitly publish current draft to public rendering.",
                required_permission=CMSPermission.PUBLISH_CONTENT.value,
                response_schema="CMSPageResponse",
            ),
            CMSApiEndpointSpec(
                method="POST",
                path="/api/v1/cms/{project_id}/pages/{page_id}/unpublish",
                summary="Unpublish page from public rendering.",
                required_permission=CMSPermission.PUBLISH_CONTENT.value,
                response_schema="CMSPageResponse",
            ),
            CMSApiEndpointSpec(
                method="POST",
                path="/api/v1/cms/{project_id}/pages/{page_id}/versions/{version_number}/restore",
                summary="Restore a previous page version into draft.",
                required_permission=CMSPermission.EDIT_CONTENT.value,
                response_schema="CMSPageResponse",
            ),
            CMSApiEndpointSpec(
                method="GET",
                path="/api/v1/cms/{project_id}/public/pages",
                summary="Serve strictly published page data (never leaks drafts).",
                auth_required=False,
                response_schema="CMSPublicPageResponse",
            ),
            CMSApiEndpointSpec(
                method="PUT",
                path="/api/v1/cms/{project_id}/settings",
                summary="Update global navigation, footer, and branding.",
                required_permission=CMSPermission.MANAGE_CMS_CONFIG.value,
                request_schema="CMSGlobalSettingsUpdateRequest",
                response_schema="CMSGlobalSettingsResponse",
            ),
        ]
        if content_models:
            endpoints.append(
                CMSApiEndpointSpec(
                    method="POST",
                    path="/api/v1/cms/{project_id}/collections/{collection_name}/items",
                    summary="Create draft or published item in a derived content collection.",
                    required_permission=CMSPermission.CREATE_CONTENT.value,
                    request_schema="CMSCollectionItemCreateRequest",
                    response_schema="CMSCollectionItemResponse",
                )
            )
        return endpoints

    @staticmethod
    def _build_auth_spec() -> AuthAndPermissionsSpec:
        roles = [
            RolePermissionRule(
                role=role.value,
                permissions=sorted(p.value for p in perms),
                description=f"Organization-scoped {role.value} permissions.",
            )
            for role, perms in ROLE_PERMISSIONS.items()
            if role in (UserRole.ADMIN, UserRole.PUBLISHER, UserRole.EDITOR, UserRole.VIEWER)
        ]
        return AuthAndPermissionsSpec(roles=roles)

    @staticmethod
    def _build_repo_change_plan(
        *,
        site_model: SiteModel,
        repo_docs: list[dict[str, Any]],
        components: list[ComponentSpec],
        pages: list[PageArchitectureSpec],
    ) -> RepoChangePlan:
        fe_repo = next((r for r in repo_docs if r.get("role") == "frontend"), None)
        be_repo = next((r for r in repo_docs if r.get("role") == "backend"), None)
        existing_cms = list((fe_repo or {}).get("existing_cms_integrations") or [])

        if existing_cms:
            scenario = "SCENARIO_A_EXISTING_CMS"
        elif be_repo is not None:
            scenario = "SCENARIO_B_EXISTING_BACKEND_NO_CMS"
        elif fe_repo is not None:
            scenario = "SCENARIO_C_FRONTEND_ONLY"
        elif site_model.existing_apis:
            scenario = "SCENARIO_D_DOCUMENTED_APIS"
        else:
            scenario = "SCENARIO_E_NO_EXISTING_BACKEND"

        files: list[RepoFileChange] = [
            RepoFileChange(
                path="src/cms/puck.config.tsx",
                action="create",
                purpose="Website-specific Puck component registry and shared React renderers.",
            ),
            RepoFileChange(
                path="src/cms/components/SharedCmsComponents.tsx",
                action="create",
                purpose="Unified React components shared across Puck editor, preview, and public pages.",
            ),
            RepoFileChange(
                path="src/app/cms/editor/page.tsx",
                action="create",
                purpose="Protected Puck visual editor page for authorized editors/admins.",
            ),
            RepoFileChange(
                path="src/app/cms/preview/page.tsx",
                action="create",
                purpose="Draft preview route rendering unpublished Puck JSON safely.",
            ),
        ]

        if scenario in ("SCENARIO_B_EXISTING_BACKEND_NO_CMS", "SCENARIO_E_NO_EXISTING_BACKEND", "SCENARIO_C_FRONTEND_ONLY"):
            files.append(
                RepoFileChange(
                    path="backend/app/api/v1/cms_runtime_routes.py",
                    action="create",
                    purpose="MongoDB Atlas PyMongo Async CMS pages, collections, versions, and publish endpoints.",
                    target_scope="lgpsm_workspace",
                )
            )

        for p in pages[:5]:
            files.append(
                RepoFileChange(
                    path=f"src/cms/seeds/{p.template_name.lower()}.json",
                    action="create",
                    purpose=f"Initial Puck data seed derived for route {p.route}.",
                )
            )

        return RepoChangePlan(
            scenario=scenario,  # type: ignore[arg-type]
            existing_cms_detected=existing_cms,
            files=files,
            new_dependencies=["@puckeditor/core"],
            required_env_vars=["MONGODB_URI", "JWT_SECRET", "HOSTINGER_CDN_BASE_URL"],
            build_and_test_commands=["npm run lint", "npx tsc --noEmit", "npm run build"],
        )

    @staticmethod
    def _page_dynamic_collections(page_type: PageType, sections: list[dict[str, Any]]) -> list[str]:
        cols: list[str] = []
        sec_types = {str(s.get("section_type") or "") for s in sections}
        if page_type in (PageType.BLOG_LISTING, PageType.BLOG_DETAIL) or "blog_list" in sec_types:
            cols.append("blog_posts")
        if page_type in (PageType.PRODUCT, PageType.CATEGORY) or "product_list" in sec_types:
            cols.append("products")
        if page_type == PageType.SERVICE or "service_list" in sec_types:
            cols.append("services")
        if page_type == PageType.FAQ:
            cols.append("faq_items")
        if page_type == PageType.PORTFOLIO:
            cols.append("portfolio_projects")
        return cols

    @staticmethod
    def _template_name_for_type(page_type: PageType) -> str:
        mapping = {
            PageType.HOME: "HomeTemplate",
            PageType.ABOUT: "AboutTemplate",
            PageType.CONTACT: "ContactTemplate",
            PageType.PRODUCT: "ProductDetailTemplate",
            PageType.SERVICE: "ServiceTemplate",
            PageType.CATEGORY: "CategoryTemplate",
            PageType.BLOG_LISTING: "BlogListingTemplate",
            PageType.BLOG_DETAIL: "BlogDetailTemplate",
            PageType.LANDING: "LandingTemplate",
            PageType.PORTFOLIO: "PortfolioTemplate",
            PageType.PRICING: "PricingTemplate",
            PageType.FAQ: "FAQTemplate",
            PageType.CUSTOM: "CustomTemplate",
        }
        return mapping.get(page_type, "CustomTemplate")

    @staticmethod
    def _route_from_page_file(file_path: str) -> str:
        cleaned = file_path.replace("\\", "/")
        for marker in ("src/app/", "app/", "src/pages/", "pages/"):
            if marker in cleaned:
                cleaned = cleaned.split(marker, 1)[1]
                break
        cleaned = re_strip_page_suffix(cleaned)
        if not cleaned or cleaned == "index":
            return "/"
        return f"/{cleaned.strip('/')}"

    @staticmethod
    def _map_ts_type_to_prop(ts_type: str) -> str:
        lower = ts_type.lower()
        if "number" in lower:
            return "number"
        if "boolean" in lower:
            return "boolean"
        if "url" in lower or "href" in lower:
            return "url"
        if "image" in lower or "src" in lower:
            return "image"
        return "string"

    @staticmethod
    def _map_ts_type_to_puck(ts_type: str) -> str:
        lower = ts_type.lower()
        if "number" in lower:
            return "number"
        if "boolean" in lower:
            return "radio"
        return "text"


def re_strip_page_suffix(rel: str) -> str:
    for suffix in ("/page.tsx", "/page.jsx", "page.tsx", "page.jsx", ".tsx", ".jsx", ".js"):
        if rel.endswith(suffix):
            rel = rel[: -len(suffix)]
            break
    return rel.strip("/")
