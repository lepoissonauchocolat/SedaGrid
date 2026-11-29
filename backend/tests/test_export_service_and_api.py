import csv
import io
import zipfile

import pytest
import soundfile
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.configuration import ApplicationSettings
from app.database.models import PhonemeAnnotation
from app.routers.export_router import fetch_project_with_full_hierarchy_or_raise
from app.services.export_service import (
    ExportInterval,
    ExportService,
    adjust_formatted_durations_to_wav_duration,
    serialize_praat_textgrid,
)
from app.services.forced_alignment_service import parse_textgrid_tiers
from tests.test_segments_api import generate_two_phrase_wav_bytes


def test_serialize_praat_textgrid_preserves_turkish_unicode_and_round_trips() -> None:
    word_intervals = (
        ExportInterval(label="SP", start_seconds=0.0, end_seconds=0.15),
        ExportInterval(label="istanbul'da", start_seconds=0.15, end_seconds=0.65),
        ExportInterval(label="ışıklar", start_seconds=0.65, end_seconds=1.10),
        ExportInterval(label="SP", start_seconds=1.10, end_seconds=1.25),
    )
    phoneme_intervals = (
        ExportInterval(label="SP", start_seconds=0.0, end_seconds=0.15),
        ExportInterval(label="i", start_seconds=0.15, end_seconds=0.40),
        ExportInterval(label="s", start_seconds=0.40, end_seconds=0.65),
        ExportInterval(label="1", start_seconds=0.65, end_seconds=0.90),
        ExportInterval(label="S", start_seconds=0.90, end_seconds=1.10),
        ExportInterval(label="SP", start_seconds=1.10, end_seconds=1.25),
    )

    textgrid_text = serialize_praat_textgrid(
        wav_duration_seconds=1.25,
        word_intervals=word_intervals,
        phoneme_intervals=phoneme_intervals,
    )
    assert 'File type = "ooTextFile"' in textgrid_text
    assert 'Object class = "TextGrid"' in textgrid_text
    assert 'name = "words"' in textgrid_text
    assert 'name = "phones"' in textgrid_text
    assert "xmax = 1.250000" in textgrid_text
    assert "\r\n" not in textgrid_text

    parsed_words, parsed_phones = parse_textgrid_tiers(textgrid_text)
    assert [interval.label for interval in parsed_words] == [
        "SP",
        "istanbul'da",
        "ışıklar",
        "SP",
    ]
    assert [interval.label for interval in parsed_phones] == ["SP", "i", "s", "1", "S", "SP"]
    assert parsed_words[0].start_seconds == pytest.approx(0.0, abs=1e-6)
    assert parsed_words[-1].end_seconds == pytest.approx(1.25, abs=1e-6)
    assert parsed_phones[-1].end_seconds == pytest.approx(1.25, abs=1e-6)


def test_adjust_formatted_durations_reconciles_rounding_drift_on_final_silence() -> None:
    adjusted = adjust_formatted_durations_to_wav_duration(
        phoneme_labels=["SP", "a", "r", "a", "b", "a", "SP"],
        raw_durations_seconds=[0.12, 0.085, 0.06, 0.095, 0.07, 0.11, 0.2495],
        wav_duration_seconds=0.7900,
    )
    assert len(adjusted) == 7
    assert adjusted[-1] == pytest.approx(0.25, abs=1e-6)
    assert sum(adjusted) == pytest.approx(0.79, abs=1e-6)
    assert all(duration > 0.0 for duration in adjusted)


