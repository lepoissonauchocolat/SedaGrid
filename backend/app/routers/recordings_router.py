from pathlib import Path
from typing import Annotated, Literal

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.configuration import ApplicationSettings, get_application_settings
from app.database.models import Project, VocalRecording, get_current_utc_timestamp
from app.database.session import get_database_session
from app.routers.projects_router import (
    fetch_project_with_recordings_or_raise,
    serialize_vocal_recording_detail,
    serialize_vocal_recording_summary,
)
from app.schemas.project_schemas import (
    VocalRecordingDetailResponse,
    VocalRecordingSummaryResponse,
    VocalRecordingUpdateRequest,
)
from app.services.audio_processing_service import (
    AudioProcessingError,
    AudioProcessingService,
)
from app.services.segmentation_service import SegmentationService

recordings_router = APIRouter(prefix="/api", tags=["recordings"])


def normalize_line_endings(raw_text: str) -> str:
    return raw_text.replace("\r\n", "\n").replace("\r", "\n").strip()


async def read_bounded_upload_bytes(
    upload_file: UploadFile,
    maximum_bytes: int,
    file_label: str,
) -> bytes:
    uploaded_bytes = await upload_file.read(maximum_bytes + 1)
    if len(uploaded_bytes) > maximum_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"{file_label} exceeds the maximum allowed size of {maximum_bytes} bytes.",
        )
    return uploaded_bytes


async def extract_lyrics_content(
    lyrics_text: str | None,
    lyrics_file: UploadFile | None,
    maximum_lyrics_bytes: int,
) -> str:
    if lyrics_file is not None and lyrics_file.filename:
        normalized_lyrics_name = lyrics_file.filename.replace("\\", "/")
        if Path(normalized_lyrics_name).suffix.lower() != ".txt":
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Lyrics file must have a .txt extension.",
            )
        raw_lyrics_bytes = await read_bounded_upload_bytes(
            upload_file=lyrics_file,
            maximum_bytes=maximum_lyrics_bytes,
            file_label="Lyrics file",
        )
        try:
            decoded_lyrics = raw_lyrics_bytes.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Lyrics file must be valid UTF-8 encoded text.",
            ) from error
        normalized_file_lyrics = normalize_line_endings(decoded_lyrics)
        if normalized_file_lyrics:
            return normalized_file_lyrics

    if lyrics_text is not None:
        if len(lyrics_text.encode("utf-8")) > maximum_lyrics_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=(
                    f"Lyrics text exceeds the maximum allowed size of "
                    f"{maximum_lyrics_bytes} bytes."
                ),
            )
        normalized_pasted_lyrics = normalize_line_endings(lyrics_text)
        if normalized_pasted_lyrics:
            return normalized_pasted_lyrics

    raise HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail="Song lyrics must be provided either as pasted text or a .txt file.",
    )


def fetch_recording_or_raise(
    database_session: Session,
    vocal_recording_id: int,
) -> VocalRecording:
    recording_statement = (
        select(VocalRecording)
        .where(VocalRecording.id == vocal_recording_id)
        .options(selectinload(VocalRecording.audio_segments))
    )
    vocal_recording = database_session.scalars(recording_statement).first()
    if vocal_recording is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Vocal recording {vocal_recording_id} was not found.",
        )
    return vocal_recording


