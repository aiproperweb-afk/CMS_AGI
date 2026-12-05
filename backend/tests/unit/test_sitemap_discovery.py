"""Unit tests for SSRF-safe robots.txt, sitemap.xml, and sitemap index discovery."""

import httpx
import pytest

from app.services.sitemap_service import SitemapService


@pytest.mark.asyncio
async def test_sitemap_index_robots_deduplication_and_limits() -> None:
    robots_txt = (
        "User-agent: *\n"
        "Disallow: /admin\n"
        "Sitemap: https://acme.example.com/sitemap-index.xml\n"
    )
    sitemap_index_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        "  <sitemap><loc>https://acme.example.com/sitemap-pages.xml</loc></sitemap>"
        "</sitemapindex>"
    )
    sitemap_pages_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        "  <url><loc>https://acme.example.com/</loc></url>"
        "  <url><loc>https://acme.example.com/about/</loc></url>"
        "  <url><loc>https://acme.example.com/about</loc></url>"
        "  <url><loc>https://acme.example.com/admin/secret</loc></url>"
        "  <url><loc>https://other-domain.com/external</loc></url>"
        "  <url><loc>http://127.0.0.1/internal</loc></url>"
        "</urlset>"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/robots.txt":
            return httpx.Response(200, text=robots_txt)
        if path == "/sitemap-index.xml":
            return httpx.Response(200, text=sitemap_index_xml)
        if path == "/sitemap-pages.xml":
            return httpx.Response(200, text=sitemap_pages_xml)
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        svc = SitemapService(http_client=client, resolve_dns=False)
        info, urls = await svc.discover(website_url="https://acme.example.com", max_urls=10)

    assert info.robots_txt_found is True
    assert "/admin" in info.disallowed_paths
    assert info.sitemap_index_detected is True
    assert len(info.parsed_sitemaps) == 2
    assert urls == [
        "https://acme.example.com/",
        "https://acme.example.com/about",
    ]


@pytest.mark.asyncio
async def test_malformed_and_xxe_sitemap_handled_safely() -> None:
    malformed_xml = '<!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><urlset>&xxe;</urlset>'

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(200, text=malformed_xml)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        svc = SitemapService(http_client=client, resolve_dns=False)
        info, urls = await svc.discover(sitemap_url="https://acme.example.com/sitemap.xml")

    assert urls == []
    assert info.parsed_sitemaps == []
    assert info.errors
