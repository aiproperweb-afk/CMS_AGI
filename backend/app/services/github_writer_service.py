"""Post-approval GitHub repository integration creating isolated working branches safely."""

import base64
from typing import Any
from urllib.parse import quote

import httpx

from app.core.config import Settings, get_settings
from app.core.constants import CMSPlanStatus
from app.core.exceptions import AuthorizationError, ConflictError, ValidationError
from app.core.security import decrypt_secret
from app.schemas.cms_plan import CMSPlan
from app.tools.github.repo_reader import is_safe_inspectable_path
from app.utils.validators import parse_github_repo, safe_fetch_with_redirect_validation

PROTECTED_BRANCHES: frozenset[str] = frozenset({"main", "master", "prod", "production"})


def validate_target_repo_path(path: str) -> str:
    """Reject path traversal, absolute paths, .git/, and secret files."""
    cleaned = path.strip().replace("\\", "/")
    if not cleaned or cleaned.startswith("/") or ".." in cleaned.split("/"):
        raise ValidationError(f"Unsafe target repository path '{path}'")
    if not is_safe_inspectable_path(cleaned, 1024):
        raise ValidationError(f"Target repository path '{path}' is restricted by security policy")
    return cleaned


class GitHubWriterService:
    """Applies approved generated CMS files to an isolated GitHub branch with conflict checks."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._http_client = http_client

    async def apply_to_isolated_branch(
        self,
        *,
        plan: CMSPlan,
        repository_url: str | None,
        generated_files: list[dict[str, Any]],
        encrypted_access_reference: str | None = None,
        base_branch: str = "main",
        overwrite_existing: bool = False,
    ) -> dict[str, Any]:
        """Create an isolated branch and commit approved CMS files without touching main/prod."""
        if plan.status != CMSPlanStatus.APPROVED:
            raise AuthorizationError("GitHub writes require an explicitly APPROVED CMSPlan.")

        if not repository_url:
            return {
                "applied": False,
                "status": "skipped_no_repository",
                "branch": None,
                "changed_files": [],
            }

        ref = parse_github_repo(repository_url)
        token = (
            decrypt_secret(encrypted_access_reference, self._settings)
            if encrypted_access_reference
            else ""
        )
        if not token:
            return {
                "applied": False,
                "status": "skipped_no_write_token",
                "repository": ref.full_name,
                "branch": f"lgpsm/cms-{plan.cms_plan_id}",
                "changed_files": [validate_target_repo_path(f["path"]) for f in generated_files],
                "note": "No GitHub write token supplied; files staged in CMS generation manifest only.",
            }

        working_branch = f"lgpsm/cms-{plan.cms_plan_id}-v{plan.plan_version}"
        if working_branch.lower() in PROTECTED_BRANCHES:
            raise ValidationError("Cannot write directly to a protected branch")

        headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "User-Agent": "LGPSM-Agentic-CMS/0.3",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        owns_client = self._http_client is None
        client = self._http_client or httpx.AsyncClient(timeout=10.0, follow_redirects=False)

        try:
            # 1. Retrieve latest base commit SHA
            ref_url = f"https://api.github.com/repos/{ref.owner}/{ref.repo}/git/ref/heads/{quote(base_branch)}"
            base_resp = await safe_fetch_with_redirect_validation(
                ref_url,
                headers=headers,
                client=client,
                resolve_dns=owns_client,
            )
            if base_resp.status_code != 200:
                return {
                    "applied": False,
                    "status": "base_branch_unreachable",
                    "status_code": base_resp.status_code,
                    "branch": working_branch,
                    "changed_files": [],
                }
            base_sha = base_resp.json()["object"]["sha"]

            # 2. Create isolated working branch
            create_ref_url = f"https://api.github.com/repos/{ref.owner}/{ref.repo}/git/refs"
            branch_resp = await client.post(
                create_ref_url,
                headers=headers,
                json={"ref": f"refs/heads/{working_branch}", "sha": base_sha},
            )
            if branch_resp.status_code not in (200, 201, 422):
                return {
                    "applied": False,
                    "status": "branch_creation_failed",
                    "status_code": branch_resp.status_code,
                    "branch": working_branch,
                    "changed_files": [],
                }

            # 3. Conflict-check and write approved files
            applied_files: list[dict[str, Any]] = []
            for file_entry in generated_files:
                safe_path = validate_target_repo_path(str(file_entry["path"]))
                encoded_path = "/".join(quote(seg) for seg in safe_path.split("/"))
                contents_url = (
                    f"https://api.github.com/repos/{ref.owner}/{ref.repo}/contents/{encoded_path}"
                )

                existing_resp = await safe_fetch_with_redirect_validation(
                    f"{contents_url}?ref={quote(working_branch)}",
                    headers=headers,
                    client=client,
                    resolve_dns=owns_client,
                )
                existing_sha = None
                if existing_resp.status_code == 200:
                    if not overwrite_existing:
                        raise ConflictError(
                            f"Target file '{safe_path}' already exists on branch '{working_branch}'"
                        )
                    existing_sha = existing_resp.json().get("sha")

                body: dict[str, Any] = {
                    "message": f"chore(cms): apply {safe_path} from approved CMSPlan v{plan.plan_version}",
                    "content": base64.b64encode(
                        str(file_entry["content"]).encode("utf-8")
                    ).decode("ascii"),
                    "branch": working_branch,
                }
                if existing_sha:
                    body["sha"] = existing_sha

                put_resp = await client.put(contents_url, headers=headers, json=body)
                if put_resp.status_code not in (200, 201):
                    return {
                        "applied": False,
                        "status": "file_commit_failed",
                        "status_code": put_resp.status_code,
                        "branch": working_branch,
                        "base_sha": base_sha,
                        "changed_files": applied_files,
                    }
                applied_files.append({"path": safe_path, "status": "committed"})

            return {
                "applied": True,
                "status": "committed_to_isolated_branch",
                "repository": ref.full_name,
                "base_branch": base_branch,
                "base_sha": base_sha,
                "branch": working_branch,
                "changed_files": applied_files,
            }
        finally:
            token = ""
            if owns_client:
                await client.aclose()
