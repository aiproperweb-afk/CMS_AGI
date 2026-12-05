"""Security primitives: password hashing, JWT tokens, secret encryption, rate limiting, and LLM sanitization."""

import base64
import hashlib
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from threading import Lock
from typing import Any

import bcrypt
import jwt
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import Settings, get_settings
from app.core.constants import SENSITIVE_FIELD_MARKERS
from app.core.exceptions import AuthenticationError, RateLimitExceededError


def hash_password(plain_password: str) -> str:
    """Hash a plain-text password using bcrypt."""
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(plain_password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plain-text password against a stored bcrypt hash."""
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            password_hash.encode("utf-8"),
        )
    except (ValueError, TypeError):
        return False


def create_access_token(
    *,
    user_id: str,
    organization_id: str,
    email: str,
    role: str,
    settings: Settings | None = None,
    expires_delta: timedelta | None = None,
) -> tuple[str, int]:
    """Create a signed JWT access token and return (token, expires_in_seconds)."""
    cfg = settings or get_settings()
    now = datetime.now(timezone.utc)
    delta = expires_delta or timedelta(minutes=cfg.access_token_expire_minutes)
    exp = now + delta

    payload = {
        "sub": user_id,
        "org_id": organization_id,
        "email": email,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "jti": str(uuid.uuid4()),
    }
    token = jwt.encode(payload, cfg.jwt_secret, algorithm=cfg.jwt_algorithm)
    return token, int(delta.total_seconds())


def decode_access_token(
    token: str,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Decode and validate a JWT access token."""
    cfg = settings or get_settings()
    try:
        payload = jwt.decode(
            token,
            cfg.jwt_secret,
            algorithms=[cfg.jwt_algorithm],
            options={"require": ["sub", "org_id", "exp", "iat"]},
        )
        return dict(payload)
    except jwt.ExpiredSignatureError as exc:
        raise AuthenticationError("Access token has expired") from exc
    except jwt.InvalidTokenError as exc:
        raise AuthenticationError("Invalid authentication token") from exc


def _get_fernet(settings: Settings | None = None) -> Fernet:
    """Derive a valid 32-byte Fernet key from configuration."""
    cfg = settings or get_settings()
    raw_key = cfg.credentials_encryption_key.strip()
    if raw_key:
        try:
            return Fernet(raw_key.encode("utf-8"))
        except Exception:
            digest = hashlib.sha256(raw_key.encode("utf-8")).digest()
            return Fernet(base64.urlsafe_b64encode(digest))

    digest = hashlib.sha256(cfg.jwt_secret.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret(plaintext: str, settings: Settings | None = None) -> str:
    """Encrypt a sensitive credential (e.g. GitHub access token/reference) before persistence."""
    if not plaintext:
        return ""
    fernet = _get_fernet(settings)
    return fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str, settings: Settings | None = None) -> str:
    """Decrypt a stored encrypted credential for authorized backend-only tool usage."""
    if not ciphertext:
        return ""
    fernet = _get_fernet(settings)
    try:
        return fernet.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise AuthenticationError("Failed to decrypt stored access reference") from exc


def mask_secret(value: str | None) -> str | None:
    """Return a non-reversible masked representation for API responses and logs."""
    if not value:
        return None
    if len(value) <= 8:
        return "****"
    return f"{value[:4]}...{value[-4:]}"


def sanitize_for_llm(payload: Any) -> Any:
    """Strip any credentials, tokens, or secrets before sending structured data to an LLM."""
    if isinstance(payload, dict):
        cleaned: dict[str, Any] = {}
        for key, value in payload.items():
            lower_key = str(key).lower()
            if any(marker in lower_key for marker in SENSITIVE_FIELD_MARKERS):
                continue
            cleaned[key] = sanitize_for_llm(value)
        return cleaned
    if isinstance(payload, list):
        return [sanitize_for_llm(item) for item in payload]
    return payload


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter (no Redis required in Phase 1)."""

    def __init__(self, max_requests: int = 60, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check_rate_limit(self, key: str, max_requests: int | None = None) -> None:
        """Record a request for key or raise RateLimitExceededError."""
        limit = max_requests or self.max_requests
        now = time.monotonic()
        cutoff = now - self.window_seconds

        with self._lock:
            bucket = self._buckets[key]
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                raise RateLimitExceededError(
                    "Rate limit exceeded. Please retry later.",
                    details={"limit": limit, "window_seconds": self.window_seconds},
                )
            bucket.append(now)

    def reset(self) -> None:
        """Clear all rate limit buckets (primarily for testing)."""
        with self._lock:
            self._buckets.clear()


rate_limiter = SlidingWindowRateLimiter()
