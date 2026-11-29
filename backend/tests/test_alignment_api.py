import pytest
from fastapi.testclient import TestClient

from app.configuration import ApplicationSettings
from tests.test_segments_api import generate_two_phrase_wav_bytes


def test_alignment_configuration_endpoint_reports_active_backend(
    api_client: TestClient,
) -> None:
    response = api_client.get("/api/alignment/configuration")
    assert response.status_code == 200
    payload = response.json()
    assert payload["backend_name"] == "mock"
    assert payload["sofa_use_mock"] is True
    assert payload["sofa_language_config"] == "tr"
    assert payload["sofa_checkpoint_filename"] == "mock_sofa_aligner"


def test_recording_alignment_and_single_segment_realignment_after_edits(
    api_client: TestClient,
) -> None:
    project_response = api_client.post(
        "/api/projects",
        json={"name": "Faz 3 Hizalama Projesi", "language_code": "tr"},
    )
    project_id = project_response.json()["id"]

    wav_bytes = generate_two_phrase_wav_bytes()
    lyrics_text = (
        "İstanbul akşamında yağmur çiselerken yürürüz\n"
        "Işıklar vurur boğaz sularına sessizce"
    )
    upload_response = api_client.post(
        f"/api/projects/{project_id}/recordings",
        data={"title": "Hizalama Kaydı", "lyrics_text": lyrics_text},
        files={"audio_file": ("hizalama_kaydi.wav", wav_bytes, "audio/wav")},
    )
    recording_id = upload_response.json()["id"]

    unsegmented_align_response = api_client.post(f"/api/recordings/{recording_id}/align")
    assert unsegmented_align_response.status_code == 422

    segment_response = api_client.post(
        f"/api/recordings/{recording_id}/segment",
        json={"min_segment_seconds": 10.0, "max_segment_seconds": 15.0, "run_g2p": True},
    )
    assert segment_response.status_code == 200
    segments = segment_response.json()["segments"]
    assert len(segments) == 2

    recording_align_response = api_client.post(f"/api/recordings/{recording_id}/align")
    assert recording_align_response.status_code == 200
    alignment_summary = recording_align_response.json()
    assert alignment_summary["processing_status"] == "aligned"
    assert alignment_summary["aligned_segment_count"] == 2
    assert alignment_summary["backend_name"] == "mock"

    first_segment_id = segments[0]["id"]
    annotations_response = api_client.get(f"/api/segments/{first_segment_id}/annotations")
    assert annotations_response.status_code == 200
    annotations_payload = annotations_response.json()
    assert annotations_payload["segment"]["alignment_status"] == "aligned"

    phonemes = annotations_payload["phoneme_annotations"]
    words = annotations_payload["word_annotations"]
    segment_duration = annotations_payload["segment"]["duration_seconds"]

    assert len(phonemes) > 5
    assert len(words) >= 3
    assert phonemes[0]["start_seconds"] == pytest.approx(0.0, abs=1e-6)
    assert phonemes[-1]["end_seconds"] == pytest.approx(segment_duration, abs=1e-6)
    for index in range(len(phonemes) - 1):
        assert phonemes[index]["end_seconds"] == pytest.approx(
            phonemes[index + 1]["start_seconds"],
            abs=1e-6,
        )
        assert phonemes[index]["phoneme_duration_seconds"] >= 0.005 - 1e-6

    edit_response = api_client.patch(
        f"/api/segments/{first_segment_id}",
        json={"lyric_text": "Güneş doğar", "recompute_g2p": True},
    )
    assert edit_response.status_code == 200

    realign_response = api_client.post(
        f"/api/segments/{first_segment_id}/align",
        json={"recompute_g2p": False},
    )
    assert realign_response.status_code == 200
    realigned_payload = realign_response.json()
    non_silence_words = [
        word["word_text"]
        for word in realigned_payload["word_annotations"]
        if word["word_text"] not in {"SP", "AP"}
    ]
    assert non_silence_words == ["güneş", "doğar"]

    non_silence_phonemes = [
        phoneme["phoneme_label"]
        for phoneme in realigned_payload["phoneme_annotations"]
        if phoneme["phoneme_label"] not in {"SP", "AP"}
    ]
    assert non_silence_phonemes == ["g", "y", "n", "e", "S", "d", "o", "G", "a", "r"]


def test_align_segment_returns_503_when_sofa_checkpoint_missing_in_real_mode(
    api_client: TestClient,
    isolated_application_settings: ApplicationSettings,
) -> None:
    project_response = api_client.post(
        "/api/projects",
        json={"name": "SOFA Eksik Testi", "language_code": "tr"},
    )
    project_id = project_response.json()["id"]

    wav_bytes = generate_two_phrase_wav_bytes()
    upload_response = api_client.post(
        f"/api/projects/{project_id}/recordings",
        data={"title": "Eksik Checkpoint", "lyrics_text": "Merhaba dünya"},
        files={"audio_file": ("eksik.wav", wav_bytes, "audio/wav")},
    )
    recording_id = upload_response.json()["id"]

    segment_response = api_client.post(
        f"/api/recordings/{recording_id}/segment",
        json={"min_segment_seconds": 10.0, "max_segment_seconds": 15.0, "run_g2p": True},
    )
    segment_id = segment_response.json()["segments"][0]["id"]

    isolated_application_settings.sofa_use_mock = False
    align_response = api_client.post(f"/api/segments/{segment_id}/align")
    assert align_response.status_code == 503
    assert "SOFA" in align_response.json()["detail"]
