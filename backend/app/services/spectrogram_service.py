import struct
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import numpy
import soundfile
from numpy.typing import NDArray
from scipy.signal import stft

from app.configuration import ApplicationSettings
from app.services.audio_processing_service import AudioProcessingService

SpectrogramColorMap = Literal["praat_grayscale", "magma"]


class SpectrogramGenerationError(ValueError):
    pass


@dataclass(frozen=True)
class SpectrogramRenderArtifact:
    png_bytes: bytes
    duration_seconds: float
    sample_rate_hertz: int
    maximum_frequency_hertz: float
    fft_window_size: int
    hop_length_samples: int
    dynamic_range_decibels: float
    image_width_pixels: int
    image_height_pixels: int


def build_magma_lookup_table() -> NDArray[numpy.uint8]:
    control_points = numpy.array(
        [
            [0.0, 0, 0, 4],
            [0.25, 81, 18, 124],
            [0.5, 182, 54, 121],
            [0.75, 251, 136, 97],
            [1.0, 252, 253, 191],
        ],
        dtype=numpy.float64,
    )
    sample_positions = numpy.linspace(0.0, 1.0, 256)
    red_channel = numpy.interp(sample_positions, control_points[:, 0], control_points[:, 1])
    green_channel = numpy.interp(sample_positions, control_points[:, 0], control_points[:, 2])
    blue_channel = numpy.interp(sample_positions, control_points[:, 0], control_points[:, 3])
    lookup_table = numpy.stack([red_channel, green_channel, blue_channel], axis=1)
    return numpy.clip(numpy.rint(lookup_table), 0, 255).astype(numpy.uint8)


MAGMA_RGB_LOOKUP_TABLE = build_magma_lookup_table()


def build_png_chunk(chunk_type: bytes, chunk_data: bytes) -> bytes:
    chunk_length = struct.pack(">I", len(chunk_data))
    checksum_value = zlib.crc32(chunk_type + chunk_data) & 0xFFFFFFFF
    return chunk_length + chunk_type + chunk_data + struct.pack(">I", checksum_value)


def encode_rgb_array_to_png_bytes(rgb_image: NDArray[numpy.uint8]) -> bytes:
    if rgb_image.ndim != 3 or rgb_image.shape[2] != 3:
        raise SpectrogramGenerationError("RGB spectrogram buffer must have shape (H, W, 3).")
    image_height, image_width, _ = rgb_image.shape
    png_signature = b"\x89PNG\r\n\x1a\n"
    header_payload = struct.pack(">IIBBBBB", image_width, image_height, 8, 2, 0, 0, 0)

    filter_prefix = numpy.zeros((image_height, 1), dtype=numpy.uint8)
    flattened_rows = rgb_image.reshape(image_height, image_width * 3)
    raw_scanlines = numpy.concatenate([filter_prefix, flattened_rows], axis=1).tobytes()
    compressed_scanlines = zlib.compress(raw_scanlines, level=6)

    return (
        png_signature
        + build_png_chunk(b"IHDR", header_payload)
        + build_png_chunk(b"IDAT", compressed_scanlines)
        + build_png_chunk(b"IEND", b"")
    )


def map_normalized_intensity_to_rgb(
    normalized_matrix: NDArray[numpy.float64],
    color_map: SpectrogramColorMap,
) -> NDArray[numpy.uint8]:
    clamped_matrix = numpy.clip(normalized_matrix, 0.0, 1.0)
    indices = numpy.clip(numpy.rint(clamped_matrix * 255.0), 0, 255).astype(numpy.uint8)
    if color_map == "praat_grayscale":
        inverted_gray = (255 - indices).astype(numpy.uint8)
        return numpy.stack([inverted_gray, inverted_gray, inverted_gray], axis=2)
    return MAGMA_RGB_LOOKUP_TABLE[indices]


