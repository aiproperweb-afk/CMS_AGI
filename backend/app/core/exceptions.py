"""Custom application exception hierarchy for consistent HTTP and agent error handling."""

from typing import Any


class AppException(Exception):
    """Base application exception."""

    status_code: int = 500
    error_code: str = "INTERNAL_ERROR"

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        error_code: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code
        if error_code is not None:
            self.error_code = error_code
        self.details = details or {}


class ValidationError(AppException):
    status_code = 422
    error_code = "VALIDATION_ERROR"


class SSRFSecurityError(AppException):
    status_code = 400
    error_code = "SSRF_BLOCKED"


class AuthenticationError(AppException):
    status_code = 401
    error_code = "AUTHENTICATION_FAILED"


class AuthorizationError(AppException):
    status_code = 403
    error_code = "FORBIDDEN"


class ResourceNotFoundError(AppException):
    status_code = 404
    error_code = "NOT_FOUND"


class ConflictError(AppException):
    status_code = 409
    error_code = "CONFLICT"


class RateLimitExceededError(AppException):
    status_code = 429
    error_code = "RATE_LIMIT_EXCEEDED"


class DatabaseError(AppException):
    status_code = 503
    error_code = "DATABASE_UNAVAILABLE"


class ExternalServiceError(AppException):
    status_code = 502
    error_code = "EXTERNAL_SERVICE_ERROR"


class WorkflowExecutionError(AppException):
    status_code = 500
    error_code = "WORKFLOW_EXECUTION_ERROR"
