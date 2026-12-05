"""Regression tests for the Phase 3 integration audit (see PHASE_3_AUDIT.md for the IDs).

GitHub is an in-process fake behind httpx.MockTransport; MongoDB is the in-memory double.
"""

import asyncio
import base64
import json
import uuid
from typing import Any

import httpx
import pytest

from app.core.security import hash_password
from app.database.repositories.cms_plan_repository import CMSPlanRepository
from app.database.repositories.user_repository import UserRepository
from app.schemas.cms_plan import (
    CMSPlan,
    ComponentPropField,
    ComponentSpec,
    compute_cms_plan_hash,
)
from app.services.cms_generator_service import _render_puck_config_tsx
from app.services.cms_plan_orchestrator import CMSPlanOrchestratorService
from app.services.github_writer_service import GitHubWriterService
from tests.integration.test_cms_phase3_end_to_end import (
    _register_and_login,
    _seed_persisted_site_model,
)

REPO_URL = "https://github.com/acme/site"


class FakeGitHub:
    def __init__(self, default_branch: str = "develop") -> None:
        self.default_branch = default_branch
        self.branches = {default_branch: "basesha"}
        self.files: dict[tuple[str, str], str] = {}
        self.commits = 0
        self.fail_puts = 0

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/repos/acme/site":
            return httpx.Response(200, json={"default_branch": self.default_branch})
        if "/git/ref/heads/" in path:
            branch = path.split("/git/ref/heads/")[1]
            if branch not in self.branches:
                return httpx.Response(404)
            return httpx.Response(200, json={"object": {"sha": self.branches[branch]}})
        if path.endswith("/git/refs"):
            body = json.loads(request.content)
            branch = body["ref"].removeprefix("refs/heads/")
            if branch in self.branches:
                return httpx.Response(422)
            self.branches[branch] = body["sha"]
            return httpx.Response(201, json={})
        file_path = path.split("/contents/")[1]
        if request.method == "GET":
            content = self.files.get((request.url.params["ref"], file_path))
            if content is None:
                return httpx.Response(404)
            return httpx.Response(200, json={"sha": "blob", "content": content})
        if self.fail_puts:
            self.fail_puts -= 1
            return httpx.Response(500)
        body = json.loads(request.content)
        self.files[(body["branch"], file_path)] = body["content"]
        self.commits += 1
        self.branches[body["branch"]] = f"commit{self.commits}"
        return httpx.Response(201, json={"commit": {"sha": f"commit{self.commits}"}})


async def _setup(client: httpx.AsyncClient, db: Any, **project: Any) -> tuple[dict, str, str]:
    token, user = await _register_and_login(
        client, email=f"{uuid.uuid4().hex[:8]}@example.com", org_name="Audit Org"
    )
    headers = {"Authorization": f"Bearer {token}"}
    resp = await client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": "Audit", "website_url": "https://acme.example", **project},
    )
    project_id = resp.json()["data"]["project_id"]
    await _seed_persisted_site_model(
        db, project_id=project_id, organization_id=user["organization_id"]
    )
    return headers, user["organization_id"], project_id


async def _plan(client: httpx.AsyncClient, headers: dict, project_id: str) -> dict:
    resp = await client.post(f"/api/v1/cms/projects/{project_id}/plan", headers=headers)
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]


async def _decide(client: httpx.AsyncClient, headers: dict, plan: dict, decision: str) -> httpx.Response:
    return await client.post(
        f"/api/v1/cms/plans/{plan['cms_plan_id']}/approval",
        headers=headers,
        json={
            "decision": decision,
            "plan_version": plan["plan_version"],
            "plan_hash": plan["plan_hash"],
        },
    )


def _use_fake_github(api_client, mongo_env, test_settings, fake: FakeGitHub) -> None:
    db, cp = mongo_env
    writer = GitHubWriterService(
        settings=test_settings,
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(fake.handler)),
    )
    api_client._transport.app.state.cms_plan_orchestrator = CMSPlanOrchestratorService(
        db_manager=db, checkpointer=cp.saver, settings=test_settings, github_writer=writer
    )


async def _start_workflow_with_token(client: httpx.AsyncClient, db: Any) -> tuple[dict, str]:
    token, user = await _register_and_login(
        client, email=f"{uuid.uuid4().hex[:8]}@example.com", org_name="Repo Org"
    )
    headers = {"Authorization": f"Bearer {token}"}
    resp = await client.post(
        "/api/v1/agent/cms/generate",
        headers=headers,
        json={
            "project_name": "Repo",
            "website_url": "https://acme.example",
            "frontend_repository_url": REPO_URL,
            "github_access_reference": "ghp_fake_token_for_tests_only",
            "require_approval": False,
            "execute_analysis": False,
        },
    )
    assert resp.status_code == 202, resp.text
    project_id = resp.json()["data"]["project_id"]
    await _seed_persisted_site_model(
        db, project_id=project_id, organization_id=user["organization_id"]
    )
    return headers, project_id


