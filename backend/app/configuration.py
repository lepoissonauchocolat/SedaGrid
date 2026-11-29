import os
import sys
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def is_frozen_executable() -> bool:
    return bool(getattr(sys, "frozen", False)) and hasattr(sys, "_MEIPASS")


def resolve_bundled_resources_directory() -> Path:
    if is_frozen_executable():
        meipass_directory = getattr(sys, "_MEIPASS", None)
        if isinstance(meipass_directory, str) and meipass_directory:
            return Path(meipass_directory).resolve()
    return Path(__file__).resolve().parents[2]


def resolve_repository_root_directory() -> Path:
    workspace_override = os.environ.get("SEDAGRID_WORKSPACE_DIR")
    if workspace_override:
        return Path(workspace_override).resolve()
    if is_frozen_executable():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


class ApplicationSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(resolve_repository_root_directory() / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = Field(default="sqlite:///./storage/sedagrid.db")
    storage_root_path: str = Field(default="./storage")
    models_root_path: str = Field(default="./models")
    frontend_dist_path: str | None = Field(default=None)
    target_sample_rate_hertz: int = Field(default=44100, ge=8000, le=192000)
    max_audio_upload_bytes: int = Field(default=262144000, ge=1024)
    max_lyrics_upload_bytes: int = Field(default=1048576, ge=256)
    min_segment_seconds: float = Field(default=10.0, gt=0.0)
    max_segment_seconds: float = Field(default=15.0, gt=0.0)
    segmentation_alignment_backend: str = Field(default="energy_vad")
    cors_allowed_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173"
    )
    mfa_conda_executable: str = Field(default="conda")
    mfa_conda_environment_name: str = Field(default="mfa")
    mfa_turkish_g2p_model_path: str = Field(default="./models/mfa/turkish_mfa.zip")
    mfa_g2p_cache_path: str = Field(
        default="./storage/g2p_cache/turkish_lexicon_cache.json"
    )
    mfa_g2p_use_mock: bool = Field(default=False)
    sofa_python_executable: str = Field(default="python3")
    sofa_repo_path: str = Field(default="./models/sofa/SOFA")
    sofa_checkpoint_path: str = Field(default="./models/sofa/pretrained.ckpt")
    sofa_dictionary_path: str = Field(default="./models/sofa/dictionary.txt")
    sofa_language_config: str = Field(default="tr")
    sofa_output_format: str = Field(default="TextGrid")
    sofa_device: str = Field(default="auto")
    sofa_inference_timeout_seconds: int = Field(default=300, ge=10, le=3600)
    sofa_use_mock: bool = Field(default=False)

    def resolve_path(self, configured_path: str) -> Path:
        candidate_path = Path(configured_path)
        if candidate_path.is_absolute():
            return candidate_path
        return (resolve_repository_root_directory() / candidate_path).resolve()

    def get_storage_root_directory(self) -> Path:
        return self.resolve_path(self.storage_root_path)

    def get_uploads_directory(self) -> Path:
        return self.get_storage_root_directory() / "uploads"

    def get_segments_directory(self) -> Path:
        return self.get_storage_root_directory() / "segments"

    def get_exports_directory(self) -> Path:
        return self.get_storage_root_directory() / "exports"

    def get_models_root_directory(self) -> Path:
        return self.resolve_path(self.models_root_path)

    def get_mfa_turkish_g2p_model_file(self) -> Path:
        return self.resolve_path(self.mfa_turkish_g2p_model_path)

    def get_mfa_g2p_cache_file(self) -> Path:
        return self.resolve_path(self.mfa_g2p_cache_path)

    def get_sofa_repo_directory(self) -> Path:
        return self.resolve_path(self.sofa_repo_path)

    def get_sofa_checkpoint_file(self) -> Path:
        return self.resolve_path(self.sofa_checkpoint_path)

    def get_sofa_dictionary_file(self) -> Path:
        return self.resolve_path(self.sofa_dictionary_path)

    def get_frontend_dist_directory(self) -> Path | None:
        if self.frontend_dist_path:
            configured_directory = self.resolve_path(self.frontend_dist_path)
            if (configured_directory / "index.html").is_file():
                return configured_directory
            return None
        if is_frozen_executable():
            bundled_directory = resolve_bundled_resources_directory() / "frontend_dist"
            if (bundled_directory / "index.html").is_file():
                return bundled_directory
        return None

    def get_resolved_database_url(self) -> str:
        sqlite_prefix = "sqlite:///"
        if not self.database_url.startswith(sqlite_prefix):
            return self.database_url
        database_location = self.database_url[len(sqlite_prefix) :]
        if database_location == ":memory:":
            return self.database_url
        database_path = self.resolve_path(database_location)
        database_path.parent.mkdir(parents=True, exist_ok=True)
        return f"{sqlite_prefix}{database_path}"

    def get_cors_origin_list(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.cors_allowed_origins.split(",")
            if origin.strip()
        ]

    def ensure_runtime_directories(self) -> None:
        self.get_uploads_directory().mkdir(parents=True, exist_ok=True)
        self.get_segments_directory().mkdir(parents=True, exist_ok=True)
        self.get_exports_directory().mkdir(parents=True, exist_ok=True)
        (self.get_models_root_directory() / "mfa").mkdir(parents=True, exist_ok=True)
        (self.get_models_root_directory() / "sofa").mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_application_settings() -> ApplicationSettings:
    return ApplicationSettings()
