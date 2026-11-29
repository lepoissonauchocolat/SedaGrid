import logging
import os
import re
import shlex
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy
import soundfile

from app.configuration import ApplicationSettings
from app.services.audio_processing_service import AudioProcessingService
from app.services.segmentation_service import (
    compute_frame_rms_envelope,
    detect_voiced_regions_from_rms,
)
from app.services.turkish_g2p_service import TurkishG2PService
from app.utils.turkish_text_normalizer import tokenize_turkish_lyrics

logger = logging.getLogger(__name__)

MINIMUM_INTERVAL_DURATION_SECONDS = 0.005
SILENCE_MARKER_TOKENS = frozenset({"SP", "AP"})
VOWEL_PHONEME_TOKENS = frozenset({"a", "e", "1", "i", "o", "2", "u", "y", "a:", "e:", "i:", "u:"})
ALLOWED_SOFA_OUTPUT_FORMATS = frozenset({"TextGrid", "htk"})
SAFE_LANGUAGE_CONFIG_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
PRAAT_FIELD_ASSIGNMENT_PATTERN = re.compile(r"^\s*(xmin|xmax|name|text|class)\s*=\s*(.+?)\s*$")


class ForcedAlignmentError(RuntimeError):
    pass


@dataclass(frozen=True)
class RawTimeInterval:
    label: str
    start_seconds: float
    end_seconds: float


@dataclass(frozen=True)
class AlignedWordInterval:
    interval_index: int
    word_text: str
    start_seconds: float
    end_seconds: float


@dataclass(frozen=True)
class AlignedPhonemeInterval:
    interval_index: int
    phoneme_label: str
    start_seconds: float
    end_seconds: float
    phoneme_duration_seconds: float


@dataclass(frozen=True)
class ForcedAlignmentResult:
    word_intervals: tuple[AlignedWordInterval, ...]
    phoneme_intervals: tuple[AlignedPhonemeInterval, ...]
    backend_name: str
    checkpoint_name: str
    device_used: str


@dataclass(frozen=True)
class SegmentAlignmentInput:
    segment_name: str
    segment_audio_path: Path
    segment_duration_seconds: float
    lyric_text: str
    normalized_words: tuple[str, ...]
    word_phoneme_sequences: tuple[tuple[str, tuple[str, ...]], ...]
    phoneme_sequence: str


class ForcedAlignmentBackend(Protocol):
    @property
    def backend_name(self) -> str: ...

    @property
    def checkpoint_name(self) -> str: ...

    def align_segment(
        self,
        alignment_input: SegmentAlignmentInput,
    ) -> tuple[list[RawTimeInterval], list[RawTimeInterval], str]: ...


def unquote_praat_string(raw_value: str) -> str:
    stripped_value = raw_value.strip()
    if len(stripped_value) >= 2 and stripped_value[0] == '"' and stripped_value[-1] == '"':
        return stripped_value[1:-1].replace('""', '"')
    return stripped_value


def normalize_interval_label(raw_label: str) -> str:
    cleaned_label = raw_label.strip()
    if not cleaned_label:
        return "SP"
    upper_label = cleaned_label.upper()
    if upper_label in {"SP", "SIL", "SILENCE", "<EPS>", "PAU"}:
        return "SP"
    if upper_label in {"AP", "BREATH", "ASP"}:
        return "AP"
    return cleaned_label


def parse_short_textgrid_tiers(
    non_empty_lines: list[str],
) -> tuple[list[RawTimeInterval], list[RawTimeInterval]]:
    words_tier: list[RawTimeInterval] = []
    phones_tier: list[RawTimeInterval] = []
    line_index = 0
    total_lines = len(non_empty_lines)

    while line_index < total_lines:
        if unquote_praat_string(non_empty_lines[line_index]) == "IntervalTier":
            if line_index + 4 >= total_lines:
                break
            tier_name = unquote_praat_string(non_empty_lines[line_index + 1]).strip().lower()
            interval_count = int(non_empty_lines[line_index + 4])
            line_index += 5
            parsed_intervals: list[RawTimeInterval] = []
            for _ in range(interval_count):
                if line_index + 2 >= total_lines:
                    break
                start_seconds = float(non_empty_lines[line_index])
                end_seconds = float(non_empty_lines[line_index + 1])
                label_text = normalize_interval_label(
                    unquote_praat_string(non_empty_lines[line_index + 2])
                )
                parsed_intervals.append(
                    RawTimeInterval(
                        label=label_text,
                        start_seconds=start_seconds,
                        end_seconds=end_seconds,
                    )
                )
                line_index += 3
            if tier_name in {"words", "word"}:
                words_tier = parsed_intervals
            elif tier_name in {"phones", "phone", "phonemes", "phoneme", "ph"}:
                phones_tier = parsed_intervals
            continue
        line_index += 1

    return words_tier, phones_tier


