"""End-to-end Phase 3 integration tests: CMSPlan, approval gate, Puck runtime, RBAC, and isolation."""

import uuid

import httpx
import pytest

from app.core.constants import InputMode, PageType, RouteCrawlStatus, UserRole
from app.core.security import hash_password
from app.database.mongodb import MongoDBManager
from app.database.repositories.analysis_repository import AnalysisRepository
from app.database.repositories.site_model_repository import SiteModelRepository
from app.database.repositories.user_repository import UserRepository
from app.schemas.site_model import ComponentDescriptor, RouteSummary


async def _register_and_login(
    client: httpx.AsyncClient,
    *,
    email: str,
    org_name: str,
) -> tuple[str, dict]:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword!123",
            "full_name": "Test User",
            "organization_name": org_name,
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()["data"]
    return data["access_token"], data["user"]


async def _seed_persisted_site_model(
    db_manager: MongoDBManager,
    *,
    project_id: str,
    organization_id: str,
    with_blog: bool = True,
) -> str:
    analysis_repo = AnalysisRepository(db_manager)
    sm_repo = SiteModelRepository(db_manager)
    analysis_id = f"ana_{uuid.uuid4().hex[:10]}"

    pages = [
        ("/", PageType.HOME.value, "Acme Home", "hero"),
        ("/services", PageType.SERVICE.value, "Our Services", "service_list"),
    ]
    if with_blog:
        pages.append(("/blog", PageType.BLOG_LISTING.value, "Insights", "blog_list"))

    for route, ptype, title, sec_type in pages:
        await analysis_repo.upsert_page(
            {
                "page_id": f"pg_{uuid.uuid4().hex[:10]}",
                "analysis_id": analysis_id,
                "project_id": project_id,
                "organization_id": organization_id,
                "canonical_url": f"https://acme.example{route}",
                "route_path": route,
                "title": title,
                "page_type": ptype,
                "sections": [{"section_type": sec_type, "heading": title}],
                "footer_summary": {"present": True},
            }
        )

    site_model_id = f"sm_{uuid.uuid4().hex[:10]}"
    routes = [
        RouteSummary(
            route_id=f"rt_{uuid.uuid4().hex[:8]}",
            path=r,
            canonical_url=f"https://acme.example{r}",
            page_type=PageType(pt),
            crawl_status=RouteCrawlStatus.CRAWLED,
        ).model_dump(mode="python")
        for r, pt, _, _ in pages
    ]
    await sm_repo.upsert_site_model(
        {
            "site_model_id": site_model_id,
            "analysis_id": analysis_id,
            "project_id": project_id,
            "organization_id": organization_id,
            "project_name": "Acme Marketing",
            "thread_id": f"thr_{uuid.uuid4().hex[:10]}",
            "source_type": InputMode.MODE_B_WEBSITE_URL.value,
            "routes": routes,
            "page_classifications": {pt: 1 for _, pt, _, _ in pages},
            "reusable_components": [
                ComponentDescriptor(
                    name="TestimonialStrip",
                    source_path="src/components/TestimonialStrip.tsx",
                    props=[{"name": "heading", "type": "string", "optional": False}],
                ).model_dump(mode="python")
            ],
            "navigation_structure": {
                "primary_nav": [{"label": title, "route": route} for route, _, title, _ in pages]
            },
        }
    )
    return site_model_id


