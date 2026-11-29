import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy
import soundfile
from numpy.typing import NDArray

from app.configuration import ApplicationSettings
from app.services.audio_processing_service import AudioProcessingService
from app.utils.turkish_text_normalizer import (
    build_ascii_safe_slug,
    estimate_turkish_syllable_count,
    extract_structured_lyric_lines,
)


class SegmentationError(ValueError):
    pass


@dataclass(frozen=True)
class VoicedRegion:
    start_seconds: float
    end_seconds: float


@dataclass(frozen=True)
class TimedWordBoundary:
    word_index: int
    word_text: str
    start_seconds: float
    end_seconds: float
    cut_seconds: float
    boundary_energy_rms: float
    is_silence_pause: bool
    is_line_break: bool


@dataclass(frozen=True)
class SegmentBoundaryPlan:
    segment_index: int
    start_word_index: int
    end_word_index: int
    source_start_seconds: float
    source_end_seconds: float
    lyric_text: str
    requires_manual_review: bool


@dataclass(frozen=True)
class GeneratedAudioSegment:
    segment_name: str
    segment_index: int
    segment_audio_relative_path: str
    source_start_seconds: float
    source_end_seconds: float
    duration_seconds: float
    lyric_text: str
    requires_manual_review: bool


class WordAlignmentStrategy(Protocol):
    def align_words_to_audio(
        self,
        audio_samples: NDArray[numpy.float64],
        sample_rate_hertz: int,
        lyric_words: list[str],
        line_end_word_indices: set[int],
    ) -> list[TimedWordBoundary]: ...


def compute_frame_rms_envelope(
    audio_samples: NDArray[numpy.float64],
    sample_rate_hertz: int,
    frame_duration_seconds: float = 0.025,
    hop_duration_seconds: float = 0.010,
) -> tuple[NDArray[numpy.float64], NDArray[numpy.float64]]:
    frame_length_samples = max(1, int(round(frame_duration_seconds * sample_rate_hertz)))
    hop_length_samples = max(1, int(round(hop_duration_seconds * sample_rate_hertz)))
    total_samples = int(audio_samples.shape[0])

    if total_samples <= frame_length_samples:
        rms_value = float(numpy.sqrt(numpy.mean(numpy.square(audio_samples))))
        center_time = float(total_samples) / (2.0 * float(sample_rate_hertz))
        return (
            numpy.array([rms_value], dtype=numpy.float64),
            numpy.array([center_time], dtype=numpy.float64),
        )

    frame_count = 1 + (total_samples - frame_length_samples) // hop_length_samples
    rms_values = numpy.empty(frame_count, dtype=numpy.float64)
    frame_centers_seconds = numpy.empty(frame_count, dtype=numpy.float64)

    for frame_index in range(frame_count):
        start_sample = frame_index * hop_length_samples
        end_sample = start_sample + frame_length_samples
        frame_slice = audio_samples[start_sample:end_sample]
        rms_values[frame_index] = float(numpy.sqrt(numpy.mean(numpy.square(frame_slice))))
        frame_centers_seconds[frame_index] = (
            float(start_sample) + 0.5 * float(frame_length_samples)
        ) / float(sample_rate_hertz)

    return rms_values, frame_centers_seconds


