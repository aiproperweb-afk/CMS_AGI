# Phase 3 integration audit

## 1. Overall status: REJECTED (Phase 3 is not complete)

The planning, approval, code generation, GitHub branch and CMS runtime chain now works in offline
tests. The generated output is **not integrated into a client website** (C5), which is the point of
Phase 3. Do not start Phase 4.

| | Found | Fixed | Open |
|---|---|---|---|
| Critical | 5 | 4 (C1–C4) | C5 |
| High | 12 | 9 (H1–H9) | H11, H12, H13 |
| Medium | 7 | 2 (M1, M2) | M3–M7 |
| Low | 3 | 0 | L1–L3 |

Nothing was committed, pushed or deployed. No live service was called.

## 2. LangGraph workflow

Phase 3 is **not** part of the main graph. It is a second graph, started by
`POST /cms/projects/{id}/plan` on its own `thr_cms_*` thread.

Main graph (`graph/edges.py`, `graph/routing.py`):

- `START → validate_input`
- `validate_input →` `persist_state` on errors, otherwise `classify_input`
- `classify_input → initialize_project → initialize_thread`
- `initialize_thread →` `check_repository_access` for repository modes, otherwise `initialize_analysis`
- `check_repository_access →` `persist_state` on failure, otherwise `initialize_analysis` (interrupt)
- `initialize_analysis →` `analysis_subgraph` if enabled and not failed, cancelled or paused, otherwise `persist_state`
- `analysis_subgraph → persist_state → workflow_complete → END`

Analysis subgraph (Phase 2): `validate_analysis_input →` sitemap and crawl (web input) or frontend
inspection; crawl `→` frontend inspection if there is a repository; then backend inspection if there
is one; `merge_and_build_site_model → persist_analysis_report → END`.

Phase 3 subgraph (`graph/subgraphs/cms_planning_subgraph.py`):

- `START → load_and_validate_site_model → generate_and_validate_cms_plan → await_human_plan_approval`
- `await_human_plan_approval →` `generate_cms_implementation` only if approved, otherwise `END`
- A plan that fails validation never reaches the interrupt.
- GitHub writing happens inside `generate_cms_implementation`; the CMS runtime is seeded with draft pages, it is not a node.
- "Request modifications" does not pass through the graph; the orchestrator edits the plan directly.

| Check | Result |
|---|---|
| Persisted SiteModel retrieved, org and project scoped | Pass |
| Planner uses SiteModel and crawl data | Pass. The planner is rule-based; the LLM only reviews the plan |
| Plan persisted, validated before approval | Pass |
| Interrupt, resume from checkpoint, resume after app restart | Pass (in-memory checkpoint store) |
| Retries do not duplicate plans, pages, versions, runs or commits | Pass after C1, C4, H6 |

## 3. Approval

- Rejection prevents generation: pass.
- Wrong version or hash: 409. Replay after success: 409. Superseded plan: 409 (fixed, M2).
- Stored hash now matches stored content and is re-checked at approval and generation (fixed, M1).
- Modifications create a new version and hash, but only `exclude_collections` has any effect (M3).

## 4. Code generation

Output is four files: `SharedCmsBlockRenderer.tsx`, `puck-config.tsx`, `CmsPublishedPageView.tsx`,
`cms-manifest.json`. After the fixes they type-check and build in a separate client app.

- The approved plan lists other files (editor route, preview route, seeds, a backend route). None are generated.
- No backend API code is generated; the plan's API list describes the LGPSM backend's own routes.
- Components from the client repository are replaced by a generic block, not reused.
- No `package.json` change adds `@puckeditor/core`.
- The contact form has no form or submission handling in the generated renderer.

## 5. GitHub branch (fake GitHub only)

Verified: approved content reaches `lgpsm/cms-<plan>-v<n>` byte for byte; the repository's default
branch is used as base and is not written to; branch, base SHA and commit SHA are recorded;
conflicts are detected before any write; a retry skips identical files; failures are recorded as
`failed` (HTTP 502 for a GitHub error response) and a repository without a token is `not_pushed`.

