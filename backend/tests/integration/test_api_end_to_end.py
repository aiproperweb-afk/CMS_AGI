"""End-to-end API integration tests for auth, projects, agent workflows, approvals, and security."""

import httpx
import pytest


async def _register_user(
    client: httpx.AsyncClient,
    *,
    email: str,
    org_name: str,
    full_name: str = "Test Engineer",
) -> dict[str, str]:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "SecurePassword123!",
            "full_name": full_name,
            "organization_name": org_name,
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()["data"]
    return {
        "token": data["access_token"],
        "user_id": data["user"]["user_id"],
        "organization_id": data["organization"]["organization_id"],
    }


@pytest.mark.asyncio
async def test_health_and_authentication_flow(api_client: httpx.AsyncClient) -> None:
    health_resp = await api_client.get("/api/v1/health")
    assert health_resp.status_code == 200
    health_body = health_resp.json()
    assert health_body["status"] == "healthy"
    assert health_body["database_connected"] is True

    # Unauthenticated request must fail with 401
    unauth = await api_client.get("/api/v1/projects")
    assert unauth.status_code == 401

    user_ctx = await _register_user(
        api_client, email="owner@acme.dev", org_name="Acme Digital"
    )
    login_resp = await api_client.post(
        "/api/v1/auth/login",
        json={"email": "owner@acme.dev", "password": "SecurePassword123!"},
    )
    assert login_resp.status_code == 200
    assert login_resp.json()["data"]["access_token"]

    me_resp = await api_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {user_ctx['token']}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["data"]["organization_id"] == user_ctx["organization_id"]


@pytest.mark.asyncio
async def test_projects_and_organization_isolation(api_client: httpx.AsyncClient) -> None:
    org_a = await _register_user(api_client, email="a@org.dev", org_name="Org Alpha")
    org_b = await _register_user(api_client, email="b@org.dev", org_name="Org Beta")

    create_resp = await api_client.post(
        "/api/v1/projects",
        headers={"Authorization": f"Bearer {org_a['token']}"},
        json={
            "name": "Alpha Marketing Site",
            "website_url": "https://alpha.example.com",
        },
    )
    assert create_resp.status_code == 201
    project_id = create_resp.json()["data"]["project_id"]

    list_a = await api_client.get(
        "/api/v1/projects",
        headers={"Authorization": f"Bearer {org_a['token']}"},
    )
    assert list_a.status_code == 200
    assert list_a.json()["data"]["total"] == 1

    # Org B cannot see or access Org A's project
    list_b = await api_client.get(
        "/api/v1/projects",
        headers={"Authorization": f"Bearer {org_b['token']}"},
    )
    assert list_b.status_code == 200
    assert list_b.json()["data"]["total"] == 0

    get_b = await api_client.get(
        f"/api/v1/projects/{project_id}",
        headers={"Authorization": f"Bearer {org_b['token']}"},
    )
    assert get_b.status_code == 404


@pytest.mark.asyncio
async def test_cms_generate_pause_approval_resume_and_artifacts(
    api_client: httpx.AsyncClient,
) -> None:
    org_a = await _register_user(api_client, email="lead@cms.dev", org_name="CMS Studio")
    org_b = await _register_user(api_client, email="intruder@other.dev", org_name="Other Studio")
    headers_a = {"Authorization": f"Bearer {org_a['token']}"}
    headers_b = {"Authorization": f"Bearer {org_b['token']}"}

    # Mode E: Website + Frontend & Backend Repos with HITL approval pause
    gen_resp = await api_client.post(
        "/api/v1/agent/cms/generate",
        headers=headers_a,
        json={
            "project_name": "Studio Portal",
            "website_url": "https://studio.example.com",
            "frontend_repository_url": "https://github.com/studio/web",
            "backend_repository_url": "https://github.com/studio/api",
            "github_access_reference": "ghp_sensitive_token_must_not_leak",
            "require_approval": True,
            "execute_analysis": False,
        },
    )
    assert gen_resp.status_code == 202, gen_resp.text
    gen_data = gen_resp.json()["data"]
    thread_id = gen_data["thread_id"]
    assert gen_data["input_type"] == "MODE_E_WEBSITE_AND_REPOS"
    assert gen_data["workflow_status"] == "awaiting_approval"
    assert gen_data["approval_status"] == "pending"

    # Cross-organization thread access must be denied with 403
    cross_org_resp = await api_client.get(
        f"/api/v1/agent/threads/{thread_id}",
        headers=headers_b,
    )
    assert cross_org_resp.status_code == 403

    # Request changes first -> keeps workflow paused
    changes_resp = await api_client.post(
        f"/api/v1/agent/threads/{thread_id}/approval",
        headers=headers_a,
        json={"decision": "request_changes", "comment": "Confirm target domain"},
    )
    assert changes_resp.status_code == 200
    assert changes_resp.json()["data"]["status"] == "changes_requested"

    # Resume workflow via /resume endpoint
    resume_resp = await api_client.post(
        f"/api/v1/agent/threads/{thread_id}/resume",
        headers=headers_a,
        json={"action": "continue", "comment": "Domain confirmed"},
    )
    assert resume_resp.status_code == 200
    resumed = resume_resp.json()["data"]
    assert resumed["workflow_status"] == "completed"
    assert resumed["current_step"] == "workflow_complete"
    assert "ghp_sensitive_token_must_not_leak" not in str(resumed)

    # Artifacts endpoint returns manifest and checkpoint history count
    artifacts_resp = await api_client.get(
        f"/api/v1/agent/threads/{thread_id}/artifacts",
        headers=headers_a,
    )
    assert artifacts_resp.status_code == 200
    artifacts = artifacts_resp.json()["data"]
    assert artifacts["checkpoints_count"] >= 5
    assert artifacts["analysis_manifest"]["ready_for_phase_2"] is True
    assert artifacts["repository_metadata"]["all_accessible"] is True


