from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.configuration import ApplicationSettings, get_application_settings
from app.database.models import Project, VocalRecording, get_current_utc_timestamp
from app.database.session import get_database_session
from app.schemas.project_schemas import (
    AudioSegmentSummaryResponse,
    ProjectCreateRequest,
    ProjectDetailResponse,
    ProjectSummaryResponse,
    ProjectUpdateRequest,
    VocalRecordingDetailResponse,
    VocalRecordingSummaryResponse,
)
from app.services.audio_processing_service import AudioProcessingService
from app.services.segmentation_service import SegmentationService

projects_router = APIRouter(prefix="/api/projects", tags=["projects"])


def serialize_vocal_recording_summary(
    vocal_recording: VocalRecording,
) -> VocalRecordingSummaryResponse:
    return VocalRecordingSummaryResponse(
        id=vocal_recording.id,
        project_id=vocal_recording.project_id,
        title=vocal_recording.title,
        original_filename=vocal_recording.original_filename,
        original_audio_relative_path=vocal_recording.original_audio_relative_path,
        normalized_audio_relative_path=vocal_recording.normalized_audio_relative_path,
        original_sample_rate_hertz=vocal_recording.original_sample_rate_hertz,
        original_channel_count=vocal_recording.original_channel_count,
        original_subtype=vocal_recording.original_subtype,
        normalized_sample_rate_hertz=vocal_recording.normalized_sample_rate_hertz,
        normalized_channel_count=vocal_recording.normalized_channel_count,
        normalized_subtype=vocal_recording.normalized_subtype,
        duration_seconds=vocal_recording.duration_seconds,
        file_size_bytes=vocal_recording.file_size_bytes,
        raw_lyrics_text=vocal_recording.raw_lyrics_text,
        processing_status=vocal_recording.processing_status,
        audio_segment_count=len(vocal_recording.audio_segments),
        created_at=vocal_recording.created_at,
        updated_at=vocal_recording.updated_at,
    )


def serialize_vocal_recording_detail(
    vocal_recording: VocalRecording,
) -> VocalRecordingDetailResponse:
    summary = serialize_vocal_recording_summary(vocal_recording)
    segments = [
        AudioSegmentSummaryResponse.model_validate(audio_segment)
        for audio_segment in vocal_recording.audio_segments
    ]
    return VocalRecordingDetailResponse(
        **summary.model_dump(),
        audio_segments=segments,
    )


def serialize_project_summary(project: Project) -> ProjectSummaryResponse:
    audio_segment_count = sum(
        len(vocal_recording.audio_segments)
        for vocal_recording in project.vocal_recordings
    )
    return ProjectSummaryResponse(
        id=project.id,
        name=project.name,
        description=project.description,
        language_code=project.language_code,
        vocal_recording_count=len(project.vocal_recordings),
        audio_segment_count=audio_segment_count,
        created_at=project.created_at,
        updated_at=project.updated_at,
    )


def serialize_project_detail(project: Project) -> ProjectDetailResponse:
    summary = serialize_project_summary(project)
    recordings = [
        serialize_vocal_recording_summary(vocal_recording)
        for vocal_recording in project.vocal_recordings
    ]
    return ProjectDetailResponse(
        **summary.model_dump(),
        vocal_recordings=recordings,
    )


def fetch_project_with_recordings_or_raise(
    database_session: Session,
    project_id: int,
) -> Project:
    project_statement = (
        select(Project)
        .where(Project.id == project_id)
        .options(
            selectinload(Project.vocal_recordings).selectinload(
                VocalRecording.audio_segments
            )
        )
    )
    project = database_session.scalars(project_statement).first()
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project {project_id} was not found.",
        )
    return project


@projects_router.get("", response_model=list[ProjectSummaryResponse])
def list_projects(
    database_session: Annotated[Session, Depends(get_database_session)],
) -> list[ProjectSummaryResponse]:
    projects_statement = (
        select(Project)
        .options(
            selectinload(Project.vocal_recordings).selectinload(
                VocalRecording.audio_segments
            )
        )
        .order_by(Project.updated_at.desc(), Project.id.desc())
    )
    projects = list(database_session.scalars(projects_statement).all())
    return [serialize_project_summary(project) for project in projects]


@projects_router.post(
    "",
    response_model=ProjectSummaryResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_project(
    payload: ProjectCreateRequest,
    database_session: Annotated[Session, Depends(get_database_session)],
) -> ProjectSummaryResponse:
    cleaned_name = payload.name.strip()
    if not cleaned_name:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Project name cannot be blank.",
        )
    cleaned_description = (
        payload.description.strip()
        if payload.description is not None and payload.description.strip()
        else None
    )
    cleaned_language_code = payload.language_code.strip() or "tr"
    project = Project(
        name=cleaned_name,
        description=cleaned_description,
        language_code=cleaned_language_code,
    )
    database_session.add(project)
    database_session.commit()
    loaded_project = fetch_project_with_recordings_or_raise(database_session, project.id)
    return serialize_project_summary(loaded_project)


@projects_router.get("/{project_id}", response_model=ProjectDetailResponse)
def get_project_detail(
    project_id: int,
    database_session: Annotated[Session, Depends(get_database_session)],
) -> ProjectDetailResponse:
    project = fetch_project_with_recordings_or_raise(database_session, project_id)
    return serialize_project_detail(project)


@projects_router.patch("/{project_id}", response_model=ProjectDetailResponse)
def update_project(
    project_id: int,
    payload: ProjectUpdateRequest,
    database_session: Annotated[Session, Depends(get_database_session)],
) -> ProjectDetailResponse:
    project = fetch_project_with_recordings_or_raise(database_session, project_id)
    if payload.name is not None:
        cleaned_name = payload.name.strip()
        if not cleaned_name:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Project name cannot be blank.",
            )
        project.name = cleaned_name
    if payload.description is not None:
        project.description = payload.description.strip() or None
    project.updated_at = get_current_utc_timestamp()
    database_session.commit()
    reloaded_project = fetch_project_with_recordings_or_raise(database_session, project_id)
    return serialize_project_detail(reloaded_project)


@projects_router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(
    project_id: int,
    database_session: Annotated[Session, Depends(get_database_session)],
    application_settings: Annotated[
        ApplicationSettings,
        Depends(get_application_settings),
    ],
) -> Response:
    project = fetch_project_with_recordings_or_raise(database_session, project_id)
    audio_processing_service = AudioProcessingService(application_settings)
    segmentation_service = SegmentationService(application_settings)
    recording_cleanup_targets = [
        (vocal_recording.id, vocal_recording.original_audio_relative_path)
        for vocal_recording in project.vocal_recordings
    ]
    database_session.delete(project)
    database_session.commit()
    for vocal_recording_id, original_audio_relative_path in recording_cleanup_targets:
        audio_processing_service.delete_recording_directory(original_audio_relative_path)
        segmentation_service.delete_recording_segments_directory(
            project_id=project_id,
            vocal_recording_id=vocal_recording_id,
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