Limits: one commit per file; once generated files are merged into the default branch, a later plan
that changes them is refused as a conflict; no pull request is opened.

## 6. Puck editor (0.24.2, headless Chromium, local backend)

| Step | Result |
|---|---|
| Load config and existing page | Pass |
| Add component, edit property, reorder | Pass |
| Save, reload, data retained | Pass |
| Set a background image path, preview draft | Pass (a typed path; there is no image picker or upload) |
| Publish, unpublish (public API) | Pass |
| Restore version 1 | Pass |
| Switch page, edit, save | Pass after C3. On the original code it replaced `/blog` content with the home page's hero |
| Public website renders published content | **Not possible**: no public page exists |
| Editor and website share components | **Fail** (H13) |
| Unsupported types and invalid properties rejected | Partial: top-level types only (M4) |

## 7. CMS runtime

Page create, edit, publish, unpublish, version and restore work. Draft and published content,
title and SEO are now separate. Collection create, update, publish and delete work, and editing a
published item leaves the published copy unchanged. Open: duplicate slugs, unvalidated props and
navigation links (M4), and no public endpoints beyond single pages (H11). SEO and navigation are
stored but nothing renders them.

## 8. MongoDB persistence (in-memory double only, no Atlas)

- Organization and project scoping on reads and writes: pass.
- Unique indexes cover page route, page version and settings. Slugs have none.
- Published data is only replaced by an explicit publish.
- Concurrent approvals and overlapping draft saves: one wins, the other gets 409.
- Database failure returns a generic 500 without connection details.
- A process killed mid-decision leaves the plan's `decision_claim` set; generate a new plan.
- Draft saves protect overlapping requests only. The editor sends no version, so an older open tab can still overwrite newer work.

## 9. Roles (direct API calls)

| Operation | Owner / Admin | Publisher | Editor / Member | Viewer |
|---|---|---|---|---|
| View | yes | yes | yes | yes |
| Create, edit, restore, register media | yes | yes | yes | no |
| Publish, unpublish, delete item | yes | yes | no | no |
| Settings, generate or approve plan | yes | no | no | no |
| Create project, start workflow (Phase 1) | yes | yes | yes | **yes (H12)** |

Cross-organization access is rejected. Only Owner can be obtained through the API (M6).

## 10. Hostinger: class C (validation and metadata only)

There is no upload request, authentication or response handling anywhere. Before the fix, setting
the variables produced an invented CDN URL. It now reports unconfigured. Live upload: unverified,
because there is nothing to execute.

## 11. Client website integration: not done

The branch receives standalone files. Existing routes, page components, data loading, draft preview,
published content retrieval, SEO and navigation are untouched and unconnected. Existing site
functionality is preserved only because nothing existing is modified. Responsive behaviour was not
tested. The separate client build used a minimal app and hand-wired seed data, not a real client
repository.

## 12. Tests

Before any change: 100 passed, 3 skipped (after installing the Playwright browser; without it 2 failed).

After the fixes:

```
python -m pytest tests -v -rs
SKIPPED [1] tests/integration/test_live_external_integrations.py:23: RUN_LIVE_EXTERNAL_TESTS=1 not set
SKIPPED [1] tests/integration/test_live_external_integrations.py:80: RUN_LIVE_EXTERNAL_TESTS=1 not set
SKIPPED [1] tests/integration/test_mongodb_atlas_live.py:17: MONGODB_URI is not configured; live MongoDB Atlas test skipped.
================== 109 passed, 3 skipped, 1 warning in 10.22s ==================
python -m compileall -q app tests scripts run.py    exit 0
npm run lint                                        No ESLint warnings or errors
npx tsc --noEmit                                    exit 0
npm run build                                       success (routes: /, /_not-found)
```