def parse_textgrid_tiers(
    textgrid_content: str,
) -> tuple[list[RawTimeInterval], list[RawTimeInterval]]:
    lines = textgrid_content.splitlines()
    has_long_format_markers = any("intervals [" in line or "item [" in line for line in lines)
    if not has_long_format_markers:
        non_empty_lines = [line.strip() for line in lines if line.strip()]
        return parse_short_textgrid_tiers(non_empty_lines)

    words_tier: list[RawTimeInterval] = []
    phones_tier: list[RawTimeInterval] = []
    current_tier_name: str | None = None
    in_interval_block = False
    pending_xmin: float | None = None
    pending_xmax: float | None = None

    for raw_line in lines:
        stripped_line = raw_line.strip()
        if stripped_line.startswith("item [") and stripped_line.endswith(":"):
            current_tier_name = None
            in_interval_block = False
            pending_xmin = None
            pending_xmax = None
            continue
        if stripped_line.startswith("intervals [") and stripped_line.endswith(":"):
            in_interval_block = True
            pending_xmin = None
            pending_xmax = None
            continue

        field_match = PRAAT_FIELD_ASSIGNMENT_PATTERN.match(raw_line)
        if field_match is None:
            continue
        field_name = field_match.group(1)
        field_value = field_match.group(2)

        if not in_interval_block:
            if field_name == "name":
                current_tier_name = unquote_praat_string(field_value).strip().lower()
            continue

        if field_name == "xmin":
            pending_xmin = float(field_value)
        elif field_name == "xmax":
            pending_xmax = float(field_value)
        elif field_name == "text" and pending_xmin is not None and pending_xmax is not None:
            interval = RawTimeInterval(
                label=normalize_interval_label(unquote_praat_string(field_value)),
                start_seconds=pending_xmin,
                end_seconds=pending_xmax,
            )
            if current_tier_name in {"words", "word"}:
                words_tier.append(interval)
            elif current_tier_name in {"phones", "phone", "phonemes", "phoneme", "ph"}:
                phones_tier.append(interval)
            pending_xmin = None
            pending_xmax = None

    return words_tier, phones_tier


def parse_htk_label_file(label_content: str) -> list[RawTimeInterval]:
    raw_entries: list[tuple[str, str, str]] = []
    for raw_line in label_content.splitlines():
        cleaned_line = raw_line.strip()
        if not cleaned_line:
            continue
        parts = cleaned_line.split()
        if len(parts) < 3:
            continue
        raw_entries.append((parts[0], parts[1], " ".join(parts[2:])))

    if not raw_entries:
        return []

    all_integer_timestamps = all(
        start_text.isdigit() and end_text.isdigit()
        for start_text, end_text, _ in raw_entries
    )
    maximum_timestamp = max(float(end_text) for _, end_text, _ in raw_entries)
    scale_factor = 1e-7 if (all_integer_timestamps and maximum_timestamp > 1000.0) else 1.0

    intervals: list[RawTimeInterval] = []
    for start_text, end_text, label_text in raw_entries:
        intervals.append(
            RawTimeInterval(
                label=normalize_interval_label(label_text),
                start_seconds=float(start_text) * scale_factor,
                end_seconds=float(end_text) * scale_factor,
            )
        )
    return intervals


