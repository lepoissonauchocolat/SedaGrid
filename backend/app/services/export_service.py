import csv
import io
import shutil
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from app.configuration import ApplicationSettings
from app.database.models import AudioSegment, Project
from app.services.audio_processing_service import (
    AudioProcessingError,
    AudioProcessingService,
)
from app.utils.turkish_text_normalizer import build_ascii_safe_slug

ExportFormat = Literal["sofa", "textgrid", "combined"]

MAXIMUM_DURATION_TOLERANCE_SECONDS = 0.002
SILENCE_PHONEME_TOKENS = frozenset({"SP", "AP"})


class ExportValidationError(ValueError):
    pass


@dataclass(frozen=True)
class ExportInterval:
    label: str
    start_seconds: float
    end_seconds: float


@dataclass(frozen=True)
class SegmentExportValidationReport:
    audio_segment_id: int
    segment_name: str
    alignment_status: str
    wav_duration_seconds: float
    word_count: int
    phoneme_count: int
    phoneme_duration_sum_seconds: float
    duration_drift_seconds: float
    is_valid: bool
    validation_errors: tuple[str, ...]


@dataclass(frozen=True)
class ValidatedSegmentExportBundle:
    export_segment_name: str
    wav_file_path: Path
    wav_duration_seconds: float
    word_intervals: tuple[ExportInterval, ...]
    phoneme_intervals: tuple[ExportInterval, ...]
    phoneme_sequence: str
    phoneme_durations_text: str


@dataclass(frozen=True)
class ProjectExportPreview:
    project_id: int
    project_name: str
    include_all_segments: bool
    total_segment_count: int
    approved_segment_count: int
    candidate_segment_count: int
    valid_segment_count: int
    invalid_segment_count: int
    can_export: bool
    segment_reports: tuple[SegmentExportValidationReport, ...]


def escape_praat_text(raw_text: str) -> str:
    return raw_text.replace('"', '""')


def serialize_praat_textgrid(
    wav_duration_seconds: float,
    word_intervals: tuple[ExportInterval, ...],
    phoneme_intervals: tuple[ExportInterval, ...],
) -> str:
    formatted_xmax = f"{wav_duration_seconds:.6f}"
    lines: list[str] = [
        'File type = "ooTextFile"',
        'Object class = "TextGrid"',
        "",
        "xmin = 0",
        f"xmax = {formatted_xmax}",
        "tiers? <exists>",
        "size = 2",
        "item []:",
    ]

    tier_definitions = (
        (1, "words", word_intervals),
        (2, "phones", phoneme_intervals),
    )

    for tier_number, tier_name, intervals in tier_definitions:
        lines.extend(
            [
                f"    item [{tier_number}]:",
                '        class = "IntervalTier"',
                f'        name = "{tier_name}"',
                "        xmin = 0",
                f"        xmax = {formatted_xmax}",
                f"        intervals: size = {len(intervals)}",
            ]
        )
        for interval_position, interval in enumerate(intervals, start=1):
            escaped_label = escape_praat_text(interval.label)
            lines.extend(
                [
                    f"        intervals [{interval_position}]:",
                    f"            xmin = {interval.start_seconds:.6f}",
                    f"            xmax = {interval.end_seconds:.6f}",
                    f'            text = "{escaped_label}"',
                ]
            )

    return "\n".join(lines) + "\n"


def serialize_sofa_transcriptions_csv(
    validated_bundles: list[ValidatedSegmentExportBundle],
) -> str:
    string_buffer = io.StringIO()
    csv_writer = csv.writer(string_buffer, lineterminator="\n")
    csv_writer.writerow(["name", "ph_seq", "ph_dur"])
    for bundle in validated_bundles:
        csv_writer.writerow(
            [
                bundle.export_segment_name,
                bundle.phoneme_sequence,
                bundle.phoneme_durations_text,
            ]
        )
    return string_buffer.getvalue()


