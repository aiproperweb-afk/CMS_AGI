# System Architecture (Phase 1 & Phase 2)

## Overview

LGPSM – Agentic CMS Generator is a stateful, tool-using AI orchestration platform built directly on the host operating system (no Docker or containers). Phase 1 establishes the FastAPI control plane, MongoDB Atlas persistence, LangGraph workflow engine, security boundaries, and SaaS dashboard. Phase 2 adds intelligent website analysis, sitemap/robots discovery, controlled Playwright crawling, evidence-based page classification, read-only GitHub repository understanding, and unified `SiteModel` synthesis.

## Core Components

1. **FastAPI Control Plane (`backend/app/api/`, `backend/app/main.py`)**
   - Versioned `/api/v1` REST endpoints for auth, projects, agent workflows, approvals, and Phase 2 analysis inspection/retry (`/api/v1/analyses/*`).
   - Lifespan-managed PyMongo Async connection pooling and LangGraph `MongoDBSaver` checkpointer initialization.

2. **LangGraph Orchestration Engine (`backend/app/graph/`)**
   - Parent workflow (`validate_input` -> `classify_input` -> `initialize_project` -> `initialize_thread` -> optional `check_repository_access` -> `initialize_analysis` -> `analysis_subgraph` -> `persist_state` -> `workflow_complete`).
   - Dedicated Phase 2 `analysis_subgraph` (`backend/app/graph/subgraphs/analysis_subgraph.py`) coordinating sitemap discovery, Playwright crawling, frontend/backend repository inspection, and `SiteModel` synthesis.
   - Official `langgraph-checkpoint-mongodb` (`MongoDBSaver`) persisting thread checkpoints to `agent_checkpoints` and `agent_checkpoint_writes`.

3. **Website Analysis & Playwright Crawler (`sitemap_service.py`, `crawler_service.py`, `browser_service.py`)**
   - `SitemapService` parses `robots.txt`, `sitemap.xml`, and sitemap index trees via `defusedxml` and `safe_fetch_with_redirect_validation`.
   - `ControlledBrowserService` drives Chromium with SSRF route interception, `accept_downloads=False`, navigation timeouts, resource blocking, DOM extraction (`dom_extractor.py`), and PNG screenshot capture.
   - `PageClassifierService` assigns evidence-backed `PageType` labels (`home`, `about`, `contact`, `product`, `service`, `category`, `blog_listing`, `blog_detail`, `landing`, `portfolio`, `pricing`, `faq`, or `custom`).

4. **Read-Only GitHub Repository Understanding (`github_service.py`, `repo_reader.py`, `repo_analyzer_service.py`)**
   - Uses read-only GitHub Git Trees & Contents APIs within file count and byte limits, blocking `.env*` and private key files, and never executing repository scripts.
   - Extracts frontend stack/routing/components/props/tokens and backend language/framework/endpoints/models/auth strictly from file evidence.

5. **Unified `SiteModel` & MongoDB Atlas Persistence (`site_model_service.py`, `database/`)**
   - Exclusive MongoDB Atlas backend via `pymongo.AsyncMongoClient`.
   - Normalized Phase 2 collections (`site_analyses`, `site_models`, `site_routes`, `site_pages`, `repository_analyses`, `analysis_artifacts`) avoiding unbounded single-document growth.
