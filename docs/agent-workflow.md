# LangGraph Agent Workflow (Phase 1, Phase 2 & Phase 3)

## Parent Graph Flow

```text
START
  └─> validate_input
        ├─ (validation error) ────────────────────────────────────┐
        └─> classify_input                                        │
              └─> initialize_project                              │
                    └─> initialize_thread                         │
                          ├─ (Modes C, D, E)                      │
                          │    └─> check_repository_access        │
                          └─ (Modes A, B)                         │
                               └─> initialize_analysis            │
                                     ├─ [HITL interrupt if req.]  │
                                     ├─ (approved & execute_analysis)
                                     │    └─> analysis_subgraph   │
                                     └─ (cancelled/disabled)      │
                                          └─> persist_state <─────┘
                                                └─> workflow_complete ─> END
```

## Phase 2 `analysis_subgraph` Flow

1. `validate_analysis_input`: Initializes `site_analyses` record and audit log.
2. `discover_sitemap` *(Modes A, B, E)*: Fetches `robots.txt`, parses `sitemap.xml` / sitemap indexes safely via `defusedxml`.
3. `schedule_and_crawl_pages` *(Modes A, B, E)*: Bounded Playwright Chromium crawl extracting DOM structures, capturing screenshots, classifying pages (`PageClassifierService`), and tracking partial failures.
4. `inspect_frontend_repository` *(Modes C, D, E)*: Read-only GitHub tree/file analysis for framework, routes, components/props, tokens, and CMS integrations.
5. `inspect_backend_repository` *(Modes D, E with backend)*: Read-only GitHub inspection for language, framework, endpoints, data models, auth, and DB tech.
6. `merge_and_build_site_model`: Synthesizes validated Pydantic v2 `SiteModel` in `site_models` with confidence score, missing info, and provenance evidence.
7. `persist_analysis_report`: Persists report artifact and logs completion audit event.

## Phase 3 `cms_planning_subgraph` Flow

```text
START
  └─> load_and_validate_site_model
        └─> generate_and_validate_cms_plan (deterministic + LLM semantic review, <= 2 repairs)
              └─> await_human_plan_approval [LangGraph interrupt bound to version & SHA-256 hash]
                    ├─ (approved & hash/version match) ──> generate_cms_implementation ─> END
                    └─ (rejected / invalid) ──────────────> END (no generation, no repo writes)
```

- `generate_and_validate_cms_plan`: Derives Sections A–I (`pages`, `components`, `content_models`, `mongodb_architecture`, `api_architecture`, `auth_and_permissions`, `media_architecture`, `frontend_integration`, `repository_change_plan`) strictly from `SiteModel`, runs deterministic & LLM validation, and repairs within the 2-iteration cap.
- `await_human_plan_approval`: Pauses execution via `interrupt()` until an authorized user approves, rejects, or requests modifications on exact `plan_version` and `plan_hash`.
- `generate_cms_implementation`: Runs only after explicit approval; produces `@puckeditor/core` config, `SharedCmsBlockRenderer.tsx`, `CmsPublishedPageView.tsx`, and manifest, seeds initial draft CMS pages into MongoDB, and applies changes safely to an isolated GitHub branch when write credentials exist.
