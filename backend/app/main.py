"""FastAPI application entrypoint for Lost & Found Detective."""

import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Literal

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from app.config import get_settings
from app.routes.admin import router as admin_router
from app.routes.claims import router as claims_router
from app.routes.internal import router as internal_router
from app.routes.items import router as items_router
from app.routes.matches import router as matches_router
from app.routes.notifications import router as notifications_router
from app.routes.profile import router as profile_router
from app.routes.sessions import router as sessions_router
from app.services.worker import run_worker_loop


class HealthResponse(BaseModel):
    """Response payload for GET /health (contains no secrets)."""

    status: Literal["ok"]
    service: str
    version: str
    environment: str
    timestamp: datetime


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Start restart-safe background matching job worker during app lifespan."""
    stop_event = asyncio.Event()
    worker_task = asyncio.create_task(run_worker_loop(stop_event))
    try:
        yield
    finally:
        stop_event.set()
        await worker_task


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        docs_url="/docs" if settings.app_env != "production" else None,
        redoc_url=None,
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @application.get("/health", response_model=HealthResponse, tags=["system"])
    def health_check() -> HealthResponse:
        """Liveness and basic service metadata endpoint."""
        return HealthResponse(
            status="ok",
            service="lost-and-found-detective-api",
            version=settings.app_version,
            environment=settings.app_env,
            timestamp=datetime.now(timezone.utc),
        )

    application.include_router(profile_router)
    application.include_router(items_router)
    application.include_router(matches_router)
    application.include_router(claims_router)
    application.include_router(sessions_router)
    application.include_router(notifications_router)
    application.include_router(admin_router)
    application.include_router(internal_router)

    return application


app = create_app()
