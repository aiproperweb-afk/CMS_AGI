"""Configurable LLM provider service with retry/backoff, secret scrubbing, and deterministic fallback."""

import asyncio
import json
import random
from dataclasses import dataclass
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage

from app.core.config import Settings, get_settings
from app.core.constants import InputMode
from app.core.logging import get_logger
from app.core.security import sanitize_for_llm
from app.prompts.classification import build_classification_prompt
from app.prompts.system_prompts import ORCHESTRATOR_SYSTEM_PROMPT
from app.schemas.input import InputClassificationResult

logger = get_logger(__name__)

TRANSIENT_STATUS_CODES: frozenset[int] = frozenset({429, 500, 502, 503})
TRANSIENT_ERROR_MARKERS: tuple[str, ...] = (
    "429",
    "500",
    "502",
    "503",
    "rate limit",
    "ratelimit",
    "too many requests",
    "service unavailable",
    "bad gateway",
    "internal server error",
    "overloaded",
    "capacity",
    "timeout",
    "timed out",
)


@dataclass(frozen=True)
class LLMCallOutcome:
    """Structured outcome from an LLM call with retry and fallback metadata."""

    success: bool
    content: str = ""
    attempts: int = 0
    degraded: bool = False
    status_code: int | None = None
    error_code: str | None = None
    warning: str | None = None


def _extract_status_code(exc: BaseException) -> int | None:
    for attr in ("status_code", "status", "code"):
        val = getattr(exc, attr, None)
        if isinstance(val, int):
            return val
    resp = getattr(exc, "response", None)
    if resp is not None:
        code = getattr(resp, "status_code", None)
        if isinstance(code, int):
            return code
    msg = str(exc).lower()
    for code in TRANSIENT_STATUS_CODES:
        if str(code) in msg:
            return code
    return None


def _is_transient_llm_error(exc: BaseException) -> bool:
    if isinstance(exc, (TimeoutError, asyncio.TimeoutError)):
        return True
    status_code = _extract_status_code(exc)
    if status_code in TRANSIENT_STATUS_CODES:
        return True
    msg = str(exc).lower()
    return any(marker in msg for marker in TRANSIENT_ERROR_MARKERS)


def classify_inputs_deterministically(input_urls: dict[str, str | None]) -> InputClassificationResult:
    """Deterministically classify Modes A-E from validated URLs and repo coordinates."""
    has_sitemap = bool(input_urls.get("sitemap_url"))
    has_website = bool(input_urls.get("website_url"))
    has_frontend_repo = bool(input_urls.get("frontend_repository_url"))
    has_backend_repo = bool(input_urls.get("backend_repository_url"))

    has_any_repo = has_frontend_repo or has_backend_repo
    has_any_web = has_website or has_sitemap

    if has_any_web and has_any_repo:
        mode = InputMode.MODE_E_WEBSITE_AND_REPOS
        rationale = "Live website/sitemap URL combined with source repository reference(s)."
        subgraphs = ["website_analysis", "repository_analysis", "cms_planning"]
    elif has_frontend_repo and has_backend_repo:
        mode = InputMode.MODE_D_FRONTEND_AND_BACKEND_REPOS
        rationale = "Separate GitHub frontend and backend repositories provided."
        subgraphs = ["repository_analysis", "cms_planning"]
    elif has_frontend_repo:
        mode = InputMode.MODE_C_FRONTEND_REPO
        rationale = "Single GitHub frontend repository provided."
        subgraphs = ["repository_analysis", "cms_planning"]
    elif has_sitemap and not has_website:
        mode = InputMode.MODE_A_SITEMAP_URL
        rationale = "Sitemap URL provided for structured route discovery."
        subgraphs = ["website_analysis", "cms_planning"]
    else:
        mode = InputMode.MODE_B_WEBSITE_URL
        rationale = "Live website URL provided for discovery."
        subgraphs = ["website_analysis", "cms_planning"]

    return InputClassificationResult(
        input_mode=mode,
        confidence=1.0,
        rationale=rationale,
        planned_subgraphs=subgraphs,
        metadata={
            "has_sitemap": has_sitemap,
            "has_website": has_website,
            "has_frontend_repo": has_frontend_repo,
            "has_backend_repo": has_backend_repo,
        },
    )


