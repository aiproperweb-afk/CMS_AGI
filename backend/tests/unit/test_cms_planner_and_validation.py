"""Unit tests for Phase 3 SiteModel-driven CMS planning, validation, Hostinger media, and GitHub writer."""

import json
import uuid

import httpx
import pytest

from app.core.config import Settings
from app.core.constants import CMSPlanStatus, InputMode, PageType, RouteCrawlStatus
from app.core.exceptions import AuthorizationError, ConflictError, SSRFSecurityError, ValidationError
from app.core.security import encrypt_secret
from app.database.mongodb import MongoDBManager
from app.database.repositories.analysis_repository import AnalysisRepository
from app.database.repositories.cms_runtime_repository import CMSRuntimeRepository
from app.database.repositories.thread_repository import ThreadRepository
from app.schemas.cms_plan import CMSPlan, CollectionFieldSpec, ContentCollectionSpec, PageArchitectureSpec
from app.schemas.cms_runtime import CMSMediaCreateRequest
from app.schemas.site_model import ComponentDescriptor, RouteSummary, SiteModel
from app.services.cms_plan_validator import CMSPlanValidator
from app.services.cms_planner_service import CMSPlannerService
from app.services.github_writer_service import GitHubWriterService, validate_target_repo_path
from app.services.media_service import MediaService


def _route(path: str, url: str, page_type: PageType) -> RouteSummary:
    return RouteSummary(
        route_id=f"rt_{uuid.uuid4().hex[:8]}",
        path=path,
        canonical_url=url,
        page_type=page_type,
        crawl_status=RouteCrawlStatus.CRAWLED,
    )


def _make_site_model(
    *,
    analysis_id: str,
    routes: list[RouteSummary],
    classifications: dict[str, int],
    components: list[ComponentDescriptor] | None = None,
) -> SiteModel:
    return SiteModel(
        site_model_id=f"sm_{uuid.uuid4().hex[:10]}",
        analysis_id=analysis_id,
        project_id="prj_unit",
        organization_id="org_unit",
        project_name="Unit Test Site",
        thread_id=f"thr_{uuid.uuid4().hex[:8]}",
        source_type=InputMode.MODE_B_WEBSITE_URL,
        routes=routes,
        page_classifications=classifications,
        reusable_components=components or [],
        navigation_structure={"primary_nav": [{"label": "Home", "route": "/"}]},
    )


@pytest.mark.asyncio
async def test_cms_plan_derived_strictly_from_site_model_without_hardcoded_collections(
    mongo_env: tuple[MongoDBManager, object],
    test_settings: Settings,
) -> None:
    db_manager, _ = mongo_env
    analysis_repo = AnalysisRepository(db_manager)
    runtime_repo = CMSRuntimeRepository(db_manager)
    media_service = MediaService(runtime_repo=runtime_repo, settings=test_settings)
    planner = CMSPlannerService(analysis_repo=analysis_repo, media_service=media_service)

    # Case 1: Consulting site with Services & Contact, NO blog
    consulting_analysis = "ana_consulting"
    for route, ptype, title, sec_type in [
        ("/", PageType.HOME.value, "Acme Consulting", "hero"),
        ("/services", PageType.SERVICE.value, "Advisory Services", "service_list"),
        ("/contact", PageType.CONTACT.value, "Contact Us", "form"),
    ]:
        await analysis_repo.upsert_page(
            {
                "page_id": f"pg_{uuid.uuid4().hex[:8]}",
                "analysis_id": consulting_analysis,
                "project_id": "prj_unit",
                "organization_id": "org_unit",
                "canonical_url": f"https://acme.example{route}",
                "route_path": route,
                "title": title,
                "page_type": ptype,
                "sections": [{"section_type": sec_type, "heading": title}],
                "footer_summary": {"present": True},
            }
        )

    sm_consulting = _make_site_model(
        analysis_id=consulting_analysis,
        routes=[
            _route("/", "https://acme.example/", PageType.HOME),
            _route("/services", "https://acme.example/services", PageType.SERVICE),
            _route("/contact", "https://acme.example/contact", PageType.CONTACT),
        ],
        classifications={"home": 1, "service": 1, "contact": 1},
    )
    consulting_plan = await planner.generate_plan(site_model=sm_consulting)
    collection_names = {c.collection_name for c in consulting_plan.content_models}
    assert "services" in collection_names
    assert "blog_posts" not in collection_names
    assert "products" not in collection_names
    assert {p.route for p in consulting_plan.pages} == {"/", "/services", "/contact"}

    # Case 2: Blog + Pricing site derives blog_posts and pricing_plans
    editorial_analysis = "ana_editorial"
    await analysis_repo.upsert_page(
        {
            "page_id": f"pg_{uuid.uuid4().hex[:8]}",
            "analysis_id": editorial_analysis,
            "project_id": "prj_unit",
            "organization_id": "org_unit",
            "canonical_url": "https://journal.example/blog",
            "route_path": "/blog",
            "title": "Journal",
            "page_type": PageType.BLOG_LISTING.value,
            "sections": [{"section_type": "blog_list", "heading": "Latest Articles"}],
        }
    )
    await analysis_repo.upsert_page(
        {
            "page_id": f"pg_{uuid.uuid4().hex[:8]}",
            "analysis_id": editorial_analysis,
            "project_id": "prj_unit",
            "organization_id": "org_unit",
            "canonical_url": "https://journal.example/pricing",
            "route_path": "/pricing",
            "title": "Plans",
            "page_type": PageType.PRICING.value,
            "sections": [{"section_type": "pricing_grid", "heading": "Membership"}],
        }
    )
    sm_editorial = _make_site_model(
        analysis_id=editorial_analysis,
        routes=[
            _route("/blog", "https://journal.example/blog", PageType.BLOG_LISTING),
            _route("/pricing", "https://journal.example/pricing", PageType.PRICING),
        ],
        classifications={"blog_listing": 1, "pricing": 1},
    )
    editorial_plan = await planner.generate_plan(site_model=sm_editorial)
    editorial_cols = {c.collection_name for c in editorial_plan.content_models}
    editorial_comps = {c.puck_component_type for c in editorial_plan.components}
    assert "blog_posts" in editorial_cols
    assert "PricingGrid" in editorial_comps


