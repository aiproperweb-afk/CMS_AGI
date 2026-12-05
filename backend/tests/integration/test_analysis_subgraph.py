"""Integration tests for Phase 2 LangGraph analysis_subgraph across Modes A-E, partial failures, and recovery."""

import base64
import json
from pathlib import Path

import httpx
import pytest

from app.core.config import Settings
from app.core.constants import AnalysisStatus, InputMode, WorkflowStatus
from app.database.mongodb import MongoDBManager
from app.database.repositories.analysis_repository import AnalysisRepository
from app.database.repositories.site_model_repository import SiteModelRepository
from app.database.repositories.thread_repository import ThreadRepository
from app.graph.builder import build_cms_workflow_graph
from app.graph.checkpointer import CheckpointerManager
from app.services.crawler_service import CrawlerService
from app.services.github_service import GitHubService
from app.services.page_classifier_service import PageClassifierService
from app.services.repo_analyzer_service import RepoAnalyzerService
from app.services.site_model_service import SiteModelService
from app.services.sitemap_service import SitemapService


def _b64(text: str) -> dict:
    return {
        "encoding": "base64",
        "size": len(text.encode("utf-8")),
        "content": base64.b64encode(text.encode("utf-8")).decode("ascii"),
    }


def _build_test_services(
    db_manager: MongoDBManager,
    settings: Settings,
    *,
    fail_contact_route: bool = False,
):
    analysis_repo = AnalysisRepository(db_manager)
    site_model_repo = SiteModelRepository(db_manager)
    thread_repo = ThreadRepository(db_manager)

    def http_handler(request: httpx.Request) -> httpx.Response:
        host = request.url.host
        path = request.url.path
        if host == "acme.example.com":
            if path == "/robots.txt":
                return httpx.Response(200, text="User-agent: *\nSitemap: https://acme.example.com/sitemap.xml\n")
            if path == "/sitemap.xml":
                return httpx.Response(
                    200,
                    text=(
                        '<?xml version="1.0" encoding="UTF-8"?>'
                        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                        "<url><loc>https://acme.example.com/</loc></url>"
                        "<url><loc>https://acme.example.com/contact</loc></url>"
                        "</urlset>"
                    ),
                )
        if host == "api.github.com":
            if path == "/repos/acme/web/git/trees/main":
                return httpx.Response(
                    200,
                    json={"tree": [{"path": "package.json", "size": 50, "type": "blob"}]},
                )
            if path == "/repos/acme/web/contents/package.json":
                return httpx.Response(200, json=_b64(json.dumps({"dependencies": {"next": "15.1.0"}})))
            if path == "/repos/acme/api/git/trees/main":
                return httpx.Response(
                    200,
                    json={"tree": [{"path": "requirements.txt", "size": 20, "type": "blob"}]},
                )
            if path == "/repos/acme/api/contents/requirements.txt":
                return httpx.Response(200, json=_b64("fastapi>=0.115.0\npymongo>=4.10.0\n"))
        return httpx.Response(404)

    async def fake_extractor(url: str, capture_screenshot: bool, screenshot_path: Path | None):
        if fail_contact_route and url.endswith("/contact"):
            raise RuntimeError("Simulated Playwright timeout on /contact")
        is_contact = url.endswith("/contact")
        return {
            "url": url,
            "http_status": 200,
            "screenshot_bytes_len": 128 if capture_screenshot else 0,
            "dom": {
                "title": "Contact Acme" if is_contact else "Acme Home",
                "meta_description": "Acme platform",
                "headings": [{"level": 1, "text": "Contact" if is_contact else "Welcome"}],
                "navigation_links": [{"label": "Home", "href": "/"}],
                "header_summary": {"present": True},
                "footer_summary": {"present": True},
                "sections": [{"section_type": "form" if is_contact else "hero", "heading": "Main"}],
                "forms": [{"action": "/submit", "method": "post", "fields": []}] if is_contact else [],
                "tables_count": 0,
                "media": [],
                "buttons_and_ctas": ["Get Started"],
                "internal_links": [],
                "responsive_signals": {"has_viewport_meta": True},
            },
        }

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(http_handler))
    gh_service = GitHubService(settings=settings, http_client=mock_client)
    sitemap_svc = SitemapService(http_client=mock_client, resolve_dns=False)
    crawler_svc = CrawlerService(
        analysis_repo=analysis_repo,
        classifier=PageClassifierService(),
        page_extractor=fake_extractor,
        settings=settings,
    )
    repo_analyzer = RepoAnalyzerService(
        github_service=gh_service,
        analysis_repo=analysis_repo,
        settings=settings,
    )
    site_model_svc = SiteModelService(
        analysis_repo=analysis_repo,
        site_model_repo=site_model_repo,
    )
    return mock_client, analysis_repo, site_model_repo, gh_service, sitemap_svc, crawler_svc, repo_analyzer, site_model_svc


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("input_urls", "expected_mode"),
    [
        (
            {
                "sitemap_url": "https://acme.example.com/sitemap.xml",
                "website_url": None,
                "frontend_repository_url": None,
                "backend_repository_url": None,
            },
            InputMode.MODE_A_SITEMAP_URL.value,
        ),
        (
            {
                "sitemap_url": None,
                "website_url": "https://acme.example.com",
                "frontend_repository_url": None,
                "backend_repository_url": None,
            },
            InputMode.MODE_B_WEBSITE_URL.value,
        ),
        (
            {
                "sitemap_url": None,
                "website_url": None,
                "frontend_repository_url": "https://github.com/acme/web",
                "backend_repository_url": None,
            },
            InputMode.MODE_C_FRONTEND_REPO.value,
        ),
        (
            {
                "sitemap_url": None,
                "website_url": None,
                "frontend_repository_url": "https://github.com/acme/web",
                "backend_repository_url": "https://github.com/acme/api",
            },
            InputMode.MODE_D_FRONTEND_AND_BACKEND_REPOS.value,
        ),
        (
            {
                "sitemap_url": None,
                "website_url": "https://acme.example.com",
                "frontend_repository_url": "https://github.com/acme/web",
                "backend_repository_url": "https://github.com/acme/api",
            },
            InputMode.MODE_E_WEBSITE_AND_REPOS.value,
        ),
    ],
)
async def test_phase2_graph_executes_all_modes_and_builds_site_model(
    mongo_env: tuple[MongoDBManager, CheckpointerManager],
    test_settings: Settings,
    input_urls: dict[str, str | None],
    expected_mode: str,
) -> None:
    db_manager, cp_manager = mongo_env
    (
        mock_client,
        analysis_repo,
        site_model_repo,
        gh_service,
        sitemap_svc,
        crawler_svc,
        repo_analyzer,
        site_model_svc,
    ) = _build_test_services(db_manager, test_settings)

    try:
        graph = build_cms_workflow_graph(
            checkpointer=cp_manager.saver,
            github_service=gh_service,
            db_manager=db_manager,
            sitemap_service=sitemap_svc,
            crawler_service=crawler_svc,
            repo_analyzer_service=repo_analyzer,
            site_model_service=site_model_svc,
            settings=test_settings,
        )

        thread_id = f"thr_p2_{expected_mode}"
        result = await graph.ainvoke(
            {
                "thread_id": thread_id,
                "user_id": "usr_1",
                "organization_id": "org_1",
                "project_id": "proj_1",
                "project_name": "Phase 2 Test",
                "input_urls": input_urls,
                "require_approval": False,
                "execute_analysis": True,
            },
            config={"configurable": {"thread_id": thread_id, "resolve_crawl_dns": False}},
        )

        assert result["input_type"] == expected_mode
        assert result["workflow_status"] == WorkflowStatus.COMPLETED.value
        assert result["analysis_id"]
        assert result["site_model_id"]
        assert result["analysis_status"] == AnalysisStatus.COMPLETED.value

        stored_model = await site_model_repo.get_by_id(result["site_model_id"], "org_1")
        assert stored_model is not None
        assert stored_model["source_type"] == expected_mode
    finally:
        await mock_client.aclose()


