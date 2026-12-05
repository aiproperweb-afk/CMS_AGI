"""Live MongoDB Atlas integration tests (executed only when MONGODB_URI is configured)."""

import os
import uuid

import pytest

from app.core.config import Settings
from app.core.constants import PHASE_1_COLLECTIONS, CollectionName
from app.database.mongodb import MongoDBManager
from app.graph.builder import build_cms_workflow_graph
from app.graph.checkpointer import CheckpointerManager

LIVE_ATLAS_URI = os.getenv("MONGODB_URI", "").strip()


@pytest.mark.asyncio
@pytest.mark.skipif(
    not LIVE_ATLAS_URI,
    reason="MONGODB_URI is not configured; live MongoDB Atlas test skipped.",
)
async def test_live_mongodb_atlas_connection_collections_indexes_and_checkpoint() -> None:
    db_name = f"lgpsm_phase1_verify_{uuid.uuid4().hex[:8]}"
    settings = Settings(
        app_env="test",
        mongodb_uri=LIVE_ATLAS_URI,
        mongodb_database=db_name,
        llm_provider="mock",
    )
    db_manager = MongoDBManager()
    cp_manager = CheckpointerManager()

    try:
        db = await db_manager.connect(settings, initialize_schema=True)
        health = await db_manager.health_check()
        assert health["connected"] is True

        existing_cols = set(await db.list_collection_names())
        for col in PHASE_1_COLLECTIONS:
            assert col.value in existing_cols

        saver = cp_manager.initialize(settings)
        graph = build_cms_workflow_graph(checkpointer=saver, settings=settings)

        thread_id = f"thr_live_{uuid.uuid4().hex[:8]}"
        result = await graph.ainvoke(
            {
                "thread_id": thread_id,
                "user_id": "usr_live",
                "organization_id": "org_live",
                "project_id": "proj_live",
                "project_name": "Live Atlas Verification",
                "input_urls": {
                    "website_url": "https://example.com",
                    "sitemap_url": None,
                    "frontend_repository_url": None,
                    "backend_repository_url": None,
                },
                "require_approval": False,
            },
            config={"configurable": {"thread_id": thread_id}},
        )
        assert result["workflow_status"] == "completed"
        assert await db[CollectionName.AGENT_CHECKPOINTS.value].count_documents({"thread_id": thread_id}) >= 1
    finally:
        if db_manager.is_connected:
            await db_manager.client.drop_database(db_name)
        await db_manager.close()
        cp_manager.close()