class LLMService:
    """Provider-agnostic LLM facade with bounded exponential backoff, jitter, and deterministic fallback."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        chat_model_override: BaseChatModel | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._chat_model_override = chat_model_override

    def get_chat_model(self) -> BaseChatModel | None:
        """Instantiate the configured LangChain chat model when an API key is present."""
        if self._chat_model_override is not None:
            return self._chat_model_override

        provider = self._settings.llm_provider
        api_key = self._settings.llm_api_key.strip()
        model_name = self._settings.llm_model

        if provider == "mock" or not api_key:
            return None

        # Never silently substitute a different model than configured.
        if provider == "openai":
            from langchain_openai import ChatOpenAI

            return ChatOpenAI(
                model=model_name,
                api_key=api_key,
                temperature=0,
                timeout=self._settings.llm_timeout_seconds,
                max_retries=0,
            )
        if provider == "anthropic":
            from langchain_anthropic import ChatAnthropic

            return ChatAnthropic(
                model=model_name,
                api_key=api_key,
                temperature=0,
                timeout=self._settings.llm_timeout_seconds,
                max_retries=0,
            )
        if provider == "google":
            from langchain_google_genai import ChatGoogleGenerativeAI

            return ChatGoogleGenerativeAI(
                model=model_name,
                google_api_key=api_key,
                temperature=0,
                timeout=self._settings.llm_timeout_seconds,
                max_retries=0,
            )

        return None

    async def invoke_with_retry(
        self,
        messages: list[BaseMessage],
        *,
        operation_name: str = "llm_call",
    ) -> LLMCallOutcome:
        """Invoke configured chat model with bounded exponential backoff + jitter on transient errors."""
        model = self.get_chat_model()
        if model is None:
            return LLMCallOutcome(
                success=False,
                attempts=0,
                degraded=False,
                error_code="LLM_NOT_CONFIGURED",
                warning="LLM provider not configured or in mock mode; using deterministic logic.",
            )

        max_retries = self._settings.llm_max_retries
        base_delay = self._settings.llm_retry_base_delay_seconds
        timeout_sec = self._settings.llm_timeout_seconds

        last_exc: BaseException | None = None
        last_status: int | None = None

        for attempt in range(max_retries + 1):
            try:
                response = await asyncio.wait_for(
                    model.ainvoke(messages),
                    timeout=timeout_sec,
                )
                content = str(getattr(response, "content", "")).strip()
                return LLMCallOutcome(
                    success=True,
                    content=content,
                    attempts=attempt + 1,
                    degraded=False,
                )
            except Exception as exc:
                last_exc = exc
                last_status = _extract_status_code(exc)
                transient = _is_transient_llm_error(exc)

                if not transient or attempt >= max_retries:
                    break

                # Exponential backoff with jitter in [0.5x, 1.5x]
                jitter_factor = random.uniform(0.5, 1.5)
                delay = min(30.0, base_delay * (2**attempt) * jitter_factor)
                logger.warning(
                    "Transient LLM error; retrying with backoff",
                    extra={
                        "extra_fields": {
                            "operation": operation_name,
                            "attempt": attempt + 1,
                            "max_retries": max_retries,
                            "status_code": last_status,
                            "delay_seconds": round(delay, 3),
                        }
                    },
                )
                await asyncio.sleep(delay)

        attempts_made = min(max_retries + 1, (max_retries + 1) if last_exc else 1)
        status_desc = f"HTTP {last_status}" if last_status else type(last_exc).__name__
        warning_msg = (
            f"LLM provider unavailable during {operation_name} ({status_desc} after "
            f"{attempts_made} attempt(s)); deterministic fallback applied."
        )
        logger.warning(
            "LLM provider degraded; falling back deterministically",
            extra={
                "extra_fields": {
                    "operation": operation_name,
                    "attempts": attempts_made,
                    "status_code": last_status,
                    "error": str(last_exc),
                }
            },
        )
        return LLMCallOutcome(
            success=False,
            attempts=attempts_made,
            degraded=True,
            status_code=last_status,
            error_code="LLM_PROVIDER_UNAVAILABLE",
            warning=warning_msg,
        )

    async def classify_input(self, raw_inputs: dict[str, Any]) -> InputClassificationResult:
        """Classify workflow input safely; never forwards secrets or credentials to LLMs."""
        safe_inputs = sanitize_for_llm(raw_inputs)
        deterministic = classify_inputs_deterministically(
            {
                "website_url": safe_inputs.get("website_url"),
                "sitemap_url": safe_inputs.get("sitemap_url"),
                "frontend_repository_url": safe_inputs.get("frontend_repository_url"),
                "backend_repository_url": safe_inputs.get("backend_repository_url"),
            }
        )

        if self.get_chat_model() is None:
            return deterministic

        prompt = build_classification_prompt(safe_inputs)
        outcome = await self.invoke_with_retry(
            [
                SystemMessage(content=ORCHESTRATOR_SYSTEM_PROMPT),
                HumanMessage(content=prompt),
            ],
            operation_name="classify_input",
        )
        if outcome.success and outcome.content:
            try:
                parsed = json.loads(outcome.content)
                llm_rationale = str(parsed.get("rationale", "")).strip()
                if llm_rationale:
                    return deterministic.model_copy(
                        update={
                            "rationale": llm_rationale,
                            "metadata": {
                                **deterministic.metadata,
                                "llm_verified": True,
                                "llm_attempts": outcome.attempts,
                            },
                        }
                    )
            except Exception:
                pass

        return deterministic.model_copy(
            update={
                "metadata": {
                    **deterministic.metadata,
                    "llm_verified": False,
                    "llm_degraded": outcome.degraded,
                    "llm_warning": outcome.warning,
                }
            }
        )
