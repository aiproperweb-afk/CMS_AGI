"""Unit tests for URL validation, GitHub repo parsing, and SSRF protection."""

import socket

import httpx
import pytest

from app.core.exceptions import SSRFSecurityError, ValidationError
from app.schemas.input import CMSGenerateInput
from app.utils.validators import (
    assert_safe_public_url,
    parse_github_repo,
    safe_fetch_with_redirect_validation,
    validate_github_repo_url,
    validate_http_url,
    validate_sitemap_url,
)


@pytest.mark.parametrize(
    "blocked_url",
    [
        "http://localhost:8000",
        "http://127.0.0.1:8080/admin",
        "http://0.0.0.0:3000",
        "http://[::1]/",
        "http://[::ffff:127.0.0.1]/",
        "http://[64:ff9b::127.0.0.1]/",
        "http://[fd00:ec2::254]/latest/meta-data/",
        "http://[fe80::1%25eth0]/",
        "http://0177.0.0.1/",
        "http://0x7f.0.0.1/",
        "http://127.1/",
        "http://2130706433/",
        "http://169.254.169.254/latest/meta-data/",
        "http://metadata.google.internal/computeMetadata/v1/",
        "http://metadata.goog/computeMetadata/v1/",
        "http://100.100.100.200/latest/meta-data/",
        "http://10.0.0.1/internal",
        "http://172.16.0.5/api",
        "http://192.168.1.10/",
        "http://service.local/health",
        "http://db.internal/",
        "http://redis/",
        "file:///etc/passwd",
        "ftp://example.com/file",
        "javascript:alert(1)",
        "https://user:secret@example.com/",
    ],
)
def test_ssrf_blocks_unsafe_targets(blocked_url: str) -> None:
    with pytest.raises((SSRFSecurityError, ValidationError)):
        assert_safe_public_url(blocked_url)


def test_dns_rebinding_resolution_to_private_ip_blocked(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_getaddrinfo(host: str, port: int, **kwargs: object) -> list[tuple[object, ...]]:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.42", port))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    with pytest.raises(SSRFSecurityError):
        assert_safe_public_url("https://rebind.example.com/page", resolve_dns=True)


@pytest.mark.asyncio
async def test_redirect_chain_to_blocked_destination_rejected() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == "https://public.example.com/start":
            return httpx.Response(
                302,
                headers={"location": "http://169.254.169.254/latest/meta-data/"},
            )
        return httpx.Response(200, text="unexpected")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(SSRFSecurityError):
            await safe_fetch_with_redirect_validation(
                "https://public.example.com/start",
                client=client,
                resolve_dns=False,
            )


@pytest.mark.asyncio
async def test_redirect_chain_max_hops_enforced() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": "https://public.example.com/loop"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(SSRFSecurityError):
            await safe_fetch_with_redirect_validation(
                "https://public.example.com/loop",
                max_redirects=2,
                client=client,
                resolve_dns=False,
            )


def test_valid_public_urls_and_sitemaps() -> None:
    assert validate_http_url("https://example.com") == "https://example.com"
    assert validate_http_url("http://docs.example.org/blog") == "http://docs.example.org/blog"
    assert validate_sitemap_url("https://example.com/sitemap.xml") == "https://example.com/sitemap.xml"

    with pytest.raises(ValidationError):
        validate_sitemap_url("https://example.com/")


def test_github_repo_validation_and_canonicalization() -> None:
    ref = parse_github_repo("https://github.com/acme-org/web-frontend.git")
    assert ref.owner == "acme-org"
    assert ref.repo == "web-frontend"
    assert ref.canonical_url == "https://github.com/acme-org/web-frontend"
    assert validate_github_repo_url("https://github.com/acme-org/api-backend/") == (
        "https://github.com/acme-org/api-backend"
    )


@pytest.mark.parametrize(
    "invalid_repo",
    [
        "http://github.com/acme/repo",
        "https://gitlab.com/acme/repo",
        "https://github.com/acme",
        "https://github.com/acme/repo/tree/main",
        "https://github.com/acme/repo?tab=readme",
        "https://github.com/../repo",
    ],
)
def test_invalid_github_repo_urls_rejected(invalid_repo: str) -> None:
    with pytest.raises(ValidationError):
        validate_github_repo_url(invalid_repo)


def test_cms_generate_input_rejects_empty_and_backend_only() -> None:
    with pytest.raises(ValueError):
        CMSGenerateInput(project_name="Empty Sources")

    with pytest.raises(ValueError):
        CMSGenerateInput(
            project_name="Backend Only",
            backend_repository_url="https://github.com/acme/backend",
        )
