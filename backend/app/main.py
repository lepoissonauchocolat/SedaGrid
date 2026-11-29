from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.configuration import ApplicationSettings, get_application_settings
from app.routers import (
    alignment_router,
    export_router,
    health_router,
    projects_router,
    recordings_router,
    segments_router,
)


def create_application(
    application_settings: ApplicationSettings | None = None,
) -> FastAPI:
    resolved_settings = application_settings or get_application_settings()

    @asynccontextmanager
    async def application_lifespan(fastapi_application: FastAPI) -> AsyncIterator[None]:
        del fastapi_application
        resolved_settings.ensure_runtime_directories()
        yield

    fastapi_application = FastAPI(
        title="SedaGrid API",
        version="0.1.0",
        description="Local-first Turkish singing voice annotation and forced alignment API",
        lifespan=application_lifespan,
    )
    fastapi_application.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.get_cors_origin_list(),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Accept"],
        expose_headers=["Content-Disposition", "X-Exported-Segment-Count"],
    )
    fastapi_application.include_router(health_router)
    fastapi_application.include_router(projects_router)
    fastapi_application.include_router(recordings_router)
    fastapi_application.include_router(segments_router)
    fastapi_application.include_router(alignment_router)
    fastapi_application.include_router(export_router)
    return fastapi_application


application = create_application()
app = application
