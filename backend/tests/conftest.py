"""Shared pytest configuration and test client fixtures."""

import sys
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
import pytest_asyncio

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import Settings  # noqa: E402
from app.core.security import rate_limiter  # noqa: E402
from app.database.mongodb import MongoDBManager  # noqa: E402
from app.graph.builder import build_cms_workflow_graph  # noqa: E402
from app.graph.checkpointer import CheckpointerManager  # noqa: E402
from app.main import create_app  # noqa: E402
from tests.fixtures.in_memory_mongo import (  # noqa: E402
    InMemoryAsyncMongoClient,
    _SharedMongoState,
)


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        app_env="test",
        debug=False,
        mongodb_uri="mongodb+srv://test:test@cluster.example.mongodb.net/",
        mongodb_database="lgpsm_agentic_cms_test",
        llm_provider="mock",
        llm_api_key="",
        jwt_secret="test-jwt-secret-key-at-least-32-characters-long",
        rate_limit_requests_per_minute=200,
    )


@pytest.fixture
def shared_mongo_state() -> _SharedMongoState:
    return _SharedMongoState()


@pytest_asyncio.fixture
async def mongo_env(
    shared_mongo_state: _SharedMongoState,
    test_settings: Settings,
) -> AsyncIterator[tuple[MongoDBManager, CheckpointerManager]]:
    rate_limiter.reset()
    async_client = InMemoryAsyncMongoClient(shared_mongo_state)
    sync_client = async_client.sync_client()

    db_manager = MongoDBManager()
    await db_manager.connect(test_settings, client_override=async_client, initialize_schema=True)

    cp_manager = CheckpointerManager()
    cp_manager.initialize(test_settings, sync_client_override=sync_client)

    yield db_manager, cp_manager

    await db_manager.close()
    cp_manager.close()


@pytest_asyncio.fixture
async def api_client(
    mongo_env: tuple[MongoDBManager, CheckpointerManager],
    test_settings: Settings,
) -> AsyncIterator[httpx.AsyncClient]:
    db_manager, cp_manager = mongo_env
    app = create_app(settings=test_settings, db_manager=db_manager, cp_manager=cp_manager)
    app.state.settings = test_settings
    app.state.db_manager = db_manager
    app.state.cp_manager = cp_manager
    app.state.workflow_graph = build_cms_workflow_graph(
        checkpointer=cp_manager.saver,
        settings=test_settings,
    )

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client
