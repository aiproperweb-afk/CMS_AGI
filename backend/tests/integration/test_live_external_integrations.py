"""Live external integration verification (executed when RUN_LIVE_EXTERNAL_TESTS=1)."""

import os

import pytest

from app.core.config import Settings
from app.core.constants import InputMode
from app.database.mongodb import MongoDBManager
from app.database.repositories.analysis_repository import AnalysisRepository
from app.database.repositories.site_model_repository import SiteModelRepository
from app.database.repositories.thread_repository import ThreadRepository
from app.graph.builder import build_cms_workflow_graph
from app.graph.checkpointer import CheckpointerManager
from app.services.github_service import GitHubService
from app.services.repo_analyzer_service import RepoAnalyzerService
from app.services.sitemap_service import SitemapService
from tests.fixtures.in_memory_mongo import InMemoryAsyncMongoClient, _SharedMongoState

RUN_LIVE = os.getenv("RUN_LIVE_EXTERNAL_TESTS", "") == "1"


@pytest.mark.asyncio
@pytest.mark.skipif(not RUN_LIVE, reason="RUN_LIVE_EXTERNAL_TESTS=1 not set")
async def test_live_public_website_analysis_example_com() -> None:
    state = _SharedMongoState()
    async_client = InMemoryAsyncMongoClient(state)
    settings = Settings(app_env="test", mongodb_database="lgpsm_live_web_verify", llm_provider="mock")

    db_manager = MongoDBManager()
    await db_manager.connect(settings, client_override=async_client, initialize_schema=True)
    cp_manager = CheckpointerManager()
    cp_manager.initialize(settings, sync_client_override=async_client.sync_client())

    try:
        graph = build_cms_workflow_graph(
            checkpointer=cp_manager.saver,
            db_manager=db_manager,
            settings=settings,
        )
        result = await graph.ainvoke(
            {
                "thread_id": "thr_live_web_example",
                "user_id": "usr_live",
                "organization_id": "org_live",
                "project_id": "proj_live_web",
                "project_name": "Example.com Live Verification",
                "input_urls": {
                    "website_url": "https://example.com",
                    "sitemap_url": None,
                    "frontend_repository_url": None,
                    "backend_repository_url": None,
                },
                "require_approval": False,
                "execute_analysis": True,
                "crawl_config": {"max_pages": 2, "max_depth": 1, "capture_screenshots": True},
            },
            config={"configurable": {"thread_id": "thr_live_web_example", "resolve_crawl_dns": True}},
        )

        assert result["input_type"] == InputMode.MODE_B_WEBSITE_URL.value
        assert result["workflow_status"] == "completed"
        assert result["site_model_id"]

        analysis_repo = AnalysisRepository(db_manager)
        site_model_repo = SiteModelRepository(db_manager)
        pages, total_pages = await analysis_repo.list_pages(result["analysis_id"], "org_live")
        assert total_pages >= 1
        assert pages[0]["title"] == "Example Domain"
        assert pages[0]["page_type"] == "home"

        sm = await site_model_repo.get_by_id(result["site_model_id"], "org_live")
        assert sm is not None
        assert sm["website_url"] == "https://example.com/"
    finally:
        await db_manager.close()
        cp_manager.close()


@pytest.mark.asyncio
@pytest.mark.skipif(not RUN_LIVE, reason="RUN_LIVE_EXTERNAL_TESTS=1 not set")
async def test_live_public_github_repo_read_only() -> None:
    state = _SharedMongoState()
    async_client = InMemoryAsyncMongoClient(state)
    settings = Settings(app_env="test", mongodb_database="lgpsm_live_gh_verify", llm_provider="mock")

    db_manager = MongoDBManager()
    await db_manager.connect(settings, client_override=async_client, initialize_schema=True)
    try:
        gh = GitHubService(settings=settings)
        verify = await gh.verify_repositories(
            frontend_repository_url="https://github.com/octocat/Hello-World",
            backend_repository_url=None,
            perform_remote_check=True,
        )
        assert verify["all_accessible"] is True
        assert verify["repositories"]["frontend"]["visibility"] == "public"
        branch = verify["repositories"]["frontend"].get("default_branch") or "master"

        analyzer = RepoAnalyzerService(
            github_service=gh,
            analysis_repo=AnalysisRepository(db_manager),
            settings=settings,
        )
        repo_res = await analyzer.analyze_repository(
            analysis_id="ana_live_gh",
            project_id="proj_live_gh",
            organization_id="org_live",
            role="frontend",
            repository_url="https://github.com/octocat/Hello-World",
            default_branch=branch,
        )
        assert repo_res["files_inspected_count"] >= 1
        assert "README" in repo_res["evidence_paths"]
        assert await gh.get_file_content(
            repository_url="https://github.com/octocat/Hello-World",
            file_path=".env",
            branch=branch,
        ) is None
    finally:
        await db_manager.close()
