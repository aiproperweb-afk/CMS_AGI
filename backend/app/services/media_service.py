"""Hostinger CDN media validation and provider abstraction (no S3/Cloudinary)."""

import re
import uuid
from typing import Any

from app.core.config import Settings, get_settings
from app.core.constants import AuditAction, CMSPermission
from app.core.exceptions import ResourceNotFoundError, ValidationError
from app.database.repositories.cms_runtime_repository import CMSRuntimeRepository
from app.database.repositories.project_repository import ProjectRepository
from app.database.repositories.thread_repository import ThreadRepository
from app.schemas.cms_plan import MediaArchitectureSpec
from app.schemas.cms_runtime import CMSMediaCreateRequest, CMSMediaResponse
from app.services.cms_plan_validator import assert_cms_permission
from app.utils.validators import assert_safe_public_url

ALLOWED_MIME_TYPES: frozenset[str] = frozenset(
    {
        "image/jpeg",
        "image/png",
        "image/webp",
        "image/svg+xml",
        "image/gif",
    }
)
SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


class MediaService:
    """Manages Hostinger CDN media configuration, validation, and metadata persistence."""

    def __init__(
        self,
        *,
        runtime_repo: CMSRuntimeRepository,
        thread_repo: ThreadRepository | None = None,
        settings: Settings | None = None,
        project_repo: ProjectRepository | None = None,
    ) -> None:
        self._projects = project_repo
        self._repo = runtime_repo
        self._threads = thread_repo
        self._settings = settings or get_settings()

    def get_architecture_spec(self) -> MediaArchitectureSpec:
        """Report honest Hostinger CDN configuration status without inventing upload APIs."""
        base_url = self._settings.hostinger_cdn_base_url.strip()
        endpoint = self._settings.hostinger_cdn_api_endpoint.strip()
        api_key = self._settings.hostinger_cdn_api_key.strip()
        credentials_present = bool(base_url and endpoint and api_key)

        # No uploader is implemented, so uploads are never reported as available.
        return MediaArchitectureSpec(
            provider="hostinger_cdn",
            configured=False,
            cdn_base_url=base_url.rstrip("/") if base_url else None,
            upload_mode="metadata_only_unconfigured",
            max_file_size_bytes=self._settings.cms_media_max_bytes,
            allowed_mime_types=sorted(ALLOWED_MIME_TYPES),
            status_note=(
                "Hostinger CDN upload is not implemented; media items are validated and stored "
                "as metadata references only."
                + (" Hostinger credentials are set but unused." if credentials_present else "")
            ),
        )

    async def register_media(
        self,
        *,
        project_id: str,
        payload: CMSMediaCreateRequest,
        user: dict[str, Any],
    ) -> CMSMediaResponse:
        """Validate MIME type, size, and source URL, then persist media metadata cleanly."""
        assert_cms_permission(user, CMSPermission.MANAGE_MEDIA)
        # The API always supplies the project repository (see api/deps.py).
        if self._projects is not None and (
            await self._projects.get_by_id(project_id, user["organization_id"]) is None
        ):
            raise ResourceNotFoundError(f"Project '{project_id}' was not found")

        mime = payload.mime_type.lower().strip()
        if mime not in ALLOWED_MIME_TYPES:
            raise ValidationError(
                f"Unsupported media MIME type '{payload.mime_type}'. Allowed: {sorted(ALLOWED_MIME_TYPES)}"
            )

        if payload.byte_size > self._settings.cms_media_max_bytes:
            raise ValidationError(
                f"Media file exceeds maximum allowed size ({self._settings.cms_media_max_bytes} bytes)"
            )

        safe_filename = SAFE_FILENAME_RE.sub("_", payload.filename.strip()).lstrip(".")
        if not safe_filename:
            raise ValidationError("Invalid media filename")

        validated_source_url: str | None = None
        if payload.source_url:
            validated_source_url = assert_safe_public_url(payload.source_url, resolve_dns=False)

        media_id = f"med_{uuid.uuid4().hex[:12]}"
        if validated_source_url:
            cdn_url = validated_source_url
            upload_status = "external_reference_hostinger_unconfigured"
        else:
            cdn_url = None
            upload_status = "unconfigured_provider"

        doc = await self._repo.create_media(
            {
                "media_id": media_id,
                "project_id": project_id,
                "organization_id": user["organization_id"],
                "filename": safe_filename,
                "mime_type": mime,
                "byte_size": payload.byte_size,
                "cdn_url": cdn_url,
                "provider": "hostinger_cdn",
                "upload_status": upload_status,
                "alt_text": payload.alt_text,
                "created_by": user["user_id"],
            }
        )

        if self._threads is not None:
            await self._threads.append_audit_log(
                {
                    "audit_id": f"aud_{uuid.uuid4().hex[:12]}",
                    "organization_id": user["organization_id"],
                    "user_id": user["user_id"],
                    "project_id": project_id,
                    "action": AuditAction.CMS_COLLECTION_ITEM_MUTATED.value,
                    "details": {"media_id": media_id, "upload_status": upload_status},
                }
            )

        return CMSMediaResponse(**doc)

    async def list_media(
        self,
        *,
        project_id: str,
        user: dict[str, Any],
    ) -> list[CMSMediaResponse]:
        assert_cms_permission(user, CMSPermission.VIEW_CONTENT)
        docs = await self._repo.list_media(project_id, user["organization_id"])
        return [CMSMediaResponse(**d) for d in docs]
