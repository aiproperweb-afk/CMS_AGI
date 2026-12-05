# MongoDB Atlas Database Schema (Phase 1, Phase 2 & Phase 3)

Database name (default): `lgpsm_agentic_cms`  
Driver: `pymongo` (`AsyncMongoClient` for app CRUD, `MongoClient` for `langgraph-checkpoint-mongodb`).

## Phase 1 Collections
- `users` (`uq_users_user_id`, `uq_users_email`, `idx_users_organization_id`, `idx_users_created_at`)
- `organizations` (`uq_orgs_organization_id`, `uq_orgs_slug`, `idx_orgs_created_at`)
- `projects` (`uq_projects_project_id`, `idx_projects_org_created`, `idx_projects_org_user`, `idx_projects_workflow_status`)
- `agent_threads` (`uq_threads_thread_id`, `idx_threads_org_user`, `idx_threads_project_id`, `idx_threads_workflow_status`, `idx_threads_created_at`)
- `agent_checkpoints` + `agent_checkpoint_writes` (`idx_checkpoints_thread_id`, `uq_checkpoints_thread_ns_id`)
- `approvals` (`uq_approvals_approval_id`, `idx_approvals_org_thread`, `idx_approvals_project_id`, `idx_approvals_created_at`)
- `execution_logs` (`idx_exec_thread_created`, `idx_exec_organization_id`, `idx_exec_project_id`)
- `audit_logs` (`idx_audit_org_created`, `idx_audit_user_id`, `idx_audit_thread_id`, `idx_audit_created_at`)

## Phase 2 Active Collections

### 1. `site_analyses`
Tracks Phase 2 execution stage, route/page/repo progress counters, confidence, warnings, and retries.
- **Indexes**: `uq_site_analyses_analysis_id`, `idx_site_analyses_org_thread`, `idx_site_analyses_org_project`, `idx_site_analyses_created_at`.

### 2. `site_models`
Stores the validated Pydantic v2 unified `SiteModel` summary consumed by Phase 3.
- **Indexes**: `uq_site_models_site_model_id`, `uq_site_models_org_analysis` (unique), `idx_site_models_org_project`, `idx_site_models_created_at`.

### 3. `site_routes`
Stores discovered and canonicalized URLs, crawl depth, source (`sitemap` | `crawl` | `manual_seed`), HTTP status, `crawl_status` (`pending` | `crawled` | `failed` | `skipped`), and retry counts.
- **Indexes**: `uq_site_routes_route_id`, `uq_site_routes_analysis_url` (unique on `analysis_id` + `canonical_url`), `idx_site_routes_org_analysis_status`.

### 4. `site_pages`
Stores extracted DOM structures (headings, nav/header/footer, sections, forms, media refs, responsive signals) and evidence-based `page_type` classification per route.
- **Indexes**: `uq_site_pages_page_id`, `uq_site_pages_analysis_url` (unique), `idx_site_pages_org_analysis_type`.

### 5. `repository_analyses`
Stores read-only frontend and backend GitHub inspection findings (framework, components, props, endpoints, data models, auth, env variable names) with file evidence paths.
- **Indexes**: `uq_repo_analyses_id`, `uq_repo_analyses_org_analysis_role` (unique on `organization_id` + `analysis_id` + `role`).

### 6. `analysis_artifacts`
Stores screenshot and report metadata with optional TTL expiration (`expires_at`).
- **Indexes**: `uq_analysis_artifacts_id`, `idx_analysis_artifacts_org_analysis`, `ttl_analysis_artifacts_expires_at` (`expireAfterSeconds=0`).

## Phase 3 Active Collections

### 1. `cms_plans`
Stores versioned `CMSPlan` specifications (Sections A–I), validation reports, status, and SHA-256 `plan_hash`.
- **Indexes**: `uq_cms_plans_plan_id`, `idx_cms_plans_org_project_ver`.

### 2. `cms_pages`
Stores generated and edited CMS pages with strict `draft_data` vs `published_data` separation, `current_version`, `published_version`, and status.
- **Indexes**: `uq_cms_pages_page_id`, `uq_cms_pages_org_project_route` (`organization_id`, `project_id`, `route`), `idx_cms_pages_status`.

### 3. `cms_page_versions`
Stores immutable per-save draft version snapshots enabling non-destructive rollback/restoration.
- **Indexes**: `uq_cms_page_versions_id`, `uq_cms_page_versions_page_num` (`page_id`, `version_number`).

### 4. `cms_collection_items`
Stores schema-validated structured collection items with draft vs published payloads.
- **Indexes**: `uq_cms_collection_items_id`, `idx_cms_collection_items_org_proj_col`.

### 5. `cms_media`
Stores validated Hostinger CDN media asset metadata (filename, MIME type, byte size, CDN URL / upload status, alt text).
- **Indexes**: `uq_cms_media_id`, `idx_cms_media_org_project`.

### 6. `cms_settings`
Stores per-project global CMS navigation, footer links, branding, and site title.
- **Indexes**: `uq_cms_settings_org_project`.

### 7. `cms_generation_runs`
Stores generated TypeScript/Puck artifact manifests and seeded page counts bound to approved plans.
- **Indexes**: `uq_cms_gen_runs_id`, `idx_cms_gen_runs_org_project`.