@pytest.mark.asyncio
async def test_c1_m2_regeneration_returns_a_new_version_and_old_plans_are_stale(
    api_client, mongo_env
) -> None:
    headers, _, project_id = await _setup(api_client, mongo_env[0])
    first = await _plan(api_client, headers, project_id)
    assert (await _decide(api_client, headers, first, "reject")).status_code == 200

    second = await _plan(api_client, headers, project_id)
    assert second["cms_plan_id"] != first["cms_plan_id"]
    assert (second["plan_version"], second["status"]) == (2, "awaiting_approval")
    # M1: stored hash matches stored content
    assert compute_cms_plan_hash(CMSPlan(**second)) == second["plan_hash"]

    third = await _plan(api_client, headers, project_id)
    assert third["plan_version"] == 3
    assert (await _decide(api_client, headers, second, "approve")).status_code == 409
    assert (await _decide(api_client, headers, third, "approve")).status_code == 200


@pytest.mark.asyncio
async def test_c2_h6_approved_files_reach_the_isolated_branch(
    api_client, mongo_env, test_settings
) -> None:
    fake = FakeGitHub(default_branch="develop")
    headers, project_id = await _start_workflow_with_token(api_client, mongo_env[0])
    _use_fake_github(api_client, mongo_env, test_settings, fake)

    plan = await _plan(api_client, headers, project_id)
    assert fake.commits == 0, "nothing may be written before approval"
    resp = await _decide(api_client, headers, plan, "approve")
    assert resp.status_code == 200, resp.text

    run = resp.json()["data"]["generated"]
    branch = f"lgpsm/cms-{plan['cms_plan_id']}-v{plan['plan_version']}"
    assert run["status"] == "completed"
    assert run["github_integration"]["base_branch"] == "develop"
    assert run["github_integration"]["branch"] == branch
    assert run["github_integration"]["commit_sha"] == f"commit{fake.commits}"
    for generated in run["generated_files"]:
        committed = base64.b64decode(fake.files[(branch, generated["path"])]).decode()
        assert committed == generated["content"]
    assert not any(ref == "develop" for ref, _ in fake.files)


@pytest.mark.asyncio
async def test_c4_failed_push_is_recorded_and_retry_completes_without_duplicates(
    api_client, mongo_env, test_settings
) -> None:
    fake = FakeGitHub()
    db = mongo_env[0]
    headers, project_id = await _start_workflow_with_token(api_client, db)
    _use_fake_github(api_client, mongo_env, test_settings, fake)
    plan = await _plan(api_client, headers, project_id)

    fake.fail_puts = 1
    assert (await _decide(api_client, headers, plan, "approve")).status_code == 502
    url = f"/api/v1/cms/projects/{project_id}/generated-artifacts"
    assert (await api_client.get(url, headers=headers)).json()["data"]["status"] == "failed"
    pages_before = (await api_client.get(f"/api/v1/cms/{project_id}/pages", headers=headers)).json()["data"]

    retried = await _decide(api_client, headers, plan, "approve")
    assert retried.status_code == 200, retried.text
    assert retried.json()["data"]["generated"]["status"] == "completed"
    pages_after = (await api_client.get(f"/api/v1/cms/{project_id}/pages", headers=headers)).json()["data"]
    assert [p["page_id"] for p in pages_after] == [p["page_id"] for p in pages_before]
    repo = CMSPlanRepository(db)
    assert len(await repo.generation_runs.find({}).to_list(length=10)) == 1
    assert len(await repo.plans.find({}).to_list(length=10)) == 1
    # A completed generation cannot be replayed.
    assert (await _decide(api_client, headers, plan, "approve")).status_code == 409


@pytest.mark.asyncio
async def test_h1_missing_checkpoint_does_not_report_success(
    api_client, mongo_env, test_settings
) -> None:
    db = mongo_env[0]
    headers, _, project_id = await _setup(api_client, db)
    plan = await _plan(api_client, headers, project_id)
    api_client._transport.app.state.cms_plan_orchestrator = CMSPlanOrchestratorService(
        db_manager=db, checkpointer=None, settings=test_settings
    )
    assert (await _decide(api_client, headers, plan, "approve")).status_code == 503
    approvals = (await api_client.get("/api/v1/approvals", headers=headers)).json()["data"]
    assert [a["status"] for a in approvals] == ["pending"]


