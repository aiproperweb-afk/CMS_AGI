"""Phase 2 LangGraph subgraph: Sitemap discovery, Playwright crawling, repo inspection, and SiteModel."""

import uuid
from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.core.constants import AnalysisStatus, AuditAction, InputMode
from app.database.repositories.analysis_repository import AnalysisRepository
from app.database.repositories.thread_repository import ThreadRepository
from app.graph.state import AgentState
from app.schemas.analysis import CrawlConfig, SitemapInfo
from app.services.crawler_service import CrawlerService
from app.services.repo_analyzer_service import RepoAnalyzerService
from app.services.site_model_service import SiteModelService
from app.services.sitemap_service import SitemapService
from app.utils.serializers import utc_now


def _step(step: str, status: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "step": step,
        "status": status,
        "timestamp": utc_now().isoformat(),
        "details": details or {},
    }


def _has_web_input(state: AgentState) -> bool:
    urls = state.get("input_urls") or {}
    return bool(urls.get("website_url") or urls.get("sitemap_url"))


def _has_frontend_repo(state: AgentState) -> bool:
    urls = state.get("input_urls") or {}
    return bool(urls.get("frontend_repository_url"))


def _has_backend_repo(state: AgentState) -> bool:
    urls = state.get("input_urls") or {}
    return bool(urls.get("backend_repository_url"))