def adjust_formatted_durations_to_wav_duration(
    phoneme_labels: list[str],
    raw_durations_seconds: list[float],
    wav_duration_seconds: float,
) -> list[float]:
    rounded_durations = [round(duration, 6) for duration in raw_durations_seconds]
    current_sum = sum(rounded_durations)
    residual_seconds = round(wav_duration_seconds - current_sum, 6)

    if abs(residual_seconds) == 0.0:
        return rounded_durations

    target_index = len(rounded_durations) - 1
    if phoneme_labels[-1] in SILENCE_PHONEME_TOKENS:
        target_index = len(rounded_durations) - 1
    else:
        for reverse_index in range(len(phoneme_labels) - 1, -1, -1):
            if phoneme_labels[reverse_index] in SILENCE_PHONEME_TOKENS:
                candidate_adjusted = round(
                    rounded_durations[reverse_index] + residual_seconds,
                    6,
                )
                if candidate_adjusted > 0.0:
                    target_index = reverse_index
                    break

    adjusted_target = round(rounded_durations[target_index] + residual_seconds, 6)
    if adjusted_target <= 0.0:
        raise ExportValidationError(
            "Unable to reconcile floating-point duration residual while keeping "
            "all phoneme durations strictly positive."
        )
    adjusted_durations = list(rounded_durations)
    adjusted_durations[target_index] = adjusted_target
    return adjusted_durations


def build_contiguous_export_intervals(
    labels: list[str],
    durations_seconds: list[float],
    wav_duration_seconds: float,
) -> tuple[ExportInterval, ...]:
    intervals: list[ExportInterval] = []
    running_start_seconds = 0.0
    total_count = len(labels)
    for index, (label, duration_seconds) in enumerate(
        zip(labels, durations_seconds, strict=True)
    ):
        end_seconds = (
            wav_duration_seconds
            if index == total_count - 1
            else running_start_seconds + duration_seconds
        )
        intervals.append(
            ExportInterval(
                label=label,
                start_seconds=running_start_seconds,
                end_seconds=end_seconds,
            )
        )
        running_start_seconds = end_seconds
    return tuple(intervals)


def resolve_unique_export_segment_name(
    raw_segment_name: str,
    audio_segment_id: int,
    used_names: set[str],
) -> str:
    safe_base_name = build_ascii_safe_slug(
        raw_segment_name,
        fallback_slug=f"segment_{audio_segment_id}",
    )
    candidate_name = safe_base_name
    if candidate_name in used_names:
        candidate_name = f"{safe_base_name}_seg{audio_segment_id}"
    suffix_counter = 2
    while candidate_name in used_names:
        candidate_name = f"{safe_base_name}_seg{audio_segment_id}_{suffix_counter}"
        suffix_counter += 1
    used_names.add(candidate_name)
    return candidate_name


