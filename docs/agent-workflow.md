# LangGraph Agent Workflow (Phase 1 & Phase 2)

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
