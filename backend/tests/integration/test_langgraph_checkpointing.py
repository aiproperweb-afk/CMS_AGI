"""Integration tests for LangGraph execution, MongoDBSaver checkpointing, pause/resume, concurrency, and restart recovery."""

import asyncio

import pytest
from langgraph.types import Command

from app.core.config import Settings
from app.core.constants import ApprovalStatus, InputMode, WorkflowStatus
from app.graph.builder import build_cms_workflow_graph
from app.graph.checkpointer import CheckpointerManager
from tests.fixtures.in_memory_mongo import InMemorySyncMongoClient, _SharedMongoState


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("input_urls", "expected_mode", "expect_repo_check"),
    [
        (
            {
                "sitemap_url": "https://example.com/sitemap.xml",
                "website_url": None,
                "frontend_repository_url": None,
                "backend_repository_url": None,
            },
            InputMode.MODE_A_SITEMAP_URL.value,
            False,
        ),
        (
            {
                "sitemap_url": None,
                "website_url": "https://example.com",
                "frontend_repository_url": None,
                "backend_repository_url": None,
            },
            InputMode.MODE_B_WEBSITE_URL.value,
            False,
        ),
        (
            {
                "sitemap_url": None,
                "website_url": None,
                "frontend_repository_url": "https://github.com/acme/web",
                "backend_repository_url": None,
            },
            InputMode.MODE_C_FRONTEND_REPO.value,
            True,
        ),
        (
            {
                "sitemap_url": None,
                "website_url": None,
                "frontend_repository_url": "https://github.com/acme/web",
                "backend_repository_url": "https://github.com/acme/api",
            },
            InputMode.MODE_D_FRONTEND_AND_BACKEND_REPOS.value,
            True,
        ),
        (
            {
                "sitemap_url": None,
                "website_url": "https://example.com",
                "frontend_repository_url": "https://github.com/acme/web",
                "backend_repository_url": None,
            },
            InputMode.MODE_E_WEBSITE_AND_REPOS.value,
            True,
        ),
    ],
)
async def test_langgraph_executes_all_modes_with_conditional_routing(
    shared_mongo_state: _SharedMongoState,
    test_settings: Settings,
    input_urls: dict[str, str | None],
    expected_mode: str,
    expect_repo_check: bool,
) -> None:
    cp = CheckpointerManager()
    cp.initialize(test_settings, sync_client_override=InMemorySyncMongoClient(shared_mongo_state))
    graph = build_cms_workflow_graph(checkpointer=cp.saver)

    thread_id = f"thr_mode_{expected_mode}"
    config = {"configurable": {"thread_id": thread_id}}
    result = await graph.ainvoke(
        {
            "thread_id": thread_id,
            "user_id": "usr_1",
            "organization_id": "org_1",
            "project_id": "proj_1",
            "project_name": "Test Mode",
            "input_urls": input_urls,
            "require_approval": False,
        },
        config=config,
    )

    assert result["input_type"] == expected_mode
    assert result["workflow_status"] == WorkflowStatus.COMPLETED.value
    assert result["current_step"] == "workflow_complete"

    executed_steps = [entry["step"] for entry in result["step_history"]]
    assert executed_steps[0] == "validate_input"
    assert executed_steps[-1] == "workflow_complete"
    assert ("check_repository_access" in executed_steps) is expect_repo_check
    cp.close()


