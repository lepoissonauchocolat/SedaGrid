import io
from collections.abc import Generator
from pathlib import Path

import numpy
import pytest
import soundfile
from alembic import command as alembic_command
from alembic.config import Config as AlembicConfig
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.configuration import ApplicationSettings, get_application_settings
from app.database.session import create_session_factory, get_database_session
from app.main import create_application


def generate_sine_wave_wav_bytes(
    sample_rate_hertz: int,
    duration_seconds: float,
    channel_count: int = 1,
    subtype: str = "PCM_16",
    frequency_hertz: float = 440.0,
) -> bytes:
    frame_count = int(sample_rate_hertz * duration_seconds)
    time_axis = numpy.linspace(0.0, duration_seconds, frame_count, endpoint=False)
    mono_waveform = 0.25 * numpy.sin(2.0 * numpy.pi * frequency_hertz * time_axis)
    if channel_count == 1:
        audio_array = mono_waveform
    else:
        channel_columns = [
            mono_waveform * (1.0 - 0.1 * channel_index)
            for channel_index in range(channel_count)
        ]
        audio_array = numpy.column_stack(channel_columns)
    memory_buffer = io.BytesIO()
    soundfile.write(
        file=memory_buffer,
        data=audio_array,
        samplerate=sample_rate_hertz,
        subtype=subtype,
        format="WAV",
    )
    return memory_buffer.getvalue()


def build_alembic_configuration(database_url: str) -> AlembicConfig:
    backend_directory = Path(__file__).resolve().parents[1]
    alembic_configuration = AlembicConfig(str(backend_directory / "alembic.ini"))
    alembic_configuration.set_main_option(
        "script_location",
        str(backend_directory / "alembic"),
    )
    alembic_configuration.set_main_option("sqlalchemy.url", database_url)
    return alembic_configuration


@pytest.fixture()
def isolated_application_settings(tmp_path: Path) -> ApplicationSettings:
    storage_directory = tmp_path / "storage"
    models_directory = tmp_path / "models"
    database_file = storage_directory / "test_sedagrid.db"
    settings = ApplicationSettings(
        database_url=f"sqlite:///{database_file}",
        storage_root_path=str(storage_directory),
        models_root_path=str(models_directory),
        target_sample_rate_hertz=44100,
        mfa_g2p_cache_path=str(storage_directory / "g2p_cache" / "turkish_lexicon_cache.json"),
        mfa_g2p_use_mock=True,
        sofa_use_mock=True,
    )
    settings.ensure_runtime_directories()
    return settings


@pytest.fixture()
def migrated_session_factory(
    isolated_application_settings: ApplicationSettings,
    monkeypatch: pytest.MonkeyPatch,
) -> sessionmaker[Session]:
    monkeypatch.setenv("DATABASE_URL", isolated_application_settings.database_url)
    monkeypatch.setenv("STORAGE_ROOT_PATH", isolated_application_settings.storage_root_path)
    monkeypatch.setenv("MODELS_ROOT_PATH", isolated_application_settings.models_root_path)
    get_application_settings.cache_clear()
    alembic_configuration = build_alembic_configuration(
        isolated_application_settings.get_resolved_database_url()
    )
    alembic_command.upgrade(alembic_configuration, "head")
    session_factory = create_session_factory(isolated_application_settings)
    return session_factory


@pytest.fixture()
def test_database_session(
    migrated_session_factory: sessionmaker[Session],
) -> Generator[Session, None, None]:
    database_session = migrated_session_factory()
    try:
        yield database_session
    finally:
        database_session.close()


@pytest.fixture()
def api_client(
    isolated_application_settings: ApplicationSettings,
    migrated_session_factory: sessionmaker[Session],
) -> Generator[TestClient, None, None]:
    fastapi_application = create_application(isolated_application_settings)

    def override_database_session() -> Generator[Session, None, None]:
        database_session = migrated_session_factory()
        try:
            yield database_session
        finally:
            database_session.close()

    def override_application_settings() -> ApplicationSettings:
        return isolated_application_settings

    fastapi_application.dependency_overrides[get_database_session] = override_database_session
    fastapi_application.dependency_overrides[get_application_settings] = (
        override_application_settings
    )
    with TestClient(fastapi_application) as client:
        yield client
    fastapi_application.dependency_overrides.clear()
    get_application_settings.cache_clear()