class SpectrogramService:
    def __init__(self, application_settings: ApplicationSettings) -> None:
        self.application_settings = application_settings
        self.audio_processing_service = AudioProcessingService(application_settings)

    def validate_parameters(
        self,
        fft_window_size: int,
        hop_length_samples: int,
        dynamic_range_decibels: float,
        maximum_frequency_hertz: float,
    ) -> None:
        if fft_window_size < 128 or fft_window_size > 4096:
            raise SpectrogramGenerationError(
                "fft_window_size must be between 128 and 4096 samples."
            )
        if hop_length_samples < 32 or hop_length_samples > fft_window_size:
            raise SpectrogramGenerationError(
                "hop_length_samples must be between 32 and fft_window_size."
            )
        if dynamic_range_decibels < 20.0 or dynamic_range_decibels > 120.0:
            raise SpectrogramGenerationError(
                "dynamic_range_decibels must be between 20.0 and 120.0 dB."
            )
        if maximum_frequency_hertz < 500.0:
            raise SpectrogramGenerationError(
                "maximum_frequency_hertz must be at least 500.0 Hz."
            )

    def render_spectrogram_from_path(
        self,
        audio_file_path: Path,
        fft_window_size: int = 1024,
        hop_length_samples: int = 256,
        dynamic_range_decibels: float = 70.0,
        maximum_frequency_hertz: float = 8000.0,
        color_map: SpectrogramColorMap = "praat_grayscale",
        maximum_width_pixels: int = 2400,
    ) -> SpectrogramRenderArtifact:
        self.validate_parameters(
            fft_window_size=fft_window_size,
            hop_length_samples=hop_length_samples,
            dynamic_range_decibels=dynamic_range_decibels,
            maximum_frequency_hertz=maximum_frequency_hertz,
        )

        raw_samples, sample_rate_hertz = soundfile.read(
            str(audio_file_path),
            dtype="float64",
            always_2d=True,
        )
        mono_samples = self.audio_processing_service.convert_samples_to_mono(
            numpy.asarray(raw_samples, dtype=numpy.float64)
        )
        total_frames = int(mono_samples.shape[0])
        if total_frames <= 0:
            raise SpectrogramGenerationError("Cannot compute spectrogram for empty audio file.")

        duration_seconds = float(total_frames) / float(sample_rate_hertz)
        effective_window_size = min(fft_window_size, total_frames)
        effective_hop_length = min(hop_length_samples, max(1, effective_window_size // 2))
        overlap_samples = effective_window_size - effective_hop_length

        frequencies_hertz, _, stft_matrix = stft(
            mono_samples,
            fs=float(sample_rate_hertz),
            window="hann",
            nperseg=effective_window_size,
            noverlap=overlap_samples,
            boundary="zeros",
            padded=True,
        )

        nyquist_hertz = 0.5 * float(sample_rate_hertz)
        clamped_maximum_frequency = min(maximum_frequency_hertz, nyquist_hertz)
        frequency_mask = numpy.asarray(frequencies_hertz, dtype=numpy.float64) <= (
            clamped_maximum_frequency + 1e-6
        )
        if not numpy.any(frequency_mask):
            frequency_mask[0] = True

        magnitude_matrix = numpy.abs(stft_matrix[frequency_mask, :])
        decibel_matrix = 20.0 * numpy.log10(numpy.maximum(magnitude_matrix, 1e-10))
        peak_decibels = float(numpy.max(decibel_matrix))
        floor_decibels = peak_decibels - dynamic_range_decibels

        normalized_matrix = (decibel_matrix - floor_decibels) / max(dynamic_range_decibels, 1e-6)
        normalized_matrix = numpy.clip(normalized_matrix, 0.0, 1.0)

        current_width = int(normalized_matrix.shape[1])
        if current_width > maximum_width_pixels:
            column_indices = numpy.linspace(
                0,
                current_width - 1,
                maximum_width_pixels,
                dtype=numpy.int64,
            )
            normalized_matrix = normalized_matrix[:, column_indices]

        oriented_matrix = numpy.flipud(normalized_matrix)
        rgb_image = map_normalized_intensity_to_rgb(oriented_matrix, color_map=color_map)
        png_bytes = encode_rgb_array_to_png_bytes(rgb_image)
        image_height, image_width, _ = rgb_image.shape

        return SpectrogramRenderArtifact(
            png_bytes=png_bytes,
            duration_seconds=duration_seconds,
            sample_rate_hertz=int(sample_rate_hertz),
            maximum_frequency_hertz=clamped_maximum_frequency,
            fft_window_size=effective_window_size,
            hop_length_samples=effective_hop_length,
            dynamic_range_decibels=dynamic_range_decibels,
            image_width_pixels=int(image_width),
            image_height_pixels=int(image_height),
        )

    def render_segment_spectrogram(
        self,
        segment_audio_relative_path: str,
        fft_window_size: int = 1024,
        hop_length_samples: int = 256,
        dynamic_range_decibels: float = 70.0,
        maximum_frequency_hertz: float = 8000.0,
        color_map: SpectrogramColorMap = "praat_grayscale",
    ) -> SpectrogramRenderArtifact:
        segment_audio_path = self.audio_processing_service.resolve_storage_file(
            segment_audio_relative_path
        )
        if not segment_audio_path.is_file():
            raise SpectrogramGenerationError("Segment audio WAV file is missing on disk.")
        return self.render_spectrogram_from_path(
            audio_file_path=segment_audio_path,
            fft_window_size=fft_window_size,
            hop_length_samples=hop_length_samples,
            dynamic_range_decibels=dynamic_range_decibels,
            maximum_frequency_hertz=maximum_frequency_hertz,
            color_map=color_map,
        )
