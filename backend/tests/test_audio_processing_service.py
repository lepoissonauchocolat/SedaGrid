from pathlib import Path

import pytest
import soundfile

from app.configuration import ApplicationSettings
from app.services.audio_processing_service import (
    AudioProcessingError,
    AudioProcessingService,
)
from tests.conftest import generate_sine_wave_wav_bytes


def test_store_and_normalize_converts_stereo_float_to_mono_pcm16_44100(
    isolated_application_settings: ApplicationSettings,
) -> None:
    audio_processing_service = AudioProcessingService(isolated_application_settings)
    original_wav_bytes = generate_sine_wave_wav_bytes(
        sample_rate_hertz=48000,
        duration_seconds=1.5,
        channel_count=2,
        subtype="FLOAT",
    )

    artifact = audio_processing_service.store_and_normalize_upload(
        project_id=7,
        original_filename="turkish_folk_vocal.wav",
        raw_audio_bytes=original_wav_bytes,
    )

    assert artifact.sanitized_original_filename == "turkish_folk_vocal.wav"
    assert artifact.original_metadata.sample_rate_hertz == 48000
    assert artifact.original_metadata.channel_count == 2
    assert artifact.original_metadata.subtype == "FLOAT"
    assert artifact.normalized_metadata.sample_rate_hertz == 44100
    assert artifact.normalized_metadata.channel_count == 1
    assert artifact.normalized_metadata.subtype == "PCM_16"
    assert abs(artifact.normalized_metadata.duration_seconds - 1.5) <= 0.005

    original_disk_path = audio_processing_service.resolve_storage_file(
        artifact.original_audio_relative_path
    )
    normalized_disk_path = audio_processing_service.resolve_storage_file(
        artifact.normalized_audio_relative_path
    )
    assert original_disk_path.read_bytes() == original_wav_bytes

    normalized_info = soundfile.info(str(normalized_disk_path))
    assert normalized_info.samplerate == 44100
    assert normalized_info.channels == 1
    assert normalized_info.subtype == "PCM_16"
    assert normalized_info.format == "WAV"


def test_store_and_normalize_rejects_non_wav_extension(
    isolated_application_settings: ApplicationSettings,
) -> None:
    audio_processing_service = AudioProcessingService(isolated_application_settings)
    with pytest.raises(AudioProcessingError, match=r"\.wav"):
        audio_processing_service.store_and_normalize_upload(
            project_id=1,
            original_filename="recording.mp3",
            raw_audio_bytes=b"fake-bytes",
        )


def test_store_and_normalize_cleans_up_directory_on_corrupt_wav(
    isolated_application_settings: ApplicationSettings,
) -> None:
    audio_processing_service = AudioProcessingService(isolated_application_settings)
    with pytest.raises(AudioProcessingError):
        audio_processing_service.store_and_normalize_upload(
            project_id=3,
            original_filename="corrupt.wav",
            raw_audio_bytes=b"not-a-valid-wav-header",
        )

    project_uploads_directory = (
        isolated_application_settings.get_uploads_directory() / "project_3"
    )
    remaining_entries = (
        list(project_uploads_directory.iterdir())
        if project_uploads_directory.exists()
        else []
    )
    assert remaining_entries == []


def test_resolve_storage_file_blocks_path_traversal(
    isolated_application_settings: ApplicationSettings,
) -> None:
    audio_processing_service = AudioProcessingService(isolated_application_settings)
    with pytest.raises(AudioProcessingError, match="escapes"):
        audio_processing_service.resolve_storage_file("../../etc/passwd")


def test_validate_wav_filename_strips_windows_separators_and_rejects_control_characters(
    isolated_application_settings: ApplicationSettings,
) -> None:
    audio_processing_service = AudioProcessingService(isolated_application_settings)
    assert (
        audio_processing_service.validate_wav_filename("..\\..\\nested\\vocal_take.wav")
        == "vocal_take.wav"
    )
    with pytest.raises(AudioProcessingError, match="control characters"):
        audio_processing_service.validate_wav_filename("bad\x00name.wav")


def test_delete_recording_directory_removes_files_safely(
    isolated_application_settings: ApplicationSettings,
) -> None:
    audio_processing_service = AudioProcessingService(isolated_application_settings)
    wav_bytes = generate_sine_wave_wav_bytes(
        sample_rate_hertz=22050,
        duration_seconds=0.5,
        channel_count=1,
        subtype="PCM_24",
    )
    artifact = audio_processing_service.store_and_normalize_upload(
        project_id=9,
        original_filename="sample.wav",
        raw_audio_bytes=wav_bytes,
    )
    original_disk_path: Path = audio_processing_service.resolve_storage_file(
        artifact.original_audio_relative_path
    )
    assert original_disk_path.exists()

    audio_processing_service.delete_recording_directory(
        artifact.original_audio_relative_path
    )
    assert not original_disk_path.parent.exists()
