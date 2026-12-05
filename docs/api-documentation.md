# API Documentation (`/api/v1`)

All protected endpoints require `Authorization: Bearer <jwt_access_token>` and enforce organization isolation plus server-side RBAC.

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

## Phase 3 CMS Planning & Approval Endpoints (`/api/v1/cms`)
- `POST /api/v1/cms/projects/{project_id}/plan` — Generate and validate website-specific `CMSPlan` from persisted `SiteModel`, pausing at human approval gate (`201`).
- `GET /api/v1/cms/projects/{project_id}/plan` — Retrieve latest `CMSPlan` for a project.
- `POST /api/v1/cms/plans/{cms_plan_id}/approval` — Submit `approve`, `reject`, or `request_modifications` bound to exact `plan_version` and `plan_hash` (`409` on mismatch). Approval generates Puck artifacts, seeds draft pages, and writes to an isolated GitHub branch when configured.
- `GET /api/v1/cms/projects/{project_id}/generated-artifacts` — Retrieve generated TSX/JSON manifests and GitHub branch status (`null` until approved).

## Phase 3 CMS Runtime Endpoints (`/api/v1/cms/{project_id}`)
- `GET /api/v1/cms/{project_id}/workspace` — Summary of plan status, draft/published page counts, collections, and media.
- `GET /api/v1/cms/{project_id}/pages` · `POST /api/v1/cms/{project_id}/pages` — List or create draft pages.
- `GET /api/v1/cms/{project_id}/pages/{page_id}` · `PUT /api/v1/cms/{project_id}/pages/{page_id}` — Read page or save draft Puck JSON (creates version snapshot without modifying `published_data`).
- `POST /api/v1/cms/{project_id}/pages/{page_id}/publish` · `/unpublish` — Explicitly publish current draft to `published_data` or unpublish (`PUBLISH_CONTENT` permission required).
- `GET /api/v1/cms/{project_id}/pages/{page_id}/versions` · `POST .../versions/{version_number}/restore` — List immutable snapshots or restore an older snapshot as a new draft version.
- `GET /api/v1/cms/{project_id}/public/pages?organization_id=...&route=...` — Public delivery returning **only** explicitly published pages (`404` for drafts or unpublished routes).
- `GET|POST /api/v1/cms/{project_id}/collections/{collection_name}/items` · `PUT|DELETE .../{item_id}` · `POST .../{item_id}/publish` — Schema-validated collection CRUD & publish.
- `GET|POST /api/v1/cms/{project_id}/media` — List or validate/register Hostinger CDN media assets (MIME allowlist, size limit, SSRF URL check).
- `GET|PUT /api/v1/cms/{project_id}/settings` — Read or update global navigation, footer links, branding, and site title (`MANAGE_CMS_CONFIG` required for updates).
