"""Unit tests for Modes A-E input classification, JWT, encryption, and LLM secret scrubbing."""

import pytest

from app.core.config import Settings
from app.core.constants import InputMode
from app.core.exceptions import AuthenticationError
from app.core.logging import redact_sensitive_data
from app.core.security import (
    create_access_token,
    decode_access_token,
    decrypt_secret,
    encrypt_secret,
    hash_password,
    sanitize_for_llm,
    verify_password,
)
from app.services.llm_service import LLMService, classify_inputs_deterministically


@pytest.mark.parametrize(
    ("input_urls", "expected_mode"),
    [
        (
            {
                "sitemap_url": "https://example.com/sitemap.xml",
                "website_url": None,
                "frontend_repository_url": None,
                "backend_repository_url": None,
            },
            InputMode.MODE_A_SITEMAP_URL,
        ),
        (
            {
                "sitemap_url": None,
                "website_url": "https://example.com",
                "frontend_repository_url": None,
                "backend_repository_url": None,
            },
            InputMode.MODE_B_WEBSITE_URL,
        ),
        (
            {
                "sitemap_url": None,
                "website_url": None,
                "frontend_repository_url": "https://github.com/acme/frontend",
                "backend_repository_url": None,
            },
            InputMode.MODE_C_FRONTEND_REPO,
        ),
        (
            {
                "sitemap_url": None,
                "website_url": None,
                "frontend_repository_url": "https://github.com/acme/frontend",
                "backend_repository_url": "https://github.com/acme/backend",
            },
            InputMode.MODE_D_FRONTEND_AND_BACKEND_REPOS,
        ),
        (
            {
                "sitemap_url": None,
                "website_url": "https://example.com",
                "frontend_repository_url": "https://github.com/acme/frontend",
                "backend_repository_url": None,
            },
            InputMode.MODE_E_WEBSITE_AND_REPOS,
        ),
    ],
)
def test_deterministic_classification_all_modes(
    input_urls: dict[str, str | None],
    expected_mode: InputMode,
) -> None:
    result = classify_inputs_deterministically(input_urls)
    assert result.input_mode == expected_mode
    assert result.confidence == 1.0
    assert result.planned_subgraphs


@pytest.mark.asyncio
async def test_llm_service_mock_and_secret_scrubbing() -> None:
    service = LLMService(Settings(llm_provider="mock", llm_api_key=""))
    result = await service.classify_input(
        {
            "project_name": "Acme CMS",
            "website_url": "https://acme.example.com",
            "github_access_reference": "ghp_supersecret12345",
            "llm_api_key": "sk-secret",
        }
    )
    assert result.input_mode == InputMode.MODE_B_WEBSITE_URL

    scrubbed = sanitize_for_llm(
        {
            "project_name": "Acme",
            "github_access_reference": "ghp_12345",
            "nested": {"api_key": "sk-abc", "url": "https://example.com"},
        }
    )
    assert "github_access_reference" not in scrubbed
    assert "api_key" not in scrubbed["nested"]
    assert scrubbed["nested"]["url"] == "https://example.com"


def test_password_jwt_encryption_and_log_redaction() -> None:
    settings = Settings(jwt_secret="unit-test-secret-with-more-than-32-chars")

    hashed = hash_password("StrongPass!123")
    assert hashed != "StrongPass!123"
    assert verify_password("StrongPass!123", hashed)
    assert not verify_password("WrongPass", hashed)

    token, expires_in = create_access_token(
        user_id="usr_1",
        organization_id="org_1",
        email="alice@example.com",
        role="owner",
        settings=settings,
    )
    assert expires_in > 0
    claims = decode_access_token(token, settings=settings)
    assert claims["sub"] == "usr_1"
    assert claims["org_id"] == "org_1"

    with pytest.raises(AuthenticationError):
        decode_access_token("invalid.jwt.token", settings=settings)

    ciphertext = encrypt_secret("ghp_my_private_token", settings=settings)
    assert ciphertext != "ghp_my_private_token"
    assert decrypt_secret(ciphertext, settings=settings) == "ghp_my_private_token"

    redacted = redact_sensitive_data(
        {"github_access_reference": "ghp_xyz", "safe": "ok", "uri": "mongodb+srv://user:pass@host"}
    )
    assert redacted["github_access_reference"] == "***REDACTED***"
    assert redacted["uri"] == "***REDACTED_CREDENTIAL***"
    assert redacted["safe"] == "ok"
