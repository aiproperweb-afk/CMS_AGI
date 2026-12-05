"""FastAPI application entrypoint, lifespan management, and exception handlers."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.core.exceptions import AppException
from app.core.logging import configure_logging, get_logger
from app.database.mongodb import MongoDBManager, mongodb_manager
from app.graph.builder import build_cms_workflow_graph
from app.graph.checkpointer import CheckpointerManager, checkpointer_manager
from app.schemas.response import ErrorDetail, ErrorResponse

logger = get_logger(__name__)


def create_app(
    *,
    settings: Settings | None = None,
    db_manager: MongoDBManager | None = None,
    cp_manager: CheckpointerManager | None = None,
) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    cfg = settings or get_settings()
    active_db = db_manager or mongodb_manager
    active_cp = cp_manager or checkpointer_manager

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        configure_logging("DEBUG" if cfg.debug else "INFO")
        app.state.settings = cfg
        app.state.db_manager = active_db
        app.state.cp_manager = active_cp

        if not active_db.is_connected and cfg.mongodb_uri:
            try:
                await active_db.connect(cfg)
            except Exception as exc:
                logger.error(
                    "MongoDB Atlas startup connection failed",
                    extra={"extra_fields": {"error": str(exc)}},
                )
        elif not cfg.mongodb_uri:
            logger.warning("MONGODB_URI is not set; database-backed endpoints will be unavailable.")

        try:
            saver = getattr(app.state, "saver_override", None)
            if saver is not None:
                active_cp.initialize(cfg, saver_override=saver)
                app.state.workflow_graph = build_cms_workflow_graph(
                    checkpointer=saver, db_manager=active_db, settings=cfg
                )
            elif cfg.mongodb_uri:
                cp_saver = active_cp.initialize(cfg)
                app.state.workflow_graph = build_cms_workflow_graph(
                    checkpointer=cp_saver, db_manager=active_db, settings=cfg
                )
        except Exception as exc:
            logger.error(
                "LangGraph MongoDB checkpointer initialization failed",
                extra={"extra_fields": {"error": str(exc)}},
            )

        yield

        await active_db.close()
        active_cp.close()

    app = FastAPI(
        title=cfg.app_name,
        version="0.1.0",
        description="Phase 1 Foundation: Stateful LangGraph orchestration and MongoDB Atlas persistence.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(AppException)
    async def handle_app_exception(_request: Request, exc: AppException) -> JSONResponse:
        body = ErrorResponse(
            error=ErrorDetail(
                code=exc.error_code,
                message=exc.message,
                details=exc.details,
            )
        )
        return JSONResponse(status_code=exc.status_code, content=body.model_dump())

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        sanitized_errors = [
            {"loc": err.get("loc"), "msg": err.get("msg"), "type": err.get("type")}
            for err in exc.errors()
        ]
        body = ErrorResponse(
            error=ErrorDetail(
                code="REQUEST_VALIDATION_ERROR",
                message="Input validation failed",
                details={"errors": sanitized_errors},
            )
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=body.model_dump(),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled server exception", exc_info=exc)
        body = ErrorResponse(
            error=ErrorDetail(
                code="INTERNAL_SERVER_ERROR",
                message="An unexpected internal error occurred.",
            )
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=body.model_dump(),
        )

    app.include_router(api_router, prefix=cfg.api_v1_prefix)
    return app


app = create_app()
