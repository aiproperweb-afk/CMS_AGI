"""Unit tests for LLM retry handling (429/500/502/503/timeout), jittered backoff, and fallback."""

import asyncio
from typing import Any

import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from app.core.config import Settings
from app.core.constants import InputMode, PageType
from app.services.llm_service import LLMService
from app.services.page_classifier_service import PageClassifierService


class _FakeStatusError(Exception):
    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code


class _SequenceFakeChatModel(BaseChatModel):
    outcomes: list[Any]
    calls: int = 0

    @property
    def _llm_type(self) -> str:
        return "sequence-fake"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        raise NotImplementedError

    async def _agenerate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        idx = min(self.calls, len(self.outcomes) - 1)
        self.calls += 1
        outcome = self.outcomes[idx]
        if isinstance(outcome, BaseException):
            raise outcome
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=str(outcome)))])


@pytest.mark.asyncio
async def test_llm_retries_503_with_jittered_backoff_and_succeeds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    delays: list[float] = []

    async def fake_sleep(sec: float) -> None:
        delays.append(sec)

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)

    fake_model = _SequenceFakeChatModel(
        outcomes=[
            _FakeStatusError(503, "HTTP 503: capacity temporarily exhausted"),
            _FakeStatusError(503, "HTTP 503: capacity temporarily exhausted"),
            '{"input_mode": "MODE_B_WEBSITE_URL", "rationale": "LLM verified website input."}',
        ]
    )
    settings = Settings(
        llm_provider="google",
        llm_api_key="dummy-key-for-test",
        llm_model="gemini-2.5-flash",
        llm_max_retries=3,
        llm_retry_base_delay_seconds=0.1,
    )
    svc = LLMService(settings=settings, chat_model_override=fake_model)

    res = await svc.classify_input({"website_url": "https://example.com"})
    assert fake_model.calls == 3
    assert len(delays) == 2
    assert 0.05 <= delays[0] <= 0.15
    assert 0.10 <= delays[1] <= 0.30
    assert res.input_mode == InputMode.MODE_B_WEBSITE_URL
    assert res.metadata["llm_verified"] is True
    assert res.metadata["llm_attempts"] == 3


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "exc",
    [
        _FakeStatusError(429, "HTTP 429 rate limit exceeded"),
        _FakeStatusError(500, "HTTP 500 internal server error"),
        _FakeStatusError(502, "HTTP 502 bad gateway"),
        _FakeStatusError(503, "HTTP 503 model capacity unavailable"),
        TimeoutError("Request timed out"),
    ],
)
async def test_llm_exhausts_max_retries_and_falls_back_deterministically(
    monkeypatch: pytest.MonkeyPatch,
    exc: BaseException,
) -> None:
    delays: list[float] = []

    async def fake_sleep(sec: float) -> None:
        delays.append(sec)

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)

    fake_model = _SequenceFakeChatModel(outcomes=[exc, exc, exc, exc])
    settings = Settings(
        llm_provider="google",
        llm_api_key="dummy-key-for-test",
        llm_model="gemini-4-hydrogen-high",
        llm_max_retries=2,
        llm_retry_base_delay_seconds=0.05,
    )
    svc = LLMService(settings=settings, chat_model_override=fake_model)

    res = await svc.classify_input({"website_url": "https://example.com"})
    assert fake_model.calls == 3  # 1 initial + 2 retries
    assert len(delays) == 2
    assert res.input_mode == InputMode.MODE_B_WEBSITE_URL
    assert res.metadata["llm_verified"] is False
    assert res.metadata["llm_degraded"] is True
    assert "unavailable" in str(res.metadata["llm_warning"]).lower()

    classifier = PageClassifierService(llm_service=svc)
    page_type, conf, evidence = await classifier.classify_page(
        {"route_path": "/custom-unclassified", "title": "Misc"}
    )
    assert page_type == PageType.CUSTOM
    assert conf == 0.5
    assert any("unavailable" in e.lower() for e in evidence)