@pytest.mark.asyncio
async def test_langgraph_pause_resume_and_recovery_after_restart(
    shared_mongo_state: _SharedMongoState,
    test_settings: Settings,
) -> None:
    thread_id = "thr_restart_recovery_01"
    config = {"configurable": {"thread_id": thread_id}}

    # Instance 1: Run until HITL interrupt
    cp1 = CheckpointerManager()
    cp1.initialize(test_settings, sync_client_override=InMemorySyncMongoClient(shared_mongo_state))
    graph1 = build_cms_workflow_graph(checkpointer=cp1.saver)

    await graph1.ainvoke(
        {
            "thread_id": thread_id,
            "user_id": "usr_1",
            "organization_id": "org_1",
            "project_id": "proj_1",
            "project_name": "Recovery Project",
            "input_urls": {
                "website_url": "https://example.com",
                "sitemap_url": None,
                "frontend_repository_url": "https://github.com/acme/frontend",
                "backend_repository_url": None,
            },
            "require_approval": True,
        },
        config=config,
    )

    paused_snapshot = await graph1.aget_state(config)
    assert paused_snapshot.next == ("initialize_analysis",)
    assert paused_snapshot.values["input_type"] == InputMode.MODE_E_WEBSITE_AND_REPOS.value
    cp1.close()

    # Simulate complete application restart: brand new CheckpointerManager & compiled graph
    cp2 = CheckpointerManager()
    cp2.initialize(test_settings, sync_client_override=InMemorySyncMongoClient(shared_mongo_state))
    graph2 = build_cms_workflow_graph(checkpointer=cp2.saver)

    recovered_snapshot = await graph2.aget_state(config)
    assert recovered_snapshot.next == ("initialize_analysis",)

    resumed_state = await graph2.ainvoke(
        Command(resume={"decision": "approve", "comment": "Looks good"}),
        config=config,
    )
    assert resumed_state["approval_status"] == ApprovalStatus.APPROVED.value
    assert resumed_state["workflow_status"] == WorkflowStatus.COMPLETED.value
    assert resumed_state["current_step"] == "workflow_complete"

    history_count = 0
    async for _ in graph2.aget_state_history(config):
        history_count += 1
    assert history_count >= 5
    cp2.close()


@pytest.mark.asyncio
async def test_concurrent_workflows_isolated_across_threads(
    shared_mongo_state: _SharedMongoState,
    test_settings: Settings,
) -> None:
    cp = CheckpointerManager()
    cp.initialize(test_settings, sync_client_override=InMemorySyncMongoClient(shared_mongo_state))
    graph = build_cms_workflow_graph(checkpointer=cp.saver)

    inputs = [
        ("thr_conc_a", InputMode.MODE_A_SITEMAP_URL.value, {"sitemap_url": "https://a.example.com/sitemap.xml"}),
        ("thr_conc_b", InputMode.MODE_B_WEBSITE_URL.value, {"website_url": "https://b.example.com"}),
        ("thr_conc_c", InputMode.MODE_C_FRONTEND_REPO.value, {"frontend_repository_url": "https://github.com/org/c"}),
        (
            "thr_conc_d",
            InputMode.MODE_D_FRONTEND_AND_BACKEND_REPOS.value,
            {
                "frontend_repository_url": "https://github.com/org/d-fe",
                "backend_repository_url": "https://github.com/org/d-be",
            },
        ),
        (
            "thr_conc_e",
            InputMode.MODE_E_WEBSITE_AND_REPOS.value,
            {
                "website_url": "https://e.example.com",
                "frontend_repository_url": "https://github.com/org/e",
            },
        ),
    ]

    async def _run_one(tid: str, urls: dict[str, str]) -> dict:
        full_urls = {
            "sitemap_url": urls.get("sitemap_url"),
            "website_url": urls.get("website_url"),
            "frontend_repository_url": urls.get("frontend_repository_url"),
            "backend_repository_url": urls.get("backend_repository_url"),
        }
        return await graph.ainvoke(
            {
                "thread_id": tid,
                "user_id": f"usr_{tid}",
                "organization_id": f"org_{tid}",
                "project_id": f"proj_{tid}",
                "project_name": f"Project {tid}",
                "input_urls": full_urls,
                "require_approval": False,
            },
            config={"configurable": {"thread_id": tid}},
        )

    results = await asyncio.gather(*(_run_one(tid, urls) for tid, _mode, urls in inputs))
    for (tid, expected_mode, _urls), result in zip(inputs, results, strict=True):
        assert result["thread_id"] == tid
        assert result["input_type"] == expected_mode
        assert result["workflow_status"] == WorkflowStatus.COMPLETED.value

        snap = await graph.aget_state({"configurable": {"thread_id": tid}})
        assert snap.values["thread_id"] == tid
        assert snap.values["input_type"] == expected_mode

    cp.close()