@pytest.mark.asyncio
async def test_phase3_end_to_end_plan_approval_puck_draft_publish_versions_and_rbac(
    api_client: httpx.AsyncClient,
    mongo_env: tuple[MongoDBManager, object],
) -> None:
    db_manager, _ = mongo_env

    # 1. Owner registers Org A & creates a project
    owner_token, owner_user = await _register_and_login(
        api_client, email="owner-cms@example.com", org_name="Acme Org"
    )
    org_id = owner_user["organization_id"]
    owner_headers = {"Authorization": f"Bearer {owner_token}"}

    prj_resp = await api_client.post(
        "/api/v1/projects",
        headers=owner_headers,
        json={"name": "Acme Marketing", "website_url": "https://acme.example"},
    )
    assert prj_resp.status_code == 201, prj_resp.text
    project_id = prj_resp.json()["data"]["project_id"]

    # Seed persisted Phase 2 SiteModel
    await _seed_persisted_site_model(db_manager, project_id=project_id, organization_id=org_id)

    # 2. Generate CMSPlan -> pauses at human approval (NO artifacts generated yet)
    plan_resp = await api_client.post(
        f"/api/v1/cms/projects/{project_id}/plan", headers=owner_headers
    )
    assert plan_resp.status_code == 201, plan_resp.text
    plan = plan_resp.json()["data"]
    assert plan["status"] == "awaiting_approval"
    assert plan["plan_version"] == 1
    assert plan["validation_report"]["passed"] is True
    assert {c["collection_name"] for c in plan["content_models"]} >= {"services", "blog_posts"}

    pre_artifacts = await api_client.get(
        f"/api/v1/cms/projects/{project_id}/generated-artifacts", headers=owner_headers
    )
    assert pre_artifacts.json()["data"] is None

    # 3. Version/Hash mismatch rejected cleanly (409 Conflict)
    mismatch_resp = await api_client.post(
        f"/api/v1/cms/plans/{plan['cms_plan_id']}/approval",
        headers=owner_headers,
        json={
            "decision": "approve",
            "plan_version": 1,
            "plan_hash": "0" * 64,
        },
    )
    assert mismatch_resp.status_code == 409

    # 4. Request modifications bumps plan_version & plan_hash, stays blocked until approved
    mod_resp = await api_client.post(
        f"/api/v1/cms/plans/{plan['cms_plan_id']}/approval",
        headers=owner_headers,
        json={
            "decision": "request_modifications",
            "plan_version": plan["plan_version"],
            "plan_hash": plan["plan_hash"],
            "comment": "Remove blog collection for initial release",
            "requested_changes": {"exclude_collections": ["blog_posts"]},
        },
    )
    assert mod_resp.status_code == 200, mod_resp.text
    revised = mod_resp.json()["data"]["plan"]
    assert revised["plan_version"] == 2
    assert revised["plan_hash"] != plan["plan_hash"]
    assert all(c["collection_name"] != "blog_posts" for c in revised["content_models"])

    # Still no generated artifacts before final approval
    assert (
        await api_client.get(
            f"/api/v1/cms/projects/{project_id}/generated-artifacts", headers=owner_headers
        )
    ).json()["data"] is None

    # 5. Approve v2 plan with exact version & hash -> generates Puck artifacts & seeds draft pages
    approve_resp = await api_client.post(
        f"/api/v1/cms/plans/{revised['cms_plan_id']}/approval",
        headers=owner_headers,
        json={
            "decision": "approve",
            "plan_version": revised["plan_version"],
            "plan_hash": revised["plan_hash"],
            "comment": "Approved v2 architecture",
        },
    )
    assert approve_resp.status_code == 200, approve_resp.text
    approved_plan = approve_resp.json()["data"]["plan"]
    assert approved_plan["status"] == "approved"

    gen_resp = await api_client.get(
        f"/api/v1/cms/projects/{project_id}/generated-artifacts", headers=owner_headers
    )
    gen_data = gen_resp.json()["data"]
    assert gen_data is not None
    gen_paths = {f["path"] for f in gen_data["generated_files"]}
    assert "src/cms/generated/puck-config.tsx" in gen_paths
    assert "src/cms/generated/SharedCmsBlockRenderer.tsx" in gen_paths
    assert "src/cms/generated/CmsPublishedPageView.tsx" in gen_paths

    # 6. Draft vs Published Separation check
    pages_resp = await api_client.get(f"/api/v1/cms/{project_id}/pages", headers=owner_headers)
    pages = pages_resp.json()["data"]
    home_page = next(p for p in pages if p["route"] == "/")
    assert home_page["status"] == "draft"
    assert home_page["published_data"] is None

    # Public route must NOT expose draft before publishing
    pub_before = await api_client.get(
        f"/api/v1/cms/{project_id}/public/pages",
        params={"organization_id": org_id, "route": "/"},
    )
    assert pub_before.status_code == 404

    # Save new Puck draft (version 2) -> still NOT published
    updated_blocks = [
        {
            "type": "HeroSection",
            "props": {"id": "hero_1", "heading": "Published Headline v2", "subtitle": "Sub"},
        }
    ]
    draft_save = await api_client.put(
        f"/api/v1/cms/{project_id}/pages/{home_page['page_id']}",
        headers=owner_headers,
        json={
            "puck_data": {"root": {"props": {"title": "Home"}}, "content": updated_blocks},
            "change_note": "Updated hero headline",
        },
    )
    assert draft_save.status_code == 200
    assert draft_save.json()["data"]["current_version"] == 2
    assert (
        await api_client.get(
            f"/api/v1/cms/{project_id}/public/pages",
            params={"organization_id": org_id, "route": "/"},
        )
    ).status_code == 404

    # Publish v2 -> public route returns v2
    pub_action = await api_client.post(
        f"/api/v1/cms/{project_id}/pages/{home_page['page_id']}/publish",
        headers=owner_headers,
    )
    assert pub_action.status_code == 200
    assert pub_action.json()["data"]["status"] == "published"

    pub_after = await api_client.get(
        f"/api/v1/cms/{project_id}/public/pages",
        params={"organization_id": org_id, "route": "/"},
    )
    assert pub_after.status_code == 200
    pub_body = pub_after.json()["data"]
    assert pub_body["published_version"] == 2
    assert pub_body["published_data"]["content"][0]["props"]["heading"] == "Published Headline v2"

    # Edit draft to v3 -> public route STILL serves v2 until re-published
    v3_blocks = [
        {
            "type": "HeroSection",
            "props": {"id": "hero_1", "heading": "Unpublished Draft v3"},
        }
    ]
    v3_save = await api_client.put(
        f"/api/v1/cms/{project_id}/pages/{home_page['page_id']}",
        headers=owner_headers,
        json={"puck_data": {"root": {}, "content": v3_blocks}, "change_note": "WIP draft"},
    )
    assert v3_save.json()["data"]["current_version"] == 3
    still_v2 = await api_client.get(
        f"/api/v1/cms/{project_id}/public/pages",
        params={"organization_id": org_id, "route": "/"},
    )
    assert still_v2.json()["data"]["published_data"]["content"][0]["props"]["heading"] == "Published Headline v2"

    # Version history + restore v1 creates draft v4 without altering published v2
    versions_resp = await api_client.get(
        f"/api/v1/cms/{project_id}/pages/{home_page['page_id']}/versions",
        headers=owner_headers,
    )
    assert [v["version_number"] for v in versions_resp.json()["data"]] == [3, 2, 1]

    restore_resp = await api_client.post(
        f"/api/v1/cms/{project_id}/pages/{home_page['page_id']}/versions/1/restore",
        headers=owner_headers,
    )
    assert restore_resp.status_code == 200
    assert restore_resp.json()["data"]["current_version"] == 4

    # Unpublish removes page from public endpoint immediately
    unpub_resp = await api_client.post(
        f"/api/v1/cms/{project_id}/pages/{home_page['page_id']}/unpublish",
        headers=owner_headers,
    )
    assert unpub_resp.status_code == 200
    assert (
        await api_client.get(
            f"/api/v1/cms/{project_id}/public/pages",
            params={"organization_id": org_id, "route": "/"},
        )
    ).status_code == 404

    # 7. Collection item validation & CRUD
    bad_item = await api_client.post(
        f"/api/v1/cms/{project_id}/collections/services/items",
        headers=owner_headers,
        json={"data": {"summary": "Missing title"}, "publish": False},
    )
    assert bad_item.status_code == 422

    good_item = await api_client.post(
        f"/api/v1/cms/{project_id}/collections/services/items",
        headers=owner_headers,
        json={
            "slug": "cloud-architecture",
            "data": {"title": "Cloud Architecture", "description": "Enterprise design"},
            "publish": False,
        },
    )
    assert good_item.status_code == 201
    item_id = good_item.json()["data"]["item_id"]

    pub_item = await api_client.post(
        f"/api/v1/cms/{project_id}/collections/services/items/{item_id}/publish",
        headers=owner_headers,
    )
    assert pub_item.status_code == 200
    assert pub_item.json()["data"]["status"] == "published"

    # 8. RBAC checks: create an Editor and Viewer user in the same org
    user_repo = UserRepository(db_manager)
    for role_val, email_addr in [
        (UserRole.EDITOR.value, "editor-cms@example.com"),
        (UserRole.VIEWER.value, "viewer-cms@example.com"),
    ]:
        await user_repo.create_user(
            {
                "user_id": f"usr_{uuid.uuid4().hex[:10]}",
                "organization_id": org_id,
                "email": email_addr,
                "full_name": role_val.title(),
                "password_hash": hash_password("StrongPassword!123"),
                "role": role_val,
            }
        )

    editor_login = await api_client.post(
        "/api/v1/auth/login",
        json={"email": "editor-cms@example.com", "password": "StrongPassword!123"},
    )
    editor_headers = {"Authorization": f"Bearer {editor_login.json()['data']['access_token']}"}
    viewer_login = await api_client.post(
        "/api/v1/auth/login",
        json={"email": "viewer-cms@example.com", "password": "StrongPassword!123"},
    )
    viewer_headers = {"Authorization": f"Bearer {viewer_login.json()['data']['access_token']}"}

    # Editor can save draft, CANNOT publish or update global config
    ed_save = await api_client.put(
        f"/api/v1/cms/{project_id}/pages/{home_page['page_id']}",
        headers=editor_headers,
        json={"title": "Edited by Editor"},
    )
    assert ed_save.status_code == 200
    assert (
        await api_client.post(
            f"/api/v1/cms/{project_id}/pages/{home_page['page_id']}/publish",
            headers=editor_headers,
        )
    ).status_code == 403
    assert (
        await api_client.put(
            f"/api/v1/cms/{project_id}/settings",
            headers=editor_headers,
            json={"site_title": "Hacked"},
        )
    ).status_code == 403

    # Viewer can read pages, CANNOT edit draft
    assert (
        await api_client.get(f"/api/v1/cms/{project_id}/pages", headers=viewer_headers)
    ).status_code == 200
    assert (
        await api_client.put(
            f"/api/v1/cms/{project_id}/pages/{home_page['page_id']}",
            headers=viewer_headers,
            json={"title": "Viewer Forbidden"},
        )
    ).status_code == 403

    # 9. Cross-organization isolation check
    org_b_token, _ = await _register_and_login(
        api_client, email="intruder-orgb@example.com", org_name="Other Org"
    )
    org_b_headers = {"Authorization": f"Bearer {org_b_token}"}
    assert (
        await api_client.get(f"/api/v1/cms/{project_id}/pages", headers=org_b_headers)
    ).status_code == 403
    assert (
        await api_client.post(
            f"/api/v1/cms/plans/{revised['cms_plan_id']}/approval",
            headers=org_b_headers,
            json={
                "decision": "approve",
                "plan_version": revised["plan_version"],
                "plan_hash": revised["plan_hash"],
            },
        )
    ).status_code == 403


