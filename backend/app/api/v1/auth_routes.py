"""Authentication routes for registration, login, and profile retrieval."""

from typing import Any

from fastapi import APIRouter, Depends, status

from app.api.deps import enforce_rate_limit, get_current_user, get_token_service
from app.core.constants import UserRole
from app.schemas.response import APIResponse
from app.schemas.user import (
    TokenResponse,
    UserLoginRequest,
    UserPublic,
    UserRegisterRequest,
)
from app.services.token_service import TokenService

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=APIResponse[TokenResponse],
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_rate_limit)],
)
async def register(
    payload: UserRegisterRequest,
    token_service: TokenService = Depends(get_token_service),
) -> APIResponse[TokenResponse]:
    """Register a new user and organization, returning a signed JWT access token."""
    result = await token_service.register_user(payload)
    return APIResponse(message="Account registered successfully", data=result)


@router.post(
    "/login",
    response_model=APIResponse[TokenResponse],
    dependencies=[Depends(enforce_rate_limit)],
)
async def login(
    payload: UserLoginRequest,
    token_service: TokenService = Depends(get_token_service),
) -> APIResponse[TokenResponse]:
    """Authenticate an existing user and issue a JWT access token."""
    result = await token_service.authenticate_user(payload)
    return APIResponse(message="Login successful", data=result)


@router.get("/me", response_model=APIResponse[UserPublic])
async def get_me(
    current_user: dict[str, Any] = Depends(get_current_user),
) -> APIResponse[UserPublic]:
    """Return the authenticated user's profile."""
    profile = UserPublic(
        user_id=current_user["user_id"],
        organization_id=current_user["organization_id"],
        email=current_user["email"],
        full_name=current_user["full_name"],
        role=UserRole(current_user["role"]),
        is_active=bool(current_user.get("is_active", True)),
        created_at=current_user["created_at"],
    )
    return APIResponse(data=profile)
