"""Authentication and JWT token issuance service."""

import re
import uuid
from typing import Any

from app.core.config import Settings, get_settings
from app.core.constants import AuditAction, UserRole
from app.core.exceptions import AuthenticationError, ConflictError
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.database.repositories.thread_repository import ThreadRepository
from app.database.repositories.user_repository import UserRepository
from app.schemas.user import (
    OrganizationPublic,
    TokenResponse,
    UserLoginRequest,
    UserPublic,
    UserRegisterRequest,
)


def _slugify(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", value.lower().strip()).strip("-")
    return cleaned or f"org-{uuid.uuid4().hex[:6]}"


class TokenService:
    """Handles user registration, login verification, and JWT session lifecycle."""

    def __init__(
        self,
        user_repo: UserRepository,
        thread_repo: ThreadRepository | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._users = user_repo
        self._threads = thread_repo
        self._settings = settings or get_settings()

    async def register_user(self, payload: UserRegisterRequest) -> TokenResponse:
        email = payload.email.lower().strip()
        existing = await self._users.get_user_by_email(email)
        if existing is not None:
            raise ConflictError("An account with this email already exists")

        org_id = f"org_{uuid.uuid4().hex[:12]}"
        base_slug = _slugify(payload.organization_name)
        slug = base_slug
        if await self._users.get_organization_by_slug(slug) is not None:
            slug = f"{base_slug}-{uuid.uuid4().hex[:6]}"

        org_doc = await self._users.create_organization(
            {
                "organization_id": org_id,
                "name": payload.organization_name.strip(),
                "slug": slug,
            }
        )

        user_id = f"usr_{uuid.uuid4().hex[:12]}"
        user_doc = await self._users.create_user(
            {
                "user_id": user_id,
                "organization_id": org_id,
                "email": email,
                "full_name": payload.full_name.strip(),
                "password_hash": hash_password(payload.password),
                "role": UserRole.OWNER.value,
                "is_active": True,
            }
        )

        if self._threads is not None:
            await self._threads.append_audit_log(
                {
                    "audit_id": f"aud_{uuid.uuid4().hex[:12]}",
                    "organization_id": org_id,
                    "user_id": user_id,
                    "action": AuditAction.USER_REGISTERED.value,
                    "details": {"email": email},
                }
            )

        return self._build_token_response(user_doc, org_doc)

    async def authenticate_user(self, payload: UserLoginRequest) -> TokenResponse:
        email = payload.email.lower().strip()
        user_doc = await self._users.get_user_by_email(email)
        if user_doc is None or not verify_password(payload.password, user_doc.get("password_hash", "")):
            if self._threads is not None and user_doc is not None:
                await self._threads.append_audit_log(
                    {
                        "audit_id": f"aud_{uuid.uuid4().hex[:12]}",
                        "organization_id": user_doc["organization_id"],
                        "user_id": user_doc["user_id"],
                        "action": AuditAction.USER_LOGIN_FAILED.value,
                        "details": {"email": email},
                    }
                )
            raise AuthenticationError("Invalid email or password")

        if not user_doc.get("is_active", True):
            raise AuthenticationError("User account is disabled")

        org_doc = await self._users.get_organization_by_id(user_doc["organization_id"])
        if org_doc is None:
            raise AuthenticationError("User organization record not found")

        if self._threads is not None:
            await self._threads.append_audit_log(
                {
                    "audit_id": f"aud_{uuid.uuid4().hex[:12]}",
                    "organization_id": user_doc["organization_id"],
                    "user_id": user_doc["user_id"],
                    "action": AuditAction.USER_LOGIN.value,
                    "details": {"email": email},
                }
            )

        return self._build_token_response(user_doc, org_doc)

    async def get_current_user_from_token(self, token: str) -> dict[str, Any]:
        claims = decode_access_token(token, self._settings)
        user_doc = await self._users.get_user_by_id(
            claims["sub"],
            organization_id=claims["org_id"],
        )
        if user_doc is None or not user_doc.get("is_active", True):
            raise AuthenticationError("Authenticated user no longer exists or is inactive")
        user_doc.pop("password_hash", None)
        return user_doc

    def _build_token_response(
        self,
        user_doc: dict[str, Any],
        org_doc: dict[str, Any],
    ) -> TokenResponse:
        token, expires_in = create_access_token(
            user_id=user_doc["user_id"],
            organization_id=user_doc["organization_id"],
            email=user_doc["email"],
            role=user_doc["role"],
            settings=self._settings,
        )
        user_public = UserPublic(
            user_id=user_doc["user_id"],
            organization_id=user_doc["organization_id"],
            email=user_doc["email"],
            full_name=user_doc["full_name"],
            role=UserRole(user_doc["role"]),
            is_active=bool(user_doc.get("is_active", True)),
            created_at=user_doc["created_at"],
        )
        org_public = OrganizationPublic(
            organization_id=org_doc["organization_id"],
            name=org_doc["name"],
            slug=org_doc["slug"],
            created_at=org_doc["created_at"],
        )
        return TokenResponse(
            access_token=token,
            expires_in=expires_in,
            user=user_public,
            organization=org_public,
        )