def detect_voiced_regions_from_rms(
    rms_values: NDArray[numpy.float64],
    frame_centers_seconds: NDArray[numpy.float64],
    total_duration_seconds: float,
    minimum_silence_seconds: float = 0.12,
) -> tuple[list[VoicedRegion], float]:
    if rms_values.size == 0:
        return [VoicedRegion(start_seconds=0.0, end_seconds=total_duration_seconds)], 0.0

    percentile_95 = float(numpy.percentile(rms_values, 95))
    percentile_10 = float(numpy.percentile(rms_values, 10))
    if percentile_95 <= 1e-6:
        return [VoicedRegion(start_seconds=0.0, end_seconds=total_duration_seconds)], 1e-6

    silence_threshold = max(
        1e-4,
        min(0.08 * percentile_95, max(2.5 * percentile_10, 0.02 * percentile_95)),
    )
    is_voiced_mask = rms_values >= silence_threshold

    raw_voiced_regions: list[VoicedRegion] = []
    region_start_index: int | None = None
    frame_count = int(is_voiced_mask.size)

    for frame_index in range(frame_count):
        if bool(is_voiced_mask[frame_index]) and region_start_index is None:
            region_start_index = frame_index
        elif not bool(is_voiced_mask[frame_index]) and region_start_index is not None:
            raw_voiced_regions.append(
                VoicedRegion(
                    start_seconds=float(frame_centers_seconds[region_start_index]),
                    end_seconds=float(frame_centers_seconds[frame_index - 1]),
                )
            )
            region_start_index = None

    if region_start_index is not None:
        raw_voiced_regions.append(
            VoicedRegion(
                start_seconds=float(frame_centers_seconds[region_start_index]),
                end_seconds=total_duration_seconds,
            )
        )

    if not raw_voiced_regions:
        return (
            [VoicedRegion(start_seconds=0.0, end_seconds=total_duration_seconds)],
            silence_threshold,
        )

    merged_regions: list[VoicedRegion] = [raw_voiced_regions[0]]
    for candidate_region in raw_voiced_regions[1:]:
        previous_region = merged_regions[-1]
        gap_seconds = candidate_region.start_seconds - previous_region.end_seconds
        if gap_seconds < minimum_silence_seconds:
            merged_regions[-1] = VoicedRegion(
                start_seconds=previous_region.start_seconds,
                end_seconds=candidate_region.end_seconds,
            )
        else:
            merged_regions.append(candidate_region)

    filtered_regions = [
        region
        for region in merged_regions
        if (region.end_seconds - region.start_seconds) >= 0.05
    ]
    if not filtered_regions:
        return (
            [VoicedRegion(start_seconds=0.0, end_seconds=total_duration_seconds)],
            silence_threshold,
        )
    return filtered_regions, silence_threshold


def sample_lowest_energy_around_time(
    target_seconds: float,
    rms_values: NDArray[numpy.float64],
    frame_centers_seconds: NDArray[numpy.float64],
    search_radius_seconds: float,
) -> tuple[float, float]:
    if rms_values.size == 0:
        return target_seconds, 0.0
    lower_bound = target_seconds - search_radius_seconds
    upper_bound = target_seconds + search_radius_seconds
    matching_indices = numpy.where(
        (frame_centers_seconds >= lower_bound) & (frame_centers_seconds <= upper_bound)
    )[0]
    if matching_indices.size == 0:
        nearest_index = int(numpy.argmin(numpy.abs(frame_centers_seconds - target_seconds)))
        return float(frame_centers_seconds[nearest_index]), float(rms_values[nearest_index])
    local_rms_slice = rms_values[matching_indices]
    minimum_offset = int(numpy.argmin(local_rms_slice))
    chosen_frame_index = int(matching_indices[minimum_offset])
    return float(frame_centers_seconds[chosen_frame_index]), float(rms_values[chosen_frame_index])