def enforce_contiguous_intervals(
    raw_intervals: list[RawTimeInterval],
    segment_duration_seconds: float,
    minimum_duration_seconds: float = MINIMUM_INTERVAL_DURATION_SECONDS,
) -> list[RawTimeInterval]:
    if segment_duration_seconds <= minimum_duration_seconds:
        raise ForcedAlignmentError(
            f"Segment duration {segment_duration_seconds:.6f}s is too short to enforce "
            f"minimum interval duration {minimum_duration_seconds:.3f}s."
        )
    if not raw_intervals:
        raise ForcedAlignmentError("Alignment produced zero intervals.")

    clamped_intervals: list[RawTimeInterval] = []
    for interval in raw_intervals:
        start_seconds = max(0.0, min(segment_duration_seconds, float(interval.start_seconds)))
        end_seconds = max(start_seconds, min(segment_duration_seconds, float(interval.end_seconds)))
        clamped_intervals.append(
            RawTimeInterval(
                label=normalize_interval_label(interval.label),
                start_seconds=start_seconds,
                end_seconds=end_seconds,
            )
        )

    gap_filled_intervals: list[RawTimeInterval] = []
    first_interval = clamped_intervals[0]
    if (
        first_interval.start_seconds > minimum_duration_seconds
        and first_interval.label not in SILENCE_MARKER_TOKENS
    ):
        gap_filled_intervals.append(
            RawTimeInterval(
                label="SP",
                start_seconds=0.0,
                end_seconds=first_interval.start_seconds,
            )
        )

    for interval in clamped_intervals:
        if gap_filled_intervals:
            previous_end = gap_filled_intervals[-1].end_seconds
            gap_duration = interval.start_seconds - previous_end
            if gap_duration > minimum_duration_seconds:
                gap_filled_intervals.append(
                    RawTimeInterval(
                        label="SP",
                        start_seconds=previous_end,
                        end_seconds=interval.start_seconds,
                    )
                )
        gap_filled_intervals.append(interval)

    last_interval = gap_filled_intervals[-1]
    trailing_gap = segment_duration_seconds - last_interval.end_seconds
    if (
        trailing_gap > minimum_duration_seconds
        and last_interval.label not in SILENCE_MARKER_TOKENS
    ):
        gap_filled_intervals.append(
            RawTimeInterval(
                label="SP",
                start_seconds=last_interval.end_seconds,
                end_seconds=segment_duration_seconds,
            )
        )

    interval_count = len(gap_filled_intervals)
    required_minimum_total = interval_count * minimum_duration_seconds
    if required_minimum_total > segment_duration_seconds + 1e-9:
        raise ForcedAlignmentError(
            f"Cannot fit {interval_count} intervals with minimum {minimum_duration_seconds:.3f}s "
            f"duration into segment duration {segment_duration_seconds:.6f}s."
        )

    raw_durations: list[float] = []
    for index, interval in enumerate(gap_filled_intervals):
        effective_start = 0.0 if index == 0 else gap_filled_intervals[index - 1].end_seconds
        effective_end = (
            segment_duration_seconds
            if index == interval_count - 1
            else max(interval.end_seconds, effective_start)
        )
        raw_durations.append(max(0.0, effective_end - effective_start))

    remaining_budget = max(0.0, segment_duration_seconds - required_minimum_total)
    excess_durations = [
        max(0.0, duration - minimum_duration_seconds) for duration in raw_durations
    ]
    total_excess = sum(excess_durations)

    adjusted_durations: list[float] = []
    if total_excess > 0.0:
        scale = remaining_budget / total_excess
        for excess_duration in excess_durations:
            adjusted_durations.append(minimum_duration_seconds + excess_duration * scale)
    else:
        equal_share = remaining_budget / float(interval_count)
        for _ in range(interval_count):
            adjusted_durations.append(minimum_duration_seconds + equal_share)

    contiguous_intervals: list[RawTimeInterval] = []
    running_start_seconds = 0.0
    for index, (interval, duration_seconds) in enumerate(
        zip(gap_filled_intervals, adjusted_durations, strict=True)
    ):
        if index == interval_count - 1:
            end_seconds = segment_duration_seconds
        else:
            end_seconds = running_start_seconds + duration_seconds
        contiguous_intervals.append(
            RawTimeInterval(
                label=interval.label,
                start_seconds=running_start_seconds,
                end_seconds=end_seconds,
            )
        )
        running_start_seconds = end_seconds

    return contiguous_intervals


def reconstruct_word_intervals_from_phonemes(
    phoneme_intervals: list[RawTimeInterval],
    word_phoneme_sequences: tuple[tuple[str, tuple[str, ...]], ...],
    segment_duration_seconds: float,
) -> list[RawTimeInterval]:
    if not word_phoneme_sequences:
        return [
            RawTimeInterval(
                label="SP",
                start_seconds=0.0,
                end_seconds=segment_duration_seconds,
            )
        ]

    non_silence_indices = [
        index
        for index, interval in enumerate(phoneme_intervals)
        if interval.label not in SILENCE_MARKER_TOKENS
    ]
    if not non_silence_indices:
        return [
            RawTimeInterval(
                label="SP",
                start_seconds=0.0,
                end_seconds=segment_duration_seconds,
            )
        ]

    expected_phone_counts = [
        max(1, len(phonemes)) for _, phonemes in word_phoneme_sequences
    ]
    total_expected = sum(expected_phone_counts)
    actual_phone_count = len(non_silence_indices)

    word_phone_index_groups: list[tuple[str, list[int]]] = []
    cursor = 0
    for word_position, (word_text, _) in enumerate(word_phoneme_sequences):
        if cursor >= actual_phone_count:
            break
        remaining_words = len(word_phoneme_sequences) - word_position
        remaining_phones = actual_phone_count - cursor
        if word_position == len(word_phoneme_sequences) - 1:
            allocated_count = remaining_phones
        elif total_expected == actual_phone_count:
            allocated_count = expected_phone_counts[word_position]
        else:
            proportional_count = int(
                round(
                    (expected_phone_counts[word_position] / float(total_expected))
                    * actual_phone_count
                )
            )
            max_allowed = max(1, remaining_phones - (remaining_words - 1))
            allocated_count = max(1, min(max_allowed, proportional_count))
        assigned_indices = non_silence_indices[cursor : cursor + allocated_count]
        word_phone_index_groups.append((word_text, assigned_indices))
        cursor += allocated_count

    raw_word_intervals: list[RawTimeInterval] = []
    for word_text, assigned_indices in word_phone_index_groups:
        first_phone = phoneme_intervals[assigned_indices[0]]
        last_phone = phoneme_intervals[assigned_indices[-1]]
        raw_word_intervals.append(
            RawTimeInterval(
                label=word_text,
                start_seconds=first_phone.start_seconds,
                end_seconds=last_phone.end_seconds,
            )
        )

    return enforce_contiguous_intervals(
        raw_intervals=raw_word_intervals,
        segment_duration_seconds=segment_duration_seconds,
    )


