import numpy
import pytest
import soundfile

from app.configuration import ApplicationSettings
from app.services.audio_processing_service import AudioProcessingService
from app.services.segmentation_service import SegmentationError, SegmentationService
from app.utils.turkish_text_normalizer import tokenize_turkish_lyrics


def write_synthetic_phrase_wav(
    output_path: str,
    sample_rate_hertz: int,
    phrase_blueprint: list[tuple[float, float]],
) -> None:
    chunks: list[numpy.typing.NDArray[numpy.float64]] = []
    for duration_seconds, amplitude in phrase_blueprint:
        frame_count = int(round(duration_seconds * sample_rate_hertz))
        time_axis = numpy.linspace(0.0, duration_seconds, frame_count, endpoint=False)
        waveform = amplitude * numpy.sin(2.0 * numpy.pi * 220.0 * time_axis)
        chunks.append(waveform.astype(numpy.float64))
    combined_audio = numpy.concatenate(chunks)
    soundfile.write(
        file=output_path,
        data=combined_audio,
        samplerate=sample_rate_hertz,
        subtype="PCM_16",
        format="WAV",
    )


def test_segmentation_prefers_silence_gap_inside_10_to_15_second_window(
    isolated_application_settings: ApplicationSettings,
) -> None:
    uploads_directory = isolated_application_settings.get_uploads_directory()
    wav_path = uploads_directory / "two_phrases.wav"
    write_synthetic_phrase_wav(
        output_path=str(wav_path),
        sample_rate_hertz=44100,
        phrase_blueprint=[
            (12.0, 0.35),
            (0.8, 0.0),
            (12.2, 0.35),
        ],
    )
    lyrics_text = (
        "İstanbul akşamında yağmur çiselerken eski sokaklarda yürürüz\n"
        "Işıklar vurur derin boğaz sularına sessiz gemiler geçer"
    )
    expected_words = tokenize_turkish_lyrics(lyrics_text)

    segmentation_service = SegmentationService(isolated_application_settings)
    relative_audio_path = wav_path.relative_to(
        isolated_application_settings.get_storage_root_directory()
    ).as_posix()

    segments = segmentation_service.segment_vocal_recording(
        project_id=1,
        vocal_recording_id=10,
        recording_title="Boğaz Şarkısı",
        normalized_audio_relative_path=relative_audio_path,
        raw_lyrics_text=lyrics_text,
        min_segment_seconds=10.0,
        max_segment_seconds=15.0,
    )

    assert len(segments) == 2
    assert segments[0].source_start_seconds == pytest.approx(0.0, abs=1e-6)
    assert 12.0 <= segments[0].source_end_seconds <= 12.8
    assert segments[0].source_end_seconds == pytest.approx(
        segments[1].source_start_seconds,
        abs=1e-6,
    )
    assert segments[1].source_end_seconds == pytest.approx(25.0, abs=0.01)
    assert segments[0].requires_manual_review is False
    assert segments[1].requires_manual_review is False
    assert segments[0].segment_name == "bogaz_sarkisi_0001"
    assert segments[1].segment_name == "bogaz_sarkisi_0002"

    reconstructed_words: list[str] = []
    audio_service = AudioProcessingService(isolated_application_settings)
    for segment in segments:
        reconstructed_words.extend(segment.lyric_text.split())
        segment_wav_path = audio_service.resolve_storage_file(
            segment.segment_audio_relative_path
        )
        segment_info = soundfile.info(str(segment_wav_path))
        assert segment_info.samplerate == 44100
        assert segment_info.channels == 1
        assert segment_info.subtype == "PCM_16"
        assert abs(segment_info.duration - segment.duration_seconds) <= 0.002

    assert reconstructed_words == expected_words


def test_continuous_phrase_longer_than_max_flags_manual_review(
    isolated_application_settings: ApplicationSettings,
) -> None:
    uploads_directory = isolated_application_settings.get_uploads_directory()
    wav_path = uploads_directory / "continuous_phrase.wav"
    write_synthetic_phrase_wav(
        output_path=str(wav_path),
        sample_rate_hertz=44100,
        phrase_blueprint=[
            (13.2, 0.40),
            (0.2, 0.12),
            (12.6, 0.40),
        ],
    )
    lyrics_text = (
        "Bir iki üç dört beş altı yedi sekiz dokuz on "
        "onbir oniki onüç ondört onbeş onaltı onyedi onsekiz ondokuz yirmi"
    )
    expected_words = tokenize_turkish_lyrics(lyrics_text)

    segmentation_service = SegmentationService(isolated_application_settings)
    relative_audio_path = wav_path.relative_to(
        isolated_application_settings.get_storage_root_directory()
    ).as_posix()

    segments = segmentation_service.segment_vocal_recording(
        project_id=2,
        vocal_recording_id=20,
        recording_title="Kesintisiz Vokal",
        normalized_audio_relative_path=relative_audio_path,
        raw_lyrics_text=lyrics_text,
        min_segment_seconds=10.0,
        max_segment_seconds=15.0,
    )

    assert len(segments) == 2
    assert 10.0 <= segments[0].duration_seconds <= 15.0
    assert segments[0].requires_manual_review is True
    assert " ".join(segment.lyric_text for segment in segments).split() == expected_words


def test_short_recording_produces_single_segment_and_rejects_invalid_window(
    isolated_application_settings: ApplicationSettings,
) -> None:
    uploads_directory = isolated_application_settings.get_uploads_directory()
    wav_path = uploads_directory / "short_vocal.wav"
    write_synthetic_phrase_wav(
        output_path=str(wav_path),
        sample_rate_hertz=44100,
        phrase_blueprint=[(6.5, 0.3)],
    )
    relative_audio_path = wav_path.relative_to(
        isolated_application_settings.get_storage_root_directory()
    ).as_posix()

    segmentation_service = SegmentationService(isolated_application_settings)
    segments = segmentation_service.segment_vocal_recording(
        project_id=3,
        vocal_recording_id=30,
        recording_title="Kısa Deneme",
        normalized_audio_relative_path=relative_audio_path,
        raw_lyrics_text="Kısa bir şarkı cümlesi",
    )
    assert len(segments) == 1
    assert segments[0].requires_manual_review is False
    assert segments[0].duration_seconds == pytest.approx(6.5, abs=0.01)

    with pytest.raises(SegmentationError, match="Invalid segmentation window"):
        segmentation_service.segment_vocal_recording(
            project_id=3,
            vocal_recording_id=30,
            recording_title="Kısa Deneme",
            normalized_audio_relative_path=relative_audio_path,
            raw_lyrics_text="Kısa bir şarkı cümlesi",
            min_segment_seconds=16.0,
            max_segment_seconds=10.0,
        )