@pytest.mark.asyncio
async def test_phase3_rejected_plan_blocks_generation(
    api_client: httpx.AsyncClient,
    mongo_env: tuple[MongoDBManager, object],
) -> None:
    db_manager, _ = mongo_env
    owner_token, owner_user = await _register_and_login(
        api_client, email="reject-owner@example.com", org_name="Reject Org"
    )
    headers = {"Authorization": f"Bearer {owner_token}"}

    prj_resp = await api_client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": "Reject Test", "website_url": "https://reject.example"},
    )
    project_id = prj_resp.json()["data"]["project_id"]
    await _seed_persisted_site_model(
        db_manager, project_id=project_id, organization_id=owner_user["organization_id"], with_blog=False
    )

    plan_resp = await api_client.post(f"/api/v1/cms/projects/{project_id}/plan", headers=headers)
    plan = plan_resp.json()["data"]

    rej_resp = await api_client.post(
        f"/api/v1/cms/plans/{plan['cms_plan_id']}/approval",
        headers=headers,
        json={
            "decision": "reject",
            "plan_version": plan["plan_version"],
            "plan_hash": plan["plan_hash"],
            "comment": "Architecture rejected",
        },
    )
    assert rej_resp.status_code == 200
    assert rej_resp.json()["data"]["plan"]["status"] == "rejected"
    assert rej_resp.json()["data"]["generated"] is None
    assert (
        await api_client.get(f"/api/v1/cms/{project_id}/pages", headers=headers)
    ).json()["data"] == []