@pytest.mark.asyncio
async def test_h2_h8_draft_metadata_stays_private_and_unapproved_plans_do_not_govern(
    api_client, mongo_env
) -> None:
    db = mongo_env[0]
    headers, org_id, project_id = await _setup(api_client, db)
    assert (await _decide(api_client, headers, await _plan(api_client, headers, project_id), "approve")).status_code == 200
    page = (await api_client.get(f"/api/v1/cms/{project_id}/pages", headers=headers)).json()["data"][0]
    page_url = f"/api/v1/cms/{project_id}/pages/{page['page_id']}"
    await api_client.post(f"{page_url}/publish", headers=headers)
    await api_client.put(
        page_url, headers=headers, json={"title": "Draft title", "seo_meta": {"title": "Draft SEO"}}
    )

    async def public() -> dict:
        resp = await api_client.get(
            f"/api/v1/cms/{project_id}/public/pages",
            params={"organization_id": org_id, "route": page["route"]},
        )
        return resp.json()["data"]

    assert (await public())["title"] == page["title"]
    assert (await public())["seo_meta"] == page["seo_meta"]
    await api_client.post(f"{page_url}/publish", headers=headers)
    assert (await public())["title"] == "Draft title"

    # A newer, unapproved plan without the "services" collection must not take it away.
    repo = CMSPlanRepository(db)
    approved = (await repo.plans.find({"project_id": project_id}).to_list(length=1))[0]
    approved.pop("_id", None)
    await repo.create_plan(
        {**approved, "cms_plan_id": "plan_unapproved", "plan_version": 9,
         "status": "awaiting_approval", "content_models": [], "components": []}
    )
    resp = await api_client.post(
        f"/api/v1/cms/{project_id}/collections/not_in_plan/items", headers=headers, json={"data": {}}
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_h3_configured_hostinger_never_invents_a_cdn_url(
    api_client, mongo_env, test_settings
) -> None:
    configured = test_settings.model_copy(
        update={
            "hostinger_cdn_base_url": "https://cdn.example.com",
            "hostinger_cdn_api_endpoint": "https://api.example.com/upload",
            "hostinger_cdn_api_key": "fake-key",
        }
    )
    headers, _, project_id = await _setup(api_client, mongo_env[0])
    api_client._transport.app.state.settings = configured
    resp = await api_client.post(
        f"/api/v1/cms/{project_id}/media",
        headers=headers,
        json={"filename": "a.png", "mime_type": "image/png", "byte_size": 10},
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["data"]["cdn_url"] is None
    assert resp.json()["data"]["upload_status"] == "unconfigured_provider"


@pytest.mark.asyncio
async def test_h7_concurrent_writes_do_not_both_win(api_client, mongo_env, monkeypatch) -> None:
    db = mongo_env[0]
    headers, _, project_id = await _setup(api_client, db)
    plan = await _plan(api_client, headers, project_id)

    # The in-memory double never yields, so force both requests to read before either writes.
    from app.database.repositories.cms_runtime_repository import CMSRuntimeRepository

    def yielding(original):
        async def wrapper(*args, **kwargs):
            result = await original(*args, **kwargs)
            await asyncio.sleep(0.02)
            return result

        return wrapper

    monkeypatch.setattr(CMSPlanRepository, "get_plan", yielding(CMSPlanRepository.get_plan))
    results = await asyncio.gather(
        _decide(api_client, headers, plan, "approve"),
        _decide(api_client, headers, plan, "approve"),
    )
    assert sorted(r.status_code for r in results) == [200, 409]
    monkeypatch.undo()

    page = (await api_client.get(f"/api/v1/cms/{project_id}/pages", headers=headers)).json()["data"][0]
    page_url = f"/api/v1/cms/{project_id}/pages/{page['page_id']}"
    monkeypatch.setattr(CMSRuntimeRepository, "get_page", yielding(CMSRuntimeRepository.get_page))
    saves = await asyncio.gather(
        api_client.put(page_url, headers=headers, json={"title": "one"}),
        api_client.put(page_url, headers=headers, json={"title": "two"}),
    )
    assert sorted(r.status_code for r in saves) == [200, 409]


@pytest.mark.asyncio
async def test_h9_media_cannot_be_registered_on_another_organizations_project(
    api_client, mongo_env
) -> None:
    db = mongo_env[0]
    _, _, victim_project = await _setup(api_client, db)
    intruder_headers, _, _ = await _setup(api_client, db)
    resp = await api_client.post(
        f"/api/v1/cms/{victim_project}/media",
        headers=intruder_headers,
        json={"filename": "a.png", "mime_type": "image/png", "byte_size": 10},
    )
    assert resp.status_code == 404


def test_h5_generated_puck_config_quotes_names_and_gives_radios_options() -> None:
    component = ComponentSpec(
        component_id="c",
        name="Card",
        description="d",
        puck_component_type="Card",
        rendering_implementation_ref="x",
        props_schema=[
            ComponentPropField(name="aria-label", prop_type="string", puck_field_type="text"),
            ComponentPropField(name="featured", prop_type="boolean", puck_field_type="radio"),
        ],
    )

    class Plan:
        cms_plan_id, plan_version, plan_hash, components = "p", 1, "a" * 64, [component]

    code = _render_puck_config_tsx(Plan())  # type: ignore[arg-type]
    assert "\"aria-label\": { type: 'text'" in code
    assert '"Card": {' in code
    assert 'options: [{"label": "Yes"' in code
