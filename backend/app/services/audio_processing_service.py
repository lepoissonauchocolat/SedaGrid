import math
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path

import numpy
import soundfile
from numpy.typing import NDArray
from scipy.signal import resample_poly

from app.configuration import ApplicationSettings


class AudioProcessingError(ValueError):
    pass


@dataclass(frozen=True)
class AudioFileMetadata:
    sample_rate_hertz: int
    channel_count: int
    frame_count: int
    duration_seconds: float
    subtype: str


@dataclass(frozen=True)
class NormalizedAudioArtifact:
    sanitized_original_filename: str
    original_audio_relative_path: str
    normalized_audio_relative_path: str
    original_metadata: AudioFileMetadata
    normalized_metadata: AudioFileMetadata
    file_size_bytes: int


class AudioProcessingService:
    def __init__(self, application_settings: ApplicationSettings) -> None:
        self.application_settings = application_settings

    def validate_wav_filename(self, original_filename: str | None) -> str:
        if not original_filename:
            raise AudioProcessingError("Uploaded audio file must include a filename.")
        if any(ord(character) < 32 or character == "\x7f" for character in original_filename):
            raise AudioProcessingError(
                "Uploaded audio filename contains invalid control characters."
            )
        normalized_separators = original_filename.replace("\\", "/")
        cleaned_filename = Path(normalized_separators).name.strip()
        if not cleaned_filename or cleaned_filename in {".", ".."}:
            raise AudioProcessingError("Uploaded audio filename cannot be empty.")
        if Path(cleaned_filename).suffix.lower() != ".wav":
            raise AudioProcessingError("Only WAV audio recordings (.wav) are supported.")
        return cleaned_filename

    def inspect_wav_file(self, audio_file_path: Path) -> AudioFileMetadata:
        try:
            audio_information = soundfile.info(str(audio_file_path))
        except (RuntimeError, ValueError, OSError) as error:
            raise AudioProcessingError(
                f"Unable to read WAV header from {audio_file_path.name}: {error}"
            ) from error
        if audio_information.format != "WAV":
            raise AudioProcessingError(
                f"Uploaded audio format must be WAV, received {audio_information.format}."
            )
        if audio_information.frames <= 0 or audio_information.samplerate <= 0:
            raise AudioProcessingError("Uploaded WAV file contains no audio frames.")
        duration_seconds = float(audio_information.frames) / float(audio_information.samplerate)
        return AudioFileMetadata(
            sample_rate_hertz=int(audio_information.samplerate),
            channel_count=int(audio_information.channels),
            frame_count=int(audio_information.frames),
            duration_seconds=duration_seconds,
            subtype=str(audio_information.subtype),
        )

    def convert_samples_to_mono(
        self,
        audio_samples: NDArray[numpy.float64],
    ) -> NDArray[numpy.float64]:
        if audio_samples.ndim == 1:
            return audio_samples
        return numpy.mean(audio_samples, axis=1, dtype=numpy.float64)

    def resample_mono_audio(
        self,
        mono_samples: NDArray[numpy.float64],
        source_sample_rate_hertz: int,
        target_sample_rate_hertz: int,
    ) -> NDArray[numpy.float64]:
        if source_sample_rate_hertz == target_sample_rate_hertz:
            return mono_samples
        greatest_common_divisor = math.gcd(
            source_sample_rate_hertz,
            target_sample_rate_hertz,
        )
        upsample_factor = target_sample_rate_hertz // greatest_common_divisor
        downsample_factor = source_sample_rate_hertz // greatest_common_divisor
        resampled_values = resample_poly(
            mono_samples,
            up=upsample_factor,
            down=downsample_factor,
        )
        return numpy.asarray(resampled_values, dtype=numpy.float64)

    def normalize_wav_file(
        self,
        source_audio_path: Path,
        destination_audio_path: Path,
        target_sample_rate_hertz: int,
    ) -> AudioFileMetadata:
        try:
            raw_samples, source_sample_rate_hertz = soundfile.read(
                str(source_audio_path),
                dtype="float64",
                always_2d=True,
            )
        except (RuntimeError, ValueError, OSError) as error:
            raise AudioProcessingError(
                f"Failed to decode WAV samples from {source_audio_path.name}: {error}"
            ) from error
        mono_samples = self.convert_samples_to_mono(
            numpy.asarray(raw_samples, dtype=numpy.float64)
        )
        resampled_samples = self.resample_mono_audio(
            mono_samples=mono_samples,
            source_sample_rate_hertz=int(source_sample_rate_hertz),
            target_sample_rate_hertz=target_sample_rate_hertz,
        )
        clipped_samples = numpy.clip(resampled_samples, -1.0, 1.0)
        destination_audio_path.parent.mkdir(parents=True, exist_ok=True)
        soundfile.write(
            file=str(destination_audio_path),
            data=clipped_samples,
            samplerate=target_sample_rate_hertz,
            subtype="PCM_16",
            format="WAV",
        )
        return self.inspect_wav_file(destination_audio_path)

    def store_and_normalize_upload(
        self,
        project_id: int,
        original_filename: str | None,
        raw_audio_bytes: bytes,
    ) -> NormalizedAudioArtifact:
        cleaned_filename = self.validate_wav_filename(original_filename)
        if not raw_audio_bytes:
            raise AudioProcessingError("Uploaded WAV file is empty.")

        storage_root_directory = self.application_settings.get_storage_root_directory()
        recording_directory = (
            self.application_settings.get_uploads_directory()
            / f"project_{project_id}"
            / f"recording_{uuid.uuid4().hex}"
        )
        recording_directory.mkdir(parents=True, exist_ok=True)

        original_audio_path = recording_directory / "original.wav"
        normalized_audio_path = recording_directory / "normalized.wav"

        try:
            original_audio_path.write_bytes(raw_audio_bytes)
            original_metadata = self.inspect_wav_file(original_audio_path)
            normalized_metadata = self.normalize_wav_file(
                source_audio_path=original_audio_path,
                destination_audio_path=normalized_audio_path,
                target_sample_rate_hertz=self.application_settings.target_sample_rate_hertz,
            )
        except Exception:
            shutil.rmtree(recording_directory, ignore_errors=True)
            raise

        original_relative_path = original_audio_path.relative_to(
            storage_root_directory
        ).as_posix()
        normalized_relative_path = normalized_audio_path.relative_to(
            storage_root_directory
        ).as_posix()

        return NormalizedAudioArtifact(
            sanitized_original_filename=cleaned_filename,
            original_audio_relative_path=original_relative_path,
            normalized_audio_relative_path=normalized_relative_path,
            original_metadata=original_metadata,
            normalized_metadata=normalized_metadata,
            file_size_bytes=len(raw_audio_bytes),
        )

    def resolve_storage_file(self, relative_path: str) -> Path:
        storage_root_directory = self.application_settings.get_storage_root_directory().resolve()
        candidate_file_path = (storage_root_directory / relative_path).resolve()
        if not candidate_file_path.is_relative_to(storage_root_directory):
            raise AudioProcessingError("Requested audio path escapes the storage root.")
        return candidate_file_path

    def delete_recording_directory(self, original_audio_relative_path: str) -> None:
        original_file_path = self.resolve_storage_file(original_audio_relative_path)
        recording_directory = original_file_path.parent
        uploads_directory = self.application_settings.get_uploads_directory().resolve()
        if (
            recording_directory.exists()
            and recording_directory.is_relative_to(uploads_directory)
            and recording_directory != uploads_directory
        ):
            shutil.rmtree(recording_directory, ignore_errors=True)