def test_project_export_zip_formats_approved_filtering_and_validation(
    api_client: TestClient,
    test_database_session: Session,
    isolated_application_settings: ApplicationSettings,
) -> None:
    project_response = api_client.post(
        "/api/projects",
        json={"name": "Boğaz Eğitim Seti", "language_code": "tr"},
    )
    project_id = project_response.json()["id"]

    wav_bytes = generate_two_phrase_wav_bytes()
    lyrics_text = (
        "İstanbul'da yağmur çiselerken yürürüz\n"
        "Işıklar vurur boğaz sularına sessizce"
    )
    upload_response = api_client.post(
        f"/api/projects/{project_id}/recordings",
        data={"title": "Boğaz Vokal", "lyrics_text": lyrics_text},
        files={"audio_file": ("bogaz_vokal.wav", wav_bytes, "audio/wav")},
    )
    recording_id = upload_response.json()["id"]

    segment_response = api_client.post(
        f"/api/recordings/{recording_id}/segment",
        json={"min_segment_seconds": 10.0, "max_segment_seconds": 15.0, "run_g2p": True},
    )
    segments = segment_response.json()["segments"]
    assert len(segments) == 2

    align_response = api_client.post(f"/api/recordings/{recording_id}/align")
    assert align_response.status_code == 200

    empty_approved_preview = api_client.get(f"/api/projects/{project_id}/export/preview")
    assert empty_approved_preview.status_code == 200
    assert empty_approved_preview.json()["approved_segment_count"] == 0
    assert empty_approved_preview.json()["can_export"] is False

    empty_approved_export = api_client.post(
        f"/api/projects/{project_id}/export",
        json={"export_format": "sofa", "include_all_segments": False},
    )
    assert empty_approved_export.status_code == 422

    first_segment_id = segments[0]["id"]
    approve_response = api_client.patch(
        f"/api/segments/{first_segment_id}",
        json={"alignment_status": "approved"},
    )
    assert approve_response.status_code == 200

    approved_preview = api_client.get(f"/api/projects/{project_id}/export/preview")
    assert approved_preview.status_code == 200
    approved_preview_payload = approved_preview.json()
    assert approved_preview_payload["total_segment_count"] == 2
    assert approved_preview_payload["approved_segment_count"] == 1
    assert approved_preview_payload["valid_segment_count"] == 1
    assert approved_preview_payload["can_export"] is True

    combined_zip_response = api_client.post(
        f"/api/projects/{project_id}/export",
        json={"export_format": "combined", "include_all_segments": False},
    )
    assert combined_zip_response.status_code == 200
    assert combined_zip_response.headers["content-type"] == "application/zip"
    assert combined_zip_response.headers["x-exported-segment-count"] == "1"

    with zipfile.ZipFile(io.BytesIO(combined_zip_response.content), mode="r") as archive:
        member_names = set(archive.namelist())
        assert "transcriptions.csv" in member_names
        csv_text = archive.read("transcriptions.csv").decode("utf-8")
        assert "\r\n" not in csv_text
        csv_rows = list(csv.reader(io.StringIO(csv_text)))
        assert csv_rows[0] == ["name", "ph_seq", "ph_dur"]
        assert len(csv_rows) == 2

        segment_name, ph_seq, ph_dur = csv_rows[1]
        assert f"wavs/{segment_name}.wav" in member_names
        assert f"textgrids/{segment_name}.TextGrid" in member_names

        phoneme_tokens = ph_seq.split()
        duration_tokens = [float(token) for token in ph_dur.split()]
        assert len(phoneme_tokens) == len(duration_tokens)
        assert all(duration > 0.0 for duration in duration_tokens)

        exported_wav_info = soundfile.info(io.BytesIO(archive.read(f"wavs/{segment_name}.wav")))
        assert abs(sum(duration_tokens) - exported_wav_info.duration) <= 0.002

        exported_textgrid = archive.read(f"textgrids/{segment_name}.TextGrid").decode("utf-8")
        parsed_words, parsed_phones = parse_textgrid_tiers(exported_textgrid)
        assert len(parsed_phones) == len(phoneme_tokens)
        assert parsed_words[0].start_seconds == pytest.approx(0.0, abs=1e-6)
        assert parsed_words[-1].end_seconds == pytest.approx(
            exported_wav_info.duration,
            abs=0.002,
        )

    include_all_sofa_response = api_client.post(
        f"/api/projects/{project_id}/export",
        json={"export_format": "sofa", "include_all_segments": True},
    )
    assert include_all_sofa_response.status_code == 200
    assert include_all_sofa_response.headers["x-exported-segment-count"] == "2"
    with zipfile.ZipFile(io.BytesIO(include_all_sofa_response.content), mode="r") as archive:
        csv_rows = list(csv.reader(io.StringIO(archive.read("transcriptions.csv").decode("utf-8"))))
        assert len(csv_rows) == 3

    single_textgrid_response = api_client.get(f"/api/segments/{first_segment_id}/textgrid")
    assert single_textgrid_response.status_code == 200
    assert 'Object class = "TextGrid"' in single_textgrid_response.text

    loaded_project = fetch_project_with_full_hierarchy_or_raise(
        test_database_session,
        project_id,
    )
    export_service = ExportService(isolated_application_settings)
    exported_directory = export_service.export_project_to_directory(
        project=loaded_project,
        export_format="combined",
        include_all_segments=False,
    )
    assert (exported_directory / "transcriptions.csv").is_file()
    assert len(list((exported_directory / "wavs").glob("*.wav"))) == 1
    assert len(list((exported_directory / "textgrids").glob("*.TextGrid"))) == 1

    last_phoneme = (
        test_database_session.query(PhonemeAnnotation)
        .filter(PhonemeAnnotation.audio_segment_id == first_segment_id)
        .order_by(PhonemeAnnotation.interval_index.desc())
        .first()
    )
    assert last_phoneme is not None
    last_phoneme.end_seconds = max(
        last_phoneme.start_seconds + 0.01,
        last_phoneme.end_seconds - 0.5,
    )
    test_database_session.commit()

    broken_preview = api_client.get(f"/api/projects/{project_id}/export/preview")
    assert broken_preview.status_code == 200
    broken_payload = broken_preview.json()
    assert broken_payload["can_export"] is False
    assert broken_payload["invalid_segment_count"] == 1
    assert broken_payload["segment_reports"][0]["validation_errors"]

    broken_export_response = api_client.post(
        f"/api/projects/{project_id}/export",
        json={"export_format": "sofa", "include_all_segments": False},
    )
    assert broken_export_response.status_code == 422
