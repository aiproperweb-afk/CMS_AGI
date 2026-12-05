"""Phase 1 Playwright installation check without launching external site crawls."""

from typing import Any

from app.tools.browser.browser_service import ControlledBrowserService


def check_playwright_readiness() -> dict[str, Any]:
    """Report Playwright package and Chromium binary availability for Phase 2+."""
    return ControlledBrowserService.check_availability()
