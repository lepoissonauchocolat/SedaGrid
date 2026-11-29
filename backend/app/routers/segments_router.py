from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.configuration import ApplicationSettings, get_application_settings
from app.database.models import AudioSegment, Project, get_current_utc_timestamp
from app.database.session import get_database_session
from app.routers.recordings_router import fetch_recording_or_raise
from app.schemas.project_schemas import AudioSegmentSummaryResponse
from app.schemas.segment_schemas import (
    AudioSegmentUpdateRequest,
    G2PConvertRequest,
    G2PConvertResponse,
    SegmentG2PResponse,
    SegmentRecordingRequest,
    SegmentRecordingResponse,
    WordPronunciationResponse,
)
from app.services.audio_processing_service import (
    AudioProcessingError,
    AudioProcessingService,
)
from app.services.segmentation_service import SegmentationError, SegmentationService
from app.services.turkish_g2p_service import (
    G2PConversionResult,
    TurkishG2PError,
    TurkishG2PService,
)

segments_router = APIRouter(prefix="/api", tags=["segments"])


def serialize_g2p_conversion(conversion: G2PConversionResult) -> G2PConvertResponse:
    return G2PConvertResponse(
        normalized_words=list(conversion.normalized_words),
        word_pronunciations=[
            WordPronunciationResponse(
                word=entry.word,
                phonemes=list(entry.phonemes),
                from_cache=entry.from_cache,
                is_out_of_vocabulary=entry.is_out_of_vocabulary,
            )
            for entry in conversion.word_pronunciations
        ],
        phoneme_sequence=conversion.phoneme_sequence,
        out_of_vocabulary_words=list(conversion.out_of_vocabulary_words),
        backend_name=conversion.backend_name,
        cache_hit_count=conversion.cache_hit_count,
        cache_miss_count=conversion.cache_miss_count,
    )


def fetch_segment_or_raise(
    database_session: Session,
    audio_segment_id: int,
) -> AudioSegment:
    audio_segment = database_session.get(AudioSegment, audio_segment_id)
    if audio_segment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Audio segment {audio_segment_id} was not found.",
        )
    return audio_segment


@segments_router.post(
    "/recordings/{vocal_recording_id}/segment",
    response_model=SegmentRecordingResponse,
)
def segment_vocal_recording(
    vocal_recording_id: int,
    database_session: Annotated[Session, Depends(get_database_session)],
    application_settings: Annotated[
        ApplicationSettings,
        Depends(get_application_settings),
    ],
    payload: SegmentRecordingRequest | None = None,
) -> SegmentRecordingResponse:
    request_options = payload or SegmentRecordingRequest()
    vocal_recording = fetch_recording_or_raise(database_session, vocal_recording_id)
    segmentation_service = SegmentationService(application_settings)

    try:
        generated_segments = segmentation_service.segment_vocal_recording(
            project_id=vocal_recording.project_id,
            vocal_recording_id=vocal_recording.id,
            recording_title=vocal_recording.title,
            normalized_audio_relative_path=vocal_recording.normalized_audio_relative_path,
            raw_lyrics_text=vocal_recording.raw_lyrics_text,
            min_segment_seconds=request_options.min_segment_seconds,
            max_segment_seconds=request_options.max_segment_seconds,
        )
    except (SegmentationError, AudioProcessingError) as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from error

    g2p_backend_used: str | None = None
    aggregated_out_of_vocabulary: list[str] = []
    segment_phoneme_sequences: list[str | None] = []

    if request_options.run_g2p:
        g2p_service = TurkishG2PService(application_settings)
        g2p_backend_used = g2p_service.g2p_backend.backend_name
        try:
            for generated_segment in generated_segments:
                conversion = g2p_service.convert_lyrics_to_phonemes(
                    generated_segment.lyric_text
                )
                segment_phoneme_sequences.append(conversion.phoneme_sequence or None)
                for oov_word in conversion.out_of_vocabulary_words:
                    if oov_word not in aggregated_out_of_vocabulary:
                        aggregated_out_of_vocabulary.append(oov_word)
        except TurkishG2PError as error:
            segmentation_service.delete_recording_segments_directory(
                project_id=vocal_recording.project_id,
                vocal_recording_id=vocal_recording.id,
            )
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(error),
            ) from error
    else:
        segment_phoneme_sequences = [None for _ in generated_segments]

    database_session.execute(
        delete(AudioSegment).where(AudioSegment.vocal_recording_id == vocal_recording.id)
    )

    persisted_segments: list[AudioSegment] = []
    for generated_segment, phoneme_sequence in zip(
        generated_segments,
        segment_phoneme_sequences,
        strict=True,
    ):
        audio_segment = AudioSegment(
            vocal_recording_id=vocal_recording.id,
            segment_name=generated_segment.segment_name,
            segment_index=generated_segment.segment_index,
            segment_audio_relative_path=generated_segment.segment_audio_relative_path,
            source_start_seconds=generated_segment.source_start_seconds,
            source_end_seconds=generated_segment.source_end_seconds,
            duration_seconds=generated_segment.duration_seconds,
            lyric_text=generated_segment.lyric_text,
            g2p_phoneme_sequence=phoneme_sequence,
            alignment_status="pending",
            requires_manual_review=generated_segment.requires_manual_review,
        )
        database_session.add(audio_segment)
        persisted_segments.append(audio_segment)

    current_timestamp = get_current_utc_timestamp()
    vocal_recording.processing_status = "segmented"
    vocal_recording.updated_at = current_timestamp
    parent_project = database_session.get(Project, vocal_recording.project_id)
    if parent_project is not None:
        parent_project.updated_at = current_timestamp
    database_session.commit()

    for audio_segment in persisted_segments:
        database_session.refresh(audio_segment)

    manual_review_count = sum(
        1 for audio_segment in persisted_segments if audio_segment.requires_manual_review
    )
    return SegmentRecordingResponse(
        vocal_recording_id=vocal_recording.id,
        processing_status=vocal_recording.processing_status,
        segments=[
            AudioSegmentSummaryResponse.model_validate(audio_segment)
            for audio_segment in persisted_segments
        ],
        g2p_backend_used=g2p_backend_used,
        out_of_vocabulary_words=aggregated_out_of_vocabulary,
        manual_review_segment_count=manual_review_count,
    )