@recordings_router.post(
    "/projects/{project_id}/recordings",
    response_model=VocalRecordingDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_vocal_recording(
    project_id: int,
    audio_file: Annotated[UploadFile, File(...)],
    database_session: Annotated[Session, Depends(get_database_session)],
    application_settings: Annotated[
        ApplicationSettings,
        Depends(get_application_settings),
    ],
    title: Annotated[str | None, Form()] = None,
    lyrics_text: Annotated[str | None, Form()] = None,
    lyrics_file: Annotated[UploadFile | None, File()] = None,
) -> VocalRecordingDetailResponse:
    project = database_session.get(Project, project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project {project_id} was not found.",
        )

    resolved_lyrics = await extract_lyrics_content(
        lyrics_text=lyrics_text,
        lyrics_file=lyrics_file,
        maximum_lyrics_bytes=application_settings.max_lyrics_upload_bytes,
    )
    raw_audio_bytes = await read_bounded_upload_bytes(
        upload_file=audio_file,
        maximum_bytes=application_settings.max_audio_upload_bytes,
        file_label="Audio file",
    )
    audio_processing_service = AudioProcessingService(application_settings)

    try:
        normalized_artifact = audio_processing_service.store_and_normalize_upload(
            project_id=project_id,
            original_filename=audio_file.filename,
            raw_audio_bytes=raw_audio_bytes,
        )
    except AudioProcessingError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from error

    resolved_title = (
        title.strip()
        if title is not None and title.strip()
        else Path(normalized_artifact.sanitized_original_filename).stem
    )

    vocal_recording = VocalRecording(
        project_id=project_id,
        title=resolved_title,
        original_filename=normalized_artifact.sanitized_original_filename,
        original_audio_relative_path=normalized_artifact.original_audio_relative_path,
        normalized_audio_relative_path=normalized_artifact.normalized_audio_relative_path,
        original_sample_rate_hertz=normalized_artifact.original_metadata.sample_rate_hertz,
        original_channel_count=normalized_artifact.original_metadata.channel_count,
        original_subtype=normalized_artifact.original_metadata.subtype,
        normalized_sample_rate_hertz=normalized_artifact.normalized_metadata.sample_rate_hertz,
        normalized_channel_count=normalized_artifact.normalized_metadata.channel_count,
        normalized_subtype=normalized_artifact.normalized_metadata.subtype,
        duration_seconds=normalized_artifact.normalized_metadata.duration_seconds,
        file_size_bytes=normalized_artifact.file_size_bytes,
        raw_lyrics_text=resolved_lyrics,
        processing_status="uploaded",
    )

    try:
        database_session.add(vocal_recording)
        project.updated_at = get_current_utc_timestamp()
        database_session.commit()
    except Exception:
        database_session.rollback()
        audio_processing_service.delete_recording_directory(
            normalized_artifact.original_audio_relative_path
        )
        raise

    loaded_recording = fetch_recording_or_raise(database_session, vocal_recording.id)
    return serialize_vocal_recording_detail(loaded_recording)


@recordings_router.get(
    "/projects/{project_id}/recordings",
    response_model=list[VocalRecordingSummaryResponse],
)
def list_project_vocal_recordings(
    project_id: int,
    database_session: Annotated[Session, Depends(get_database_session)],
) -> list[VocalRecordingSummaryResponse]:
    project = fetch_project_with_recordings_or_raise(database_session, project_id)
    return [
        serialize_vocal_recording_summary(vocal_recording)
        for vocal_recording in project.vocal_recordings
    ]


@recordings_router.get(
    "/recordings/{vocal_recording_id}",
    response_model=VocalRecordingDetailResponse,
)
def get_vocal_recording_detail(
    vocal_recording_id: int,
    database_session: Annotated[Session, Depends(get_database_session)],
) -> VocalRecordingDetailResponse:
    vocal_recording = fetch_recording_or_raise(database_session, vocal_recording_id)
    return serialize_vocal_recording_detail(vocal_recording)


@recordings_router.patch(
    "/recordings/{vocal_recording_id}",
    response_model=VocalRecordingDetailResponse,
)
def update_vocal_recording(
    vocal_recording_id: int,
    payload: VocalRecordingUpdateRequest,
    database_session: Annotated[Session, Depends(get_database_session)],
) -> VocalRecordingDetailResponse:
    vocal_recording = fetch_recording_or_raise(database_session, vocal_recording_id)
    if payload.title is not None:
        cleaned_title = payload.title.strip()
        if not cleaned_title:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Recording title cannot be blank.",
            )
        vocal_recording.title = cleaned_title
    if payload.raw_lyrics_text is not None:
        normalized_lyrics = normalize_line_endings(payload.raw_lyrics_text)
        if not normalized_lyrics:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Recording lyrics cannot be blank.",
            )
        vocal_recording.raw_lyrics_text = normalized_lyrics
    vocal_recording.updated_at = get_current_utc_timestamp()
    database_session.commit()
    reloaded_recording = fetch_recording_or_raise(database_session, vocal_recording_id)
    return serialize_vocal_recording_detail(reloaded_recording)


@recordings_router.delete(
    "/recordings/{vocal_recording_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_vocal_recording(
    vocal_recording_id: int,
    database_session: Annotated[Session, Depends(get_database_session)],
    application_settings: Annotated[
        ApplicationSettings,
        Depends(get_application_settings),
    ],
) -> Response:
    vocal_recording = fetch_recording_or_raise(database_session, vocal_recording_id)
    project_id = vocal_recording.project_id
    original_audio_relative_path = vocal_recording.original_audio_relative_path
    database_session.delete(vocal_recording)
    database_session.commit()
    audio_processing_service = AudioProcessingService(application_settings)
    audio_processing_service.delete_recording_directory(original_audio_relative_path)
    segmentation_service = SegmentationService(application_settings)
    segmentation_service.delete_recording_segments_directory(
        project_id=project_id,
        vocal_recording_id=vocal_recording_id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@recordings_router.get("/recordings/{vocal_recording_id}/audio")
def stream_vocal_recording_audio(
    vocal_recording_id: int,
    database_session: Annotated[Session, Depends(get_database_session)],
    application_settings: Annotated[
        ApplicationSettings,
        Depends(get_application_settings),
    ],
    variant: Annotated[Literal["normalized", "original"], Query()] = "normalized",
) -> FileResponse:
    vocal_recording = fetch_recording_or_raise(database_session, vocal_recording_id)
    selected_relative_path = (
        vocal_recording.normalized_audio_relative_path
        if variant == "normalized"
        else vocal_recording.original_audio_relative_path
    )
    audio_processing_service = AudioProcessingService(application_settings)
    try:
        audio_file_path = audio_processing_service.resolve_storage_file(
            selected_relative_path
        )
    except AudioProcessingError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        ) from error
    if not audio_file_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Stored audio file is missing on disk.",
        )
    download_filename = (
        f"{Path(vocal_recording.original_filename).stem}_{variant}.wav"
    )
    return FileResponse(
        path=audio_file_path,
        media_type="audio/wav",
        filename=download_filename,
    )
