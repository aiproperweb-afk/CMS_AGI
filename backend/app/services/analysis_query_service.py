"""Service layer for querying Phase 2 analyses, routes, pages, SiteModels, and retrying failures."""

import uuid
from typing import Any

from app.core.config import Settings, get_settings
from app.core.constants import AnalysisStatus, AuditAction, InputMode
from app.core.exceptions import AuthorizationError, ResourceNotFoundError
from app.database.repositories.analysis_repository import AnalysisRepository
from app.database.repositories.site_model_repository import SiteModelRepository
from app.database.repositories.thread_repository import ThreadRepository
from app.schemas.analysis import (
    AnalysisProgressResponse,
    DiscoveredRoute,
    PageAnalysis,
    RepositoryAnalysis,
    SitemapInfo,
)
from app.schemas.site_model import SiteModel
from app.services.crawler_service import CrawlerService
from app.services.site_model_service import SiteModelService


class AnalysisQueryService:
    """Handles organization-scoped Phase 2 analysis retrieval and failed-route retries."""

    def __init__(
        self,
        *,
        analysis_repo: AnalysisRepository,
        site_model_repo: SiteModelRepository,
        thread_repo: ThreadRepository,
        crawler_service: CrawlerService | None = None,
        site_model_service: SiteModelService | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._analysis_repo = analysis_repo
        self._site_model_repo = site_model_repo
        self._thread_repo = thread_repo
        self._settings = settings or get_settings()
        self._crawler = crawler_service or CrawlerService(
            analysis_repo=analysis_repo,
            settings=self._settings,
        )
        self._site_model_svc = site_model_service or SiteModelService(
            analysis_repo=analysis_repo,
            site_model_repo=site_model_repo,
        )

    async def get_analysis(
        self,
        analysis_id: str,
        *,
        user: dict[str, Any],
    ) -> AnalysisProgressResponse:
        doc = await self._authorize_analysis(analysis_id, user=user)
        return self._to_progress_response(doc)

    async def get_analysis_by_thread(
        self,
        thread_id: str,
        *,
        user: dict[str, Any],
    ) -> AnalysisProgressResponse | None:
        doc = await self._analysis_repo.get_analysis_by_thread(
            thread_id, user["organization_id"]
        )
        return self._to_progress_response(doc) if doc else None

    async def list_routes(
        self,
        analysis_id: str,
        *,
        user: dict[str, Any],
        skip: int = 0,
        limit: int = 100,
    ) -> dict[str, Any]:
        await self._authorize_analysis(analysis_id, user=user)
        docs, total = await self._analysis_repo.list_routes(
            analysis_id, user["organization_id"], skip=skip, limit=limit
        )
        return {
            "items": [DiscoveredRoute(**d) for d in docs],
            "total": total,
        }

    async def list_pages(
        self,
        analysis_id: str,
        *,
        user: dict[str, Any],
        skip: int = 0,
        limit: int = 100,
    ) -> dict[str, Any]:
        await self._authorize_analysis(analysis_id, user=user)
        docs, total = await self._analysis_repo.list_pages(
            analysis_id, user["organization_id"], skip=skip, limit=limit
        )
        return {
            "items": [PageAnalysis(**d) for d in docs],
            "total": total,
        }

    async def list_repositories(
        self,
        analysis_id: str,
        *,
        user: dict[str, Any],
    ) -> list[RepositoryAnalysis]:
        await self._authorize_analysis(analysis_id, user=user)
        docs = await self._analysis_repo.list_repo_analyses(
            analysis_id, user["organization_id"]
        )
        return [RepositoryAnalysis(**d) for d in docs]

    async def get_site_model(
        self,
        analysis_id: str,
        *,
        user: dict[str, Any],
    ) -> SiteModel:
        await self._authorize_analysis(analysis_id, user=user)
        doc = await self._site_model_repo.get_by_analysis(
            analysis_id, user["organization_id"]
        )
        if doc is None:
            raise ResourceNotFoundError(
                f"SiteModel for analysis '{analysis_id}' is not available yet"
            )
        return SiteModel(**doc)

    async def retry_failed(
        self,
        analysis_id: str,
        *,
        user: dict[str, Any],
        resolve_dns: bool = True,
    ) -> AnalysisProgressResponse:
        doc = await self._authorize_analysis(analysis_id, user=user)
        organization_id = user["organization_id"]
        project_id = doc["project_id"]
        thread_id = doc["thread_id"]

        retry_stats = await self._crawler.retry_failed_routes(
            analysis_id=analysis_id,
            project_id=project_id,
            organization_id=organization_id,
            resolve_dns=resolve_dns,
        )

        routes_docs, total_routes = await self._analysis_repo.list_routes(
            analysis_id, organization_id, limit=500
        )
        pages_docs, total_pages = await self._analysis_repo.list_pages(
            analysis_id, organization_id, limit=500
        )
        crawled_count = sum(1 for r in routes_docs if r.get("crawl_status") == "crawled")
        failed_count = sum(1 for r in routes_docs if r.get("crawl_status") == "failed")

        thread_doc = await self._thread_repo.get_thread(thread_id, organization_id)
        urls = (thread_doc or {}).get("input_urls") or {}
        sitemap_raw = doc.get("sitemap_info")
        sitemap_obj = SitemapInfo(**sitemap_raw) if isinstance(sitemap_raw, dict) else None

        site_model = await self._site_model_svc.build_and_persist(
            analysis_id=analysis_id,
            project_id=project_id,
            project_name=(thread_doc or {}).get("project_name") or "Project",
            thread_id=thread_id,
            organization_id=organization_id,
            source_type=InputMode(doc["input_mode"]),
            website_url=urls.get("website_url"),
            sitemap_info=sitemap_obj,
            repository_metadata=(thread_doc or {}).get("repository_metadata") or {},
        )

        new_status = (
            AnalysisStatus.PARTIAL.value
            if failed_count > 0
            else AnalysisStatus.COMPLETED.value
        )
        updated = await self._analysis_repo.update_analysis(
            analysis_id,
            organization_id,
            {
                "status": new_status,
                "total_routes_discovered": total_routes,
                "routes_crawled": crawled_count,
                "routes_failed": failed_count,
                "pages_classified": total_pages,
                "site_model_id": site_model.site_model_id,
                "analysis_confidence": site_model.analysis_confidence,
                "retry_count": int(doc.get("retry_count", 0)) + 1,
            },
        )

        await self._thread_repo.append_audit_log(
            {
                "audit_id": f"aud_{uuid.uuid4().hex[:12]}",
                "organization_id": organization_id,
                "user_id": user["user_id"],
                "project_id": project_id,
                "thread_id": thread_id,
                "action": AuditAction.ANALYSIS_RETRIED.value,
                "details": {"analysis_id": analysis_id, **retry_stats},
            }
        )
        return self._to_progress_response(updated or doc)

    async def _authorize_analysis(
        self,
        analysis_id: str,
        *,
        user: dict[str, Any],
    ) -> dict[str, Any]:
        doc = await self._analysis_repo.get_analysis(analysis_id, user["organization_id"])
        if doc is None:
            unscoped = await self._analysis_repo.get_analysis_unscoped(analysis_id)
            if unscoped is not None:
                await self._thread_repo.append_audit_log(
                    {
                        "audit_id": f"aud_{uuid.uuid4().hex[:12]}",
                        "organization_id": user["organization_id"],
                        "user_id": user["user_id"],
                        "action": AuditAction.AUTHORIZATION_DENIED.value,
                        "details": {"analysis_id": analysis_id, "reason": "Cross-org access"},
                    }
                )
                raise AuthorizationError("You are not authorized to access this analysis")
            raise ResourceNotFoundError(f"Analysis '{analysis_id}' was not found")
        return doc

    @staticmethod
    def _to_progress_response(doc: dict[str, Any]) -> AnalysisProgressResponse:
        sitemap_raw = doc.get("sitemap_info")
        return AnalysisProgressResponse(
            analysis_id=doc["analysis_id"],
            project_id=doc["project_id"],
            thread_id=doc["thread_id"],
            organization_id=doc["organization_id"],
            input_mode=InputMode(doc["input_mode"]),
            status=AnalysisStatus(doc["status"]),
            current_stage=doc.get("current_stage", "unknown"),
            sitemap_info=SitemapInfo(**sitemap_raw) if isinstance(sitemap_raw, dict) else None,
            total_routes_discovered=int(doc.get("total_routes_discovered", 0)),
            routes_crawled=int(doc.get("routes_crawled", 0)),
            routes_failed=int(doc.get("routes_failed", 0)),
            pages_classified=int(doc.get("pages_classified", 0)),
            frontend_repo_analyzed=bool(doc.get("frontend_repo_analyzed", False)),
            backend_repo_analyzed=bool(doc.get("backend_repo_analyzed", False)),
            site_model_id=doc.get("site_model_id"),
            analysis_confidence=float(doc.get("analysis_confidence", 0.0)),
            warnings=list(doc.get("warnings") or []),
            errors=list(doc.get("errors") or []),
            retry_count=int(doc.get("retry_count", 0)),
            created_at=doc["created_at"],
            updated_at=doc["updated_at"],
        )
