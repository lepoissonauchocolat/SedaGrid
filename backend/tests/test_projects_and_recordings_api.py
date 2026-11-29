import pytest
from alembic import command as alembic_command
from fastapi.testclient import TestClient
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from app.configuration import ApplicationSettings, get_application_settings
from app.database.models import (
    AudioSegment,
    PhonemeAnnotation,
    VocalRecording,
    WordAnnotation,
)
from app.database.session import create_database_engine
from app.services.audio_processing_service import AudioProcessingService
from tests.conftest import build_alembic_configuration, generate_sine_wave_wav_bytes


def test_health_endpoint_reports_ready_status(api_client: TestClient) -> None:
    response = api_client.get("/api/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload == {
        "status": "healthy",
        "database_connected": True,
        "target_sample_rate_hertz": 44100,
        "storage_root_ready": True,
    }


def test_project_crud_lifecycle(api_client: TestClient) -> None:
    create_response = api_client.post(
        "/api/projects",
        json={
            "name": "Türkü Derleme Projesi",
            "description": "İstanbul kayıtları",
            "language_code": "tr",
        },
    )
    assert create_response.status_code == 201
    created_project = create_response.json()
    project_id = created_project["id"]
    assert created_project["name"] == "Türkü Derleme Projesi"
    assert created_project["description"] == "İstanbul kayıtları"
    assert created_project["language_code"] == "tr"
    assert created_project["vocal_recording_count"] == 0
    assert created_project["audio_segment_count"] == 0

    list_response = api_client.get("/api/projects")
    assert list_response.status_code == 200
    assert len(list_response.json()) == 1

    update_response = api_client.patch(
        f"/api/projects/{project_id}",
        json={"name": "Güncellenmiş Türkü Projesi", "description": "Güncel notlar"},
    )
    assert update_response.status_code == 200
    assert update_response.json()["name"] == "Güncellenmiş Türkü Projesi"
    assert update_response.json()["description"] == "Güncel notlar"

    delete_response = api_client.delete(f"/api/projects/{project_id}")
    assert delete_response.status_code == 204

    missing_response = api_client.get(f"/api/projects/{project_id}")
    assert missing_response.status_code == 404


def test_upload_wav_with_pasted_turkish_lyrics_and_stream_audio(
    api_client: TestClient,
    isolated_application_settings: ApplicationSettings,
) -> None:
    project_response = api_client.post(
        "/api/projects",
        json={"name": "Boğaz Kayıtları", "description": None, "language_code": "tr"},
    )
    project_id = project_response.json()["id"]

    original_wav_bytes = generate_sine_wave_wav_bytes(
        sample_rate_hertz=48000,
        duration_seconds=1.25,
        channel_count=2,
        subtype="PCM_24",
    )
    turkish_lyrics = "İstanbul akşamında yağmur çiselerken\r\nIşıklar vurur eski Boğaz sularına"

    upload_response = api_client.post(
        f"/api/projects/{project_id}/recordings",
        data={
            "title": "Boğaz Vokal 01",
            "lyrics_text": turkish_lyrics,
        },
        files={
            "audio_file": ("bogaz_vokal_01.wav", original_wav_bytes, "audio/wav"),
        },
    )
    assert upload_response.status_code == 201
    uploaded_recording = upload_response.json()
    recording_id = uploaded_recording["id"]

    assert uploaded_recording["title"] == "Boğaz Vokal 01"
    assert uploaded_recording["original_filename"] == "bogaz_vokal_01.wav"
    assert uploaded_recording["original_sample_rate_hertz"] == 48000
    assert uploaded_recording["original_channel_count"] == 2
    assert uploaded_recording["original_subtype"] == "PCM_24"
    assert uploaded_recording["normalized_sample_rate_hertz"] == 44100
    assert uploaded_recording["normalized_channel_count"] == 1
    assert uploaded_recording["normalized_subtype"] == "PCM_16"
    assert uploaded_recording["raw_lyrics_text"] == (
        "İstanbul akşamında yağmur çiselerken\nIşıklar vurur eski Boğaz sularına"
    )
    assert uploaded_recording["processing_status"] == "uploaded"

    project_detail_response = api_client.get(f"/api/projects/{project_id}")
    assert project_detail_response.status_code == 200
    project_detail = project_detail_response.json()
    assert project_detail["vocal_recording_count"] == 1
    assert len(project_detail["vocal_recordings"]) == 1

    normalized_audio_response = api_client.get(
        f"/api/recordings/{recording_id}/audio?variant=normalized"
    )
    assert normalized_audio_response.status_code == 200
    assert normalized_audio_response.headers["content-type"] == "audio/wav"
    assert len(normalized_audio_response.content) > 44

    original_audio_response = api_client.get(
        f"/api/recordings/{recording_id}/audio?variant=original"
    )
    assert original_audio_response.status_code == 200
    assert original_audio_response.content == original_wav_bytes

    update_recording_response = api_client.patch(
        f"/api/recordings/{recording_id}",
        json={"title": "Boğaz Vokal Düzenlenmiş", "raw_lyrics_text": "Şarkı sözü güncellendi"},
    )
    assert update_recording_response.status_code == 200
    assert update_recording_response.json()["title"] == "Boğaz Vokal Düzenlenmiş"
    assert update_recording_response.json()["raw_lyrics_text"] == "Şarkı sözü güncellendi"

    audio_service = AudioProcessingService(isolated_application_settings)
    original_disk_path = audio_service.resolve_storage_file(
        uploaded_recording["original_audio_relative_path"]
    )
    assert original_disk_path.exists()

    delete_recording_response = api_client.delete(f"/api/recordings/{recording_id}")
    assert delete_recording_response.status_code == 204
    assert not original_disk_path.parent.exists()


