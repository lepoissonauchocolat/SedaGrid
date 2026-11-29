from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.configuration import ApplicationSettings, get_application_settings
from app.routers import (
    alignment_router,
    export_router,
    health_router,
    projects_router,
    recordings_router,
    segments_router,
)


def mount_bundled_frontend_static_routes(
    fastapi_application: FastAPI,
    frontend_dist_directory: Path,
) -> None:
    resolved_dist_root = frontend_dist_directory.resolve()
    assets_directory = resolved_dist_root / "assets"
    if assets_directory.is_dir():
        fastapi_application.mount(
            "/assets",
            StaticFiles(directory=str(assets_directory)),
            name="frontend_assets",
        )

    index_html_file = resolved_dist_root / "index.html"

    @fastapi_application.get("/", include_in_schema=False)
    def serve_frontend_root() -> FileResponse:
        return FileResponse(path=index_html_file, media_type="text/html")

    @fastapi_application.get("/{requested_path:path}", include_in_schema=False)
    def serve_frontend_fallback(requested_path: str) -> FileResponse:
        if requested_path == "api" or requested_path.startswith("api/"):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="API endpoint was not found.",
            )
        candidate_file = (resolved_dist_root / requested_path).resolve()
        if candidate_file.is_relative_to(resolved_dist_root) and candidate_file.is_file():
            return FileResponse(path=candidate_file)
        return FileResponse(path=index_html_file, media_type="text/html")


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

    frontend_dist_directory = resolved_settings.get_frontend_dist_directory()
    if frontend_dist_directory is not None:
        mount_bundled_frontend_static_routes(
            fastapi_application=fastapi_application,
            frontend_dist_directory=frontend_dist_directory,
        )

    return fastapi_application


application = create_application()
app = application
