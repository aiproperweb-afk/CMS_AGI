"""Health check endpoint verifying application readiness and MongoDB Atlas connectivity."""

from fastapi import APIRouter, Depends

from app.api.deps import get_app_settings, get_db_manager
from app.core.config import Settings
from app.database.mongodb import MongoDBManager
from app.schemas.response import HealthResponse
from app.utils.serializers import utc_now

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthResponse)
async def health_check(
    db: MongoDBManager = Depends(get_db_manager),
    settings: Settings = Depends(get_app_settings),
) -> HealthResponse:
    """Return application health and live MongoDB Atlas ping status."""
    db_status = await db.health_check()
    is_healthy = bool(db_status.get("connected"))
    return HealthResponse(
        status="healthy" if is_healthy else "degraded",
        app_name=settings.app_name,
        environment=settings.app_env,
        database_connected=is_healthy,
        database_name=db_status.get("database") or settings.mongodb_database,
        database_latency_ms=db_status.get("latency_ms"),
        timestamp=utc_now(),
    )
