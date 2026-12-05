# System Architecture (Phase 1, Phase 2 & Phase 3)

## Overview

LGPSM – Agentic CMS Generator is a stateful, tool-using AI orchestration platform built directly on the host operating system (no Docker or containers). Phase 1 establishes the FastAPI control plane, MongoDB Atlas persistence, LangGraph workflow engine, security boundaries, and SaaS dashboard. Phase 2 adds intelligent website analysis, sitemap/robots discovery, controlled Playwright crawling, evidence-based page classification, read-only GitHub repository understanding, and unified `SiteModel` synthesis. Phase 3 adds AI-driven website-specific CMS planning, bounded validation/repair, mandatory human approval gating, Puck visual editing, full-stack MongoDB CMS runtime APIs, Hostinger CDN media validation, and isolated GitHub branch integration.

## Core Components

1. **FastAPI Control Plane (`backend/app/api/`, `backend/app/main.py`)**
   - Versioned `/api/v1` REST endpoints for auth, projects, agent workflows, approvals, Phase 2 analyses (`/api/v1/analyses/*`), Phase 3 CMS planning (`/api/v1/cms/projects/{project_id}/plan`, `/api/v1/cms/plans/{cms_plan_id}/approval`), and Phase 3 runtime CMS operations (`/api/v1/cms/{project_id}/*`).
   - Lifespan-managed PyMongo Async connection pooling and LangGraph `MongoDBSaver` checkpointer initialization.

2. **LangGraph Orchestration Engine (`backend/app/graph/`)**
   - Parent workflow (`validate_input` -> `classify_input` -> `initialize_project` -> `initialize_thread` -> optional `check_repository_access` -> `initialize_analysis` -> `analysis_subgraph` -> `persist_state` -> `workflow_complete`).
   - Dedicated Phase 2 `analysis_subgraph` (`backend/app/graph/subgraphs/analysis_subgraph.py`) coordinating sitemap discovery, Playwright crawling, frontend/backend repository inspection, and `SiteModel` synthesis.
   - Dedicated Phase 3 `cms_planning_subgraph` (`backend/app/graph/subgraphs/cms_planning_subgraph.py`) coordinating `SiteModel` validation, website-specific `CMSPlan` generation & max-2 repair loop, version/hash-bound `interrupt()` approval gate, and post-approval Puck/TSX generation + isolated GitHub branch writes.
   - Official `langgraph-checkpoint-mongodb` (`MongoDBSaver`) persisting thread checkpoints to `agent_checkpoints` and `agent_checkpoint_writes`.

3. **Website Analysis & Playwright Crawler (`sitemap_service.py`, `crawler_service.py`, `browser_service.py`)**
   - `SitemapService` parses `robots.txt`, `sitemap.xml`, and sitemap index trees via `defusedxml` and `safe_fetch_with_redirect_validation`.
   - `ControlledBrowserService` drives Chromium with SSRF route interception, `accept_downloads=False`, navigation timeouts, resource blocking, DOM extraction (`dom_extractor.py`), and PNG screenshot capture.
   - `PageClassifierService` assigns evidence-backed `PageType` labels (`home`, `about`, `contact`, `product`, `service`, `category`, `blog_listing`, `blog_detail`, `landing`, `portfolio`, `pricing`, `faq`, or `custom`).

4. **Read-Only GitHub Repository Understanding & Isolated Branch Writer (`github_service.py`, `github_writer_service.py`)**
   - Read-only inspection scans Git Trees & Contents APIs within file/byte limits, blocking `.env*` and private keys.
   - Post-approval `GitHubWriterService` writes approved generated CMS files strictly to an isolated working branch (`lgpsm/cms-{cms_plan_id}-v{plan_version}`), enforcing base SHA lookup, conflict detection, path traversal protection, and protected branch guards (`main`/`master`/`prod`/`production`).

5. **Phase 3 CMS Planning, Puck Visual Editor & Runtime Backend**
   - `CMSPlannerService` + `CMSPlanValidator` derive Sections A–I strictly from the persisted `SiteModel`, validate deterministically and semantically (max 2 repairs), and bind approvals to exact `plan_version` and SHA-256 `plan_hash`.
   - `CMSGeneratorService` generates `@puckeditor/core` configs, unified `SharedCmsBlockRenderer.tsx`, `CmsPublishedPageView.tsx`, and initial `draft` page seeds.
   - `CMSRuntimeService` manages draft vs published page separation, immutable version snapshots/restoration, schema-validated collections, global settings, Hostinger CDN media metadata (`MediaService`), and server-side RBAC (`CMSPermission`).
   - Next.js Admin Workspace + `PuckVisualEditor` (`@puckeditor/core`) uses `SharedCmsComponents.tsx` identically for editing and draft previews.