@pytest.mark.asyncio
async def test_validator_catches_errors_and_repairs_within_budget(
    mongo_env: tuple[MongoDBManager, object],
    test_settings: Settings,
) -> None:
    db_manager, _ = mongo_env
    planner = CMSPlannerService(
        analysis_repo=AnalysisRepository(db_manager),
        media_service=MediaService(runtime_repo=CMSRuntimeRepository(db_manager), settings=test_settings),
    )
    validator = CMSPlanValidator()

    sm = _make_site_model(
        analysis_id="ana_val",
        routes=[_route("/", "https://v.example/", PageType.HOME)],
        classifications={"home": 1},
    )
    plan = await planner.generate_plan(site_model=sm)

    # Inject deliberate defects: invalid route without leading '/', broken relationship target
    broken = plan.model_copy(deep=True)
    broken.pages.append(
        PageArchitectureSpec(
            route="no-leading-slash",
            title="Broken Route",
            template_name="CustomTemplate",
            sections=[],
        )
    )
    broken.content_models.append(
        ContentCollectionSpec(
            collection_name="case_studies",
            display_name="Case Studies",
            description="Portfolio items",
            fields=[
                CollectionFieldSpec(
                    name="author",
                    field_type="relation",
                    relationship_target="nonexistent_collection",
                )
            ],
        )
    )

    det_ok, issues = validator.validate_deterministic(broken, sm)
    assert det_ok is False
    codes = {i.code for i in issues}
    assert "INVALID_ROUTE" in codes
    assert "BROKEN_RELATIONSHIP" in codes

    repaired = validator.repair_plan(broken, await validator.validate_full(broken, sm), sm)
    repaired_report = await validator.validate_full(repaired, sm, repair_iterations=1)
    assert repaired_report.passed is True
    assert repaired_report.repair_iterations == 1
    assert repaired.plan_hash != plan.plan_hash


