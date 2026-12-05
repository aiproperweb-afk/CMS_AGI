"""Standardized API envelope, error, and health response schemas."""

from datetime import datetime
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class APIResponse(BaseModel, Generic[T]):
    """Consistent response wrapper for Phase 1 endpoints."""

    success: bool = True
    message: str = "OK"
    data: T


class ErrorDetail(BaseModel):
    """Structured error payload."""

    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class ErrorResponse(BaseModel):
    """Standardized error response."""

    success: bool = False
    error: ErrorDetail


class HealthResponse(BaseModel):
    """Health check response for application and MongoDB Atlas connectivity."""

    status: str
    app_name: str
    environment: str
    database_connected: bool
    database_name: str
    database_latency_ms: float | None = None
    timestamp: datetime = Field(...)
