"""Environment-driven application configuration using Pydantic v2 Settings."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "LGPSM Agentic CMS Generator"
    app_env: Literal["development", "staging", "production", "test"] = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    # MongoDB Atlas
    mongodb_uri: str = Field(
        default="",
        description="MongoDB Atlas connection string (mongodb+srv://... or mongodb://...)",
    )
    mongodb_database: str = Field(default="lgpsm_agentic_cms")
    mongodb_connect_timeout_ms: int = Field(default=10000, ge=1000)
    mongodb_server_selection_timeout_ms: int = Field(default=10000, ge=1000)

    # Configurable LLM provider
    llm_provider: Literal["openai", "anthropic", "google", "mock"] = "mock"
    llm_api_key: str = Field(default="", repr=False)
    llm_model: str = Field(default="gpt-4o-mini")
    llm_max_retries: int = Field(default=3, ge=0, le=10)
    llm_retry_base_delay_seconds: float = Field(default=0.5, ge=0.05, le=10.0)
    llm_timeout_seconds: float = Field(default=20.0, ge=1.0, le=120.0)

    # Security & JWT
    jwt_secret: str = Field(
        default="dev-only-insecure-secret-change-in-production-32chars",
        repr=False,
    )
    jwt_algorithm: str = Field(default="HS256")
    access_token_expire_minutes: int = Field(default=60, ge=5, le=10080)
    credentials_encryption_key: str = Field(default="", repr=False)

    # GitHub App / API
    github_app_id: str = Field(default="")
    github_private_key: str = Field(default="", repr=False)
    github_webhook_secret: str = Field(default="", repr=False)

    # URLs & CORS
    frontend_url: str = Field(default="http://localhost:3000")
    backend_url: str = Field(default="http://localhost:8000")

    # Hostinger CDN (Media Hosting)
    hostinger_cdn_base_url: str = Field(default="")
    hostinger_cdn_api_endpoint: str = Field(default="")
    hostinger_cdn_api_key: str = Field(default="", repr=False)

    # Phase 3: CMS Planning & Media Controls
    cms_max_plan_repairs: int = Field(default=2, ge=0, le=5)
    cms_media_max_bytes: int = Field(default=10 * 1024 * 1024, ge=1024)

    # Rate Limiting
    rate_limit_requests_per_minute: int = Field(default=60, ge=1)

    # Phase 2: Website Crawling & Repository Analysis Budgets
    crawl_max_pages: int = Field(default=25, ge=1, le=500)
    crawl_max_depth: int = Field(default=3, ge=0, le=10)
    crawl_timeout_ms: int = Field(default=15000, ge=1000, le=120000)
    crawl_concurrency: int = Field(default=3, ge=1, le=10)
    repo_max_files: int = Field(default=200, ge=1, le=2000)
    repo_max_file_bytes: int = Field(default=100_000, ge=1024, le=1_000_000)
    screenshots_output_dir: str = Field(default="artifacts/screenshots")

    @field_validator("jwt_algorithm")
    @classmethod
    def validate_jwt_algorithm(cls, value: str) -> str:
        allowed = {"HS256", "HS384", "HS512"}
        upper = value.upper()
        if upper not in allowed:
            raise ValueError(f"JWT algorithm must be one of {sorted(allowed)}")
        return upper

    @property
    def cors_origins(self) -> list[str]:
        origins = [self.frontend_url.rstrip("/")]
        if self.app_env == "development":
            for local in ("http://localhost:3000", "http://127.0.0.1:3000"):
                if local not in origins:
                    origins.append(local)
        return origins


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