class EnergyVadWordAlignmentStrategy:
    def align_words_to_audio(
        self,
        audio_samples: NDArray[numpy.float64],
        sample_rate_hertz: int,
        lyric_words: list[str],
        line_end_word_indices: set[int],
    ) -> list[TimedWordBoundary]:
        total_duration_seconds = float(audio_samples.shape[0]) / float(sample_rate_hertz)
        rms_values, frame_centers_seconds = compute_frame_rms_envelope(
            audio_samples=audio_samples,
            sample_rate_hertz=sample_rate_hertz,
        )
        voiced_regions, silence_threshold = detect_voiced_regions_from_rms(
            rms_values=rms_values,
            frame_centers_seconds=frame_centers_seconds,
            total_duration_seconds=total_duration_seconds,
        )

        word_weights = [
            float(estimate_turkish_syllable_count(word_text)) for word_text in lyric_words
        ]
        total_weight = sum(word_weights)
        total_voiced_seconds = sum(
            region.end_seconds - region.start_seconds for region in voiced_regions
        )

        cumulative_voiced_times: list[tuple[float, float, VoicedRegion]] = []
        running_voiced_offset = 0.0
        for region in voiced_regions:
            region_duration = region.end_seconds - region.start_seconds
            cumulative_voiced_times.append(
                (running_voiced_offset, running_voiced_offset + region_duration, region)
            )
            running_voiced_offset += region_duration

        def map_voiced_offset_to_wall_time(voiced_offset_seconds: float) -> tuple[float, int]:
            clamped_offset = max(0.0, min(total_voiced_seconds, voiced_offset_seconds))
            for region_index, (range_start, range_end, region) in enumerate(
                cumulative_voiced_times
            ):
                if clamped_offset <= range_end or region_index == len(cumulative_voiced_times) - 1:
                    local_offset = clamped_offset - range_start
                    return region.start_seconds + local_offset, region_index
            last_region = voiced_regions[-1]
            return last_region.end_seconds, len(voiced_regions) - 1

        provisional_spans: list[tuple[float, float, int]] = []
        running_weight = 0.0
        for weight_value in word_weights:
            start_voiced_offset = (running_weight / total_weight) * total_voiced_seconds
            running_weight += weight_value
            end_voiced_offset = (running_weight / total_weight) * total_voiced_seconds
            word_start_seconds, start_region_index = map_voiced_offset_to_wall_time(
                start_voiced_offset
            )
            word_end_seconds, end_region_index = map_voiced_offset_to_wall_time(
                end_voiced_offset
            )
            if end_region_index > start_region_index:
                midpoint_weight_offset = 0.5 * (start_voiced_offset + end_voiced_offset)
                _, midpoint_region_index = map_voiced_offset_to_wall_time(
                    midpoint_weight_offset
                )
                chosen_region = voiced_regions[midpoint_region_index]
                word_start_seconds = max(chosen_region.start_seconds, word_start_seconds)
                word_end_seconds = min(chosen_region.end_seconds, word_end_seconds)
                if word_end_seconds <= word_start_seconds:
                    word_start_seconds = chosen_region.start_seconds
                    word_end_seconds = chosen_region.end_seconds
                assigned_region_index = midpoint_region_index
            else:
                assigned_region_index = end_region_index
            provisional_spans.append(
                (word_start_seconds, word_end_seconds, assigned_region_index)
            )

        timed_boundaries: list[TimedWordBoundary] = []
        word_count = len(lyric_words)

        for word_index in range(word_count):
            word_start_seconds, word_end_seconds, current_region_index = provisional_spans[
                word_index
            ]
            if word_index < word_count - 1:
                next_word_start_seconds, _, next_region_index = provisional_spans[word_index + 1]
                if next_region_index > current_region_index:
                    gap_start = voiced_regions[current_region_index].end_seconds
                    gap_end = voiced_regions[current_region_index + 1].start_seconds
                    cut_seconds = 0.5 * (gap_start + gap_end)
                    _, boundary_energy_rms = sample_lowest_energy_around_time(
                        target_seconds=cut_seconds,
                        rms_values=rms_values,
                        frame_centers_seconds=frame_centers_seconds,
                        search_radius_seconds=max(0.05, 0.5 * (gap_end - gap_start)),
                    )
                    is_silence_pause = True
                else:
                    midpoint_boundary = 0.5 * (word_end_seconds + next_word_start_seconds)
                    half_word_span = max(
                        0.02,
                        min(
                            0.12,
                            0.4 * max(0.05, word_end_seconds - word_start_seconds),
                        ),
                    )
                    cut_seconds, boundary_energy_rms = sample_lowest_energy_around_time(
                        target_seconds=midpoint_boundary,
                        rms_values=rms_values,
                        frame_centers_seconds=frame_centers_seconds,
                        search_radius_seconds=half_word_span,
                    )
                    is_silence_pause = boundary_energy_rms < silence_threshold
            else:
                cut_seconds = total_duration_seconds
                boundary_energy_rms = 0.0
                is_silence_pause = True

            timed_boundaries.append(
                TimedWordBoundary(
                    word_index=word_index,
                    word_text=lyric_words[word_index],
                    start_seconds=word_start_seconds,
                    end_seconds=word_end_seconds,
                    cut_seconds=max(0.0, min(total_duration_seconds, cut_seconds)),
                    boundary_energy_rms=boundary_energy_rms,
                    is_silence_pause=is_silence_pause,
                    is_line_break=word_index in line_end_word_indices,
                )
            )

        return timed_boundaries


