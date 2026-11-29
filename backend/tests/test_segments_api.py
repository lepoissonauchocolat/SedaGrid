import io

import numpy
import soundfile
from fastapi.testclient import TestClient

from app.configuration import ApplicationSettings
from app.services.audio_processing_service import AudioProcessingService


def generate_two_phrase_wav_bytes(sample_rate_hertz: int = 44100) -> bytes:
    blueprint = [(11.8, 0.35), (0.8, 0.0), (11.9, 0.35)]
    chunks: list[numpy.typing.NDArray[numpy.float64]] = []
    for duration_seconds, amplitude in blueprint:
        frame_count = int(round(duration_seconds * sample_rate_hertz))
        time_axis = numpy.linspace(0.0, duration_seconds, frame_count, endpoint=False)
        waveform = amplitude * numpy.sin(2.0 * numpy.pi * 240.0 * time_axis)
        chunks.append(waveform.astype(numpy.float64))
    buffer = io.BytesIO()
    soundfile.write(
        file=buffer,
        data=numpy.concatenate(chunks),
        samplerate=sample_rate_hertz,
        subtype="PCM_16",
        format="WAV",
    )
    return buffer.getvalue()


def test_segment_and_g2p_api_end_to_end_lifecycle(
    api_client: TestClient,
    isolated_application_settings: ApplicationSettings,
) -> None:
    project_response = api_client.post(
        "/api/projects",
        json={"name": "Faz 2 Segmentasyon Testi", "language_code": "tr"},
    )
    project_id = project_response.json()["id"]

    wav_bytes = generate_two_phrase_wav_bytes()
    lyrics_text = (
        "İstanbul akşamında yağmur çiselerken yürürüz\n"
        "Işıklar vurur boğaz sularına sessizce"
    )
    upload_response = api_client.post(
        f"/api/projects/{project_id}/recordings",
        data={"title": "Boğaz Kaydı", "lyrics_text": lyrics_text},
        files={"audio_file": ("bogaz_kaydi.wav", wav_bytes, "audio/wav")},
    )
    assert upload_response.status_code == 201
    recording_id = upload_response.json()["id"]

    segment_response = api_client.post(
        f"/api/recordings/{recording_id}/segment",
        json={
            "min_segment_seconds": 10.0,
            "max_segment_seconds": 15.0,
            "run_g2p": True,
        },
    )
    assert segment_response.status_code == 200
    segmentation_payload = segment_response.json()
    assert segmentation_payload["processing_status"] == "segmented"
    assert segmentation_payload["g2p_backend_used"] == "mock"
    assert segmentation_payload["out_of_vocabulary_words"] == []
    assert segmentation_payload["manual_review_segment_count"] == 0
    assert len(segmentation_payload["segments"]) == 2

    first_segment = segmentation_payload["segments"][0]
    first_segment_id = first_segment["id"]
    assert first_segment["alignment_status"] == "pending"
    assert first_segment["g2p_phoneme_sequence"]

    list_segments_response = api_client.get(f"/api/recordings/{recording_id}/segments")
    assert list_segments_response.status_code == 200
    assert len(list_segments_response.json()) == 2

    audio_stream_response = api_client.get(f"/api/segments/{first_segment_id}/audio")
    assert audio_stream_response.status_code == 200
    assert audio_stream_response.headers["content-type"] == "audio/wav"
    assert len(audio_stream_response.content) > 44

    update_segment_response = api_client.patch(
        f"/api/segments/{first_segment_id}",
        json={
            "lyric_text": "Güneş doğar dağlardan",
            "recompute_g2p": True,
            "alignment_status": "in_review",
        },
    )
    assert update_segment_response.status_code == 200
    updated_segment = update_segment_response.json()
    assert updated_segment["lyric_text"] == "Güneş doğar dağlardan"
    assert updated_segment["g2p_phoneme_sequence"] == "g y n e S d o G a r d a G l a r d a n"
    assert updated_segment["alignment_status"] == "in_review"

    recompute_g2p_response = api_client.post(f"/api/segments/{first_segment_id}/g2p")
    assert recompute_g2p_response.status_code == 200
    recompute_payload = recompute_g2p_response.json()
    assert recompute_payload["conversion"]["backend_name"] == "mock"
    assert recompute_payload["conversion"]["cache_hit_count"] == 3

    standalone_g2p_response = api_client.post(
        "/api/g2p/convert",
        json={"text": "İSTANBUL IŞIK"},
    )
    assert standalone_g2p_response.status_code == 200
    assert standalone_g2p_response.json()["normalized_words"] == ["istanbul", "ışık"]

    audio_service = AudioProcessingService(isolated_application_settings)
    segment_disk_path = audio_service.resolve_storage_file(
        first_segment["segment_audio_relative_path"]
    )
    assert segment_disk_path.exists()

    delete_recording_response = api_client.delete(f"/api/recordings/{recording_id}")
    assert delete_recording_response.status_code == 204
    assert not segment_disk_path.parent.exists()


def test_g2p_endpoint_returns_503_when_mfa_model_missing_in_non_mock_mode(
    api_client: TestClient,
    isolated_application_settings: ApplicationSettings,
) -> None:
    isolated_application_settings.mfa_g2p_use_mock = False
    response = api_client.post(
        "/api/g2p/convert",
        json={"text": "Merhaba dünya"},
    )
    assert response.status_code == 503
    assert "MFA Turkish G2P model file was not found" in response.json()["detail"]
