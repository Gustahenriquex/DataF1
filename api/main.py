"""FastAPI application entry point for F1 Intelligence 2.0."""

from __future__ import annotations

import logging
import time

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from api.dependencies import get_app_settings, get_warehouse_service
from api.routers import intelligence, warehouse
from api.schemas import HealthResponse
from f1_intelligence import __version__
from f1_intelligence.config import Settings, get_settings
from f1_intelligence.exceptions import (
    DatabaseUnavailableError,
    DataNotFoundError,
    ModelNotAvailableError,
)
from f1_intelligence.services import WarehouseService

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    """Construct and configure the FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title="F1 Intelligence 2.0 API",
        description=(
            "Strategic Formula 1 analytics, ML inference, Monte Carlo strategy simulation, "
            "and tool-grounded AI Race Engineer API."
        ),
        version=__version__,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.api_cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def log_requests(request: Request, call_next):  # type: ignore[no-untyped-def]
        start = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        logger.info(
            "http_request method=%s path=%s status=%s duration_ms=%.1f",
            request.method,
            request.url.path,
            response.status_code,
            elapsed_ms,
        )
        return response

    @app.exception_handler(DataNotFoundError)
    async def handle_not_found(_request: Request, exc: DataNotFoundError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": exc.message})

    @app.exception_handler(ValueError)
    async def handle_value_error(_request: Request, exc: ValueError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.exception_handler(ModelNotAvailableError)
    async def handle_model_unavailable(
        _request: Request, exc: ModelNotAvailableError
    ) -> JSONResponse:
        return JSONResponse(status_code=503, content={"detail": exc.message})

    @app.exception_handler(DatabaseUnavailableError)
    async def handle_db_unavailable(
        _request: Request, exc: DatabaseUnavailableError
    ) -> JSONResponse:
        return JSONResponse(status_code=503, content={"detail": exc.message})

    @app.get("/health", response_model=HealthResponse, tags=["health"])
    def health_check(
        cfg: Settings = Depends(get_app_settings),
        service: WarehouseService = Depends(get_warehouse_service),
    ) -> HealthResponse:
        db_ok = True
        try:
            service.list_seasons()
        except Exception:
            db_ok = False
        return HealthResponse(status="ok", env=cfg.env, database_connected=db_ok)

    app.include_router(warehouse.router)
    app.include_router(intelligence.router)
    return app


app = create_app()
