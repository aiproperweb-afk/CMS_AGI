"""Unit tests for MongoDB Atlas connection manager, Phase 1 collections, and indexes."""

import pytest
from pymongo.errors import DuplicateKeyError

from app.core.constants import ACTIVE_COLLECTIONS, PHASE_1_COLLECTIONS, PHASE_2_COLLECTIONS, CollectionName
from app.database.mongodb import MongoDBManager
from app.database.repositories.user_repository import UserRepository


@pytest.mark.asyncio
async def test_phase1_collections_and_indexes_initialized(
    mongo_env: tuple[MongoDBManager, object],
) -> None:
    db_manager, _ = mongo_env
    assert db_manager.is_connected

    health = await db_manager.health_check()
    assert health["connected"] is True
    assert health["database"] == "lgpsm_agentic_cms_test"
    assert isinstance(health["latency_ms"], float)

    collections = set(await db_manager.database.list_collection_names())
    for col in ACTIVE_COLLECTIONS:
        assert col.value in collections
    for col in PHASE_1_COLLECTIONS:
        assert col.value in collections
    for col in PHASE_2_COLLECTIONS:
        assert col.value in collections

    # Later-phase collections remain reserved for Phase 3+
    assert CollectionName.CMS_PLANS.value not in collections

    # Verify indexes exist on Phase 1 collections
    threads_indexes = await db_manager.get_collection(CollectionName.AGENT_THREADS).list_indexes_list()
    thread_index_names = {idx["name"] for idx in threads_indexes}
    assert "uq_threads_thread_id" in thread_index_names
    assert "idx_threads_org_user" in thread_index_names
    assert "idx_threads_project_id" in thread_index_names
    assert "idx_threads_workflow_status" in thread_index_names
    assert "idx_threads_created_at" in thread_index_names


@pytest.mark.asyncio
async def test_unique_index_enforces_user_email_uniqueness(
    mongo_env: tuple[MongoDBManager, object],
) -> None:
    db_manager, _ = mongo_env
    repo = UserRepository(db_manager)

    await repo.create_user(
        {
            "user_id": "usr_a",
            "organization_id": "org_a",
            "email": "dup@example.com",
            "full_name": "Alice",
            "password_hash": "hash",
            "role": "owner",
        }
    )

    with pytest.raises(DuplicateKeyError):
        await repo.create_user(
            {
                "user_id": "usr_b",
                "organization_id": "org_b",
                "email": "dup@example.com",
                "full_name": "Bob",
                "password_hash": "hash",
                "role": "owner",
            }
        )