The nine new tests in `backend/tests/integration/test_cms_phase3_audit_regressions.py` all fail on
the original code. No existing test was changed. The in-memory Mongo double was changed so
`update_one` returns `matched_count`, as PyMongo does. The browser walkthrough was a manual script
and is not part of the suite. C3 therefore has no automated regression test.

## 13. Issues

See the list at the end of this file, written before any fix.

## 14. Fixes applied

| IDs | Fix |
|---|---|
| C1, M1, M2 | Plan versions increase per project; the new plan is looked up by its own thread; hash covers the stored content; superseded plans are refused |
| C2 | Token comes from the project's workflow thread, only for the same repository |
| C3 | One editor instance per page |
| C4 | Run status reflects the real outcome; approving again retries; stable run id |
| H1 | Planning and decisions require a resumable checkpoint |
| H2 | Title and SEO are snapshotted at publish |
| H3 | No invented CDN URL |
| H4 | Type label removed; image, items and columns rendered |
| H5 | Quoted keys; radio options |
| H6 | Default branch, preflight conflicts, idempotent retry, commit SHA |
| H7 | Atomic decision claim, version compare-and-set, insert-only page creation |
| H8 | The approved plan governs runtime validation |
| H9 | Project ownership checked |

Behaviour changes to expect: plans created before these fixes fail the new hash check and must be
regenerated; `ready_for_hostinger_cdn` is no longer returned; generation status can be `generating`,
`completed`, `not_pushed` or `failed`.

## 15. Remaining blockers

1. C5: integrate generated code into the client repository (routes, data loading, preview, SEO, navigation) and generate what the plan promises.
2. H11, H13: public read endpoints, a public renderer, and one component implementation for editor and site.
3. H12: add role checks to the Phase 1 project and workflow routes. Not changed here because the brief excludes Phase 1 changes; needs a decision.
4. Hostinger upload, if Phase 3 is meant to include it. It needs the real API documentation.
5. The UI shows no retry button or warning after a reload when generation is `failed` or `not_pushed`.

## 16. Live integrations not verified

MongoDB Atlas (including the checkpointer), GitHub, any LLM provider, Hostinger, and live website
crawling.

## 17. Recommendation

Keep Phase 3 open. Review and merge these fixes, then do C5 with H11 and H13 as one piece of work
against a real test repository, run the skipped live tests with test credentials, and re-audit
sections 5, 6 and 11 before Phase 4.

---

# Issue list (recorded before any fix)


Paths are relative to `backend/app/` unless they start with `frontend/`.
Type: **Bug** = implementation bug, **Missing** = missing integration.

## Critical

| ID | Type | Finding | Where |
|----|------|---------|-------|
| C1 | Bug | Every new CMSPlan is version 1 and "latest" sorts by version only. Regenerating returns an older plan (even a rejected one), re-points its thread, and orphans the new plan with no approval record. | `services/cms_plan_orchestrator.py` `start_planning`; `database/repositories/cms_plan_repository.py` `get_latest_plan_for_project`; `services/cms_planner_service.py` `generate_plan` |
| C2 | Bug | The stored GitHub token is looked up on the CMS planning thread, which has no thread record. The writer never gets a token, so generated code never reaches a branch, yet the run says `completed`. | `services/cms_plan_orchestrator.py` `submit_plan_approval` |
| C3 | Bug | Puck 0.24.2 reads `data` only on mount. The editor is not remounted when another page is selected, so an edit and save can write one page's content onto another. (Found by reading code and the installed library; reproduced in a browser afterwards.) | `frontend/src/features/cms/PuckVisualEditor.tsx` |
| C4 | Bug | If the GitHub step fails after approval, the plan stays `approved`, the generation run already says `completed`, and retry returns 409. | `services/cms_generator_service.py` `generate_from_approved_plan`; `graph/subgraphs/cms_planning_subgraph.py` `generate_cms_implementation` |
| C5 | Missing | The client website is not integrated. Output is three TSX files and a manifest; the planned editor route, preview route, seeds, data loading, SEO and navigation are never generated. Generated files do not match the approved plan's file list. | `services/cms_generator_service.py`; `services/cms_planner_service.py` `_build_repo_change_plan` |

