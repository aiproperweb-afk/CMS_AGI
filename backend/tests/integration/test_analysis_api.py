"""End-to-end API tests for Phase 2 /api/v1/analyses endpoints, organization isolation, and retries."""

from pathlib import Path

import httpx
import pytest

from app.core.config import Settings
from app.database.mongodb import MongoDBManager
from app.database.repositories.analysis_repository import AnalysisRepository
from app.database.repositories.site_model_repository import SiteModelRepository
from app.database.repositories.thread_repository import ThreadRepository
from app.graph.builder import build_cms_workflow_graph
from app.graph.checkpointer import CheckpointerManager
from app.services.analysis_query_service import AnalysisQueryService
from app.services.crawler_service import CrawlerService
from app.services.page_classifier_service import PageClassifierService
from app.services.site_model_service import SiteModelService
from app.services.sitemap_service import SitemapService


async def _register(client: httpx.AsyncClient, email: str, org_name: str) -> str:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Phase 2 Tester",
            "organization_name": org_name,
        },
    )
    assert resp.status_code == 201
    return resp.json()["data"]["access_token"]


@pytest.mark.asyncio
async def test_phase2_analysis_endpoints_retry_and_org_isolation(
    api_client: httpx.AsyncClient,
    mongo_env: tuple[MongoDBManager, CheckpointerManager],
    test_settings: Settings,
) -> None:
    db_manager, cp_manager = mongo_env
    app = api_client._transport.app  # type: ignore[attr-defined]
    analysis_repo = AnalysisRepository(db_manager)
    site_model_repo = SiteModelRepository(db_manager)
    thread_repo = ThreadRepository(db_manager)

    state = {"fail_pricing": True}

    def http_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nSitemap: https://demo.example.com/sitemap.xml\n")
        if request.url.path == "/sitemap.xml":
            return httpx.Response(
                200,
                text=(
                    '<?xml version="1.0" encoding="UTF-8"?>'
                    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                    "<url><loc>https://demo.example.com/</loc></url>"
                    "<url><loc>https://demo.example.com/pricing</loc></url>"
                    "</urlset>"
                ),
            )
        return httpx.Response(404)

    async def fake_extractor(url: str, capture_screenshot: bool, screenshot_path: Path | None):
        if state["fail_pricing"] and url.endswith("/pricing"):
            raise RuntimeError("Transient 503 on /pricing")
        is_pricing = url.endswith("/pricing")
        return {
            "url": url,
            "http_status": 200,
            "screenshot_bytes_len": 64 if capture_screenshot else 0,
            "dom": {
                "title": "Pricing" if is_pricing else "Home",
                "meta_description": "Demo",
                "headings": [{"level": 1, "text": "Plans" if is_pricing else "Welcome"}],
                "navigation_links": [{"label": "Pricing", "href": "/pricing"}],
                "header_summary": {"present": True},
                "footer_summary": {"present": True},
                "sections": [{"section_type": "pricing_grid" if is_pricing else "hero", "heading": "Main"}],
                "forms": [],
                "tables_count": 0,
                "media": [],
                "buttons_and_ctas": ["Start"],
                "internal_links": [],
                "responsive_signals": {"has_viewport_meta": True},
            },
        }

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(http_handler))
    crawler_svc = CrawlerService(
        analysis_repo=analysis_repo,
        classifier=PageClassifierService(),
        page_extractor=fake_extractor,
        settings=test_settings,
    )
    site_model_svc = SiteModelService(
        analysis_repo=analysis_repo,
        site_model_repo=site_model_repo,
    )
    app.state.workflow_graph = build_cms_workflow_graph(
        checkpointer=cp_manager.saver,
        db_manager=db_manager,
        sitemap_service=SitemapService(http_client=mock_client, resolve_dns=False),
        crawler_service=crawler_svc,
        site_model_service=site_model_svc,
        settings=test_settings,
    )
    app.state.analysis_query_service = AnalysisQueryService(
        analysis_repo=analysis_repo,
        site_model_repo=site_model_repo,
        thread_repo=thread_repo,
        crawler_service=crawler_svc,
        site_model_service=site_model_svc,
        settings=test_settings,
    )

    try:
        token_a = await _register(api_client, "p2a@org.dev", "Org P2 A")
        token_b = await _register(api_client, "p2b@org.dev", "Org P2 B")
        headers_a = {"Authorization": f"Bearer {token_a}"}
        headers_b = {"Authorization": f"Bearer {token_b}"}

        gen_resp = await api_client.post(
            "/api/v1/agent/cms/generate",
            headers=headers_a,
            json={
                "project_name": "Demo Site",
                "website_url": "https://demo.example.com",
                "require_approval": False,
                "execute_analysis": True,
            },
        )
        assert gen_resp.status_code == 202, gen_resp.text
        gen_data = gen_resp.json()["data"]
        analysis_id = gen_data["analysis_id"]
        thread_id = gen_data["thread_id"]
        assert analysis_id
        assert gen_data["site_model_id"]

        by_thread = await api_client.get(
            f"/api/v1/analyses/by-thread/{thread_id}", headers=headers_a
        )
        assert by_thread.status_code == 200
        assert by_thread.json()["data"]["status"] == "partial"
        assert by_thread.json()["data"]["routes_failed"] == 1

        # Cross-org isolation must deny access with 403
        cross = await api_client.get(f"/api/v1/analyses/{analysis_id}", headers=headers_b)
        assert cross.status_code == 403

        # Retry failed route after clearing transient failure
        state["fail_pricing"] = False
        retry_resp = await api_client.post(f"/api/v1/analyses/{analysis_id}/retry", headers=headers_a)
        assert retry_resp.status_code == 200
        assert retry_resp.json()["data"]["status"] == "completed"
        assert retry_resp.json()["data"]["routes_crawled"] == 2
        assert retry_resp.json()["data"]["routes_failed"] == 0

        routes_resp = await api_client.get(f"/api/v1/analyses/{analysis_id}/routes", headers=headers_a)
        assert routes_resp.status_code == 200
        assert routes_resp.json()["data"]["total"] == 2

        pages_resp = await api_client.get(f"/api/v1/analyses/{analysis_id}/pages", headers=headers_a)
        assert pages_resp.status_code == 200
        assert pages_resp.json()["data"]["total"] == 2

        sm_resp = await api_client.get(f"/api/v1/analyses/{analysis_id}/site-model", headers=headers_a)
        assert sm_resp.status_code == 200
        sm = sm_resp.json()["data"]
        assert sm["page_classifications"]["home"] == 1
        assert sm["page_classifications"]["pricing"] == 1
    finally:
        await mock_client.aclose()
