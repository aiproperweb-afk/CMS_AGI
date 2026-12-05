"""Controlled Playwright browser service with SSRF, download, redirect, and resource controls."""

import asyncio
import importlib.util
from dataclasses import dataclass, field
from typing import Any

from pathlib import Path

from app.core.exceptions import SSRFSecurityError
from app.tools.browser.dom_extractor import EXTRACT_DOM_STRUCTURE_JS, normalize_extracted_dom
from app.utils.validators import assert_safe_public_url

DEFAULT_BLOCKED_RESOURCE_TYPES: frozenset[str] = frozenset({"media", "font", "websocket"})


@dataclass(frozen=True)
class ControlledBrowserConfig:
    """Safety limits applied to every Playwright browser context (Phase 1+ foundation)."""

    navigation_timeout_ms: int = 15000
    max_requests_per_page: int = 100
    max_response_bytes: int = 5 * 1024 * 1024  # 5 MiB per page navigation
    accept_downloads: bool = False
    viewport_width: int = 1280
    viewport_height: int = 800
    blocked_resource_types: frozenset[str] = field(
        default_factory=lambda: DEFAULT_BLOCKED_RESOURCE_TYPES
    )


class ControlledBrowserService:
    """Provides SSRF-hardened, resource-bounded Playwright navigation and screenshot capture.

    Note: Full website crawling is reserved for Phase 2. In Phase 1, this service
    establishes and verifies controlled browser security invariants.
    """

    def __init__(self, config: ControlledBrowserConfig | None = None) -> None:
        self.config = config or ControlledBrowserConfig()

    @staticmethod
    def check_availability() -> dict[str, Any]:
        """Check Playwright Python package and Chromium binary availability."""
        import os
        from concurrent.futures import ThreadPoolExecutor

        spec = importlib.util.find_spec("playwright")
        if spec is None:
            return {
                "installed": False,
                "chromium_installed": False,
                "executable_path": None,
                "phase_1_crawling_enabled": False,
            }

        def _probe_sync() -> tuple[str | None, bool, str | None]:
            from playwright.sync_api import sync_playwright

            executable_path: str | None = None
            try:
                with sync_playwright() as pw:
                    executable_path = pw.chromium.executable_path
                    exists = bool(executable_path and os.path.exists(executable_path))
                return executable_path, exists, None
            except Exception as exc:
                return executable_path, False, str(exc)

        try:
            asyncio.get_running_loop()
            in_loop = True
        except RuntimeError:
            in_loop = False

        if in_loop:
            with ThreadPoolExecutor(max_workers=1) as executor:
                executable_path, chromium_exists, err = executor.submit(_probe_sync).result(
                    timeout=10
                )
        else:
            executable_path, chromium_exists, err = _probe_sync()

        result: dict[str, Any] = {
            "installed": True,
            "chromium_installed": chromium_exists,
            "executable_path": executable_path,
            "phase_1_crawling_enabled": False,
        }
        if err:
            result["error"] = err
        return result

    @staticmethod
    async def acheck_availability() -> dict[str, Any]:
        """Async Playwright package and Chromium binary availability check."""
        import os

        spec = importlib.util.find_spec("playwright")
        if spec is None:
            return {
                "installed": False,
                "chromium_installed": False,
                "executable_path": None,
                "phase_1_crawling_enabled": False,
            }

        from playwright.async_api import async_playwright

        executable_path: str | None = None
        try:
            async with async_playwright() as pw:
                executable_path = pw.chromium.executable_path
                chromium_exists = bool(executable_path and os.path.exists(executable_path))
            return {
                "installed": True,
                "chromium_installed": chromium_exists,
                "executable_path": executable_path,
                "phase_1_crawling_enabled": False,
            }
        except Exception as exc:
            return {
                "installed": True,
                "chromium_installed": False,
                "executable_path": executable_path,
                "error": str(exc),
                "phase_1_crawling_enabled": False,
            }

    def validate_navigation_target(self, url: str, *, resolve_dns: bool = True) -> str:
        """Validate a target URL before Playwright navigation."""
        return assert_safe_public_url(url, resolve_dns=resolve_dns)

    async def capture_controlled_html_snapshot(
        self,
        html_content: str,
        *,
        full_page: bool = False,
    ) -> dict[str, Any]:
        """Verify Chromium launch, download restriction, and screenshot capture on local HTML."""
        from playwright.async_api import async_playwright

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=True)
            try:
                context = await browser.new_context(
                    accept_downloads=self.config.accept_downloads,
                    viewport={
                        "width": self.config.viewport_width,
                        "height": self.config.viewport_height,
                    },
                    java_script_enabled=True,
                )
                page = await context.new_page()
                page.set_default_navigation_timeout(self.config.navigation_timeout_ms)
                page.set_default_timeout(self.config.navigation_timeout_ms)

                # Block all external network traffic during controlled snapshot verification
                async def _deny_external(route: Any) -> None:
                    req_url = route.request.url
                    if req_url.startswith("data:") or req_url == "about:blank":
                        await route.continue_()
                    else:
                        await route.abort("blockedbyclient")

                await page.route("**/*", _deny_external)
                await page.set_content(html_content, wait_until="domcontentloaded")
                title = await page.title()
                screenshot_bytes = await page.screenshot(full_page=full_page, type="png")
                return {
                    "title": title,
                    "screenshot_bytes_len": len(screenshot_bytes),
                    "accept_downloads": self.config.accept_downloads,
                    "navigation_timeout_ms": self.config.navigation_timeout_ms,
                }
            finally:
                await browser.close()

    async def navigate_with_controls(
        self,
        url: str,
        *,
        capture_screenshot: bool = False,
        resolve_dns: bool = True,
    ) -> dict[str, Any]:
        """Navigate to a validated public URL with SSRF route interception, timeouts, and download blocks."""
        validated_url = self.validate_navigation_target(url, resolve_dns=resolve_dns)
        from playwright.async_api import async_playwright

        request_counter = 0

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=True)
            try:
                context = await browser.new_context(
                    accept_downloads=self.config.accept_downloads,
                    viewport={
                        "width": self.config.viewport_width,
                        "height": self.config.viewport_height,
                    },
                )
                page = await context.new_page()
                page.set_default_navigation_timeout(self.config.navigation_timeout_ms)
                page.set_default_timeout(self.config.navigation_timeout_ms)

                async def _route_guard(route: Any) -> None:
                    nonlocal request_counter
                    request_counter += 1
                    if request_counter > self.config.max_requests_per_page:
                        await route.abort("blockedbyclient")
                        return

                    req = route.request
                    if req.resource_type in self.config.blocked_resource_types:
                        await route.abort("blockedbyclient")
                        return

                    try:
                        assert_safe_public_url(req.url, resolve_dns=resolve_dns)
                    except Exception:
                        await route.abort("accessdenied")
                        return

                    await route.continue_()

                await page.route("**/*", _route_guard)
                response = await page.goto(validated_url, wait_until="domcontentloaded")
                final_url = page.url
                # Verify final post-redirect destination
                try:
                    assert_safe_public_url(final_url, resolve_dns=resolve_dns)
                except Exception as exc:
                    raise SSRFSecurityError(
                        f"Redirect landed on blocked destination: {final_url}"
                    ) from exc

                title = await page.title()
                screenshot = await page.screenshot(type="png") if capture_screenshot else b""
                return {
                    "url": final_url,
                    "status": response.status if response else None,
                    "title": title,
                    "requests_observed": request_counter,
                    "screenshot_bytes_len": len(screenshot),
                }
            finally:
                await browser.close()

    async def extract_page_with_controls(
        self,
        url: str,
        *,
        capture_screenshot: bool = True,
        screenshot_path: Path | None = None,
        resolve_dns: bool = True,
    ) -> dict[str, Any]:
        """Navigate to a validated URL, extract structured DOM regions, and save optional screenshot."""
        validated_url = self.validate_navigation_target(url, resolve_dns=resolve_dns)
        from playwright.async_api import async_playwright

        request_counter = 0
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=True)
            try:
                context = await browser.new_context(
                    accept_downloads=self.config.accept_downloads,
                    viewport={
                        "width": self.config.viewport_width,
                        "height": self.config.viewport_height,
                    },
                )
                page = await context.new_page()
                page.set_default_navigation_timeout(self.config.navigation_timeout_ms)
                page.set_default_timeout(self.config.navigation_timeout_ms)

                async def _route_guard(route: Any) -> None:
                    nonlocal request_counter
                    request_counter += 1
                    if request_counter > self.config.max_requests_per_page:
                        await route.abort("blockedbyclient")
                        return
                    req = route.request
                    if req.resource_type in self.config.blocked_resource_types:
                        await route.abort("blockedbyclient")
                        return
                    try:
                        assert_safe_public_url(req.url, resolve_dns=resolve_dns)
                    except Exception:
                        await route.abort("accessdenied")
                        return
                    await route.continue_()

                await page.route("**/*", _route_guard)
                response = await page.goto(validated_url, wait_until="domcontentloaded")
                final_url = page.url
                assert_safe_public_url(final_url, resolve_dns=resolve_dns)

                raw_dom = await page.evaluate(EXTRACT_DOM_STRUCTURE_JS)
                normalized_dom = normalize_extracted_dom(raw_dom, final_url)

                screenshot_bytes = b""
                if capture_screenshot:
                    screenshot_bytes = await page.screenshot(full_page=False, type="png")
                    if screenshot_path is not None:
                        screenshot_path.parent.mkdir(parents=True, exist_ok=True)
                        screenshot_path.write_bytes(screenshot_bytes)

                return {
                    "url": final_url,
                    "http_status": response.status if response else None,
                    "dom": normalized_dom,
                    "requests_observed": request_counter,
                    "screenshot_bytes_len": len(screenshot_bytes),
                }
            finally:
                await browser.close()


def run_sync_browser_availability_check() -> dict[str, Any]:
    """Convenience helper for synchronous scripts."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return ControlledBrowserService.check_availability()
    return ControlledBrowserService.check_availability()