@pytest.mark.asyncio
async def test_hostinger_media_validation_and_honest_unconfigured_status(
    mongo_env: tuple[MongoDBManager, object],
    test_settings: Settings,
) -> None:
    db_manager, _ = mongo_env
    media_svc = MediaService(
        runtime_repo=CMSRuntimeRepository(db_manager),
        thread_repo=ThreadRepository(db_manager),
        settings=test_settings,
    )

    arch = media_svc.get_architecture_spec()
    assert arch.provider == "hostinger_cdn"
    assert arch.configured is False
    assert arch.upload_mode == "metadata_only_unconfigured"

    owner = {"user_id": "u1", "organization_id": "org1", "role": "owner"}
    with pytest.raises(ValidationError):
        await media_svc.register_media(
            project_id="p1",
            payload=CMSMediaCreateRequest(
                filename="payload.exe",
                mime_type="application/x-msdownload",
                byte_size=1024,
            ),
            user=owner,
        )

    with pytest.raises(ValidationError):
        await media_svc.register_media(
            project_id="p1",
            payload=CMSMediaCreateRequest(
                filename="huge.png",
                mime_type="image/png",
                byte_size=50_000_000,
            ),
            user=owner,
        )

    with pytest.raises(SSRFSecurityError):
        await media_svc.register_media(
            project_id="p1",
            payload=CMSMediaCreateRequest(
                filename="ssrf.png",
                mime_type="image/png",
                byte_size=2048,
                source_url="http://127.0.0.1/secret.png",
            ),
            user=owner,
        )

    valid = await media_svc.register_media(
        project_id="p1",
        payload=CMSMediaCreateRequest(
            filename="hero banner.png",
            mime_type="image/png",
            byte_size=4096,
            alt_text="Hero",
        ),
        user=owner,
    )
    assert valid.upload_status == "unconfigured_provider"


@pytest.mark.asyncio
async def test_github_writer_enforces_approval_path_safety_and_isolated_branch(
    mongo_env: tuple[MongoDBManager, object],
    test_settings: Settings,
) -> None:
    db_manager, _ = mongo_env
    planner = CMSPlannerService(
        analysis_repo=AnalysisRepository(db_manager),
        media_service=MediaService(runtime_repo=CMSRuntimeRepository(db_manager), settings=test_settings),
    )
    sm = _make_site_model(
        analysis_id="ana_gh",
        routes=[_route("/", "https://gh.example/", PageType.HOME)],
        classifications={"home": 1},
    )
    plan = await planner.generate_plan(site_model=sm)

    # Path safety check
    with pytest.raises(ValidationError):
        validate_target_repo_path("../.env")
    with pytest.raises(ValidationError):
        validate_target_repo_path(".git/config")

    # Requires explicit APPROVED status
    writer = GitHubWriterService(settings=test_settings)
    with pytest.raises(AuthorizationError):
        await writer.apply_to_isolated_branch(
            plan=plan,
            repository_url="https://github.com/acme/web",
            generated_files=[{"path": "src/cms/puck-config.tsx", "content": "// ok"}],
        )

    plan.status = CMSPlanStatus.APPROVED
    calls: list[tuple[str, str]] = []
    existing_file = False

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, str(request.url)))
        if request.method == "GET" and "/git/ref/heads/main" in str(request.url):
            return httpx.Response(200, json={"object": {"sha": "abc123sha"}})
        if request.method == "POST" and str(request.url).endswith("/git/refs"):
            payload = json.loads(request.content.decode("utf-8"))
            assert payload["ref"].startswith("refs/heads/lgpsm/cms-")
            return httpx.Response(201, json={"ref": payload["ref"]})
        if request.method == "GET" and "/contents/" in str(request.url):
            if existing_file:
                return httpx.Response(200, json={"sha": "oldfile123"})
            return httpx.Response(404, json={"message": "Not Found"})
        if request.method == "PUT" and "/contents/" in str(request.url):
            payload = json.loads(request.content.decode("utf-8"))
            assert payload["branch"].startswith("lgpsm/cms-")
            assert payload["branch"] not in {"main", "master"}
            return httpx.Response(201, json={"content": {"path": "src/cms/puck-config.tsx"}})
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport, follow_redirects=False) as mock_client:
        writer_mocked = GitHubWriterService(settings=test_settings, http_client=mock_client)
        encrypted_token = encrypt_secret("ghp_test_token_12345", test_settings)
        res = await writer_mocked.apply_to_isolated_branch(
            plan=plan,
            repository_url="https://github.com/acme/web",
            generated_files=[{"path": "src/cms/puck-config.tsx", "content": "export const x = 1;"}],
            encrypted_access_reference=encrypted_token,
        )
        assert res["applied"] is True
        assert res["branch"].startswith("lgpsm/cms-")
        assert res["base_sha"] == "abc123sha"

        # Conflict detection when file already exists & overwrite_existing=False
        existing_file = True
        with pytest.raises(ConflictError):
            await writer_mocked.apply_to_isolated_branch(
                plan=plan,
                repository_url="https://github.com/acme/web",
                generated_files=[{"path": "src/cms/puck-config.tsx", "content": "export const x = 2;"}],
                encrypted_access_reference=encrypted_token,
                overwrite_existing=False,
            )
