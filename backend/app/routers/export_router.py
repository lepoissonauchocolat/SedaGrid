from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.configuration import ApplicationSettings, get_application_settings
from app.database.models import AudioSegment, Project, VocalRecording
from app.database.session import get_database_session
from app.routers.alignment_router import fetch_segment_with_annotations_or_raise
from app.schemas.export_schemas import (
    ProjectExportPreviewResponse,
    ProjectExportRequest,
    SegmentExportValidationResponse,
)
from app.services.export_service import (
    ExportService,
    ExportValidationError,
    serialize_praat_textgrid,
)

export_router = APIRouter(prefix="/api", tags=["export"])


def fetch_project_with_full_hierarchy_or_raise(
    database_session: Session,
    project_id: int,
) -> Project:
    project_statement = (
        select(Project)
        .where(Project.id == project_id)
        .options(
            selectinload(Project.vocal_recordings)
            .selectinload(VocalRecording.audio_segments)
            .selectinload(AudioSegment.word_annotations),
            selectinload(Project.vocal_recordings)
            .selectinload(VocalRecording.audio_segments)
            .selectinload(AudioSegment.phoneme_annotations),
        )
    )
    project = database_session.scalars(project_statement).first()
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project {project_id} was not found.",
        )
    return project


@export_router.get(
    "/projects/{project_id}/export/preview",
    response_model=ProjectExportPreviewResponse,
)
def preview_project_dataset_export(
    project_id: int,
    database_session: Annotated[Session, Depends(get_database_session)],
    application_settings: Annotated[
        ApplicationSettings,
        Depends(get_application_settings),
    ],
    include_all_segments: Annotated[bool, Query()] = False,
) -> ProjectExportPreviewResponse:
    project = fetch_project_with_full_hierarchy_or_raise(database_session, project_id)
    export_service = ExportService(application_settings)
    preview, _ = export_service.evaluate_project_export(
        project=project,
        include_all_segments=include_all_segments,
    )
    return ProjectExportPreviewResponse(
        project_id=preview.project_id,
        project_name=preview.project_name,
        include_all_segments=preview.include_all_segments,
        total_segment_count=preview.total_segment_count,
        approved_segment_count=preview.approved_segment_count,
        candidate_segment_count=preview.candidate_segment_count,
        valid_segment_count=preview.valid_segment_count,
        invalid_segment_count=preview.invalid_segment_count,
        can_export=preview.can_export,
        segment_reports=[
            SegmentExportValidationResponse(
                audio_segment_id=report.audio_segment_id,
                segment_name=report.segment_name,
                alignment_status=report.alignment_status,
                wav_duration_seconds=report.wav_duration_seconds,
                word_count=report.word_count,
                phoneme_count=report.phoneme_count,
                phoneme_duration_sum_seconds=report.phoneme_duration_sum_seconds,
                duration_drift_seconds=report.duration_drift_seconds,
                is_valid=report.is_valid,
                validation_errors=list(report.validation_errors),
            )
            for report in preview.segment_reports
        ],
    )


@export_router.post("/projects/{project_id}/export")
def download_project_dataset_export_zip(
    project_id: int,
    database_session: Annotated[Session, Depends(get_database_session)],
    application_settings: Annotated[
        ApplicationSettings,
        Depends(get_application_settings),
    ],
    payload: ProjectExportRequest | None = None,
) -> Response:
    request_options = payload or ProjectExportRequest()
    project = fetch_project_with_full_hierarchy_or_raise(database_session, project_id)
    export_service = ExportService(application_settings)
    try:
        zip_bytes, download_filename, exported_segment_count = (
            export_service.build_project_export_zip(
                project=project,
                export_format=request_options.export_format,
                include_all_segments=request_options.include_all_segments,
            )
        )
    except ExportValidationError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from error

    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{download_filename}"',
            "X-Exported-Segment-Count": str(exported_segment_count),
        },
    )


@export_router.get("/segments/{audio_segment_id}/textgrid")
def download_segment_textgrid(
    audio_segment_id: int,
    database_session: Annotated[Session, Depends(get_database_session)],
    application_settings: Annotated[
        ApplicationSettings,
        Depends(get_application_settings),
    ],
) -> Response:
    audio_segment = fetch_segment_with_annotations_or_raise(
        database_session,
        audio_segment_id,
    )
    export_service = ExportService(application_settings)
    report, bundle = export_service.validate_segment_for_export(
        audio_segment=audio_segment,
        used_export_names=set(),
    )
    if bundle is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="; ".join(report.validation_errors)
            or "Segment failed pre-export TextGrid validation.",
        )

    textgrid_content = serialize_praat_textgrid(
        wav_duration_seconds=bundle.wav_duration_seconds,
        word_intervals=bundle.word_intervals,
        phoneme_intervals=bundle.phoneme_intervals,
    )
    return Response(
        content=textgrid_content.encode("utf-8"),
        media_type="text/plain; charset=utf-8",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{bundle.export_segment_name}.TextGrid"'
            ),
        },
    )
