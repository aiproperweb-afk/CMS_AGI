"""Input validation, DNS-rebinding defense, redirect validation, and SSRF protection utilities."""

import ipaddress
import re
import socket
from dataclasses import dataclass
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx

from app.core.constants import ALLOWED_URL_SCHEMES, GITHUB_ALLOWED_HOSTS
from app.core.exceptions import SSRFSecurityError, ValidationError

BLOCKED_HOSTNAMES: frozenset[str] = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "ip6-localhost",
        "ip6-loopback",
        "metadata.google.internal",
        "metadata.goog",
        "metadata",
        "169.254.169.254",
        "100.100.100.200",
        "0.0.0.0",
    }
)

BLOCKED_HOSTNAME_SUFFIXES: tuple[str, ...] = (
    ".local",
    ".internal",
    ".localhost",
    ".localdomain",
    ".home.arpa",
)

GITHUB_SEGMENT_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9._-]{0,98}[A-Za-z0-9])?$")
NON_CANONICAL_IP_LABEL_RE = re.compile(r"^(?:0[xX][0-9a-fA-F]+|0[0-7]+|\d+)$")


@dataclass(frozen=True)
class GitHubRepoRef:
    """Validated GitHub repository coordinates."""

    owner: str
    repo: str
    canonical_url: str

    @property
    def full_name(self) -> str:
        return f"{self.owner}/{self.repo}"


