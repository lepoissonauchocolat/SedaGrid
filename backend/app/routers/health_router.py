from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.configuration import ApplicationSettings, get_application_settings
from app.database.session import get_database_session
from app.schemas.project_schemas import HealthStatusResponse

health_router = APIRouter(prefix="/api", tags=["health"])


@health_router.get("/health", response_model=HealthStatusResponse)
def check_service_health(
    database_session: Annotated[Session, Depends(get_database_session)],
    application_settings: Annotated[
        ApplicationSettings,
        Depends(get_application_settings),
    ],
) -> HealthStatusResponse:
    database_session.execute(text("SELECT 1"))
    storage_ready = application_settings.get_storage_root_directory().exists()
    return HealthStatusResponse(
        status="healthy",
        database_connected=True,
        target_sample_rate_hertz=application_settings.target_sample_rate_hertz,
        storage_root_ready=storage_ready,
    )