def build_analysis_subgraph(
    *,
    analysis_repo: AnalysisRepository,
    thread_repo: ThreadRepository,
    sitemap_service: SitemapService,
    crawler_service: CrawlerService,
    repo_analyzer_service: RepoAnalyzerService,
    site_model_service: SiteModelService,
) -> CompiledStateGraph:
    """Build and compile the Phase 2 LangGraph analysis subgraph."""

    async def validate_analysis_input(state: AgentState) -> dict[str, Any]:
        analysis_id = state.get("analysis_id") or f"ana_{uuid.uuid4().hex[:12]}"
        organization_id = str(state.get("organization_id") or "")
        project_id = str(state.get("project_id") or "")
        thread_id = str(state.get("thread_id") or "")
        input_mode = str(state.get("input_type") or InputMode.MODE_B_WEBSITE_URL.value)

        existing = await analysis_repo.get_analysis(analysis_id, organization_id)
        if existing is None:
            await analysis_repo.create_analysis(
                {
                    "analysis_id": analysis_id,
                    "project_id": project_id,
                    "thread_id": thread_id,
                    "organization_id": organization_id,
                    "input_mode": input_mode,
                    "status": AnalysisStatus.RUNNING.value,
                    "current_stage": "validate_analysis_input",
                    "sitemap_info": None,
                    "total_routes_discovered": 0,
                    "routes_crawled": 0,
                    "routes_failed": 0,
                    "pages_classified": 0,
                    "frontend_repo_analyzed": False,
                    "backend_repo_analyzed": False,
                    "site_model_id": None,
                    "analysis_confidence": 0.0,
                    "warnings": [],
                    "errors": [],
                    "retry_count": 0,
                }
            )
            await thread_repo.append_audit_log(
                {
                    "audit_id": f"aud_{uuid.uuid4().hex[:12]}",
                    "organization_id": organization_id,
                    "user_id": state.get("user_id"),
                    "project_id": project_id,
                    "thread_id": thread_id,
                    "action": AuditAction.ANALYSIS_STARTED.value,
                    "details": {"analysis_id": analysis_id, "input_mode": input_mode},
                }
            )
        else:
            await analysis_repo.update_analysis(
                analysis_id,
                organization_id,
                {"status": AnalysisStatus.RUNNING.value, "current_stage": "validate_analysis_input"},
            )

        return {
            "analysis_id": analysis_id,
            "analysis_status": AnalysisStatus.RUNNING.value,
            "current_step": "validate_analysis_input",
            "iteration_count": 1,
            "updated_at": utc_now().isoformat(),
            "step_history": [_step("validate_analysis_input", "completed", {"analysis_id": analysis_id})],
        }

    async def discover_sitemap(state: AgentState) -> dict[str, Any]:
        analysis_id = str(state["analysis_id"])
        organization_id = str(state["organization_id"])
        urls = state.get("input_urls") or {}
        crawl_cfg = CrawlConfig(**(state.get("crawl_config") or {}))

        sitemap_info, discovered_urls = await sitemap_service.discover(
            website_url=urls.get("website_url"),
            sitemap_url=urls.get("sitemap_url"),
            max_urls=crawl_cfg.max_pages,
        )
        sitemap_dict = sitemap_info.model_dump(mode="json")
        sitemap_dict["discovered_urls"] = discovered_urls

        await analysis_repo.update_analysis(
            analysis_id,
            organization_id,
            {
                "current_stage": "discover_sitemap",
                "sitemap_info": sitemap_info.model_dump(mode="json"),
                "total_routes_discovered": len(discovered_urls) or (1 if urls.get("website_url") else 0),
            },
        )
        return {
            "sitemap_info": sitemap_dict,
            "current_step": "discover_sitemap",
            "iteration_count": 1,
            "updated_at": utc_now().isoformat(),
            "step_history": [
                _step(
                    "discover_sitemap",
                    "completed",
                    {
                        "parsed_sitemaps": len(sitemap_info.parsed_sitemaps),
                        "discovered_urls": len(discovered_urls),
                    },
                )
            ],
        }

    async def schedule_and_crawl_pages(
        state: AgentState,
        config: RunnableConfig,
    ) -> dict[str, Any]:
        analysis_id = str(state["analysis_id"])
        project_id = str(state["project_id"])
        organization_id = str(state["organization_id"])
        urls = state.get("input_urls") or {}
        sitemap_dict = state.get("sitemap_info") or {}
        crawl_cfg = CrawlConfig(**(state.get("crawl_config") or {}))
        resolve_dns = bool(config.get("configurable", {}).get("resolve_crawl_dns", True))

        seed_urls: list[str] = []
        if urls.get("website_url"):
            seed_urls.append(str(urls["website_url"]))
        for u in sitemap_dict.get("discovered_urls") or []:
            if u not in seed_urls:
                seed_urls.append(str(u))

        stats = await crawler_service.schedule_and_crawl(
            analysis_id=analysis_id,
            project_id=project_id,
            organization_id=organization_id,
            seed_urls=seed_urls,
            config=crawl_cfg,
            disallowed_paths=list(sitemap_dict.get("disallowed_paths") or []),
            resolve_dns=resolve_dns,
        )

        await analysis_repo.update_analysis(
            analysis_id,
            organization_id,
            {
                "current_stage": "schedule_and_crawl_pages",
                "total_routes_discovered": stats["total_routes_discovered"],
                "routes_crawled": stats["routes_crawled"],
                "routes_failed": stats["routes_failed"],
                "pages_classified": stats["pages_classified"],
                "warnings": stats["warnings"][:20],
            },
        )
        return {
            "crawl_stats": stats,
            "current_step": "schedule_and_crawl_pages",
            "iteration_count": 1,
            "updated_at": utc_now().isoformat(),
            "step_history": [_step("schedule_and_crawl_pages", "completed", stats)],
        }

    async def inspect_frontend_repository(
        state: AgentState,
        config: RunnableConfig,
    ) -> dict[str, Any]:
        analysis_id = str(state["analysis_id"])
        project_id = str(state["project_id"])
        organization_id = str(state["organization_id"])
        urls = state.get("input_urls") or {}
        repo_meta = state.get("repository_metadata") or {}
        fe_url = urls.get("frontend_repository_url")
        if not fe_url:
            return {"current_step": "inspect_frontend_repository", "iteration_count": 1}

        fe_info = (repo_meta.get("repositories") or {}).get("frontend") or {}
        branch = str(fe_info.get("default_branch") or "main")
        encrypted_ref = config.get("configurable", {}).get("encrypted_github_ref")

        result = await repo_analyzer_service.analyze_repository(
            analysis_id=analysis_id,
            project_id=project_id,
            organization_id=organization_id,
            role="frontend",
            repository_url=str(fe_url),
            default_branch=branch,
            encrypted_access_reference=encrypted_ref,
        )

        await analysis_repo.update_analysis(
            analysis_id,
            organization_id,
            {
                "current_stage": "inspect_frontend_repository",
                "frontend_repo_analyzed": True,
            },
        )
        return {
            "current_step": "inspect_frontend_repository",
            "iteration_count": 1,
            "updated_at": utc_now().isoformat(),
            "step_history": [
                _step(
                    "inspect_frontend_repository",
                    "completed",
                    {
                        "framework": result.get("framework"),
                        "files_inspected": result.get("files_inspected_count"),
                    },
                )
            ],
        }

    async def inspect_backend_repository(
        state: AgentState,
        config: RunnableConfig,
    ) -> dict[str, Any]:
        analysis_id = str(state["analysis_id"])
        project_id = str(state["project_id"])
        organization_id = str(state["organization_id"])
        urls = state.get("input_urls") or {}
        repo_meta = state.get("repository_metadata") or {}
        be_url = urls.get("backend_repository_url")
        if not be_url:
            return {"current_step": "inspect_backend_repository", "iteration_count": 1}

        be_info = (repo_meta.get("repositories") or {}).get("backend") or {}
        branch = str(be_info.get("default_branch") or "main")
        encrypted_ref = config.get("configurable", {}).get("encrypted_github_ref")

        result = await repo_analyzer_service.analyze_repository(
            analysis_id=analysis_id,
            project_id=project_id,
            organization_id=organization_id,
            role="backend",
            repository_url=str(be_url),
            default_branch=branch,
            encrypted_access_reference=encrypted_ref,
        )

        await analysis_repo.update_analysis(
            analysis_id,
            organization_id,
            {
                "current_stage": "inspect_backend_repository",
                "backend_repo_analyzed": True,
            },
        )
        return {
            "current_step": "inspect_backend_repository",
            "iteration_count": 1,
            "updated_at": utc_now().isoformat(),
            "step_history": [
                _step(
                    "inspect_backend_repository",
                    "completed",
                    {
                        "framework": result.get("framework"),
                        "endpoints": len(result.get("discovered_endpoints") or []),
                    },
                )
            ],
        }

    async def merge_and_build_site_model(state: AgentState) -> dict[str, Any]:
        analysis_id = str(state["analysis_id"])
        project_id = str(state["project_id"])
        organization_id = str(state["organization_id"])
        thread_id = str(state["thread_id"])
        urls = state.get("input_urls") or {}
        input_mode = InputMode(str(state.get("input_type") or InputMode.MODE_B_WEBSITE_URL.value))

        sitemap_raw = dict(state.get("sitemap_info") or {})
        sitemap_raw.pop("discovered_urls", None)
        sitemap_obj = SitemapInfo(**sitemap_raw) if sitemap_raw else None

        site_model = await site_model_service.build_and_persist(
            analysis_id=analysis_id,
            project_id=project_id,
            project_name=str(state.get("project_name") or "Untitled Project"),
            thread_id=thread_id,
            organization_id=organization_id,
            source_type=input_mode,
            website_url=urls.get("website_url"),
            sitemap_info=sitemap_obj,
            repository_metadata=state.get("repository_metadata") or {},
        )

        crawl_stats = state.get("crawl_stats") or {}
        has_partial_failures = bool(crawl_stats.get("routes_failed", 0) > 0)
        final_analysis_status = (
            AnalysisStatus.PARTIAL.value if has_partial_failures else AnalysisStatus.COMPLETED.value
        )

        existing_ana = await analysis_repo.get_analysis(analysis_id, organization_id)
        merged_warnings = list((existing_ana or {}).get("warnings") or [])
        manifest_cls = ((state.get("analysis_manifest") or {}).get("classification") or {}).get("metadata") or {}
        llm_warn = manifest_cls.get("llm_warning")
        if llm_warn and llm_warn not in merged_warnings:
            merged_warnings.append(str(llm_warn))

        await analysis_repo.update_analysis(
            analysis_id,
            organization_id,
            {
                "status": final_analysis_status,
                "current_stage": "merge_and_build_site_model",
                "site_model_id": site_model.site_model_id,
                "analysis_confidence": site_model.analysis_confidence,
                "warnings": merged_warnings[:25],
            },
        )

        compact_summary = {
            "site_model_id": site_model.site_model_id,
            "analysis_confidence": site_model.analysis_confidence,
            "route_count": len(site_model.routes),
            "page_count": len(site_model.pages),
            "page_classifications": site_model.page_classifications,
            "missing_information": site_model.missing_information,
        }

        return {
            "site_model_id": site_model.site_model_id,
            "analysis_status": final_analysis_status,
            "site_model": compact_summary,
            "current_step": "merge_and_build_site_model",
            "iteration_count": 1,
            "updated_at": utc_now().isoformat(),
            "step_history": [
                _step(
                    "merge_and_build_site_model",
                    "completed",
                    {
                        "site_model_id": site_model.site_model_id,
                        "confidence": site_model.analysis_confidence,
                    },
                )
            ],
        }

    async def persist_analysis_report(state: AgentState) -> dict[str, Any]:
        analysis_id = str(state["analysis_id"])
        project_id = str(state["project_id"])
        organization_id = str(state["organization_id"])
        thread_id = str(state["thread_id"])

        await analysis_repo.upsert_report_artifact(
            {
                "artifact_id": f"art_{analysis_id}_report",
                "analysis_id": analysis_id,
                "project_id": project_id,
                "organization_id": organization_id,
                "artifact_type": "analysis_report",
                "route_path": None,
                "storage_path": None,
                "byte_size": 0,
                "mime_type": "application/json",
                "metadata": {
                    "site_model_id": state.get("site_model_id"),
                    "analysis_status": state.get("analysis_status"),
                    "summary": state.get("site_model") or {},
                },
            }
        )
        await analysis_repo.update_analysis(
            analysis_id,
            organization_id,
            {"current_stage": "persist_analysis_report"},
        )
        await thread_repo.append_audit_log(
            {
                "audit_id": f"aud_{uuid.uuid4().hex[:12]}",
                "organization_id": organization_id,
                "user_id": state.get("user_id"),
                "project_id": project_id,
                "thread_id": thread_id,
                "action": AuditAction.ANALYSIS_COMPLETED.value,
                "details": {
                    "analysis_id": analysis_id,
                    "site_model_id": state.get("site_model_id"),
                    "status": state.get("analysis_status"),
                },
            }
        )
        return {
            "current_step": "persist_analysis_report",
            "iteration_count": 1,
            "updated_at": utc_now().isoformat(),
            "step_history": [_step("persist_analysis_report", "completed")],
        }

    def route_after_validate(state: AgentState) -> str:
        return "discover_sitemap" if _has_web_input(state) else "inspect_frontend_repository"

    def route_after_crawl(state: AgentState) -> str:
        return "inspect_frontend_repository" if _has_frontend_repo(state) else "merge_and_build_site_model"

    def route_after_fe_repo(state: AgentState) -> str:
        return "inspect_backend_repository" if _has_backend_repo(state) else "merge_and_build_site_model"

    graph = StateGraph(AgentState)
    graph.add_node("validate_analysis_input", validate_analysis_input)
    graph.add_node("discover_sitemap", discover_sitemap)
    graph.add_node("schedule_and_crawl_pages", schedule_and_crawl_pages)
    graph.add_node("inspect_frontend_repository", inspect_frontend_repository)
    graph.add_node("inspect_backend_repository", inspect_backend_repository)
    graph.add_node("merge_and_build_site_model", merge_and_build_site_model)
    graph.add_node("persist_analysis_report", persist_analysis_report)

    graph.add_edge(START, "validate_analysis_input")
    graph.add_conditional_edges(
        "validate_analysis_input",
        route_after_validate,
        {
            "discover_sitemap": "discover_sitemap",
            "inspect_frontend_repository": "inspect_frontend_repository",
        },
    )
    graph.add_edge("discover_sitemap", "schedule_and_crawl_pages")
    graph.add_conditional_edges(
        "schedule_and_crawl_pages",
        route_after_crawl,
        {
            "inspect_frontend_repository": "inspect_frontend_repository",
            "merge_and_build_site_model": "merge_and_build_site_model",
        },
    )
    graph.add_conditional_edges(
        "inspect_frontend_repository",
        route_after_fe_repo,
        {
            "inspect_backend_repository": "inspect_backend_repository",
            "merge_and_build_site_model": "merge_and_build_site_model",
        },
    )
    graph.add_edge("inspect_backend_repository", "merge_and_build_site_model")
    graph.add_edge("merge_and_build_site_model", "persist_analysis_report")
    graph.add_edge("persist_analysis_report", END)

    return graph.compile()
