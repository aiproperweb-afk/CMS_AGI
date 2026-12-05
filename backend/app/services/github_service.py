"""GitHub repository verification and bounded read-only tree/content service."""

import base64
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote

import httpx
import jwt

from app.core.config import Settings, get_settings
from app.core.exceptions import AppException, ExternalServiceError
from app.core.logging import get_logger
from app.core.security import decrypt_secret
from app.tools.github.repo_reader import is_safe_inspectable_path
from app.utils.validators import (
    GitHubRepoRef,
    parse_github_repo,
    safe_fetch_with_redirect_validation,
)

logger = get_logger(__name__)


def build_github_app_jwt(settings: Settings) -> str | None:
    """Create a short-lived RS256 JWT for GitHub App authentication when configured."""
    app_id = settings.github_app_id.strip()
    private_key = settings.github_private_key.strip()
    if not app_id or not private_key:
        return None

    normalized_key = private_key.replace("\\n", "\n")
    now = datetime.now(timezone.utc)
    payload = {
        "iat": int((now - timedelta(seconds=60)).timestamp()),
        "exp": int((now + timedelta(minutes=9)).timestamp()),
        "iss": app_id,
    }
    return jwt.encode(payload, normalized_key, algorithm="RS256")


class GitHubService:
    """Verifies GitHub repository URLs and permissions without leaking credentials."""

    def __init__(
        self,
        settings: Settings | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._http_client = http_client

    async def verify_repositories(
        self,
        *,
        frontend_repository_url: str | None,
        backend_repository_url: str | None,
        encrypted_access_reference: str | None = None,
        perform_remote_check: bool = False,
    ) -> dict[str, Any]:
        """Validate GitHub coordinates and optionally probe GitHub API accessibility."""
        results: dict[str, Any] = {
            "checked": True,
            "all_accessible": True,
            "rate_limited": False,
            "repositories": {},
        }

        token = ""
        if encrypted_access_reference:
            token = decrypt_secret(encrypted_access_reference, self._settings)

        targets: list[tuple[str, str]] = []
        if frontend_repository_url:
            targets.append(("frontend", frontend_repository_url))
        if backend_repository_url:
            targets.append(("backend", backend_repository_url))

        if not targets:
            return {
                "checked": False,
                "all_accessible": True,
                "rate_limited": False,
                "repositories": {},
                "note": "No GitHub repositories provided for this workflow mode.",
            }

        try:
            for role, url in targets:
                ref = parse_github_repo(url)
                entry = await self._check_single_repo(
                    ref,
                    token=token,
                    perform_remote_check=perform_remote_check,
                )
                results["repositories"][role] = entry
                if not entry["accessible"]:
                    results["all_accessible"] = False
                if entry.get("rate_limited"):
                    results["rate_limited"] = True
        finally:
            # Never keep decrypted token in memory
            token = ""

        return results

    async def _check_single_repo(
        self,
        ref: GitHubRepoRef,
        *,
        token: str,
        perform_remote_check: bool,
    ) -> dict[str, Any]:
        base_meta: dict[str, Any] = {
            "owner": ref.owner,
            "repo": ref.repo,
            "full_name": ref.full_name,
            "canonical_url": ref.canonical_url,
            "token_supplied": bool(token),
            "github_app_configured": bool(
                self._settings.github_app_id.strip() and self._settings.github_private_key.strip()
            ),
            "accessible": True,
            "verified": False,
            "rate_limited": False,
            "visibility": "unverified_offline",
            "permissions": {"pull": True},
        }

        if not perform_remote_check:
            return base_meta

        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": "LGPSM-Agentic-CMS/0.1",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"

        api_url = f"https://api.github.com/repos/{ref.owner}/{ref.repo}"
        try:
            resp = await safe_fetch_with_redirect_validation(
                api_url,
                headers=headers,
                timeout_seconds=8.0,
                max_redirects=3,
                client=self._http_client,
                resolve_dns=self._http_client is None,
            )

            remaining = resp.headers.get("x-ratelimit-remaining")
            reset_at = resp.headers.get("x-ratelimit-reset")
            retry_after = resp.headers.get("retry-after")

            if resp.status_code == 429 or (resp.status_code == 403 and remaining == "0"):
                return {
                    **base_meta,
                    "accessible": False,
                    "verified": False,
                    "rate_limited": True,
                    "status_code": resp.status_code,
                    "rate_limit": {
                        "remaining": remaining,
                        "reset_at": reset_at,
                        "retry_after": retry_after,
                    },
                    "reason": "GitHub API rate limit exceeded. Retry after reset window.",
                }

            if resp.status_code == 200:
                data = resp.json()
                return {
                    **base_meta,
                    "accessible": True,
                    "verified": True,
                    "visibility": "private" if data.get("private") else "public",
                    "default_branch": data.get("default_branch"),
                    "permissions": data.get("permissions") or {"pull": True},
                }

            if resp.status_code in (401, 403, 404):
                return {
                    **base_meta,
                    "accessible": False,
                    "verified": False,
                    "status_code": resp.status_code,
                    "reason": "Repository is private, inaccessible, or does not exist.",
                }

            return {
                **base_meta,
                "accessible": False,
                "verified": False,
                "status_code": resp.status_code,
                "reason": "Unexpected response from GitHub API.",
            }
        except ExternalServiceError:
            raise
        except httpx.HTTPError as exc:
            logger.warning(
                "GitHub API reachability check failed",
                extra={"extra_fields": {"repo": ref.full_name, "error": str(exc)}},
            )
            return {
                **base_meta,
                "accessible": False,
                "verified": False,
                "visibility": "remote_check_failed",
                "reason": f"Network error while contacting GitHub API: {type(exc).__name__}",
            }

    async def get_repository_tree(
        self,
        *,
        repository_url: str,
        branch: str = "main",
        encrypted_access_reference: str | None = None,
    ) -> dict[str, Any]:
        """Fetch bounded repository file tree via GitHub Git Trees API (read-only)."""
        ref = parse_github_repo(repository_url)
        token = (
            decrypt_secret(encrypted_access_reference, self._settings)
            if encrypted_access_reference
            else ""
        )
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": "LGPSM-Agentic-CMS/0.2",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"

        api_url = f"https://api.github.com/repos/{ref.owner}/{ref.repo}/git/trees/{quote(branch)}?recursive=1"
        try:
            resp = await safe_fetch_with_redirect_validation(
                api_url,
                headers=headers,
                timeout_seconds=10.0,
                max_redirects=3,
                client=self._http_client,
                resolve_dns=self._http_client is None,
            )
            if resp.status_code != 200:
                return {"ok": False, "status_code": resp.status_code, "tree": []}
            data = resp.json()
            blobs = [
                {
                    "path": item.get("path", ""),
                    "size": int(item.get("size") or 0),
                    "type": item.get("type", ""),
                }
                for item in (data.get("tree") or [])
                if item.get("type") == "blob"
            ]
            return {
                "ok": True,
                "truncated": bool(data.get("truncated", False)),
                "tree": blobs,
            }
        except (AppException, httpx.HTTPError) as exc:
            return {"ok": False, "error": str(exc), "tree": []}
        finally:
            token = ""

    async def get_file_content(
        self,
        *,
        repository_url: str,
        file_path: str,
        branch: str = "main",
        encrypted_access_reference: str | None = None,
    ) -> str | None:
        """Fetch a single text file via GitHub Contents API within byte limits."""
        ref = parse_github_repo(repository_url)
        normalized_path = file_path.lstrip("/")
        if not is_safe_inspectable_path(normalized_path, 0, self._settings.repo_max_file_bytes):
            return None

        token = (
            decrypt_secret(encrypted_access_reference, self._settings)
            if encrypted_access_reference
            else ""
        )
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": "LGPSM-Agentic-CMS/0.2",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"

        encoded_path = "/".join(quote(seg) for seg in normalized_path.split("/"))
        api_url = f"https://api.github.com/repos/{ref.owner}/{ref.repo}/contents/{encoded_path}?ref={quote(branch)}"
        try:
            resp = await safe_fetch_with_redirect_validation(
                api_url,
                headers=headers,
                timeout_seconds=10.0,
                max_redirects=3,
                client=self._http_client,
                resolve_dns=self._http_client is None,
            )
            if resp.status_code != 200:
                return None
            data = resp.json()
            if int(data.get("size") or 0) > self._settings.repo_max_file_bytes:
                return None
            if data.get("encoding") == "base64" and data.get("content"):
                decoded = base64.b64decode(data["content"])
                if len(decoded) > self._settings.repo_max_file_bytes:
                    return None
                return decoded.decode("utf-8", errors="replace")
            return None
        except (AppException, httpx.HTTPError, ValueError):
            return None
        finally:
            token = ""