class ExportService:
    def __init__(self, application_settings: ApplicationSettings) -> None:
        self.application_settings = application_settings
        self.audio_processing_service = AudioProcessingService(application_settings)

    def collect_project_segments(
        self,
        project: Project,
    ) -> list[AudioSegment]:
        ordered_recordings = sorted(
            project.vocal_recordings,
            key=lambda recording: recording.id,
        )
        collected_segments: list[AudioSegment] = []
        for vocal_recording in ordered_recordings:
            ordered_segments = sorted(
                vocal_recording.audio_segments,
                key=lambda segment: (segment.segment_index, segment.id),
            )
            collected_segments.extend(ordered_segments)
        return collected_segments

    def validate_segment_for_export(
        self,
        audio_segment: AudioSegment,
        used_export_names: set[str],
    ) -> tuple[SegmentExportValidationReport, ValidatedSegmentExportBundle | None]:
        validation_errors: list[str] = []
        wav_file_path: Path | None = None
        wav_duration_seconds = float(audio_segment.duration_seconds)

        try:
            resolved_wav_path = self.audio_processing_service.resolve_storage_file(
                audio_segment.segment_audio_relative_path
            )
            if not resolved_wav_path.is_file():
                validation_errors.append("Segment WAV file is missing on disk.")
            else:
                wav_metadata = self.audio_processing_service.inspect_wav_file(
                    resolved_wav_path
                )
                wav_duration_seconds = wav_metadata.duration_seconds
                wav_file_path = resolved_wav_path
        except AudioProcessingError as error:
            validation_errors.append(str(error))

        ordered_phonemes = sorted(
            audio_segment.phoneme_annotations,
            key=lambda item: (item.interval_index, item.id),
        )
        ordered_words = sorted(
            audio_segment.word_annotations,
            key=lambda item: (item.interval_index, item.id),
        )

        if not ordered_phonemes:
            validation_errors.append("Segment has no phoneme annotations.")
        if not ordered_words:
            validation_errors.append("Segment has no word annotations.")

        phoneme_labels: list[str] = []
        phoneme_durations: list[float] = []
        for index, phoneme in enumerate(ordered_phonemes):
            cleaned_label = phoneme.phoneme_label.strip()
            if not cleaned_label:
                validation_errors.append(f"Phoneme interval {index} has a blank label.")
            elif any(character.isspace() for character in cleaned_label):
                validation_errors.append(
                    f"Phoneme interval {index} ({cleaned_label!r}) contains whitespace."
                )
            duration_value = float(phoneme.end_seconds) - float(phoneme.start_seconds)
            if duration_value <= 0.0:
                validation_errors.append(
                    f"Phoneme interval {index} ({cleaned_label}) has non-positive duration."
                )
            if (
                index == 0
                and abs(float(phoneme.start_seconds) - 0.0)
                > MAXIMUM_DURATION_TOLERANCE_SECONDS
            ):
                validation_errors.append("Phoneme tier does not start at 0.0 seconds.")
            if index > 0:
                previous_end = float(ordered_phonemes[index - 1].end_seconds)
                if (
                    abs(float(phoneme.start_seconds) - previous_end)
                    > MAXIMUM_DURATION_TOLERANCE_SECONDS
                ):
                    validation_errors.append(
                        f"Phoneme tier has a gap or overlap between intervals "
                        f"{index - 1} and {index}."
                    )
            phoneme_labels.append(cleaned_label)
            phoneme_durations.append(duration_value)

        word_intervals: list[ExportInterval] = []
        for index, word in enumerate(ordered_words):
            cleaned_word = word.word_text.strip()
            if not cleaned_word:
                validation_errors.append(f"Word interval {index} has a blank label.")
            word_duration = float(word.end_seconds) - float(word.start_seconds)
            if word_duration <= 0.0:
                validation_errors.append(
                    f"Word interval {index} ({cleaned_word}) has non-positive duration."
                )
            if (
                index == 0
                and abs(float(word.start_seconds) - 0.0)
                > MAXIMUM_DURATION_TOLERANCE_SECONDS
            ):
                validation_errors.append("Word tier does not start at 0.0 seconds.")
            if index > 0:
                previous_word_end = float(ordered_words[index - 1].end_seconds)
                if (
                    abs(float(word.start_seconds) - previous_word_end)
                    > MAXIMUM_DURATION_TOLERANCE_SECONDS
                ):
                    validation_errors.append(
                        f"Word tier has a gap or overlap between intervals "
                        f"{index - 1} and {index}."
                    )
            word_start = 0.0 if index == 0 else word_intervals[index - 1].end_seconds
            word_end = (
                wav_duration_seconds
                if index == len(ordered_words) - 1
                else float(word.end_seconds)
            )
            word_intervals.append(
                ExportInterval(
                    label=cleaned_word,
                    start_seconds=word_start,
                    end_seconds=word_end,
                )
            )

        if ordered_words:
            last_word_end = float(ordered_words[-1].end_seconds)
            if abs(last_word_end - wav_duration_seconds) > MAXIMUM_DURATION_TOLERANCE_SECONDS:
                validation_errors.append(
                    f"Word tier end ({last_word_end:.6f}s) deviates from WAV duration "
                    f"({wav_duration_seconds:.6f}s) beyond 0.002s tolerance."
                )

        phoneme_duration_sum = sum(phoneme_durations)
        duration_drift_seconds = abs(phoneme_duration_sum - wav_duration_seconds)
        if ordered_phonemes and duration_drift_seconds > MAXIMUM_DURATION_TOLERANCE_SECONDS:
            validation_errors.append(
                f"Sum of phoneme durations ({phoneme_duration_sum:.6f}s) deviates from "
                f"WAV duration ({wav_duration_seconds:.6f}s) by {duration_drift_seconds:.6f}s "
                f"(exceeds 0.002s tolerance)."
            )

        if validation_errors or wav_file_path is None:
            report = SegmentExportValidationReport(
                audio_segment_id=audio_segment.id,
                segment_name=audio_segment.segment_name,
                alignment_status=audio_segment.alignment_status,
                wav_duration_seconds=wav_duration_seconds,
                word_count=len(ordered_words),
                phoneme_count=len(ordered_phonemes),
                phoneme_duration_sum_seconds=phoneme_duration_sum,
                duration_drift_seconds=duration_drift_seconds,
                is_valid=False,
                validation_errors=tuple(validation_errors),
            )
            return report, None

        try:
            adjusted_durations = adjust_formatted_durations_to_wav_duration(
                phoneme_labels=phoneme_labels,
                raw_durations_seconds=phoneme_durations,
                wav_duration_seconds=wav_duration_seconds,
            )
        except ExportValidationError as error:
            report = SegmentExportValidationReport(
                audio_segment_id=audio_segment.id,
                segment_name=audio_segment.segment_name,
                alignment_status=audio_segment.alignment_status,
                wav_duration_seconds=wav_duration_seconds,
                word_count=len(ordered_words),
                phoneme_count=len(ordered_phonemes),
                phoneme_duration_sum_seconds=phoneme_duration_sum,
                duration_drift_seconds=duration_drift_seconds,
                is_valid=False,
                validation_errors=(str(error),),
            )
            return report, None

        phoneme_sequence = " ".join(phoneme_labels)
        phoneme_durations_text = " ".join(
            f"{duration:.6f}" for duration in adjusted_durations
        )

        if len(phoneme_sequence.split()) != len(phoneme_durations_text.split()):
            raise ExportValidationError(
                f"Phoneme sequence token count does not match duration count for "
                f"{audio_segment.segment_name}."
            )
        recomputed_sum = sum(float(token) for token in phoneme_durations_text.split())
        recomputed_drift = abs(recomputed_sum - wav_duration_seconds)
        if recomputed_drift > MAXIMUM_DURATION_TOLERANCE_SECONDS:
            raise ExportValidationError(
                f"Post-adjustment phoneme duration sum deviates from WAV duration by "
                f"{recomputed_drift:.6f}s."
            )

        export_segment_name = resolve_unique_export_segment_name(
            raw_segment_name=audio_segment.segment_name,
            audio_segment_id=audio_segment.id,
            used_names=used_export_names,
        )
        contiguous_phoneme_intervals = build_contiguous_export_intervals(
            labels=phoneme_labels,
            durations_seconds=adjusted_durations,
            wav_duration_seconds=wav_duration_seconds,
        )

        bundle = ValidatedSegmentExportBundle(
            export_segment_name=export_segment_name,
            wav_file_path=wav_file_path,
            wav_duration_seconds=wav_duration_seconds,
            word_intervals=tuple(word_intervals),
            phoneme_intervals=contiguous_phoneme_intervals,
            phoneme_sequence=phoneme_sequence,
            phoneme_durations_text=phoneme_durations_text,
        )
        report = SegmentExportValidationReport(
            audio_segment_id=audio_segment.id,
            segment_name=export_segment_name,
            alignment_status=audio_segment.alignment_status,
            wav_duration_seconds=wav_duration_seconds,
            word_count=len(word_intervals),
            phoneme_count=len(phoneme_labels),
            phoneme_duration_sum_seconds=recomputed_sum,
            duration_drift_seconds=recomputed_drift,
            is_valid=True,
            validation_errors=(),
        )
        return report, bundle

    def evaluate_project_export(
        self,
        project: Project,
        include_all_segments: bool = False,
    ) -> tuple[ProjectExportPreview, list[ValidatedSegmentExportBundle]]:
        all_segments = self.collect_project_segments(project)
        approved_segments = [
            segment for segment in all_segments if segment.alignment_status == "approved"
        ]
        candidate_segments = all_segments if include_all_segments else approved_segments

        used_export_names: set[str] = set()
        reports: list[SegmentExportValidationReport] = []
        valid_bundles: list[ValidatedSegmentExportBundle] = []

        for audio_segment in candidate_segments:
            report, bundle = self.validate_segment_for_export(
                audio_segment=audio_segment,
                used_export_names=used_export_names,
            )
            reports.append(report)
            if bundle is not None:
                valid_bundles.append(bundle)

        valid_count = len(valid_bundles)
        invalid_count = len(reports) - valid_count
        can_export = valid_count > 0 and invalid_count == 0

        preview = ProjectExportPreview(
            project_id=project.id,
            project_name=project.name,
            include_all_segments=include_all_segments,
            total_segment_count=len(all_segments),
            approved_segment_count=len(approved_segments),
            candidate_segment_count=len(candidate_segments),
            valid_segment_count=valid_count,
            invalid_segment_count=invalid_count,
            can_export=can_export,
            segment_reports=tuple(reports),
        )
        return preview, valid_bundles

    def require_valid_bundles(
        self,
        project: Project,
        include_all_segments: bool,
    ) -> list[ValidatedSegmentExportBundle]:
        preview, valid_bundles = self.evaluate_project_export(
            project=project,
            include_all_segments=include_all_segments,
        )
        if preview.candidate_segment_count == 0:
            if include_all_segments:
                raise ExportValidationError(
                    "Project contains no audio segments to export."
                )
            raise ExportValidationError(
                "Project has no approved segments to export. Approve segments in the "
                "editor or enable include_all_segments."
            )
        if preview.invalid_segment_count > 0:
            failing_summaries = [
                f"{report.segment_name}: {'; '.join(report.validation_errors)}"
                for report in preview.segment_reports
                if not report.is_valid
            ]
            raise ExportValidationError(
                "Pre-export validation failed for one or more segments: "
                + " | ".join(failing_summaries)
            )
        return valid_bundles

    def build_project_export_zip(
        self,
        project: Project,
        export_format: ExportFormat = "combined",
        include_all_segments: bool = False,
    ) -> tuple[bytes, str, int]:
        valid_bundles = self.require_valid_bundles(
            project=project,
            include_all_segments=include_all_segments,
        )
        archive_buffer = io.BytesIO()
        with zipfile.ZipFile(
            archive_buffer,
            mode="w",
            compression=zipfile.ZIP_DEFLATED,
        ) as zip_archive:
            if export_format in {"sofa", "combined"}:
                transcriptions_csv = serialize_sofa_transcriptions_csv(valid_bundles)
                zip_archive.writestr(
                    "transcriptions.csv",
                    transcriptions_csv.encode("utf-8"),
                )
                for bundle in valid_bundles:
                    zip_archive.write(
                        filename=bundle.wav_file_path,
                        arcname=f"wavs/{bundle.export_segment_name}.wav",
                    )

            if export_format in {"textgrid", "combined"}:
                textgrid_prefix = "textgrids/" if export_format == "combined" else ""
                for bundle in valid_bundles:
                    textgrid_content = serialize_praat_textgrid(
                        wav_duration_seconds=bundle.wav_duration_seconds,
                        word_intervals=bundle.word_intervals,
                        phoneme_intervals=bundle.phoneme_intervals,
                    )
                    zip_archive.writestr(
                        f"{textgrid_prefix}{bundle.export_segment_name}.TextGrid",
                        textgrid_content.encode("utf-8"),
                    )

        project_slug = build_ascii_safe_slug(
            project.name,
            fallback_slug=f"project_{project.id}",
        )
        download_filename = f"{project_slug}_{export_format}_export.zip"
        return archive_buffer.getvalue(), download_filename, len(valid_bundles)

    def export_project_to_directory(
        self,
        project: Project,
        export_format: ExportFormat = "combined",
        include_all_segments: bool = False,
    ) -> Path:
        valid_bundles = self.require_valid_bundles(
            project=project,
            include_all_segments=include_all_segments,
        )
        project_slug = build_ascii_safe_slug(
            project.name,
            fallback_slug=f"project_{project.id}",
        )
        timestamp_slug = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
        output_directory = (
            self.application_settings.get_exports_directory()
            / f"project_{project.id}"
            / f"{project_slug}_{export_format}_{timestamp_slug}"
        )
        output_directory.mkdir(parents=True, exist_ok=True)

        if export_format in {"sofa", "combined"}:
            wavs_directory = output_directory / "wavs"
            wavs_directory.mkdir(parents=True, exist_ok=True)
            transcriptions_csv = serialize_sofa_transcriptions_csv(valid_bundles)
            (output_directory / "transcriptions.csv").write_text(
                transcriptions_csv,
                encoding="utf-8",
            )
            for bundle in valid_bundles:
                shutil.copy2(
                    bundle.wav_file_path,
                    wavs_directory / f"{bundle.export_segment_name}.wav",
                )

        if export_format in {"textgrid", "combined"}:
            textgrid_directory = (
                output_directory / "textgrids"
                if export_format == "combined"
                else output_directory
            )
            textgrid_directory.mkdir(parents=True, exist_ok=True)
            for bundle in valid_bundles:
                textgrid_content = serialize_praat_textgrid(
                    wav_duration_seconds=bundle.wav_duration_seconds,
                    word_intervals=bundle.word_intervals,
                    phoneme_intervals=bundle.phoneme_intervals,
                )
                (textgrid_directory / f"{bundle.export_segment_name}.TextGrid").write_text(
                    textgrid_content,
                    encoding="utf-8",
                )

        return output_directory