def select_word_safe_segment_plans(
    timed_words: list[TimedWordBoundary],
    total_duration_seconds: float,
    min_segment_seconds: float,
    max_segment_seconds: float,
) -> list[SegmentBoundaryPlan]:
    if not timed_words:
        raise SegmentationError("Cannot segment recording without normalized lyric words.")
    if min_segment_seconds <= 0.0 or max_segment_seconds < min_segment_seconds:
        raise SegmentationError(
            "Invalid segmentation window: require 0 < min_segment_seconds <= max_segment_seconds."
        )

    word_count = len(timed_words)
    if total_duration_seconds <= max_segment_seconds or word_count == 1:
        return [
            SegmentBoundaryPlan(
                segment_index=0,
                start_word_index=0,
                end_word_index=word_count - 1,
                source_start_seconds=0.0,
                source_end_seconds=total_duration_seconds,
                lyric_text=" ".join(word.word_text for word in timed_words),
                requires_manual_review=total_duration_seconds > max_segment_seconds,
            )
        ]

    target_midpoint_seconds = 0.5 * (min_segment_seconds + max_segment_seconds)
    window_span_seconds = max(0.001, max_segment_seconds - min_segment_seconds)
    minimum_healthy_tail_seconds = min(2.5, 0.25 * min_segment_seconds)

    plans: list[SegmentBoundaryPlan] = []
    current_start_seconds = 0.0
    current_start_word_index = 0
    segment_index = 0

    while current_start_word_index < word_count:
        remaining_duration = total_duration_seconds - current_start_seconds
        if (
            remaining_duration <= max_segment_seconds
            or current_start_word_index == word_count - 1
        ):
            segment_words = timed_words[current_start_word_index:word_count]
            plans.append(
                SegmentBoundaryPlan(
                    segment_index=segment_index,
                    start_word_index=current_start_word_index,
                    end_word_index=word_count - 1,
                    source_start_seconds=current_start_seconds,
                    source_end_seconds=total_duration_seconds,
                    lyric_text=" ".join(word.word_text for word in segment_words),
                    requires_manual_review=remaining_duration > max_segment_seconds,
                )
            )
            break

        candidate_boundaries = [
            boundary
            for boundary in timed_words[current_start_word_index : word_count - 1]
            if boundary.cut_seconds > current_start_seconds
            and min_segment_seconds
            <= (boundary.cut_seconds - current_start_seconds)
            <= max_segment_seconds
        ]

        healthy_tail_candidates = [
            boundary
            for boundary in candidate_boundaries
            if (total_duration_seconds - boundary.cut_seconds) >= minimum_healthy_tail_seconds
        ]
        active_candidates = (
            healthy_tail_candidates if healthy_tail_candidates else candidate_boundaries
        )

        if active_candidates:
            silence_candidates = [
                boundary for boundary in active_candidates if boundary.is_silence_pause
            ]
            if silence_candidates:
                chosen_boundary = min(
                    silence_candidates,
                    key=lambda boundary: (
                        abs(
                            (boundary.cut_seconds - current_start_seconds)
                            - target_midpoint_seconds
                        )
                        - (0.35 if boundary.is_line_break else 0.0),
                        boundary.boundary_energy_rms,
                    ),
                )
                requires_manual_review = False
            else:
                maximum_energy = max(
                    max(boundary.boundary_energy_rms for boundary in active_candidates),
                    1e-9,
                )
                chosen_boundary = min(
                    active_candidates,
                    key=lambda boundary: (
                        (boundary.boundary_energy_rms / maximum_energy)
                        + 0.25
                        * (
                            (max_segment_seconds - (boundary.cut_seconds - current_start_seconds))
                            / window_span_seconds
                        )
                    ),
                )
                requires_manual_review = True
        else:
            remaining_boundaries = [
                boundary
                for boundary in timed_words[current_start_word_index : word_count - 1]
                if boundary.cut_seconds > current_start_seconds
            ]
            if not remaining_boundaries:
                segment_words = timed_words[current_start_word_index:word_count]
                plans.append(
                    SegmentBoundaryPlan(
                        segment_index=segment_index,
                        start_word_index=current_start_word_index,
                        end_word_index=word_count - 1,
                        source_start_seconds=current_start_seconds,
                        source_end_seconds=total_duration_seconds,
                        lyric_text=" ".join(word.word_text for word in segment_words),
                        requires_manual_review=True,
                    )
                )
                break
            chosen_boundary = min(
                remaining_boundaries,
                key=lambda boundary: abs(
                    (boundary.cut_seconds - current_start_seconds) - max_segment_seconds
                ),
            )
            requires_manual_review = True

        segment_words = timed_words[
            current_start_word_index : chosen_boundary.word_index + 1
        ]
        plans.append(
            SegmentBoundaryPlan(
                segment_index=segment_index,
                start_word_index=current_start_word_index,
                end_word_index=chosen_boundary.word_index,
                source_start_seconds=current_start_seconds,
                source_end_seconds=chosen_boundary.cut_seconds,
                lyric_text=" ".join(word.word_text for word in segment_words),
                requires_manual_review=requires_manual_review,
            )
        )
        current_start_seconds = chosen_boundary.cut_seconds
        current_start_word_index = chosen_boundary.word_index + 1
        segment_index += 1

    return plans