def test_upload_wav_with_utf8_bom_lyrics_txt_file(api_client: TestClient) -> None:
    project_response = api_client.post(
        "/api/projects",
        json={"name": "Dosya Yükleme Testi", "language_code": "tr"},
    )
    project_id = project_response.json()["id"]

    wav_bytes = generate_sine_wave_wav_bytes(
        sample_rate_hertz=44100,
        duration_seconds=0.8,
        channel_count=1,
        subtype="PCM_16",
    )
    lyrics_bytes = "\ufeffGüneş doğar dağların ardından\r\nÇiçekler açar baharda".encode()

    upload_response = api_client.post(
        f"/api/projects/{project_id}/recordings",
        files={
            "audio_file": ("gunes_dogar.wav", wav_bytes, "audio/wav"),
            "lyrics_file": ("gunes_dogar.txt", lyrics_bytes, "text/plain"),
        },
    )
    assert upload_response.status_code == 201
    uploaded_recording = upload_response.json()
    assert uploaded_recording["title"] == "gunes_dogar"
    assert uploaded_recording["raw_lyrics_text"] == (
        "Güneş doğar dağların ardından\nÇiçekler açar baharda"
    )


def test_upload_rejects_missing_lyrics_and_invalid_audio(api_client: TestClient) -> None:
    project_response = api_client.post(
        "/api/projects",
        json={"name": "Doğrulama Testi", "language_code": "tr"},
    )
    project_id = project_response.json()["id"]

    wav_bytes = generate_sine_wave_wav_bytes(
        sample_rate_hertz=44100,
        duration_seconds=0.5,
    )
    missing_lyrics_response = api_client.post(
        f"/api/projects/{project_id}/recordings",
        files={"audio_file": ("no_lyrics.wav", wav_bytes, "audio/wav")},
    )
    assert missing_lyrics_response.status_code == 422

    invalid_audio_response = api_client.post(
        f"/api/projects/{project_id}/recordings",
        data={"lyrics_text": "Deneme sözleri"},
        files={"audio_file": ("invalid.mp3", b"invalid", "audio/mpeg")},
    )
    assert invalid_audio_response.status_code == 422


def test_upload_enforces_maximum_audio_and_lyrics_sizes(
    api_client: TestClient,
    isolated_application_settings: ApplicationSettings,
) -> None:
    isolated_application_settings.max_audio_upload_bytes = 2048
    isolated_application_settings.max_lyrics_upload_bytes = 256

    project_response = api_client.post(
        "/api/projects",
        json={"name": "Boyut Sınırı Testi", "language_code": "tr"},
    )
    project_id = project_response.json()["id"]

    oversized_wav_bytes = generate_sine_wave_wav_bytes(
        sample_rate_hertz=44100,
        duration_seconds=0.5,
    )
    oversized_audio_response = api_client.post(
        f"/api/projects/{project_id}/recordings",
        data={"lyrics_text": "Kısa söz"},
        files={"audio_file": ("large.wav", oversized_wav_bytes, "audio/wav")},
    )
    assert oversized_audio_response.status_code == 413

    oversized_lyrics_response = api_client.post(
        f"/api/projects/{project_id}/recordings",
        data={"lyrics_text": "a" * 300},
        files={"audio_file": ("small.wav", b"RIFF", "audio/wav")},
    )
    assert oversized_lyrics_response.status_code == 413