def resolve_inference_device(configured_device: str) -> str:
    normalized_device = configured_device.strip().lower()
    if normalized_device == "cpu":
        return "cpu"
    if normalized_device == "cuda":
        return "cuda"
    nvidia_smi_path = shutil.which("nvidia-smi")
    if nvidia_smi_path is None:
        return "cpu"
    try:
        probe_result = subprocess.run(
            [nvidia_smi_path, "--query-gpu=name", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            check=False,
            shell=False,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return "cpu"
    if probe_result.returncode == 0 and probe_result.stdout.strip():
        return "cuda"
    return "cpu"


class MockSofaAlignmentBackend:
    @property
    def backend_name(self) -> str:
        return "mock"

    @property
    def checkpoint_name(self) -> str:
        return "mock_sofa_aligner"

    def align_segment(
        self,
        alignment_input: SegmentAlignmentInput,
    ) -> tuple[list[RawTimeInterval], list[RawTimeInterval], str]:
        raw_samples, sample_rate_hertz = soundfile.read(
            str(alignment_input.segment_audio_path),
            dtype="float64",
            always_2d=True,
        )
        mono_samples = numpy.mean(
            numpy.asarray(raw_samples, dtype=numpy.float64),
            axis=1,
            dtype=numpy.float64,
        )
        total_duration = alignment_input.segment_duration_seconds
        rms_values, frame_centers = compute_frame_rms_envelope(
            audio_samples=mono_samples,
            sample_rate_hertz=int(sample_rate_hertz),
        )
        voiced_regions, _ = detect_voiced_regions_from_rms(
            rms_values=rms_values,
            frame_centers_seconds=frame_centers,
            total_duration_seconds=total_duration,
            minimum_silence_seconds=0.10,
        )

        speech_start = max(0.0, voiced_regions[0].start_seconds)
        speech_end = min(total_duration, voiced_regions[-1].end_seconds)
        if speech_end - speech_start < 0.05:
            margin = min(0.05, total_duration * 0.05)
            speech_start = margin
            speech_end = max(speech_start + 0.02, total_duration - margin)

        word_entries = alignment_input.word_phoneme_sequences
        if not word_entries:
            silence_only = [
                RawTimeInterval(label="SP", start_seconds=0.0, end_seconds=total_duration)
            ]
            return silence_only, silence_only, "cpu"

        speech_duration = speech_end - speech_start
        weighted_words: list[tuple[str, tuple[str, ...], list[float], float]] = []
        total_weight = 0.0
        for word_text, phonemes in word_entries:
            effective_phonemes = phonemes if phonemes else (word_text,)
            phoneme_weights = [
                2.2 if phoneme in VOWEL_PHONEME_TOKENS else 1.0
                for phoneme in effective_phonemes
            ]
            word_weight = sum(phoneme_weights)
            weighted_words.append((word_text, effective_phonemes, phoneme_weights, word_weight))
            total_weight += word_weight

        raw_words: list[RawTimeInterval] = []
        raw_phonemes: list[RawTimeInterval] = []

        if speech_start >= MINIMUM_INTERVAL_DURATION_SECONDS:
            raw_words.append(
                RawTimeInterval(label="SP", start_seconds=0.0, end_seconds=speech_start)
            )
            raw_phonemes.append(
                RawTimeInterval(label="SP", start_seconds=0.0, end_seconds=speech_start)
            )

        current_time = speech_start
        for word_text, effective_phonemes, phoneme_weights, word_weight in weighted_words:
            word_duration = (word_weight / total_weight) * speech_duration
            word_start = current_time
            word_end = min(speech_end, word_start + word_duration)
            raw_words.append(
                RawTimeInterval(
                    label=word_text,
                    start_seconds=word_start,
                    end_seconds=word_end,
                )
            )

            phoneme_cursor = word_start
            for phoneme_label, phoneme_weight in zip(
                effective_phonemes,
                phoneme_weights,
                strict=True,
            ):
                phoneme_duration = (phoneme_weight / word_weight) * (word_end - word_start)
                phoneme_end = min(word_end, phoneme_cursor + phoneme_duration)
                raw_phonemes.append(
                    RawTimeInterval(
                        label=phoneme_label,
                        start_seconds=phoneme_cursor,
                        end_seconds=phoneme_end,
                    )
                )
                phoneme_cursor = phoneme_end

            current_time = word_end

        if total_duration - speech_end >= MINIMUM_INTERVAL_DURATION_SECONDS:
            raw_words.append(
                RawTimeInterval(label="SP", start_seconds=speech_end, end_seconds=total_duration)
            )
            raw_phonemes.append(
                RawTimeInterval(label="SP", start_seconds=speech_end, end_seconds=total_duration)
            )

        return raw_words, raw_phonemes, "cpu"


class SofaSubprocessAlignmentBackend:
    def __init__(
        self,
        python_executable: str,
        sofa_repo_directory: Path,
        sofa_checkpoint_file: Path,
        sofa_dictionary_file: Path,
        sofa_language_config: str,
        sofa_output_format: str,
        sofa_device: str,
        timeout_seconds: int = 300,
    ) -> None:
        self.python_executable = python_executable.strip()
        self.sofa_repo_directory = sofa_repo_directory
        self.sofa_checkpoint_file = sofa_checkpoint_file
        self.sofa_dictionary_file = sofa_dictionary_file
        self.sofa_language_config = sofa_language_config.strip()
        self.sofa_output_format = sofa_output_format.strip()
        self.sofa_device = sofa_device.strip()
        self.timeout_seconds = timeout_seconds

    @property
    def backend_name(self) -> str:
        return "sofa"

    @property
    def checkpoint_name(self) -> str:
        return self.sofa_checkpoint_file.name

    def validate_runtime_configuration(self) -> Path:
        if not self.python_executable:
            raise ForcedAlignmentError("SOFA_PYTHON_EXECUTABLE is not configured.")
        if self.sofa_output_format not in ALLOWED_SOFA_OUTPUT_FORMATS:
            raise ForcedAlignmentError(
                f"Unsupported SOFA output format {self.sofa_output_format!r}. "
                f"Expected one of: {sorted(ALLOWED_SOFA_OUTPUT_FORMATS)}."
            )
        if not SAFE_LANGUAGE_CONFIG_PATTERN.fullmatch(self.sofa_language_config):
            raise ForcedAlignmentError(
                f"Invalid SOFA language config: {self.sofa_language_config!r}."
            )
        infer_script_path = self.sofa_repo_directory / "infer.py"
        if not infer_script_path.is_file():
            raise ForcedAlignmentError(
                f"SOFA inference script was not found at {infer_script_path}. "
                f"Configure SOFA_REPO_PATH or set SOFA_USE_MOCK=true for offline testing."
            )
        if not self.sofa_checkpoint_file.is_file():
            raise ForcedAlignmentError(
                f"SOFA checkpoint file was not found at {self.sofa_checkpoint_file}. "
                f"Configure SOFA_CHECKPOINT_PATH or set SOFA_USE_MOCK=true."
            )
        if not self.sofa_dictionary_file.is_file():
            raise ForcedAlignmentError(
                f"SOFA dictionary file was not found at {self.sofa_dictionary_file}. "
                f"Configure SOFA_DICTIONARY_PATH or set SOFA_USE_MOCK=true."
            )
        return infer_script_path

    def build_runtime_dictionary(
        self,
        destination_dictionary_path: Path,
        word_phoneme_sequences: tuple[tuple[str, tuple[str, ...]], ...],
    ) -> None:
        base_lines = self.sofa_dictionary_file.read_text(encoding="utf-8").splitlines()
        existing_words: set[str] = set()
        merged_lines: list[str] = []

        for raw_line in base_lines:
            cleaned_line = raw_line.strip()
            if not cleaned_line:
                continue
            first_token = cleaned_line.split()[0]
            existing_words.add(first_token)
            merged_lines.append(cleaned_line)

        for word_text, phonemes in word_phoneme_sequences:
            if word_text and phonemes and word_text not in existing_words:
                merged_lines.append(f"{word_text}\t{' '.join(phonemes)}")
                existing_words.add(word_text)

        destination_dictionary_path.write_text(
            "\n".join(merged_lines) + "\n",
            encoding="utf-8",
        )

    def build_command(
        self,
        infer_script_path: Path,
        staging_audio_folder: Path,
        runtime_dictionary_path: Path,
    ) -> list[str]:
        return [
            self.python_executable,
            str(infer_script_path),
            "--ckpt",
            str(self.sofa_checkpoint_file),
            "--folder",
            str(staging_audio_folder),
            "--dictionary",
            str(runtime_dictionary_path),
            "--out_formats",
            self.sofa_output_format.lower(),
        ]

    def locate_generated_alignment_output(
        self,
        staging_audio_folder: Path,
        segment_name: str,
    ) -> tuple[str, Path]:
        textgrid_candidates = [
            staging_audio_folder / "TextGrid" / f"{segment_name}.TextGrid",
            staging_audio_folder / "textgrid" / f"{segment_name}.TextGrid",
            staging_audio_folder / f"{segment_name}.TextGrid",
        ]
        for candidate_path in textgrid_candidates:
            if candidate_path.is_file():
                return "TextGrid", candidate_path

        htk_candidates = [
            staging_audio_folder / "htk" / "phones" / f"{segment_name}.lab",
            staging_audio_folder / "phones" / f"{segment_name}.lab",
            staging_audio_folder / "htk" / f"{segment_name}.lab",
        ]
        for candidate_path in htk_candidates:
            if candidate_path.is_file():
                return "htk", candidate_path

        discovered_textgrids = sorted(staging_audio_folder.rglob("*.TextGrid"))
        if discovered_textgrids:
            return "TextGrid", discovered_textgrids[0]

        raise ForcedAlignmentError(
            f"SOFA inference completed without producing a .TextGrid or HTK .lab output "
            f"for segment {segment_name}."
        )

    def align_segment(
        self,
        alignment_input: SegmentAlignmentInput,
    ) -> tuple[list[RawTimeInterval], list[RawTimeInterval], str]:
        infer_script_path = self.validate_runtime_configuration()
        resolved_device = resolve_inference_device(self.sofa_device)

        with tempfile.TemporaryDirectory(prefix="sedagrid_sofa_align_") as temporary_directory:
            temporary_root = Path(temporary_directory)
            staging_audio_folder = temporary_root / "inputs"
            staging_audio_folder.mkdir(parents=True, exist_ok=True)
            staged_wav_path = staging_audio_folder / f"{alignment_input.segment_name}.wav"
            staged_lab_path = staging_audio_folder / f"{alignment_input.segment_name}.lab"
            runtime_dictionary_path = temporary_root / "runtime_dictionary.txt"

            shutil.copy2(alignment_input.segment_audio_path, staged_wav_path)
            staged_lab_path.write_text(
                " ".join(alignment_input.normalized_words) + "\n",
                encoding="utf-8",
            )
            self.build_runtime_dictionary(
                destination_dictionary_path=runtime_dictionary_path,
                word_phoneme_sequences=alignment_input.word_phoneme_sequences,
            )

            command_arguments = self.build_command(
                infer_script_path=infer_script_path,
                staging_audio_folder=staging_audio_folder,
                runtime_dictionary_path=runtime_dictionary_path,
            )
            formatted_command = shlex.join(command_arguments)
            logger.info(
                "Executing SOFA forced alignment command (device=%s, language=%s): %s",
                resolved_device,
                self.sofa_language_config,
                formatted_command,
            )

            subprocess_environment = os.environ.copy()
            subprocess_environment["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"
            subprocess_environment["OMP_NUM_THREADS"] = "1"
            subprocess_environment["SEDAGRID_SOFA_LANGUAGE"] = self.sofa_language_config
            if resolved_device == "cpu":
                subprocess_environment["CUDA_VISIBLE_DEVICES"] = ""

            try:
                completed_process = subprocess.run(
                    command_arguments,
                    cwd=str(self.sofa_repo_directory),
                    env=subprocess_environment,
                    capture_output=True,
                    text=True,
                    check=False,
                    shell=False,
                    timeout=self.timeout_seconds,
                )
            except FileNotFoundError as error:
                raise ForcedAlignmentError(
                    f"SOFA Python executable not found while running `{formatted_command}`: "
                    f"{error}. Verify SOFA_PYTHON_EXECUTABLE or set SOFA_USE_MOCK=true."
                ) from error
            except subprocess.TimeoutExpired as error:
                raise ForcedAlignmentError(
                    f"SOFA forced alignment timed out after {self.timeout_seconds}s: "
                    f"`{formatted_command}`."
                ) from error

            if completed_process.returncode != 0:
                captured_stderr = completed_process.stderr.strip() or "(empty stderr)"
                logger.error(
                    "SOFA forced alignment failed (exit %s): %s | stderr: %s",
                    completed_process.returncode,
                    formatted_command,
                    captured_stderr,
                )
                raise ForcedAlignmentError(
                    f"SOFA forced alignment exited with status {completed_process.returncode}: "
                    f"`{formatted_command}`. stderr: {captured_stderr}"
                )

            output_kind, output_file_path = self.locate_generated_alignment_output(
                staging_audio_folder=staging_audio_folder,
                segment_name=alignment_input.segment_name,
            )
            output_content = output_file_path.read_text(encoding="utf-8")

            if output_kind == "TextGrid":
                raw_words, raw_phones = parse_textgrid_tiers(output_content)
                if not raw_phones:
                    raise ForcedAlignmentError(
                        f"SOFA TextGrid output {output_file_path.name} contained no phone tier."
                    )
                if not raw_words:
                    raw_words = reconstruct_word_intervals_from_phonemes(
                        phoneme_intervals=raw_phones,
                        word_phoneme_sequences=alignment_input.word_phoneme_sequences,
                        segment_duration_seconds=alignment_input.segment_duration_seconds,
                    )
                return raw_words, raw_phones, resolved_device

            raw_phones = parse_htk_label_file(output_content)
            if not raw_phones:
                raise ForcedAlignmentError(
                    f"SOFA HTK label output {output_file_path.name} contained no phone intervals."
                )
            raw_words = reconstruct_word_intervals_from_phonemes(
                phoneme_intervals=raw_phones,
                word_phoneme_sequences=alignment_input.word_phoneme_sequences,
                segment_duration_seconds=alignment_input.segment_duration_seconds,
            )
            return raw_words, raw_phones, resolved_device


class ForcedAlignmentService:
    def __init__(
        self,
        application_settings: ApplicationSettings,
        alignment_backend: ForcedAlignmentBackend | None = None,
    ) -> None:
        self.application_settings = application_settings
        self.audio_processing_service = AudioProcessingService(application_settings)
        self.alignment_backend: ForcedAlignmentBackend = (
            alignment_backend or self.build_configured_backend()
        )

    def build_configured_backend(self) -> ForcedAlignmentBackend:
        if self.application_settings.sofa_use_mock:
            return MockSofaAlignmentBackend()
        return SofaSubprocessAlignmentBackend(
            python_executable=self.application_settings.sofa_python_executable,
            sofa_repo_directory=self.application_settings.get_sofa_repo_directory(),
            sofa_checkpoint_file=self.application_settings.get_sofa_checkpoint_file(),
            sofa_dictionary_file=self.application_settings.get_sofa_dictionary_file(),
            sofa_language_config=self.application_settings.sofa_language_config,
            sofa_output_format=self.application_settings.sofa_output_format,
            sofa_device=self.application_settings.sofa_device,
            timeout_seconds=self.application_settings.sofa_inference_timeout_seconds,
        )

    def build_word_phoneme_pairs(
        self,
        lyric_text: str,
        g2p_phoneme_sequence: str | None,
    ) -> tuple[tuple[str, ...], tuple[tuple[str, tuple[str, ...]], ...], str]:
        normalized_words = tuple(tokenize_turkish_lyrics(lyric_text))
        if not normalized_words:
            raise ForcedAlignmentError(
                "Cannot align audio segment because lyric text contains no words."
            )

        edited_phoneme_tokens = (
            [token for token in g2p_phoneme_sequence.split() if token]
            if g2p_phoneme_sequence is not None
            else []
        )

        g2p_service = TurkishG2PService(self.application_settings)
        word_phoneme_pairs: list[tuple[str, tuple[str, ...]]] = []

        if self.application_settings.mfa_g2p_use_mock or not edited_phoneme_tokens:
            g2p_result = g2p_service.convert_lyrics_to_phonemes(lyric_text)
            g2p_word_list = [
                (entry.word, entry.phonemes)
                for entry in g2p_result.word_pronunciations
                if entry.phonemes
            ]
            g2p_flat_phonemes = [
                phoneme for _, phonemes in g2p_word_list for phoneme in phonemes
            ]
            if (
                edited_phoneme_tokens
                and edited_phoneme_tokens != g2p_flat_phonemes
            ):
                word_phoneme_pairs = self.distribute_phonemes_across_words(
                    normalized_words=normalized_words,
                    phoneme_tokens=edited_phoneme_tokens,
                )
                return (
                    normalized_words,
                    tuple(word_phoneme_pairs),
                    " ".join(edited_phoneme_tokens),
                )
            if g2p_word_list and len(g2p_word_list) == len(normalized_words):
                return (
                    normalized_words,
                    tuple(g2p_word_list),
                    " ".join(g2p_flat_phonemes),
                )

        if edited_phoneme_tokens:
            word_phoneme_pairs = self.distribute_phonemes_across_words(
                normalized_words=normalized_words,
                phoneme_tokens=edited_phoneme_tokens,
            )
            return (
                normalized_words,
                tuple(word_phoneme_pairs),
                " ".join(edited_phoneme_tokens),
            )

        raise ForcedAlignmentError(
            "Segment has no phoneme sequence. Run Turkish G2P before forced alignment."
        )

    def distribute_phonemes_across_words(
        self,
        normalized_words: tuple[str, ...],
        phoneme_tokens: list[str],
    ) -> list[tuple[str, tuple[str, ...]]]:
        non_silence_tokens = [
            token for token in phoneme_tokens if token.upper() not in SILENCE_MARKER_TOKENS
        ]
        if not non_silence_tokens:
            return [(word, ()) for word in normalized_words]

        character_weights = [
            max(1, sum(1 for character in word if character.isalpha()))
            for word in normalized_words
        ]
        total_weight = sum(character_weights)
        total_phonemes = len(non_silence_tokens)
        distributed_pairs: list[tuple[str, tuple[str, ...]]] = []
        cursor = 0

        for word_index, (word, weight) in enumerate(
            zip(normalized_words, character_weights, strict=True)
        ):
            if cursor >= total_phonemes:
                distributed_pairs.append((word, ()))
                continue
            remaining_words = len(normalized_words) - word_index
            remaining_phonemes = total_phonemes - cursor
            if word_index == len(normalized_words) - 1:
                take_count = remaining_phonemes
            else:
                proportional_take = int(round((weight / float(total_weight)) * total_phonemes))
                max_take = max(1, remaining_phonemes - (remaining_words - 1))
                take_count = max(1, min(max_take, proportional_take))
            assigned = tuple(non_silence_tokens[cursor : cursor + take_count])
            distributed_pairs.append((word, assigned))
            cursor += take_count

        return distributed_pairs

    def align_audio_segment(
        self,
        segment_name: str,
        segment_audio_relative_path: str,
        lyric_text: str,
        g2p_phoneme_sequence: str | None,
    ) -> ForcedAlignmentResult:
        segment_audio_path = self.audio_processing_service.resolve_storage_file(
            segment_audio_relative_path
        )
        if not segment_audio_path.is_file():
            raise ForcedAlignmentError(
                f"Segment audio WAV file for {segment_name} is missing on disk."
            )
        audio_metadata = self.audio_processing_service.inspect_wav_file(segment_audio_path)
        normalized_words, word_phoneme_sequences, resolved_phoneme_sequence = (
            self.build_word_phoneme_pairs(
                lyric_text=lyric_text,
                g2p_phoneme_sequence=g2p_phoneme_sequence,
            )
        )
        alignment_input = SegmentAlignmentInput(
            segment_name=segment_name,
            segment_audio_path=segment_audio_path,
            segment_duration_seconds=audio_metadata.duration_seconds,
            lyric_text=lyric_text,
            normalized_words=normalized_words,
            word_phoneme_sequences=word_phoneme_sequences,
            phoneme_sequence=resolved_phoneme_sequence,
        )

        raw_words, raw_phonemes, device_used = self.alignment_backend.align_segment(
            alignment_input
        )
        contiguous_phonemes = enforce_contiguous_intervals(
            raw_intervals=raw_phonemes,
            segment_duration_seconds=audio_metadata.duration_seconds,
        )
        contiguous_words = enforce_contiguous_intervals(
            raw_intervals=raw_words,
            segment_duration_seconds=audio_metadata.duration_seconds,
        )

        aligned_phonemes = tuple(
            AlignedPhonemeInterval(
                interval_index=interval_index,
                phoneme_label=interval.label,
                start_seconds=interval.start_seconds,
                end_seconds=interval.end_seconds,
                phoneme_duration_seconds=interval.end_seconds - interval.start_seconds,
            )
            for interval_index, interval in enumerate(contiguous_phonemes)
        )
        aligned_words = tuple(
            AlignedWordInterval(
                interval_index=interval_index,
                word_text=interval.label,
                start_seconds=interval.start_seconds,
                end_seconds=interval.end_seconds,
            )
            for interval_index, interval in enumerate(contiguous_words)
        )

        return ForcedAlignmentResult(
            word_intervals=aligned_words,
            phoneme_intervals=aligned_phonemes,
            backend_name=self.alignment_backend.backend_name,
            checkpoint_name=self.alignment_backend.checkpoint_name,
            device_used=device_used,
        )