class SegmentationService:
    def __init__(
        self,
        application_settings: ApplicationSettings,
        word_alignment_strategy: WordAlignmentStrategy | None = None,
    ) -> None:
        self.application_settings = application_settings
        self.audio_processing_service = AudioProcessingService(application_settings)
        self.word_alignment_strategy: WordAlignmentStrategy = (
            word_alignment_strategy or self.build_default_alignment_strategy()
        )

    def build_default_alignment_strategy(self) -> WordAlignmentStrategy:
        configured_backend = (
            self.application_settings.segmentation_alignment_backend.strip().lower()
        )
        if configured_backend == "energy_vad":
            return EnergyVadWordAlignmentStrategy()
        raise SegmentationError(
            f"Unsupported segmentation alignment backend: {configured_backend}."
        )

    def get_recording_segments_directory(
        self,
        project_id: int,
        vocal_recording_id: int,
    ) -> Path:
        return (
            self.application_settings.get_segments_directory()
            / f"project_{project_id}"
            / f"recording_{vocal_recording_id}"
        )

    def delete_recording_segments_directory(
        self,
        project_id: int,
        vocal_recording_id: int,
    ) -> None:
        segments_directory = self.get_recording_segments_directory(
            project_id=project_id,
            vocal_recording_id=vocal_recording_id,
        ).resolve()
        segments_root = self.application_settings.get_segments_directory().resolve()
        if (
            segments_directory.exists()
            and segments_directory.is_relative_to(segments_root)
            and segments_directory != segments_root
        ):
            shutil.rmtree(segments_directory, ignore_errors=True)

    def segment_vocal_recording(
        self,
        project_id: int,
        vocal_recording_id: int,
        recording_title: str,
        normalized_audio_relative_path: str,
        raw_lyrics_text: str,
        min_segment_seconds: float | None = None,
        max_segment_seconds: float | None = None,
    ) -> list[GeneratedAudioSegment]:
        resolved_min_seconds = (
            min_segment_seconds
            if min_segment_seconds is not None
            else self.application_settings.min_segment_seconds
        )
        resolved_max_seconds = (
            max_segment_seconds
            if max_segment_seconds is not None
            else self.application_settings.max_segment_seconds
        )

        structured_lines = extract_structured_lyric_lines(raw_lyrics_text)
        lyric_words: list[str] = []
        line_end_word_indices: set[int] = set()
        for structured_line in structured_lines:
            lyric_words.extend(structured_line.normalized_words)
            if lyric_words:
                line_end_word_indices.add(len(lyric_words) - 1)

        if not lyric_words:
            raise SegmentationError(
                "Recording lyrics do not contain any recognizable Turkish word tokens."
            )

        normalized_audio_path = self.audio_processing_service.resolve_storage_file(
            normalized_audio_relative_path
        )
        if not normalized_audio_path.is_file():
            raise SegmentationError("Normalized working-copy WAV file is missing on disk.")

        raw_samples, sample_rate_hertz = soundfile.read(
            str(normalized_audio_path),
            dtype="float64",
            always_2d=True,
        )
        mono_samples = self.audio_processing_service.convert_samples_to_mono(
            numpy.asarray(raw_samples, dtype=numpy.float64)
        )
        total_frames = int(mono_samples.shape[0])
        total_duration_seconds = float(total_frames) / float(sample_rate_hertz)

        timed_words = self.word_alignment_strategy.align_words_to_audio(
            audio_samples=mono_samples,
            sample_rate_hertz=int(sample_rate_hertz),
            lyric_words=lyric_words,
            line_end_word_indices=line_end_word_indices,
        )
        segment_plans = select_word_safe_segment_plans(
            timed_words=timed_words,
            total_duration_seconds=total_duration_seconds,
            min_segment_seconds=resolved_min_seconds,
            max_segment_seconds=resolved_max_seconds,
        )

        self.delete_recording_segments_directory(
            project_id=project_id,
            vocal_recording_id=vocal_recording_id,
        )
        output_directory = self.get_recording_segments_directory(
            project_id=project_id,
            vocal_recording_id=vocal_recording_id,
        )
        output_directory.mkdir(parents=True, exist_ok=True)
        storage_root_directory = self.application_settings.get_storage_root_directory()
        recording_slug = build_ascii_safe_slug(
            recording_title,
            fallback_slug=f"recording_{vocal_recording_id}",
        )

        generated_segments: list[GeneratedAudioSegment] = []
        previous_end_frame = 0

        for plan_position, segment_plan in enumerate(segment_plans):
            start_frame = previous_end_frame
            if plan_position == len(segment_plans) - 1:
                end_frame = total_frames
            else:
                computed_end_frame = int(
                    round(segment_plan.source_end_seconds * float(sample_rate_hertz))
                )
                end_frame = max(start_frame + 1, min(total_frames - 1, computed_end_frame))

            segment_samples = numpy.clip(mono_samples[start_frame:end_frame], -1.0, 1.0)
            segment_name = f"{recording_slug}_{segment_plan.segment_index + 1:04d}"
            segment_wav_path = output_directory / f"{segment_name}.wav"
            soundfile.write(
                file=str(segment_wav_path),
                data=segment_samples,
                samplerate=int(sample_rate_hertz),
                subtype="PCM_16",
                format="WAV",
            )

            exact_start_seconds = float(start_frame) / float(sample_rate_hertz)
            exact_end_seconds = float(end_frame) / float(sample_rate_hertz)
            exact_duration_seconds = exact_end_seconds - exact_start_seconds
            segment_relative_path = segment_wav_path.relative_to(
                storage_root_directory
            ).as_posix()

            generated_segments.append(
                GeneratedAudioSegment(
                    segment_name=segment_name,
                    segment_index=segment_plan.segment_index,
                    segment_audio_relative_path=segment_relative_path,
                    source_start_seconds=exact_start_seconds,
                    source_end_seconds=exact_end_seconds,
                    duration_seconds=exact_duration_seconds,
                    lyric_text=segment_plan.lyric_text,
                    requires_manual_review=segment_plan.requires_manual_review,
                )
            )
            previous_end_frame = end_frame

        return generated_segments
