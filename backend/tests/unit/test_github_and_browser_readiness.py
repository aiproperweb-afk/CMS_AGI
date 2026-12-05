"""Unit tests for GitHub verification, rate-limit handling, and Playwright readiness."""

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app.core.config import Settings
from app.core.exceptions import SSRFSecurityError
from app.core.security import encrypt_secret
from app.services.github_service import GitHubService, build_github_app_jwt
from app.tools.browser.browser_service import ControlledBrowserConfig, ControlledBrowserService


@pytest.mark.asyncio
async def test_github_service_public_private_rate_limit_and_network_errors() -> None:
    settings = Settings(jwt_secret="github-test-secret-minimum-32-characters")
    encrypted_ref = encrypt_secret("ghp_test_token_value", settings)

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/repos/acme/public-web":
            return httpx.Response(
                200,
                json={"private": False, "default_branch": "main", "permissions": {"pull": True}},
            )
        if path == "/repos/acme/rate-limited":
            return httpx.Response(
                403,
                headers={"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1800000000"},
            )
        if path == "/repos/acme/missing":
            return httpx.Response(404)
        raise httpx.ConnectError("simulated network outage", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        svc = GitHubService(settings=settings, http_client=client)

        ok_res = await svc.verify_repositories(
            frontend_repository_url="https://github.com/acme/public-web",
            backend_repository_url=None,
            encrypted_access_reference=encrypted_ref,
            perform_remote_check=True,
        )
        assert ok_res["all_accessible"] is True
        assert ok_res["repositories"]["frontend"]["default_branch"] == "main"
        assert "ghp_test_token_value" not in str(ok_res)

        rl_res = await svc.verify_repositories(
            frontend_repository_url="https://github.com/acme/rate-limited",
            backend_repository_url=None,
            perform_remote_check=True,
        )
        assert rl_res["all_accessible"] is False
        assert rl_res["rate_limited"] is True
        assert rl_res["repositories"]["frontend"]["rate_limited"] is True

        missing_res = await svc.verify_repositories(
            frontend_repository_url="https://github.com/acme/missing",
            backend_repository_url=None,
            perform_remote_check=True,
        )
        assert missing_res["all_accessible"] is False
        assert missing_res["repositories"]["frontend"]["status_code"] == 404

        net_err = await svc.verify_repositories(
            frontend_repository_url="https://github.com/acme/network-down",
            backend_repository_url=None,
            perform_remote_check=True,
        )
        assert net_err["all_accessible"] is False
        assert net_err["repositories"]["frontend"]["verified"] is False

        # Direct secret file reads must be blocked before making any HTTP call
        for secret_path in (".env", ".env.production", "config/credentials.json", "keys/id_rsa", "cert.pem"):
            assert (
                await svc.get_file_content(
                    repository_url="https://github.com/acme/public-web",
                    file_path=secret_path,
                    branch="main",
                )
                is None
            )


def test_github_app_jwt_generation() -> None:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")
    pub_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )

    settings = Settings(github_app_id="123456", github_private_key=pem)
    token = build_github_app_jwt(settings)
    assert token is not None
    claims = jwt.decode(token, pub_pem, algorithms=["RS256"])
    assert claims["iss"] == "123456"


@pytest.mark.asyncio
async def test_controlled_browser_readiness_and_snapshot() -> None:
    availability = ControlledBrowserService.check_availability()
    assert availability["installed"] is True
    assert availability["chromium_installed"] is True
    assert availability["phase_1_crawling_enabled"] is False

    service = ControlledBrowserService(
        ControlledBrowserConfig(navigation_timeout_ms=10000, accept_downloads=False)
    )
    with pytest.raises(SSRFSecurityError):
        service.validate_navigation_target("http://127.0.0.1:8000", resolve_dns=False)

    snapshot = await service.capture_controlled_html_snapshot(
        "<!doctype html><html><head><title>Phase 1 Controlled Probe</title></head>"
        "<body><h1>LGPSM Ready</h1></body></html>"
    )
    assert snapshot["title"] == "Phase 1 Controlled Probe"
    assert snapshot["accept_downloads"] is False
    assert snapshot["screenshot_bytes_len"] > 0


@pytest.mark.asyncio
async def test_dom_extractor_executes_in_real_chromium() -> None:
    from playwright.async_api import async_playwright

    from app.tools.browser.dom_extractor import (
        EXTRACT_DOM_STRUCTURE_JS,
        normalize_extracted_dom,
    )

    sample_html = """
    <!doctype html>
    <html>
      <head>
        <title>Acme Demo</title>
        <meta name="description" content="Demo site" />
        <meta name="viewport" content="width=device-width, initial-scale=1" />
      </head>
      <body>
        <header><nav><a href="/pricing">Pricing</a></nav></header>
        <main>
          <section><h1>Build Faster</h1><a class="btn" href="/contact">Get Started</a></section>
          <section>
            <form action="/lead" method="post">
              <label for="email">Email</label>
              <input id="email" name="email" type="email" required />
            </form>
          </section>
        </main>
        <footer><a href="/about">About</a></footer>
      </body>
    </html>
    """
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        try:
            page = await browser.new_page()
            await page.set_content(sample_html, wait_until="domcontentloaded")
            raw_dom = await page.evaluate(EXTRACT_DOM_STRUCTURE_JS)
        finally:
            await browser.close()

    normalized = normalize_extracted_dom(raw_dom, "https://acme.example.com/")
    assert normalized["title"] == "Acme Demo"
    assert normalized["meta_description"] == "Demo site"
    assert normalized["headings"][0]["text"] == "Build Faster"
    assert len(normalized["forms"]) == 1
    assert normalized["forms"][0]["fields"][0]["name"] == "email"
    assert "https://acme.example.com/pricing" in normalized["internal_links"]
