# LGPSM – Agentic CMS Generator (Phase 1)

Autonomous, stateful AI-powered CMS generation platform built with **FastAPI**, **LangGraph**, **PyMongo Async**, **MongoDB Atlas**, and **Next.js + TypeScript + Tailwind CSS**.

> **Phase 1 Scope**: Foundation, backend architecture, MongoDB Atlas persistence, LangGraph orchestration with official MongoDB checkpointing, security controls, and frontend control plane shell. Website crawling, repository parsing, and CMS/Puck generation begin in Phase 2+.

## Quick Start (Windows PowerShell)

```powershell
.\scripts\setup.ps1
# Configure backend\.env (MONGODB_URI, JWT_SECRET, etc.)
cd backend
.\.venv\Scripts\python.exe scripts\initialize_database.py
..\scripts\start-backend.ps1
# In a second terminal:
.\scripts\start-frontend.ps1
```

## Documentation

- [Architecture](docs/architecture.md)
- [Database Schema](docs/database-schema.md)
- [API Documentation](docs/api-documentation.md)
- [Agent Workflow](docs/agent-workflow.md)
- [Development Setup](docs/development-setup.md)
