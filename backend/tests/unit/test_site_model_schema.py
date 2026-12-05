"""Unit tests for Pydantic v2 SiteModel schema and synthesis."""

import pytest

from app.core.constants import InputMode, PageType, RouteCrawlStatus
from app.database.mongodb import MongoDBManager
from app.database.repositories.analysis_repository import AnalysisRepository
from app.database.repositories.site_model_repository import SiteModelRepository
from app.schemas.analysis import SitemapInfo
from app.services.site_model_service import SiteModelService


@pytest.mark.asyncio
async def test_site_model_synthesis_from_pages_and_repos(
    mongo_env: tuple[MongoDBManager, object],
) -> None:
    db_manager, _ = mongo_env
    analysis_repo = AnalysisRepository(db_manager)
    site_model_repo = SiteModelRepository(db_manager)

    await analysis_repo.upsert_route(
        {
            "route_id": "rt_1",
            "analysis_id": "ana_sm_1",
            "project_id": "proj_1",
            "organization_id": "org_1",
            "url": "https://acme.example.com/",
            "canonical_url": "https://acme.example.com/",
            "path": "/",
            "source": "sitemap",
            "depth": 0,
            "crawl_status": RouteCrawlStatus.CRAWLED.value,
        }
    )
    await analysis_repo.upsert_page(
        {
            "page_id": "pg_1",
            "analysis_id": "ana_sm_1",
            "project_id": "proj_1",
            "organization_id": "org_1",
            "url": "https://acme.example.com/",
            "canonical_url": "https://acme.example.com/",
            "route_path": "/",
            "title": "Acme Home",
            "sections": [{"section_type": "hero", "heading": "Welcome"}],
            "media": [{"src": "https://acme.example.com/hero.jpg", "alt": "Hero", "media_type": "image"}],
            "navigation_links": [{"label": "Home", "href": "/"}],
            "page_type": PageType.HOME.value,
            "classification_confidence": 0.96,
        }
    )
    await analysis_repo.upsert_repo_analysis(
        {
            "repo_analysis_id": "repo_fe_1",
            "analysis_id": "ana_sm_1",
            "project_id": "proj_1",
            "organization_id": "org_1",
            "role": "frontend",
            "repository_url": "https://github.com/acme/web",
            "language": "TypeScript",
            "framework": "Next.js",
            "reusable_components": [
                {"name": "Hero", "source_path": "src/components/Hero.tsx", "props": [{"name": "title", "type": "string"}]}
            ],
            "evidence_paths": ["package.json", "src/components/Hero.tsx"],
            "files_inspected_count": 2,
        }
    )

    svc = SiteModelService(analysis_repo=analysis_repo, site_model_repo=site_model_repo)
    model = await svc.build_and_persist(
        analysis_id="ana_sm_1",
        project_id="proj_1",
        project_name="Acme Site",
        thread_id="thr_1",
        organization_id="org_1",
        source_type=InputMode.MODE_E_WEBSITE_AND_REPOS,
        website_url="https://acme.example.com",
        sitemap_info=SitemapInfo(discovered_url_count=1, parsed_sitemaps=["https://acme.example.com/sitemap.xml"]),
        repository_metadata={"all_accessible": True},
    )

    assert model.site_model_id.startswith("sm_")
    assert model.page_classifications["home"] == 1
    assert model.reusable_components[0].name == "Hero"
    assert model.asset_references[0].hostinger_cdn_target == "pending_phase_4_upload"
    assert model.analysis_confidence > 0.6
    assert any("backend repository" in gap.lower() for gap in model.missing_information)
