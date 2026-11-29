from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class HealthStatusResponse(BaseModel):
    status: str
    database_connected: bool
    target_sample_rate_hertz: int
    storage_root_ready: bool


class ProjectCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=4000)
    language_code: str = Field(default="tr", min_length=2, max_length=16)


class ProjectUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=4000)


class WordAnnotationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    audio_segment_id: int
    interval_index: int
    word_text: str
    start_seconds: float
    end_seconds: float
    created_at: datetime
    updated_at: datetime


class PhonemeAnnotationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    audio_segment_id: int
    interval_index: int
    phoneme_label: str
    start_seconds: float
    end_seconds: float
    phoneme_duration_seconds: float
    created_at: datetime
    updated_at: datetime


class AudioSegmentSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    vocal_recording_id: int
    segment_name: str
    segment_index: int
    segment_audio_relative_path: str
    source_start_seconds: float
    source_end_seconds: float
    duration_seconds: float
    lyric_text: str
    g2p_phoneme_sequence: str | None
    alignment_status: str
    requires_manual_review: bool
    created_at: datetime
    updated_at: datetime


class VocalRecordingSummaryResponse(BaseModel):
    id: int
    project_id: int
    title: str
    original_filename: str
    original_audio_relative_path: str
    normalized_audio_relative_path: str
    original_sample_rate_hertz: int
    original_channel_count: int
    original_subtype: str
    normalized_sample_rate_hertz: int
    normalized_channel_count: int
    normalized_subtype: str
    duration_seconds: float
    file_size_bytes: int
    raw_lyrics_text: str
    processing_status: str
    audio_segment_count: int
    created_at: datetime
    updated_at: datetime


class VocalRecordingDetailResponse(VocalRecordingSummaryResponse):
    audio_segments: list[AudioSegmentSummaryResponse]


class VocalRecordingUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    raw_lyrics_text: str | None = Field(default=None, min_length=1)


class ProjectSummaryResponse(BaseModel):
    id: int
    name: str
    description: str | None
    language_code: str
    vocal_recording_count: int
    audio_segment_count: int
    created_at: datetime
    updated_at: datetime


class ProjectDetailResponse(ProjectSummaryResponse):
    vocal_recordings: list[VocalRecordingSummaryResponse]
