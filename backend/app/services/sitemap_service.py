"""SSRF-safe robots.txt and XML sitemap / sitemap-index discovery service."""

import gzip
from typing import Any
from urllib.parse import urljoin, urlparse

import defusedxml.ElementTree as ET
import httpx

from app.core.exceptions import AppException
from app.core.logging import get_logger
from app.schemas.analysis import SitemapInfo
from app.utils.url_utils import extract_domain, normalize_url
from app.utils.validators import assert_safe_public_url, safe_fetch_with_redirect_validation

logger = get_logger(__name__)

MAX_SITEMAP_BYTES = 5 * 1024 * 1024  # 5 MiB guard against oversized XML payloads
MAX_SITEMAP_INDEX_FILES = 15


class SitemapService:
    """Discovers robots.txt rules, sitemap indexes, and canonicalized website URLs."""

    def __init__(
        self,
        *,
        http_client: httpx.AsyncClient | None = None,
        resolve_dns: bool = True,
    ) -> None:
        self._http_client = http_client
        self._resolve_dns = resolve_dns if http_client is None else False

    async def discover(
        self,
        *,
        website_url: str | None = None,
        sitemap_url: str | None = None,
        max_urls: int = 100,
    ) -> tuple[SitemapInfo, list[str]]:
        """Discover and parse robots.txt + sitemaps, returning SitemapInfo and deduplicated URLs."""
        anchor_url = sitemap_url or website_url
        if not anchor_url:
            return SitemapInfo(), []

        parsed_anchor = urlparse(anchor_url)
        base_origin = f"{parsed_anchor.scheme.lower()}://{parsed_anchor.netloc.lower()}"
        allowed_domain = extract_domain(anchor_url)

        robots_url = f"{base_origin}/robots.txt"
        disallowed_paths, robots_sitemaps, robots_found, robots_errors = await self._fetch_robots(
            robots_url
        )

        candidate_sitemaps: list[str] = []
        if sitemap_url:
            candidate_sitemaps.append(sitemap_url)
        for sm in robots_sitemaps:
            if sm not in candidate_sitemaps:
                candidate_sitemaps.append(sm)
        if not candidate_sitemaps:
            candidate_sitemaps.append(f"{base_origin}/sitemap.xml")

        parsed_sitemaps: list[str] = []
        discovered_urls: list[str] = []
        seen_urls: set[str] = set()
        seen_sitemaps: set[str] = set()
        sitemap_index_detected = False
        errors = list(robots_errors)

        queue: list[str] = list(candidate_sitemaps)
        while queue and len(parsed_sitemaps) < MAX_SITEMAP_INDEX_FILES and len(discovered_urls) < max_urls:
            current_sm = queue.pop(0)
            if current_sm in seen_sitemaps:
                continue
            seen_sitemaps.add(current_sm)

            try:
                assert_safe_public_url(current_sm, resolve_dns=self._resolve_dns)
                resp = await safe_fetch_with_redirect_validation(
                    current_sm,
                    timeout_seconds=10.0,
                    max_redirects=3,
                    client=self._http_client,
                    resolve_dns=self._resolve_dns,
                )
            except (AppException, httpx.HTTPError) as exc:
                errors.append(f"Failed to fetch sitemap {current_sm}: {exc}")
                continue

            if resp.status_code != 200:
                errors.append(f"Sitemap {current_sm} returned HTTP {resp.status_code}")
                continue

            raw_bytes = resp.content[: MAX_SITEMAP_BYTES + 1]
            if len(raw_bytes) > MAX_SITEMAP_BYTES:
                errors.append(f"Sitemap {current_sm} exceeded {MAX_SITEMAP_BYTES} byte limit")
                continue

            if current_sm.lower().endswith(".gz") or resp.headers.get("content-type", "").startswith(
                "application/x-gzip"
            ):
                try:
                    raw_bytes = gzip.decompress(raw_bytes)
                except Exception as exc:
                    errors.append(f"Invalid gzipped sitemap {current_sm}: {exc}")
                    continue

            try:
                root = ET.fromstring(raw_bytes)
            except Exception as exc:
                errors.append(f"Malformed XML in sitemap {current_sm}: {exc}")
                continue

            parsed_sitemaps.append(current_sm)
            root_tag = self._strip_ns(root.tag).lower()

            if root_tag == "sitemapindex":
                sitemap_index_detected = True
                for child_loc in self._extract_locs(root, "sitemap"):
                    resolved = urljoin(current_sm, child_loc)
                    if resolved not in seen_sitemaps:
                        queue.append(resolved)
            elif root_tag == "urlset":
                for loc in self._extract_locs(root, "url"):
                    if len(discovered_urls) >= max_urls:
                        break
                    resolved = urljoin(current_sm, loc)
                    try:
                        safe_url = assert_safe_public_url(resolved, resolve_dns=False)
                    except AppException:
                        continue
                    if extract_domain(safe_url) != allowed_domain:
                        continue
                    canonical = normalize_url(safe_url)
                    if self._is_disallowed(canonical, disallowed_paths):
                        continue
                    if canonical not in seen_urls:
                        seen_urls.add(canonical)
                        discovered_urls.append(canonical)
            else:
                errors.append(f"Unsupported root XML tag '{root_tag}' in {current_sm}")

        info = SitemapInfo(
            robots_txt_url=robots_url,
            robots_txt_found=robots_found,
            disallowed_paths=disallowed_paths,
            declared_sitemaps=robots_sitemaps,
            parsed_sitemaps=parsed_sitemaps,
            sitemap_index_detected=sitemap_index_detected,
            discovered_url_count=len(discovered_urls),
            errors=errors,
        )
        return info, discovered_urls

    async def _fetch_robots(
        self,
        robots_url: str,
    ) -> tuple[list[str], list[str], bool, list[str]]:
        disallowed: list[str] = []
        sitemaps: list[str] = []
        errors: list[str] = []
        try:
            resp = await safe_fetch_with_redirect_validation(
                robots_url,
                timeout_seconds=8.0,
                max_redirects=3,
                client=self._http_client,
                resolve_dns=self._resolve_dns,
            )
        except (AppException, httpx.HTTPError) as exc:
            errors.append(f"robots.txt fetch skipped: {exc}")
            return disallowed, sitemaps, False, errors

        if resp.status_code != 200:
            return disallowed, sitemaps, False, errors

        in_wildcard_block = False
        for raw_line in resp.text.splitlines():
            line = raw_line.split("#", 1)[0].strip()
            if not line or ":" not in line:
                continue
            directive, value = [part.strip() for part in line.split(":", 1)]
            key = directive.lower()
            if key == "user-agent":
                in_wildcard_block = value == "*"
            elif key == "disallow" and in_wildcard_block and value:
                if value not in disallowed:
                    disallowed.append(value)
            elif key == "sitemap" and value:
                try:
                    safe_sm = assert_safe_public_url(value, resolve_dns=False)
                    if safe_sm not in sitemaps:
                        sitemaps.append(safe_sm)
                except AppException:
                    continue

        return disallowed, sitemaps, True, errors

    @staticmethod
    def _strip_ns(tag: str) -> str:
        if "}" in tag:
            return tag.split("}", 1)[1]
        return tag

    def _extract_locs(self, root: Any, child_tag_name: str) -> list[str]:
        locs: list[str] = []
        for elem in root:
            if self._strip_ns(elem.tag).lower() != child_tag_name:
                continue
            for sub in elem:
                if self._strip_ns(sub.tag).lower() == "loc" and sub.text:
                    locs.append(sub.text.strip())
        return locs

    @staticmethod
    def _is_disallowed(url: str, disallowed_paths: list[str]) -> bool:
        path = urlparse(url).path or "/"
        return any(rule != "/" and path.startswith(rule) for rule in disallowed_paths if rule)
