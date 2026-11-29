from pydantic import BaseModel, Field

from app.services.export_service import ExportFormat


class SegmentExportValidationResponse(BaseModel):
    audio_segment_id: int
    segment_name: str
    alignment_status: str
    wav_duration_seconds: float
    word_count: int
    phoneme_count: int
    phoneme_duration_sum_seconds: float
    duration_drift_seconds: float
    is_valid: bool
    validation_errors: list[str]


class ProjectExportPreviewResponse(BaseModel):
    project_id: int
    project_name: str
    include_all_segments: bool
    total_segment_count: int
    approved_segment_count: int
    candidate_segment_count: int
    valid_segment_count: int
    invalid_segment_count: int
    can_export: bool
    segment_reports: list[SegmentExportValidationResponse]


class ProjectExportRequest(BaseModel):
    export_format: ExportFormat = Field(default="combined")
    include_all_segments: bool = Field(default=False)
