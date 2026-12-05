"""User, organization, and authentication schemas."""

from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from app.core.constants import UserRole


class UserRegisterRequest(BaseModel):
    """User registration payload creating a user and organization."""

    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str = Field(..., min_length=2, max_length=120)
    organization_name: str = Field(..., min_length=2, max_length=120)


class UserLoginRequest(BaseModel):
    """User login credentials."""

    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class OrganizationPublic(BaseModel):
    """Organization representation returned to clients."""

    organization_id: str
    name: str
    slug: str
    created_at: datetime


class UserPublic(BaseModel):
    """Safe user profile without password hash."""

    user_id: str
    organization_id: str
    email: EmailStr
    full_name: str
    role: UserRole
    is_active: bool = True
    created_at: datetime


class TokenResponse(BaseModel):
    """JWT authentication response."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserPublic
    organization: OrganizationPublic
