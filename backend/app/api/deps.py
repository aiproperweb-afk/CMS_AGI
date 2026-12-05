"""FastAPI dependency injection for authentication, rate limiting, and services."""

from typing import Any

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import Settings, get_settings
from app.core.exceptions import AuthenticationError
from app.core.security import rate_limiter
from app.database.mongodb import MongoDBManager, mongodb_manager
from app.database.repositories.analysis_repository import AnalysisRepository
from app.database.repositories.approval_repository import ApprovalRepository
from app.database.repositories.cms_plan_repository import CMSPlanRepository
from app.database.repositories.cms_runtime_repository import CMSRuntimeRepository
from app.database.repositories.project_repository import ProjectRepository
from app.database.repositories.site_model_repository import SiteModelRepository
from app.database.repositories.thread_repository import ThreadRepository
from app.database.repositories.user_repository import UserRepository
from app.services.agent_service import AgentService
from app.services.analysis_query_service import AnalysisQueryService
from app.services.approval_service import ApprovalService
from app.services.cms_plan_orchestrator import CMSPlanOrchestratorService
from app.services.cms_runtime_service import CMSRuntimeService
from app.services.media_service import MediaService
from app.services.project_service import ProjectService
from app.services.token_service import TokenService

bearer_scheme = HTTPBearer(auto_error=False)


def get_db_manager(request: Request) -> MongoDBManager:
    """Return the active MongoDBManager from app state or module singleton."""
    return getattr(request.app.state, "db_manager", mongodb_manager)


def get_app_settings(request: Request) -> Settings:
    """Return active application settings."""
    return getattr(request.app.state, "settings", get_settings())


def get_token_service(
    db: MongoDBManager = Depends(get_db_manager),
    settings: Settings = Depends(get_app_settings),
) -> TokenService:
    return TokenService(
        user_repo=UserRepository(db),
        thread_repo=ThreadRepository(db),
        settings=settings,
    )


def get_project_service(
    db: MongoDBManager = Depends(get_db_manager),
) -> ProjectService:
    return ProjectService(
        project_repo=ProjectRepository(db),
        thread_repo=ThreadRepository(db),
    )


def get_approval_service(
    db: MongoDBManager = Depends(get_db_manager),
) -> ApprovalService:
    return ApprovalService(
        approval_repo=ApprovalRepository(db),
        thread_repo=ThreadRepository(db),
    )


def get_analysis_query_service(
    request: Request,
    db: MongoDBManager = Depends(get_db_manager),
    settings: Settings = Depends(get_app_settings),
) -> AnalysisQueryService:
    override = getattr(request.app.state, "analysis_query_service", None)
    if override is not None:
        return override
    return AnalysisQueryService(
        analysis_repo=AnalysisRepository(db),
        site_model_repo=SiteModelRepository(db),
        thread_repo=ThreadRepository(db),
        settings=settings,
    )


def get_media_service(
    db: MongoDBManager = Depends(get_db_manager),
    settings: Settings = Depends(get_app_settings),
) -> MediaService:
    return MediaService(
        runtime_repo=CMSRuntimeRepository(db),
        thread_repo=ThreadRepository(db),
        settings=settings,
        project_repo=ProjectRepository(db),
    )


def get_cms_runtime_service(
    db: MongoDBManager = Depends(get_db_manager),
    media_service: MediaService = Depends(get_media_service),
) -> CMSRuntimeService:
    return CMSRuntimeService(
        runtime_repo=CMSRuntimeRepository(db),
        plan_repo=CMSPlanRepository(db),
        project_repo=ProjectRepository(db),
        thread_repo=ThreadRepository(db),
        media_service=media_service,
    )


def get_cms_plan_orchestrator(
    request: Request,
    db: MongoDBManager = Depends(get_db_manager),
    settings: Settings = Depends(get_app_settings),
) -> CMSPlanOrchestratorService:
    from app.graph.checkpointer import checkpointer_manager

    override = getattr(request.app.state, "cms_plan_orchestrator", None)
    if override is not None:
        return override
    cp_manager = getattr(request.app.state, "cp_manager", checkpointer_manager)
    saver = getattr(cp_manager, "_saver", None)
    return CMSPlanOrchestratorService(
        db_manager=db,
        checkpointer=saver,
        settings=settings,
    )


def get_agent_service(
    request: Request,
    db: MongoDBManager = Depends(get_db_manager),
    settings: Settings = Depends(get_app_settings),
    approval_service: ApprovalService = Depends(get_approval_service),
) -> AgentService:
    graph = getattr(request.app.state, "workflow_graph", None)
    if graph is None:
        from app.graph.builder import build_cms_workflow_graph
        from app.graph.checkpointer import checkpointer_manager

        cp_manager = getattr(request.app.state, "cp_manager", checkpointer_manager)
        graph = build_cms_workflow_graph(
            checkpointer=cp_manager.saver, db_manager=db, settings=settings
        )
        request.app.state.workflow_graph = graph

    return AgentService(
        graph=graph,
        thread_repo=ThreadRepository(db),
        project_repo=ProjectRepository(db),
        approval_service=approval_service,
        settings=settings,
    )


async def enforce_rate_limit(
    request: Request,
    settings: Settings = Depends(get_app_settings),
) -> None:
    """Apply per-IP/route sliding-window rate limiting."""
    client_host = request.client.host if request.client else "unknown"
    key = f"{client_host}:{request.url.path}"
    rate_limiter.check_rate_limit(key, max_requests=settings.rate_limit_requests_per_minute)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    token_service: TokenService = Depends(get_token_service),
) -> dict[str, Any]:
    """Authenticate Bearer JWT and resolve active user with organization context."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AuthenticationError("Missing or invalid Bearer authorization header")
    return await token_service.get_current_user_from_token(credentials.credentials)