@pytest.mark.asyncio
async def test_ssrf_rejected_and_ownership_spoofing_blocked(
    api_client: httpx.AsyncClient,
) -> None:
    user_ctx = await _register_user(api_client, email="sec@cms.dev", org_name="Sec Org")
    headers = {"Authorization": f"Bearer {user_ctx['token']}"}

    ssrf_resp = await api_client.post(
        "/api/v1/agent/cms/generate",
        headers=headers,
        json={
            "project_name": "SSRF Probe",
            "website_url": "http://169.254.169.254/latest/meta-data/",
        },
    )
    assert ssrf_resp.status_code == 400
    assert ssrf_resp.json()["error"]["code"] == "SSRF_BLOCKED"

    spoof_resp = await api_client.post(
        "/api/v1/agent/cms/generate",
        headers=headers,
        json={
            "project_name": "Org Spoof",
            "website_url": "https://example.com",
            "organization_id": "org_someone_else",
        },
    )
    assert spoof_resp.status_code == 403


@pytest.mark.asyncio
async def test_all_five_modes_and_approval_reject_via_api(
    api_client: httpx.AsyncClient,
) -> None:
    user_ctx = await _register_user(api_client, email="modes@cms.dev", org_name="Modes Org")
    headers = {"Authorization": f"Bearer {user_ctx['token']}"}

    cases = [
        (
            {"project_name": "Mode A", "sitemap_url": "https://example.com/sitemap.xml", "require_approval": False, "execute_analysis": False},
            "MODE_A_SITEMAP_URL",
        ),
        (
            {"project_name": "Mode B", "website_url": "https://example.com", "require_approval": False, "execute_analysis": False},
            "MODE_B_WEBSITE_URL",
        ),
        (
            {"project_name": "Mode C", "frontend_repository_url": "https://github.com/acme/web", "require_approval": False, "execute_analysis": False},
            "MODE_C_FRONTEND_REPO",
        ),
        (
            {
                "project_name": "Mode D",
                "frontend_repository_url": "https://github.com/acme/web",
                "backend_repository_url": "https://github.com/acme/api",
                "require_approval": False,
                "execute_analysis": False,
            },
            "MODE_D_FRONTEND_AND_BACKEND_REPOS",
        ),
        (
            {
                "project_name": "Mode E",
                "website_url": "https://example.com",
                "frontend_repository_url": "https://github.com/acme/web",
                "require_approval": True,
                "execute_analysis": False,
            },
            "MODE_E_WEBSITE_AND_REPOS",
        ),
    ]

    last_thread_id = ""
    for payload, expected_mode in cases:
        resp = await api_client.post("/api/v1/agent/cms/generate", headers=headers, json=payload)
        assert resp.status_code == 202, resp.text
        data = resp.json()["data"]
        assert data["input_type"] == expected_mode
        last_thread_id = data["thread_id"]

    # Reject the Mode E paused thread
    reject_resp = await api_client.post(
        f"/api/v1/agent/threads/{last_thread_id}/approval",
        headers=headers,
        json={"decision": "reject", "comment": "Not ready yet"},
    )
    assert reject_resp.status_code == 200
    assert reject_resp.json()["data"]["status"] == "rejected"

    thread_resp = await api_client.get(f"/api/v1/agent/threads/{last_thread_id}", headers=headers)
    assert thread_resp.status_code == 200
    assert thread_resp.json()["data"]["workflow_status"] == "cancelled"

    # Re-submitting an approval decision on an already-rejected thread must fail with 409
    re_decide_resp = await api_client.post(
        f"/api/v1/agent/threads/{last_thread_id}/approval",
        headers=headers,
        json={"decision": "approve"},
    )
    assert re_decide_resp.status_code == 409
    assert re_decide_resp.json()["error"]["code"] == "CONFLICT"


@pytest.mark.asyncio
async def test_rate_limiting_enforced(api_client: httpx.AsyncClient) -> None:
    from app.core.security import rate_limiter

    rate_limiter.reset()
    user_ctx = await _register_user(api_client, email="rl@cms.dev", org_name="RL Org")
    headers = {"Authorization": f"Bearer {user_ctx['token']}"}

    # Temporarily lower app rate limit to test 429 cleanly
    api_client._transport.app.state.settings.rate_limit_requests_per_minute = 2  # type: ignore[attr-defined]
    r1 = await api_client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": "RL Proj 1"},
    )
    r2 = await api_client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": "RL Proj 2"},
    )
    r3 = await api_client.post(
        "/api/v1/projects",
        headers=headers,
        json={"name": "RL Proj 3"},
    )
    assert r1.status_code == 201
    assert r2.status_code == 201
    assert r3.status_code == 429
    assert r3.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"

