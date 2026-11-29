import struct

import pytest
from fastapi.testclient import TestClient

from app.configuration import ApplicationSettings
from app.services.spectrogram_service import (
    SpectrogramGenerationError,
    SpectrogramService,
)
from tests.test_forced_alignment_service import write_padded_vocal_wav
from tests.test_segments_api import generate_two_phrase_wav_bytes


def decode_png_dimensions(png_bytes: bytes) -> tuple[int, int]:
    assert png_bytes.startswith(b"\x89PNG\r\n\x1a\n")
    assert png_bytes[12:16] == b"IHDR"
    width, height = struct.unpack(">II", png_bytes[16:24])
    return int(width), int(height)


def test_spectrogram_service_renders_valid_png_for_both_palettes(
    isolated_application_settings: ApplicationSettings,
) -> None:
    wav_path = isolated_application_settings.get_segments_directory() / "spec_test.wav"
    write_padded_vocal_wav(wav_path)
    spectrogram_service = SpectrogramService(isolated_application_settings)

    grayscale_artifact = spectrogram_service.render_spectrogram_from_path(
        audio_file_path=wav_path,
        fft_window_size=1024,
        hop_length_samples=256,
        dynamic_range_decibels=65.0,
        maximum_frequency_hertz=8000.0,
        color_map="praat_grayscale",
    )
    width_gray, height_gray = decode_png_dimensions(grayscale_artifact.png_bytes)
    assert width_gray == grayscale_artifact.image_width_pixels
    assert height_gray == grayscale_artifact.image_height_pixels
    assert width_gray > 100
    assert height_gray > 50
    assert grayscale_artifact.maximum_frequency_hertz == 8000.0

    magma_artifact = spectrogram_service.render_spectrogram_from_path(
        audio_file_path=wav_path,
        fft_window_size=512,
        hop_length_samples=128,
        dynamic_range_decibels=80.0,
        maximum_frequency_hertz=5000.0,
        color_map="magma",
    )
    width_magma, height_magma = decode_png_dimensions(magma_artifact.png_bytes)
    assert width_magma == magma_artifact.image_width_pixels
    assert height_magma == magma_artifact.image_height_pixels
    assert magma_artifact.png_bytes != grayscale_artifact.png_bytes


def test_spectrogram_service_rejects_invalid_parameters(
    isolated_application_settings: ApplicationSettings,
) -> None:
    wav_path = isolated_application_settings.get_segments_directory() / "spec_bad.wav"
    write_padded_vocal_wav(wav_path)
    spectrogram_service = SpectrogramService(isolated_application_settings)

    with pytest.raises(SpectrogramGenerationError, match="hop_length_samples"):
        spectrogram_service.render_spectrogram_from_path(
            audio_file_path=wav_path,
            fft_window_size=512,
            hop_length_samples=1024,
        )

    with pytest.raises(SpectrogramGenerationError, match="dynamic_range_decibels"):
        spectrogram_service.render_spectrogram_from_path(
            audio_file_path=wav_path,
            dynamic_range_decibels=10.0,
        )


def test_spectrogram_endpoints_and_manual_annotation_save_and_approve(
    api_client: TestClient,
) -> None:
    project_response = api_client.post(
        "/api/projects",
        json={"name": "Praat Editör Testi", "language_code": "tr"},
    )
    project_id = project_response.json()["id"]

    wav_bytes = generate_two_phrase_wav_bytes()
    upload_response = api_client.post(
        f"/api/projects/{project_id}/recordings",
        data={
            "title": "Editör Kaydı",
            "lyrics_text": "İstanbul akşamında yağmur\nIşıklar vurur boğaza",
        },
        files={"audio_file": ("editor_kaydi.wav", wav_bytes, "audio/wav")},
    )
    recording_id = upload_response.json()["id"]

    segment_response = api_client.post(
        f"/api/recordings/{recording_id}/segment",
        json={"min_segment_seconds": 10.0, "max_segment_seconds": 15.0, "run_g2p": True},
    )
    first_segment = segment_response.json()["segments"][0]
    segment_id = first_segment["id"]
    segment_duration = float(first_segment["duration_seconds"])

    image_response = api_client.get(
        f"/api/segments/{segment_id}/spectrogram",
        params={
            "fft_window_size": 1024,
            "hop_length_samples": 256,
            "dynamic_range_decibels": 70.0,
            "maximum_frequency_hertz": 8000.0,
            "color_map": "magma",
        },
    )
    assert image_response.status_code == 200
    assert image_response.headers["content-type"] == "image/png"
    png_width, png_height = decode_png_dimensions(image_response.content)
    assert png_width > 50 and png_height > 50

    metadata_response = api_client.get(
        f"/api/segments/{segment_id}/spectrogram/metadata",
        params={"fft_window_size": 1024, "hop_length_samples": 256},
    )
    assert metadata_response.status_code == 200
    metadata_payload = metadata_response.json()
    assert metadata_payload["image_width_pixels"] == png_width
    assert metadata_payload["image_height_pixels"] == png_height

    save_response = api_client.put(
        f"/api/segments/{segment_id}/annotations",
        json={
            "word_annotations": [
                {"word_text": "SP", "start_seconds": 0.0, "end_seconds": 0.25},
                {
                    "word_text": "istanbul",
                    "start_seconds": 0.25,
                    "end_seconds": segment_duration - 0.25,
                },
                {
                    "word_text": "AP",
                    "start_seconds": segment_duration - 0.25,
                    "end_seconds": segment_duration,
                },
            ],
            "phoneme_annotations": [
                {"phoneme_label": "SP", "start_seconds": 0.0, "end_seconds": 0.25},
                {"phoneme_label": "i", "start_seconds": 0.25, "end_seconds": 2.5},
                {
                    "phoneme_label": "s",
                    "start_seconds": 2.5,
                    "end_seconds": segment_duration - 0.25,
                },
                {
                    "phoneme_label": "AP",
                    "start_seconds": segment_duration - 0.25,
                    "end_seconds": segment_duration,
                },
            ],
            "alignment_status": "approved",
        },
    )
    assert save_response.status_code == 200
    saved_payload = save_response.json()
    assert saved_payload["segment"]["alignment_status"] == "approved"
    assert saved_payload["segment"]["requires_manual_review"] is False
    assert [item["phoneme_label"] for item in saved_payload["phoneme_annotations"]] == [
        "SP",
        "i",
        "s",
        "AP",
    ]

    gap_rejected_response = api_client.put(
        f"/api/segments/{segment_id}/annotations",
        json={
            "word_annotations": [
                {"word_text": "SP", "start_seconds": 0.0, "end_seconds": segment_duration}
            ],
            "phoneme_annotations": [
                {"phoneme_label": "SP", "start_seconds": 0.0, "end_seconds": 1.0},
                {"phoneme_label": "a", "start_seconds": 1.5, "end_seconds": segment_duration},
            ],
        },
    )
    assert gap_rejected_response.status_code == 422

    too_short_rejected_response = api_client.put(
        f"/api/segments/{segment_id}/annotations",
        json={
            "word_annotations": [
                {"word_text": "SP", "start_seconds": 0.0, "end_seconds": segment_duration}
            ],
            "phoneme_annotations": [
                {"phoneme_label": "SP", "start_seconds": 0.0, "end_seconds": 0.002},
                {"phoneme_label": "a", "start_seconds": 0.002, "end_seconds": segment_duration},
            ],
        },
    )
    assert too_short_rejected_response.status_code == 422
