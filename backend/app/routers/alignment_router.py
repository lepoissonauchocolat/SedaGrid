from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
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
    SaveSegmentAnnotationsRequest,
    SegmentAlignmentResponse,
    SegmentAnnotationsResponse,
    SpectrogramMetadataResponse,
)
from app.schemas.project_schemas import (
    AudioSegmentSummaryResponse,
    PhonemeAnnotationResponse,
    WordAnnotationResponse,
)
from app.services.audio_processing_service import (
    AudioProcessingError,
    AudioProcessingService,
)
from app.services.forced_alignment_service import (
    MINIMUM_INTERVAL_DURATION_SECONDS,
    ForcedAlignmentError,
    ForcedAlignmentService,
)
from app.services.spectrogram_service import (
    SpectrogramColorMap,
    SpectrogramGenerationError,
    SpectrogramService,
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


def validate_contiguous_tier_intervals(
    tier_name: str,
    interval_tuples: list[tuple[str, float, float]],
    segment_duration_seconds: float,
) -> list[tuple[str, float, float]]:
    if not interval_tuples:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"{tier_name} tier must contain at least one interval.",
        )

    contiguity_tolerance_seconds = 0.002
    if abs(interval_tuples[0][1] - 0.0) > contiguity_tolerance_seconds:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"{tier_name} tier must begin at 0.0 seconds.",
        )
    if abs(interval_tuples[-1][2] - segment_duration_seconds) > contiguity_tolerance_seconds:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"{tier_name} tier must end at segment duration "
                f"{segment_duration_seconds:.6f}s."
            ),
        )

    validated_intervals: list[tuple[str, float, float]] = []
    interval_count = len(interval_tuples)
    for index, (raw_label, start_seconds, end_seconds) in enumerate(interval_tuples):
        cleaned_label = raw_label.strip()
        if not cleaned_label:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"{tier_name} interval {index} label cannot be blank; use SP or AP.",
            )
        normalized_start = 0.0 if index == 0 else validated_intervals[index - 1][2]
        if index > 0 and abs(start_seconds - normalized_start) > contiguity_tolerance_seconds:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=(
                    f"{tier_name} tier has a gap or overlap between interval {index - 1} "
                    f"and interval {index}."
                ),
            )
        normalized_end = (
            segment_duration_seconds if index == interval_count - 1 else end_seconds
        )
        interval_duration = normalized_end - normalized_start
        if interval_duration < MINIMUM_INTERVAL_DURATION_SECONDS - 1e-6:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=(
                    f"{tier_name} interval {index} ({cleaned_label}) duration "
                    f"{interval_duration:.6f}s is below the minimum 0.005s."
                ),
            )
        validated_intervals.append((cleaned_label, normalized_start, normalized_end))

    return validated_intervals


@alignment_router.put(
    "/segments/{audio_segment_id}/annotations",
    response_model=SegmentAnnotationsResponse,
)
def save_segment_annotations(
    audio_segment_id: int,
    payload: SaveSegmentAnnotationsRequest,
    database_session: Annotated[Session, Depends(get_database_session)],
    application_settings: Annotated[
        ApplicationSettings,
        Depends(get_application_settings),
    ],
) -> SegmentAnnotationsResponse:
    audio_segment = fetch_segment_with_annotations_or_raise(
        database_session,
        audio_segment_id,
    )
    audio_processing_service = AudioProcessingService(application_settings)
    try:
        segment_audio_path = audio_processing_service.resolve_storage_file(
            audio_segment.segment_audio_relative_path
        )
        segment_duration_seconds = (
            audio_processing_service.inspect_wav_file(segment_audio_path).duration_seconds
            if segment_audio_path.is_file()
            else audio_segment.duration_seconds
        )
    except AudioProcessingError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from error

    validated_words = validate_contiguous_tier_intervals(
        tier_name="Words",
        interval_tuples=[
            (item.word_text, item.start_seconds, item.end_seconds)
            for item in payload.word_annotations
        ],
        segment_duration_seconds=segment_duration_seconds,
    )
    validated_phonemes = validate_contiguous_tier_intervals(
        tier_name="Phonemes",
        interval_tuples=[
            (item.phoneme_label, item.start_seconds, item.end_seconds)
            for item in payload.phoneme_annotations
        ],
        segment_duration_seconds=segment_duration_seconds,
    )

    database_session.execute(
        delete(WordAnnotation).where(WordAnnotation.audio_segment_id == audio_segment.id)
    )
    database_session.execute(
        delete(PhonemeAnnotation).where(
            PhonemeAnnotation.audio_segment_id == audio_segment.id
        )
    )

    for interval_index, (word_text, start_seconds, end_seconds) in enumerate(validated_words):
        database_session.add(
            WordAnnotation(
                audio_segment_id=audio_segment.id,
                interval_index=interval_index,
                word_text=word_text,
                start_seconds=start_seconds,
                end_seconds=end_seconds,
            )
        )

    for interval_index, (phoneme_label, start_seconds, end_seconds) in enumerate(
        validated_phonemes
    ):
        database_session.add(
            PhonemeAnnotation(
                audio_segment_id=audio_segment.id,
                interval_index=interval_index,
                phoneme_label=phoneme_label,
                start_seconds=start_seconds,
                end_seconds=end_seconds,
                phoneme_duration_seconds=end_seconds - start_seconds,
            )
        )

    current_timestamp = get_current_utc_timestamp()
    if payload.alignment_status is not None:
        audio_segment.alignment_status = payload.alignment_status
    elif audio_segment.alignment_status == "pending":
        audio_segment.alignment_status = "in_review"

    if payload.requires_manual_review is not None:
        audio_segment.requires_manual_review = payload.requires_manual_review
    elif payload.alignment_status == "approved":
        audio_segment.requires_manual_review = False

    audio_segment.updated_at = current_timestamp
    database_session.commit()
    database_session.expire_all()
    reloaded_segment = fetch_segment_with_annotations_or_raise(
        database_session,
        audio_segment.id,
    )
    return serialize_segment_annotations(reloaded_segment)


