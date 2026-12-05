"""Phase 2 API endpoints for analysis inspection, discovered routes/pages, SiteModel, and retries."""

from typing import Any

from fastapi import APIRouter, Depends, Query

from app.api.deps import enforce_rate_limit, get_analysis_query_service, get_current_user
from app.schemas.analysis import AnalysisProgressResponse, RepositoryAnalysis
from app.schemas.response import APIResponse
from app.schemas.site_model import SiteModel
from app.services.analysis_query_service import AnalysisQueryService

router = APIRouter(prefix="/analyses", tags=["Phase 2 Analysis"])


@router.get(
    "/by-thread/{thread_id}",
    response_model=APIResponse[AnalysisProgressResponse | None],
)
async def get_analysis_by_thread(
    thread_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    service: AnalysisQueryService = Depends(get_analysis_query_service),
) -> APIResponse[AnalysisProgressResponse | None]:
    """Retrieve the latest Phase 2 analysis associated with a workflow thread."""
    result = await service.get_analysis_by_thread(thread_id, user=current_user)
    return APIResponse(data=result)


@router.get("/{analysis_id}", response_model=APIResponse[AnalysisProgressResponse])
async def get_analysis_status(
    analysis_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    service: AnalysisQueryService = Depends(get_analysis_query_service),
) -> APIResponse[AnalysisProgressResponse]:
    """Retrieve Phase 2 analysis progress, counters, and warnings."""
    result = await service.get_analysis(analysis_id, user=current_user)
    return APIResponse(data=result)


@router.get("/{analysis_id}/routes", response_model=APIResponse[dict[str, Any]])
async def list_analysis_routes(
    analysis_id: str,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    current_user: dict[str, Any] = Depends(get_current_user),
    service: AnalysisQueryService = Depends(get_analysis_query_service),
) -> APIResponse[dict[str, Any]]:
    """Retrieve paginated discovered routes and their crawl status."""
    data = await service.list_routes(analysis_id, user=current_user, skip=skip, limit=limit)
    return APIResponse(data=data)


@router.get("/{analysis_id}/pages", response_model=APIResponse[dict[str, Any]])
async def list_analysis_pages(
    analysis_id: str,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    current_user: dict[str, Any] = Depends(get_current_user),
    service: AnalysisQueryService = Depends(get_analysis_query_service),
) -> APIResponse[dict[str, Any]]:
    """Retrieve paginated crawled page structures and AI classifications."""
    data = await service.list_pages(analysis_id, user=current_user, skip=skip, limit=limit)
    return APIResponse(data=data)


@router.get("/{analysis_id}/repositories", response_model=APIResponse[list[RepositoryAnalysis]])
async def list_analysis_repositories(
    analysis_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    service: AnalysisQueryService = Depends(get_analysis_query_service),
) -> APIResponse[list[RepositoryAnalysis]]:
    """Retrieve read-only frontend/backend repository inspection findings."""
    data = await service.list_repositories(analysis_id, user=current_user)
    return APIResponse(data=data)


@router.get("/{analysis_id}/site-model", response_model=APIResponse[SiteModel])
async def get_site_model(
    analysis_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    service: AnalysisQueryService = Depends(get_analysis_query_service),
) -> APIResponse[SiteModel]:
    """Retrieve the unified Pydantic v2 SiteModel for Phase 3 consumption."""
    model = await service.get_site_model(analysis_id, user=current_user)
    return APIResponse(data=model)


@router.post(
    "/{analysis_id}/retry",
    response_model=APIResponse[AnalysisProgressResponse],
    dependencies=[Depends(enforce_rate_limit)],
)
async def retry_failed_analysis_tasks(
    analysis_id: str,
    current_user: dict[str, Any] = Depends(get_current_user),
    service: AnalysisQueryService = Depends(get_analysis_query_service),
) -> APIResponse[AnalysisProgressResponse]:
    """Retry failed crawl routes for an analysis and rebuild SiteModel."""
    updated = await service.retry_failed(analysis_id, user=current_user)
    return APIResponse(message="Failed analysis routes retried", data=updated)