@pytest.mark.asyncio
async def test_phase2_partial_crawl_failure_records_partial_status(
    mongo_env: tuple[MongoDBManager, CheckpointerManager],
    test_settings: Settings,
) -> None:
    db_manager, cp_manager = mongo_env
    (
        mock_client,
        analysis_repo,
        _site_model_repo,
        gh_service,
        sitemap_svc,
        crawler_svc,
        repo_analyzer,
        site_model_svc,
    ) = _build_test_services(db_manager, test_settings, fail_contact_route=True)

    try:
        graph = build_cms_workflow_graph(
            checkpointer=cp_manager.saver,
            github_service=gh_service,
            db_manager=db_manager,
            sitemap_service=sitemap_svc,
            crawler_service=crawler_svc,
            repo_analyzer_service=repo_analyzer,
            site_model_service=site_model_svc,
            settings=test_settings,
        )

        thread_id = "thr_p2_partial"
        result = await graph.ainvoke(
            {
                "thread_id": thread_id,
                "user_id": "usr_1",
                "organization_id": "org_1",
                "project_id": "proj_1",
                "project_name": "Partial Crawl",
                "input_urls": {
                    "sitemap_url": None,
                    "website_url": "https://acme.example.com",
                    "frontend_repository_url": None,
                    "backend_repository_url": None,
                },
                "require_approval": False,
                "execute_analysis": True,
            },
            config={"configurable": {"thread_id": thread_id, "resolve_crawl_dns": False}},
        )

        assert result["analysis_status"] == AnalysisStatus.PARTIAL.value
        ana = await analysis_repo.get_analysis(result["analysis_id"], "org_1")
        assert ana is not None
        assert ana["routes_crawled"] == 1
        assert ana["routes_failed"] == 1
    finally:
        await mock_client.aclose()