@alignment_router.get("/segments/{audio_segment_id}/spectrogram")
def get_segment_spectrogram_image(
    audio_segment_id: int,
    database_session: Annotated[Session, Depends(get_database_session)],
    application_settings: Annotated[
        ApplicationSettings,
        Depends(get_application_settings),
    ],
    fft_window_size: Annotated[int, Query(ge=128, le=4096)] = 1024,
    hop_length_samples: Annotated[int, Query(ge=32, le=2048)] = 256,
    dynamic_range_decibels: Annotated[float, Query(ge=20.0, le=120.0)] = 70.0,
    maximum_frequency_hertz: Annotated[float, Query(ge=500.0, le=22050.0)] = 8000.0,
    color_map: Annotated[SpectrogramColorMap, Query()] = "praat_grayscale",
) -> Response:
    audio_segment = fetch_segment_with_annotations_or_raise(
        database_session,
        audio_segment_id,
    )
    spectrogram_service = SpectrogramService(application_settings)
    try:
        artifact = spectrogram_service.render_segment_spectrogram(
            segment_audio_relative_path=audio_segment.segment_audio_relative_path,
            fft_window_size=fft_window_size,
            hop_length_samples=hop_length_samples,
            dynamic_range_decibels=dynamic_range_decibels,
            maximum_frequency_hertz=maximum_frequency_hertz,
            color_map=color_map,
        )
    except (SpectrogramGenerationError, AudioProcessingError) as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from error

    return Response(
        content=artifact.png_bytes,
        media_type="image/png",
        headers={
            "X-Segment-Duration-Seconds": f"{artifact.duration_seconds:.6f}",
            "X-Sample-Rate-Hertz": str(artifact.sample_rate_hertz),
            "X-Maximum-Frequency-Hertz": f"{artifact.maximum_frequency_hertz:.1f}",
            "Cache-Control": "private, max-age=300",
        },
    )


@alignment_router.get(
    "/segments/{audio_segment_id}/spectrogram/metadata",
    response_model=SpectrogramMetadataResponse,
)
def get_segment_spectrogram_metadata(
    audio_segment_id: int,
    database_session: Annotated[Session, Depends(get_database_session)],
    application_settings: Annotated[
        ApplicationSettings,
        Depends(get_application_settings),
    ],
    fft_window_size: Annotated[int, Query(ge=128, le=4096)] = 1024,
    hop_length_samples: Annotated[int, Query(ge=32, le=2048)] = 256,
    dynamic_range_decibels: Annotated[float, Query(ge=20.0, le=120.0)] = 70.0,
    maximum_frequency_hertz: Annotated[float, Query(ge=500.0, le=22050.0)] = 8000.0,
    color_map: Annotated[SpectrogramColorMap, Query()] = "praat_grayscale",
) -> SpectrogramMetadataResponse:
    audio_segment = fetch_segment_with_annotations_or_raise(
        database_session,
        audio_segment_id,
    )
    spectrogram_service = SpectrogramService(application_settings)
    try:
        artifact = spectrogram_service.render_segment_spectrogram(
            segment_audio_relative_path=audio_segment.segment_audio_relative_path,
            fft_window_size=fft_window_size,
            hop_length_samples=hop_length_samples,
            dynamic_range_decibels=dynamic_range_decibels,
            maximum_frequency_hertz=maximum_frequency_hertz,
            color_map=color_map,
        )
    except (SpectrogramGenerationError, AudioProcessingError) as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(error),
        ) from error

    return SpectrogramMetadataResponse(
        audio_segment_id=audio_segment.id,
        duration_seconds=artifact.duration_seconds,
        sample_rate_hertz=artifact.sample_rate_hertz,
        maximum_frequency_hertz=artifact.maximum_frequency_hertz,
        fft_window_size=artifact.fft_window_size,
        hop_length_samples=artifact.hop_length_samples,
        dynamic_range_decibels=artifact.dynamic_range_decibels,
        image_width_pixels=artifact.image_width_pixels,
        image_height_pixels=artifact.image_height_pixels,
    )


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
