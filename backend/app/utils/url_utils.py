"""URL normalization and domain extraction utilities."""

from urllib.parse import urlparse, urlunparse


def normalize_url(url: str) -> str:
    """Canonicalize scheme/host casing and strip redundant trailing slashes."""
    parsed = urlparse(url.strip())
    scheme = parsed.scheme.lower()
    netloc = parsed.netloc.lower()
    path = parsed.path or "/"
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")
    return urlunparse((scheme, netloc, path, "", parsed.query, ""))


def extract_domain(url: str) -> str:
    """Extract lowercase hostname from a URL."""
    return (urlparse(url).hostname or "").lower()