def _is_forbidden_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Return True if an IP address belongs to a private, loopback, link-local, or reserved range."""
    if isinstance(ip_obj, ipaddress.IPv6Address):
        if ip_obj.ipv4_mapped is not None and _is_forbidden_ip(ip_obj.ipv4_mapped):
            return True
        if ip_obj.sixtofour is not None and _is_forbidden_ip(ip_obj.sixtofour):
            return True
        if ip_obj.teredo is not None:
            client_ip, server_ip = ip_obj.teredo
            if _is_forbidden_ip(client_ip) or _is_forbidden_ip(server_ip):
                return True
        # NAT64 well-known prefix 64:ff9b::/96
        if int(ip_obj) >> 32 == 0x0064FF9B0000000000000000:
            embedded_v4 = ipaddress.IPv4Address(int(ip_obj) & 0xFFFFFFFF)
            if _is_forbidden_ip(embedded_v4):
                return True
        # AWS EC2 IPv6 metadata fd00:ec2::254
        if str(ip_obj) == "fd00:ec2::254":
            return True

    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
        or not ip_obj.is_global
    )


def _is_obfuscated_ip_hostname(hostname: str) -> bool:
    """Detect octal, hex, decimal-integer, or shorthand IPv4 representations (e.g. 0177.0.0.1, 127.1)."""
    labels = hostname.split(".")
    if len(labels) <= 4 and all(NON_CANONICAL_IP_LABEL_RE.match(lbl) for lbl in labels if lbl):
        # A standard decimal IPv4 would have been parsed by ipaddress.ip_address already.
        # Anything reaching here with only numeric/hex/octal labels is an obfuscated or shorthand IP.
        return True
    return False


def resolve_and_validate_host(hostname: str, port: int) -> list[str]:
    """Resolve DNS for hostname and ensure every returned IP is strictly public."""
    try:
        addr_infos = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise ValidationError(f"Could not resolve hostname '{hostname}'") from exc

    validated_ips: list[str] = []
    for info in addr_infos:
        resolved_ip_raw = info[4][0].split("%")[0]
        try:
            resolved_ip = ipaddress.ip_address(resolved_ip_raw)
        except ValueError:
            continue
        if _is_forbidden_ip(resolved_ip):
            raise SSRFSecurityError(
                f"Hostname '{hostname}' resolved to a restricted IP address"
            )
        if resolved_ip_raw not in validated_ips:
            validated_ips.append(resolved_ip_raw)

    if not validated_ips:
        raise ValidationError(f"Hostname '{hostname}' did not resolve to any valid IP address")

    return validated_ips


def assert_safe_public_url(url: str, *, resolve_dns: bool = False) -> str:
    """Validate URL format, protocol, and enforce SSRF protection against private/internal targets."""
    if not url or not isinstance(url, str):
        raise ValidationError("URL must be a non-empty string")

    candidate = url.strip()
    if any(ch in candidate for ch in ("\r", "\n", "\x00", " ")):
        raise ValidationError("URL contains invalid whitespace or control characters")

    parsed = urlparse(candidate)
    scheme = parsed.scheme.lower()
    if scheme not in ALLOWED_URL_SCHEMES:
        raise SSRFSecurityError(
            f"Unsupported URL scheme '{parsed.scheme}'. Only HTTP and HTTPS are allowed."
        )

    if parsed.username or parsed.password:
        raise SSRFSecurityError("Embedded URL credentials are prohibited")

    raw_host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not raw_host:
        raise ValidationError("URL must include a valid hostname")

    # Reject IPv6 zone identifiers (e.g. fe80::1%eth0)
    if "%" in raw_host:
        raise SSRFSecurityError("IPv6 zone identifiers are blocked by SSRF policy")

    hostname = raw_host
    if hostname in BLOCKED_HOSTNAMES or hostname.endswith(BLOCKED_HOSTNAME_SUFFIXES):
        raise SSRFSecurityError(f"Target hostname '{hostname}' is blocked by SSRF policy")

    try:
        ip_obj = ipaddress.ip_address(hostname)
    except ValueError:
        ip_obj = None

    if ip_obj is not None:
        if _is_forbidden_ip(ip_obj):
            raise SSRFSecurityError(f"Target IP '{hostname}' is blocked by SSRF policy")
    else:
        if "." not in hostname:
            raise SSRFSecurityError(
                f"Single-label internal hostname '{hostname}' is blocked by SSRF policy"
            )
        if _is_obfuscated_ip_hostname(hostname):
            raise SSRFSecurityError(
                f"Obfuscated or non-canonical IP hostname '{hostname}' is blocked by SSRF policy"
            )

    if parsed.port is not None and not (1 <= parsed.port <= 65535):
        raise ValidationError("URL port must be between 1 and 65535")

    if resolve_dns and ip_obj is None:
        resolve_and_validate_host(hostname, parsed.port or (443 if scheme == "https" else 80))

    return candidate


async def safe_fetch_with_redirect_validation(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    timeout_seconds: float = 8.0,
    max_redirects: int = 5,
    client: httpx.AsyncClient | None = None,
    resolve_dns: bool = True,
) -> httpx.Response:
    """Perform an HTTP GET while validating the initial destination and every redirect hop against SSRF."""
    current_url = assert_safe_public_url(url, resolve_dns=resolve_dns)
    owns_client = client is None
    active_client = client or httpx.AsyncClient(timeout=timeout_seconds, follow_redirects=False)

    try:
        for _hop in range(max_redirects + 1):
            response = await active_client.get(
                current_url,
                headers=headers,
                follow_redirects=False,
            )
            if response.status_code in (301, 302, 303, 307, 308):
                location = response.headers.get("location")
                if not location:
                    return response
                next_url = urljoin(current_url, location)
                current_url = assert_safe_public_url(next_url, resolve_dns=resolve_dns)
                continue
            return response

        raise SSRFSecurityError(f"Exceeded maximum safe redirect limit ({max_redirects})")
    finally:
        if owns_client:
            await active_client.aclose()


def validate_http_url(url: str, *, resolve_dns: bool = False) -> str:
    """Validate a public HTTP/HTTPS website URL."""
    return assert_safe_public_url(url, resolve_dns=resolve_dns)


def validate_sitemap_url(url: str, *, resolve_dns: bool = False) -> str:
    """Validate a public HTTP/HTTPS sitemap URL."""
    validated = assert_safe_public_url(url, resolve_dns=resolve_dns)
    parsed = urlparse(validated)
    path_lower = parsed.path.lower()
    if not path_lower or path_lower == "/":
        raise ValidationError(
            "Sitemap URL must point to a sitemap path (e.g. /sitemap.xml)"
        )
    return validated


def parse_github_repo(url: str) -> GitHubRepoRef:
    """Validate and extract owner/repo from a GitHub repository URL."""
    validated = assert_safe_public_url(url, resolve_dns=False)
    parsed = urlparse(validated)

    if parsed.scheme.lower() != "https":
        raise ValidationError("GitHub repository URL must use HTTPS")

    hostname = (parsed.hostname or "").lower()
    if hostname not in GITHUB_ALLOWED_HOSTS:
        raise ValidationError("Repository URL must point to github.com")

    if parsed.query or parsed.fragment:
        raise ValidationError("GitHub repository URL must not contain query parameters or fragments")

    segments = [seg for seg in parsed.path.strip("/").split("/") if seg]
    if len(segments) != 2:
        raise ValidationError(
            "GitHub repository URL must match https://github.com/<owner>/<repository>"
        )

    owner, repo = segments[0], segments[1]
    if repo.endswith(".git"):
        repo = repo[:-4]

    if ".." in owner or ".." in repo:
        raise ValidationError("Invalid path traversal sequence in repository URL")

    if not GITHUB_SEGMENT_RE.match(owner) or not GITHUB_SEGMENT_RE.match(repo):
        raise ValidationError("Invalid GitHub owner or repository name format")

    canonical = f"https://github.com/{owner}/{repo}"
    return GitHubRepoRef(owner=owner, repo=repo, canonical_url=canonical)


def validate_github_repo_url(url: str) -> str:
    """Validate a GitHub repository URL and return its canonical HTTPS URL."""
    return parse_github_repo(url).canonical_url
