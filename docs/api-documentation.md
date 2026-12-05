# API Documentation (`/api/v1`)

All protected endpoints require `Authorization: Bearer <jwt_access_token>`.

## Health & Auth
- `GET /api/v1/health` — Application status and MongoDB Atlas ping latency.
- `POST /api/v1/auth/register` — Register user & organization and issue JWT.
- `POST /api/v1/auth/login` — Authenticate and issue JWT.
- `GET /api/v1/auth/me` — Current user profile.

## Projects
- `POST /api/v1/projects` — Create an organization-scoped project.
- `GET /api/v1/projects` — List organization projects.
- `GET /api/v1/projects/{project_id}` — Get project details.

## Agent Workflows
- `POST /api/v1/agent/cms/generate` — Validate inputs, classify Mode A–E, initialize thread, run Phase 1 + optional HITL gate + Phase 2 `analysis_subgraph`, returning `thread_id`, `analysis_id`, and `site_model_id`.
- `GET /api/v1/agent/threads` — List organization workflow threads.
- `GET /api/v1/agent/threads/{thread_id}` — Thread execution status, `current_step`, `checkpoint_id`, and `step_history`.
- `POST /api/v1/agent/threads/{thread_id}/resume` — Resume interrupted/paused workflow from MongoDB checkpoint.
- `POST /api/v1/agent/threads/{thread_id}/approval` — Submit `approve`, `reject`, or `request_changes`.
- `GET /api/v1/agent/threads/{thread_id}/artifacts` — Workflow artifacts and checkpoint history count.

## Approvals
- `GET /api/v1/approvals` — List organization approvals.

## Phase 2 Analysis Endpoints (`/api/v1/analyses`)
- `GET /api/v1/analyses/by-thread/{thread_id}` — Retrieve latest Phase 2 analysis linked to a thread.
- `GET /api/v1/analyses/{analysis_id}` — Retrieve crawl/repo progress counters, sitemap metadata, confidence, and warnings.
- `GET /api/v1/analyses/{analysis_id}/routes` — Paginated `site_routes` list (`skip`, `limit`).
- `GET /api/v1/analyses/{analysis_id}/pages` — Paginated `site_pages` list with classifications and extracted sections.
- `GET /api/v1/analyses/{analysis_id}/repositories` — Frontend and backend `repository_analyses`.
- `GET /api/v1/analyses/{analysis_id}/site-model` — Unified Pydantic v2 `SiteModel` for Phase 3.
- `POST /api/v1/analyses/{analysis_id}/retry` — Retry failed crawl routes and regenerate `SiteModel`.