def test_project_deletion_cascades_segments_and_annotations(
    api_client: TestClient,
    test_database_session: Session,
    isolated_application_settings: ApplicationSettings,
) -> None:
    project_response = api_client.post(
        "/api/projects",
        json={"name": "Kaskad Testi", "language_code": "tr"},
    )
    project_id = project_response.json()["id"]

    wav_bytes = generate_sine_wave_wav_bytes(sample_rate_hertz=44100, duration_seconds=1.0)
    upload_response = api_client.post(
        f"/api/projects/{project_id}/recordings",
        data={"lyrics_text": "Araba"},
        files={"audio_file": ("araba.wav", wav_bytes, "audio/wav")},
    )
    recording_payload = upload_response.json()
    recording_id = recording_payload["id"]

    audio_segment = AudioSegment(
        vocal_recording_id=recording_id,
        segment_name="song01_0001",
        segment_index=0,
        segment_audio_relative_path="segments/song01_0001.wav",
        source_start_seconds=0.0,
        source_end_seconds=1.0,
        duration_seconds=1.0,
        lyric_text="Araba",
        g2p_phoneme_sequence="SP a r a b a SP",
        alignment_status="aligned",
        requires_manual_review=False,
    )
    test_database_session.add(audio_segment)
    test_database_session.flush()

    word_annotation = WordAnnotation(
        audio_segment_id=audio_segment.id,
        interval_index=0,
        word_text="Araba",
        start_seconds=0.1,
        end_seconds=0.9,
    )
    phoneme_annotation = PhonemeAnnotation(
        audio_segment_id=audio_segment.id,
        interval_index=0,
        phoneme_label="SP",
        start_seconds=0.0,
        end_seconds=0.1,
        phoneme_duration_seconds=0.1,
    )
    test_database_session.add_all([word_annotation, phoneme_annotation])
    test_database_session.commit()
    audio_segment_id = audio_segment.id
    word_annotation_id = word_annotation.id
    phoneme_annotation_id = phoneme_annotation.id
    test_database_session.expunge_all()

    audio_service = AudioProcessingService(isolated_application_settings)
    original_disk_path = audio_service.resolve_storage_file(
        recording_payload["original_audio_relative_path"]
    )
    assert original_disk_path.exists()

    delete_response = api_client.delete(f"/api/projects/{project_id}")
    assert delete_response.status_code == 204
    assert not original_disk_path.parent.exists()

    assert test_database_session.get(VocalRecording, recording_id) is None
    assert test_database_session.get(AudioSegment, audio_segment_id) is None
    assert test_database_session.get(WordAnnotation, word_annotation_id) is None
    assert test_database_session.get(PhonemeAnnotation, phoneme_annotation_id) is None


def test_alembic_initial_migration_upgrade_and_downgrade(
    isolated_application_settings: ApplicationSettings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", isolated_application_settings.database_url)
    get_application_settings.cache_clear()
    resolved_database_url = isolated_application_settings.get_resolved_database_url()
    alembic_configuration = build_alembic_configuration(resolved_database_url)

    alembic_command.upgrade(alembic_configuration, "head")
    database_engine = create_database_engine(resolved_database_url)
    created_tables = set(inspect(database_engine).get_table_names())
    assert {
        "projects",
        "vocal_recordings",
        "audio_segments",
        "word_annotations",
        "phoneme_annotations",
    }.issubset(created_tables)

    alembic_command.downgrade(alembic_configuration, "base")
    remaining_tables = set(inspect(database_engine).get_table_names())
    assert "projects" not in remaining_tables
    assert "vocal_recordings" not in remaining_tables
    assert "audio_segments" not in remaining_tables
    assert "word_annotations" not in remaining_tables
    assert "phoneme_annotations" not in remaining_tables
    database_engine.dispose()
    get_application_settings.cache_clear()
