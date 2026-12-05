"""Bounded Playwright website crawler orchestrating route scheduling, DOM extraction, and retries."""

import uuid
from collections import deque
from pathlib import Path
from typing import Any, Awaitable, Callable
from urllib.parse import urlparse

from app.core.config import Settings, get_settings
from app.core.constants import RouteCrawlStatus
from app.core.exceptions import AppException
from app.core.logging import get_logger
from app.database.repositories.analysis_repository import AnalysisRepository
from app.schemas.analysis import CrawlConfig
from app.services.page_classifier_service import PageClassifierService
from app.tools.browser.browser_service import ControlledBrowserConfig, ControlledBrowserService
from app.utils.serializers import utc_now
from app.utils.url_utils import extract_domain, normalize_url
from app.utils.validators import assert_safe_public_url

logger = get_logger(__name__)

PageExtractorFn = Callable[[str, bool, Path | None], Awaitable[dict[str, Any]]]


class CrawlerService:
    """Executes SSRF-safe, depth- and budget-limited crawling and persists routes/pages."""

    def __init__(
        self,
        *,
        analysis_repo: AnalysisRepository,
        classifier: PageClassifierService | None = None,
        browser_service: ControlledBrowserService | None = None,
        page_extractor: PageExtractorFn | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._repo = analysis_repo
        self._classifier = classifier or PageClassifierService()
        self._settings = settings or get_settings()
        self._browser = browser_service or ControlledBrowserService(
            ControlledBrowserConfig(
                navigation_timeout_ms=self._settings.crawl_timeout_ms,
                accept_downloads=False,
            )
        )
        self._page_extractor = page_extractor

    async def schedule_and_crawl(
        self,
        *,
        analysis_id: str,
        project_id: str,
        organization_id: str,
        seed_urls: list[str],
        config: CrawlConfig | None = None,
        disallowed_paths: list[str] | None = None,
        resolve_dns: bool = True,
    ) -> dict[str, Any]:
        """Schedule discovered URLs, crawl within budget, extract structures, and classify pages."""
        cfg = config or CrawlConfig(
            max_pages=self._settings.crawl_max_pages,
            max_depth=self._settings.crawl_max_depth,
            timeout_ms=self._settings.crawl_timeout_ms,
        )
        blocked_prefixes = disallowed_paths or []

        queue: deque[tuple[str, int, str]] = deque()
        seen_canonical: set[str] = set()
        allowed_origin: tuple[str, str] | None = None

        for idx, raw_url in enumerate(seed_urls):
            try:
                safe = assert_safe_public_url(raw_url, resolve_dns=False)
            except AppException:
                continue
            canonical = normalize_url(safe)
            parsed_canon = urlparse(canonical)
            origin = (parsed_canon.scheme.lower(), parsed_canon.netloc.lower())
            if allowed_origin is None:
                allowed_origin = origin
            if origin != allowed_origin:
                continue
            if canonical not in seen_canonical:
                seen_canonical.add(canonical)
                source = "manual_seed" if idx == 0 else "sitemap"
                queue.append((canonical, 0, source))
                await self._upsert_route_entry(
                    analysis_id=analysis_id,
                    project_id=project_id,
                    organization_id=organization_id,
                    canonical_url=canonical,
                    source=source,
                    depth=0,
                    status=RouteCrawlStatus.PENDING,
                )

        crawled_count = 0
        failed_count = 0
        classified_count = 0
        warnings: list[str] = []

        while queue and (crawled_count + failed_count) < cfg.max_pages:
            target_url, depth, source = queue.popleft()
            if self._is_disallowed(target_url, blocked_prefixes):
                await self._upsert_route_entry(
                    analysis_id=analysis_id,
                    project_id=project_id,
                    organization_id=organization_id,
                    canonical_url=target_url,
                    source=source,
                    depth=depth,
                    status=RouteCrawlStatus.SKIPPED,
                    error_message="Disallowed by robots.txt",
                )
                continue

            outcome = await self._crawl_single_route(
                analysis_id=analysis_id,
                project_id=project_id,
                organization_id=organization_id,
                target_url=target_url,
                depth=depth,
                source=source,
                capture_screenshots=cfg.capture_screenshots,
                resolve_dns=resolve_dns,
            )

            if outcome["success"]:
                crawled_count += 1
                classified_count += 1
                if depth < cfg.max_depth:
                    for child_url in outcome.get("discovered_links") or []:
                        if len(seen_canonical) >= cfg.max_pages * 2:
                            break
                        parsed_child = urlparse(child_url)
                        child_origin = (parsed_child.scheme.lower(), parsed_child.netloc.lower())
                        if allowed_origin and child_origin != allowed_origin:
                            continue
                        if child_url not in seen_canonical:
                            seen_canonical.add(child_url)
                            queue.append((child_url, depth + 1, "crawl"))
                            await self._upsert_route_entry(
                                analysis_id=analysis_id,
                                project_id=project_id,
                                organization_id=organization_id,
                                canonical_url=child_url,
                                source="crawl",
                                depth=depth + 1,
                                status=RouteCrawlStatus.PENDING,
                            )
            else:
                failed_count += 1
                warnings.append(f"Crawl failed for {target_url}: {outcome['error']}")

        return {
            "total_routes_discovered": len(seen_canonical),
            "routes_crawled": crawled_count,
            "routes_failed": failed_count,
            "pages_classified": classified_count,
            "warnings": warnings,
        }

    async def retry_failed_routes(
        self,
        *,
        analysis_id: str,
        project_id: str,
        organization_id: str,
        capture_screenshots: bool = True,
        resolve_dns: bool = True,
    ) -> dict[str, Any]:
        """Re-attempt crawling routes currently in FAILED state."""
        failed_routes, _ = await self._repo.list_routes(
            analysis_id,
            organization_id,
            status=RouteCrawlStatus.FAILED,
            limit=50,
        )
        recovered = 0
        still_failed = 0
        for route in failed_routes:
            outcome = await self._crawl_single_route(
                analysis_id=analysis_id,
                project_id=project_id,
                organization_id=organization_id,
                target_url=route["canonical_url"],
                depth=int(route.get("depth", 0)),
                source=route.get("source", "retry"),
                capture_screenshots=capture_screenshots,
                resolve_dns=resolve_dns,
                retry_count=int(route.get("retry_count", 0)) + 1,
            )
            if outcome["success"]:
                recovered += 1
            else:
                still_failed += 1
        return {"recovered": recovered, "still_failed": still_failed}

    async def _crawl_single_route(
        self,
        *,
        analysis_id: str,
        project_id: str,
        organization_id: str,
        target_url: str,
        depth: int,
        source: str,
        capture_screenshots: bool,
        resolve_dns: bool,
        retry_count: int = 0,
    ) -> dict[str, Any]:
        route_path = urlparse(target_url).path or "/"
        screenshot_path = (
            Path(self._settings.screenshots_output_dir)
            / analysis_id
            / f"{uuid.uuid4().hex[:10]}.png"
        )
        try:
            if self._page_extractor is not None:
                extracted = await self._page_extractor(
                    target_url,
                    capture_screenshots,
                    screenshot_path if capture_screenshots else None,
                )
            else:
                extracted = await self._browser.extract_page_with_controls(
                    target_url,
                    capture_screenshot=capture_screenshots,
                    screenshot_path=screenshot_path if capture_screenshots else None,
                    resolve_dns=resolve_dns,
                )

            dom = extracted.get("dom") or {}
            http_status = extracted.get("http_status", 200)
            screenshot_bytes_len = int(extracted.get("screenshot_bytes_len", 0))

            artifact_id: str | None = None
            if capture_screenshots and screenshot_bytes_len > 0:
                artifact_id = f"art_{uuid.uuid4().hex[:12]}"
                await self._repo.create_artifact(
                    {
                        "artifact_id": artifact_id,
                        "analysis_id": analysis_id,
                        "project_id": project_id,
                        "organization_id": organization_id,
                        "artifact_type": "screenshot",
                        "route_path": route_path,
                        "storage_path": str(screenshot_path),
                        "byte_size": screenshot_bytes_len,
                        "mime_type": "image/png",
                        "metadata": {"url": target_url},
                    }
                )

            page_payload = {
                "route_path": route_path,
                **dom,
            }
            page_type, confidence, evidence = await self._classifier.classify_page(page_payload)

            page_id = f"pg_{uuid.uuid4().hex[:12]}"
            await self._repo.upsert_page(
                {
                    "page_id": page_id,
                    "analysis_id": analysis_id,
                    "project_id": project_id,
                    "organization_id": organization_id,
                    "url": target_url,
                    "canonical_url": target_url,
                    "route_path": route_path,
                    "title": dom.get("title"),
                    "meta_description": dom.get("meta_description"),
                    "headings": dom.get("headings") or [],
                    "navigation_links": dom.get("navigation_links") or [],
                    "header_summary": dom.get("header_summary") or {},
                    "footer_summary": dom.get("footer_summary") or {},
                    "sections": dom.get("sections") or [],
                    "forms": dom.get("forms") or [],
                    "tables_count": int(dom.get("tables_count") or 0),
                    "media": dom.get("media") or [],
                    "buttons_and_ctas": dom.get("buttons_and_ctas") or [],
                    "internal_links": dom.get("internal_links") or [],
                    "responsive_signals": dom.get("responsive_signals") or {},
                    "page_type": page_type.value,
                    "classification_confidence": confidence,
                    "classification_evidence": evidence,
                    "screenshot_artifact_id": artifact_id,
                }
            )

            await self._upsert_route_entry(
                analysis_id=analysis_id,
                project_id=project_id,
                organization_id=organization_id,
                canonical_url=target_url,
                source=source,
                depth=depth,
                status=RouteCrawlStatus.CRAWLED,
                http_status=http_status,
                retry_count=retry_count,
            )

            return {
                "success": True,
                "page_id": page_id,
                "discovered_links": dom.get("internal_links") or [],
            }
        except Exception as exc:
            logger.warning(
                "Route crawl failed",
                extra={"extra_fields": {"url": target_url, "error": str(exc)}},
            )
            await self._upsert_route_entry(
                analysis_id=analysis_id,
                project_id=project_id,
                organization_id=organization_id,
                canonical_url=target_url,
                source=source,
                depth=depth,
                status=RouteCrawlStatus.FAILED,
                error_message=str(exc),
                retry_count=retry_count,
            )
            return {"success": False, "error": str(exc)}

    async def _upsert_route_entry(
        self,
        *,
        analysis_id: str,
        project_id: str,
        organization_id: str,
        canonical_url: str,
        source: str,
        depth: int,
        status: RouteCrawlStatus,
        http_status: int | None = None,
        error_message: str | None = None,
        retry_count: int = 0,
    ) -> None:
        parsed = urlparse(canonical_url)
        await self._repo.upsert_route(
            {
                "route_id": f"rt_{uuid.uuid4().hex[:12]}",
                "analysis_id": analysis_id,
                "project_id": project_id,
                "organization_id": organization_id,
                "url": canonical_url,
                "canonical_url": canonical_url,
                "path": parsed.path or "/",
                "source": source,
                "depth": depth,
                "crawl_status": status.value,
                "http_status": http_status,
                "error_message": error_message,
                "retry_count": retry_count,
                "last_crawled_at": utc_now() if status != RouteCrawlStatus.PENDING else None,
            }
        )

    @staticmethod
    def _is_disallowed(url: str, disallowed_paths: list[str]) -> bool:
        path = urlparse(url).path or "/"
        return any(rule != "/" and path.startswith(rule) for rule in disallowed_paths if rule)
