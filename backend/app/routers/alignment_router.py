from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from app.configuration import ApplicationSettings, get_application_settings
from app.database.models import (
    AudioSegment,
    PhonemeAnnotation,
    Project,
    VocalRecording,
    WordAnnotation,
    get_current_utc_timestamp,
)
from app.database.session import get_database_session
from app.routers.recordings_router import fetch_recording_or_raise
from app.schemas.alignment_schemas import (
    AlignmentConfigurationResponse,
    AlignSegmentRequest,
    RecordingAlignmentResponse,
    SegmentAlignmentResponse,
    SegmentAnnotationsResponse,
)
from app.schemas.project_schemas import (
    AudioSegmentSummaryResponse,
    PhonemeAnnotationResponse,
    WordAnnotationResponse,
)
from app.services.audio_processing_service import AudioProcessingError
from app.services.forced_alignment_service import (
    ForcedAlignmentError,
    ForcedAlignmentService,
)
from app.services.turkish_g2p_service import TurkishG2PError, TurkishG2PService

alignment_router = APIRouter(prefix="/api", tags=["alignment"])

ALIGNED_SEGMENT_STATUSES = frozenset({"aligned", "in_review", "approved"})


def fetch_segment_with_annotations_or_raise(
    database_session: Session,
    audio_segment_id: int,
) -> AudioSegment:
    segment_statement = (
        select(AudioSegment)
        .where(AudioSegment.id == audio_segment_id)
        .options(
            selectinload(AudioSegment.word_annotations),
            selectinload(AudioSegment.phoneme_annotations),
        )
    )
    audio_segment = database_session.scalars(segment_statement).first()
    if audio_segment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Audio segment {audio_segment_id} was not found.",
        )
    return audio_segment


def serialize_segment_annotations(
    audio_segment: AudioSegment,
) -> SegmentAnnotationsResponse:
    return SegmentAnnotationsResponse(
        segment=AudioSegmentSummaryResponse.model_validate(audio_segment),
        word_annotations=[
            WordAnnotationResponse.model_validate(word_annotation)
            for word_annotation in audio_segment.word_annotations
        ],
        phoneme_annotations=[
            PhonemeAnnotationResponse.model_validate(phoneme_annotation)
            for phoneme_annotation in audio_segment.phoneme_annotations
        ],
    )


def execute_segment_alignment_and_persist(
    audio_segment: AudioSegment,
    recompute_g2p: bool,
    database_session: Session,
    application_settings: ApplicationSettings,
    alignment_service: ForcedAlignmentService,
) -> SegmentAlignmentResponse:
    if recompute_g2p or not audio_segment.g2p_phoneme_sequence:
        g2p_service = TurkishG2PService(application_settings)
        try:
            g2p_conversion = g2p_service.convert_lyrics_to_phonemes(
                audio_segment.lyric_text
            )
        except TurkishG2PError as error:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(error),
            ) from error
        audio_segment.g2p_phoneme_sequence = g2p_conversion.phoneme_sequence or None

    try:
        alignment_result = alignment_service.align_audio_segment(
            segment_name=audio_segment.segment_name,
            segment_audio_relative_path=audio_segment.segment_audio_relative_path,
            lyric_text=audio_segment.lyric_text,
            g2p_phoneme_sequence=audio_segment.g2p_phoneme_sequence,
        )
    except AudioProcessingError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from error
    except ForcedAlignmentError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(error),
        ) from error

    database_session.execute(
        delete(WordAnnotation).where(WordAnnotation.audio_segment_id == audio_segment.id)
    )
    database_session.execute(
        delete(PhonemeAnnotation).where(
            PhonemeAnnotation.audio_segment_id == audio_segment.id
        )
    )

    for word_interval in alignment_result.word_intervals:
        database_session.add(
            WordAnnotation(
                audio_segment_id=audio_segment.id,
                interval_index=word_interval.interval_index,
                word_text=word_interval.word_text,
                start_seconds=word_interval.start_seconds,
                end_seconds=word_interval.end_seconds,
            )
        )

    for phoneme_interval in alignment_result.phoneme_intervals:
        database_session.add(
            PhonemeAnnotation(
                audio_segment_id=audio_segment.id,
                interval_index=phoneme_interval.interval_index,
                phoneme_label=phoneme_interval.phoneme_label,
                start_seconds=phoneme_interval.start_seconds,
                end_seconds=phoneme_interval.end_seconds,
                phoneme_duration_seconds=phoneme_interval.phoneme_duration_seconds,
            )
        )

    current_timestamp = get_current_utc_timestamp()
    audio_segment.alignment_status = "aligned"
    audio_segment.updated_at = current_timestamp
    database_session.flush()

    parent_recording = database_session.get(
        VocalRecording,
        audio_segment.vocal_recording_id,
    )
    if parent_recording is not None:
        sibling_statuses = list(
            database_session.scalars(
                select(AudioSegment.alignment_status).where(
                    AudioSegment.vocal_recording_id == parent_recording.id
                )
            ).all()
        )
        if sibling_statuses and all(
            sibling_status in ALIGNED_SEGMENT_STATUSES
            for sibling_status in sibling_statuses
        ):
            parent_recording.processing_status = "aligned"
        parent_recording.updated_at = current_timestamp
        parent_project = database_session.get(Project, parent_recording.project_id)
        if parent_project is not None:
            parent_project.updated_at = current_timestamp

    database_session.commit()
    database_session.expire_all()
    reloaded_segment = fetch_segment_with_annotations_or_raise(
        database_session,
        audio_segment.id,
    )
    serialized_annotations = serialize_segment_annotations(reloaded_segment)

    return SegmentAlignmentResponse(
        segment=serialized_annotations.segment,
        word_annotations=serialized_annotations.word_annotations,
        phoneme_annotations=serialized_annotations.phoneme_annotations,
        backend_name=alignment_result.backend_name,
        checkpoint_name=alignment_result.checkpoint_name,
        device_used=alignment_result.device_used,
    )