## High

| ID | Type | Finding | Where |
|----|------|---------|-------|
| H1 | Bug | Without a checkpointer or resumable checkpoint, approval returns 200, consumes the approval record and does nothing. | `services/cms_plan_orchestrator.py` |
| H2 | Bug | Draft title and SEO appear on the public endpoint at once; an Editor can change live metadata without publish permission. | `services/cms_runtime_service.py` `update_page_draft`, `get_public_page` |
| H3 | Bug | With Hostinger variables set, media gets a made-up CDN URL and `ready_for_hostinger_cdn` although nothing is uploaded. | `services/media_service.py` |
| H4 | Bug | Generated public renderer prints the component type name to visitors and ignores items, columns, background image and submit label. Dashboard hero ignores the background image. | `services/cms_generator_service.py` `_render_shared_block_tsx`; `frontend/src/features/cms/puck/SharedCmsComponents.tsx` |
| H5 | Bug | Generated Puck config is invalid TypeScript for prop names such as `aria-label`; boolean (radio) fields have no options. | `services/cms_generator_service.py` `_render_puck_config_tsx` |
| H6 | Bug | GitHub writer assumes `main`; can commit some files then fail on a conflict; retry on its own branch always conflicts; branch and commit SHA are not stored. | `services/github_writer_service.py`; `services/cms_generator_service.py` |
| H7 | Bug | Approval decisions and draft saves are check-then-write; concurrent requests can both pass. Page creation uses an upsert that can overwrite an existing page in a race. | `services/cms_plan_orchestrator.py`; `services/cms_runtime_service.py`; `database/repositories/cms_runtime_repository.py` |
| H8 | Bug | Runtime validation uses the latest plan of any status, so an unapproved or rejected plan changes which components and collections are allowed. | `services/cms_runtime_service.py` |
| H9 | Bug | Media registration does not check that the project belongs to the caller's organization. | `services/media_service.py` `register_media` |
| H11 | Missing | No public endpoint for navigation, settings, collections or media, and no public page renderer anywhere. | `api/v1/cms_runtime_routes.py` |
| H12 | Bug (Phase 1) | A Viewer can create projects and start agent workflows. | `api/v1/project_routes.py`, `api/v1/agent_routes.py` |
| H13 | Missing | Editor/preview components and generated website components are two separate implementations. | `frontend/src/features/cms/puck/`; `services/cms_generator_service.py` |

## Medium

| ID | Type | Finding | Where |
|----|------|---------|-------|
| M1 | Bug | Stored plan hash does not match stored plan content (thread id changes after hashing). | `services/cms_plan_orchestrator.py` |
| M2 | Bug | An older, superseded plan can still be approved. | `services/cms_plan_orchestrator.py` `submit_plan_approval` |
| M3 | Missing | "Request modifications" only handles `exclude_collections`; the UI sends only a comment, so nothing but the version changes. The previous version is overwritten. | `services/cms_planner_service.py` `apply_modifications` |
| M4 | Bug | Component props and nested `zones` are not validated; `javascript:` navigation links and duplicate slugs are accepted. | `services/cms_runtime_service.py` |
| M5 | Bug | Approve button in the approval queue returns 404 for CMS plan approvals. | `frontend/src/features/approvals/ApprovalQueue.tsx` |
| M6 | Missing | No API or UI to assign roles; every registered user is an Owner. | `services/token_service.py` |
| M7 | Bug | The CMS workspace disappears whenever the latest plan is not approved. | `frontend/src/features/cms/CMSWorkspace.tsx` |

## Low

| ID | Type | Finding |
|----|------|---------|
| L1 | Bug | Puck's own "Publish" button only saves a draft. |
| L2 | Bug | README and API description still describe Phase 1. |
| L3 | Bug | Version history lists at most 50 versions. |