@segments_router.get(
    "/recordings/{vocal_recording_id}/segments",
    response_model=list[AudioSegmentSummaryResponse],
)
def list_recording_segments(
    vocal_recording_id: int,
    database_session: Annotated[Session, Depends(get_database_session)],
) -> list[AudioSegmentSummaryResponse]:
    fetch_recording_or_raise(database_session, vocal_recording_id)
    segments_statement = (
        select(AudioSegment)
        .where(AudioSegment.vocal_recording_id == vocal_recording_id)
        .order_by(AudioSegment.segment_index.asc())
    )
    segments = list(database_session.scalars(segments_statement).all())
    return [
        AudioSegmentSummaryResponse.model_validate(audio_segment)
        for audio_segment in segments
    ]


@segments_router.patch(
    "/segments/{audio_segment_id}",
    response_model=AudioSegmentSummaryResponse,
)
def update_audio_segment(
    audio_segment_id: int,
    payload: AudioSegmentUpdateRequest,
    database_session: Annotated[Session, Depends(get_database_session)],
    application_settings: Annotated[
        ApplicationSettings,
        Depends(get_application_settings),
    ],
) -> AudioSegmentSummaryResponse:
    audio_segment = fetch_segment_or_raise(database_session, audio_segment_id)

    if payload.lyric_text is not None:
        cleaned_lyrics = payload.lyric_text.strip()
        if not cleaned_lyrics:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Segment lyrics cannot be blank.",
            )
        audio_segment.lyric_text = cleaned_lyrics

    if payload.recompute_g2p:
        g2p_service = TurkishG2PService(application_settings)
        try:
            conversion = g2p_service.convert_lyrics_to_phonemes(audio_segment.lyric_text)
        except TurkishG2PError as error:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(error),
            ) from error
        audio_segment.g2p_phoneme_sequence = conversion.phoneme_sequence or None
    elif payload.g2p_phoneme_sequence is not None:
        cleaned_phonemes = " ".join(payload.g2p_phoneme_sequence.split())
        audio_segment.g2p_phoneme_sequence = cleaned_phonemes or None

    if payload.requires_manual_review is not None:
        audio_segment.requires_manual_review = payload.requires_manual_review

    if payload.alignment_status is not None:
        audio_segment.alignment_status = payload.alignment_status

    audio_segment.updated_at = get_current_utc_timestamp()
    database_session.commit()
    database_session.refresh(audio_segment)
    return AudioSegmentSummaryResponse.model_validate(audio_segment)


@segments_router.post(
    "/segments/{audio_segment_id}/g2p",
    response_model=SegmentG2PResponse,
)
def recompute_segment_turkish_g2p(
    audio_segment_id: int,
    database_session: Annotated[Session, Depends(get_database_session)],
    application_settings: Annotated[
        ApplicationSettings,
        Depends(get_application_settings),
    ],
) -> SegmentG2PResponse:
    audio_segment = fetch_segment_or_raise(database_session, audio_segment_id)
    g2p_service = TurkishG2PService(application_settings)
    try:
        conversion = g2p_service.convert_lyrics_to_phonemes(audio_segment.lyric_text)
    except TurkishG2PError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(error),
        ) from error

    audio_segment.g2p_phoneme_sequence = conversion.phoneme_sequence or None
    audio_segment.updated_at = get_current_utc_timestamp()
    database_session.commit()
    database_session.refresh(audio_segment)

    return SegmentG2PResponse(
        segment=AudioSegmentSummaryResponse.model_validate(audio_segment),
        conversion=serialize_g2p_conversion(conversion),
    )


@segments_router.post("/g2p/convert", response_model=G2PConvertResponse)
def convert_turkish_text_to_phonemes(
    payload: G2PConvertRequest,
    application_settings: Annotated[
        ApplicationSettings,
        Depends(get_application_settings),
    ],
) -> G2PConvertResponse:
    g2p_service = TurkishG2PService(application_settings)
    try:
        conversion = g2p_service.convert_lyrics_to_phonemes(payload.text)
    except TurkishG2PError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(error),
        ) from error
    return serialize_g2p_conversion(conversion)


@segments_router.get("/segments/{audio_segment_id}/audio")
def stream_audio_segment(
    audio_segment_id: int,
    database_session: Annotated[Session, Depends(get_database_session)],
    application_settings: Annotated[
        ApplicationSettings,
        Depends(get_application_settings),
    ],
) -> FileResponse:
    audio_segment = fetch_segment_or_raise(database_session, audio_segment_id)
    audio_processing_service = AudioProcessingService(application_settings)
    try:
        segment_file_path = audio_processing_service.resolve_storage_file(
            audio_segment.segment_audio_relative_path
        )
    except AudioProcessingError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error),
        ) from error
    if not segment_file_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Stored audio segment file is missing on disk.",
        )
    return FileResponse(
        path=segment_file_path,
        media_type="audio/wav",
        filename=f"{audio_segment.segment_name}.wav",
    )
