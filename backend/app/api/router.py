"""Top-level API v1 router aggregation."""

from fastapi import APIRouter

from app.api.v1 import (
    agent_routes,
    analysis_routes,
    approval_routes,
    auth_routes,
    cms_plan_routes,
    cms_runtime_routes,
    health,
    project_routes,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth_routes.router)
api_router.include_router(project_routes.router)
api_router.include_router(agent_routes.router)
api_router.include_router(approval_routes.router)
api_router.include_router(analysis_routes.router)
api_router.include_router(cms_plan_routes.router)
api_router.include_router(cms_runtime_routes.router)