@alignment_router.get(
    "/alignment/configuration",
    response_model=AlignmentConfigurationResponse,
)
def get_alignment_configuration(
    application_settings: Annotated[
        ApplicationSettings,
        Depends(get_application_settings),
    ],
) -> AlignmentConfigurationResponse:
    checkpoint_file = application_settings.get_sofa_checkpoint_file()
    dictionary_file = application_settings.get_sofa_dictionary_file()
    repo_directory = application_settings.get_sofa_repo_directory()
    return AlignmentConfigurationResponse(
        backend_name="mock" if application_settings.sofa_use_mock else "sofa",
        sofa_use_mock=application_settings.sofa_use_mock,
        sofa_language_config=application_settings.sofa_language_config,
        sofa_output_format=application_settings.sofa_output_format,
        sofa_device=application_settings.sofa_device,
        sofa_checkpoint_filename=(
            "mock_sofa_aligner"
            if application_settings.sofa_use_mock
            else checkpoint_file.name
        ),
        sofa_checkpoint_exists=checkpoint_file.is_file(),
        sofa_dictionary_exists=dictionary_file.is_file(),
        sofa_repo_exists=(repo_directory / "infer.py").is_file(),
    )


@alignment_router.get(
    "/segments/{audio_segment_id}/annotations",
    response_model=SegmentAnnotationsResponse,
)
def get_segment_annotations(
    audio_segment_id: int,
    database_session: Annotated[Session, Depends(get_database_session)],
) -> SegmentAnnotationsResponse:
    audio_segment = fetch_segment_with_annotations_or_raise(
        database_session,
        audio_segment_id,
    )
    return serialize_segment_annotations(audio_segment)


@alignment_router.post(
    "/segments/{audio_segment_id}/align",
    response_model=SegmentAlignmentResponse,
)
def align_single_segment(
    audio_segment_id: int,
    database_session: Annotated[Session, Depends(get_database_session)],
    application_settings: Annotated[
        ApplicationSettings,
        Depends(get_application_settings),
    ],
    payload: AlignSegmentRequest | None = None,
) -> SegmentAlignmentResponse:
    request_options = payload or AlignSegmentRequest()
    audio_segment = fetch_segment_with_annotations_or_raise(
        database_session,
        audio_segment_id,
    )
    alignment_service = ForcedAlignmentService(application_settings)
    return execute_segment_alignment_and_persist(
        audio_segment=audio_segment,
        recompute_g2p=request_options.recompute_g2p,
        database_session=database_session,
        application_settings=application_settings,
        alignment_service=alignment_service,
    )


@alignment_router.post(
    "/recordings/{vocal_recording_id}/align",
    response_model=RecordingAlignmentResponse,
)
def align_all_recording_segments(
    vocal_recording_id: int,
    database_session: Annotated[Session, Depends(get_database_session)],
    application_settings: Annotated[
        ApplicationSettings,
        Depends(get_application_settings),
    ],
    payload: AlignSegmentRequest | None = None,
) -> RecordingAlignmentResponse:
    request_options = payload or AlignSegmentRequest()
    vocal_recording = fetch_recording_or_raise(database_session, vocal_recording_id)
    if not vocal_recording.audio_segments:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Vocal recording has no audio segments to align. Segment the recording first.",
        )

    alignment_service = ForcedAlignmentService(application_settings)
    segment_results: list[SegmentAlignmentResponse] = []
    for audio_segment in vocal_recording.audio_segments:
        alignment_response = execute_segment_alignment_and_persist(
            audio_segment=audio_segment,
            recompute_g2p=request_options.recompute_g2p,
            database_session=database_session,
            application_settings=application_settings,
            alignment_service=alignment_service,
        )
        segment_results.append(alignment_response)

    refreshed_recording = fetch_recording_or_raise(database_session, vocal_recording_id)
    first_result = segment_results[0]
    return RecordingAlignmentResponse(
        vocal_recording_id=refreshed_recording.id,
        processing_status=refreshed_recording.processing_status,
        aligned_segment_count=len(segment_results),
        backend_name=first_result.backend_name,
        checkpoint_name=first_result.checkpoint_name,
        device_used=first_result.device_used,
        results=segment_results,
    )
