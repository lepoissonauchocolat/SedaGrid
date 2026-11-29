from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.project_schemas import (
    AudioSegmentSummaryResponse,
    PhonemeAnnotationResponse,
    WordAnnotationResponse,
)


class AlignmentConfigurationResponse(BaseModel):
    backend_name: str
    sofa_use_mock: bool
    sofa_language_config: str
    sofa_output_format: str
    sofa_device: str
    sofa_checkpoint_filename: str
    sofa_checkpoint_exists: bool
    sofa_dictionary_exists: bool
    sofa_repo_exists: bool


class AlignSegmentRequest(BaseModel):
    recompute_g2p: bool = Field(default=False)


class WordAnnotationInput(BaseModel):
    word_text: str = Field(min_length=1, max_length=255)
    start_seconds: float = Field(ge=0.0)
    end_seconds: float = Field(gt=0.0)


class PhonemeAnnotationInput(BaseModel):
    phoneme_label: str = Field(min_length=1, max_length=64)
    start_seconds: float = Field(ge=0.0)
    end_seconds: float = Field(gt=0.0)


class SaveSegmentAnnotationsRequest(BaseModel):
    word_annotations: list[WordAnnotationInput] = Field(min_length=1)
    phoneme_annotations: list[PhonemeAnnotationInput] = Field(min_length=1)
    alignment_status: Literal["pending", "aligned", "in_review", "approved"] | None = None
    requires_manual_review: bool | None = None


class SpectrogramMetadataResponse(BaseModel):
    audio_segment_id: int
    duration_seconds: float
    sample_rate_hertz: int
    maximum_frequency_hertz: float
    fft_window_size: int
    hop_length_samples: int
    dynamic_range_decibels: float
    image_width_pixels: int
    image_height_pixels: int


class SegmentAnnotationsResponse(BaseModel):
    segment: AudioSegmentSummaryResponse
    word_annotations: list[WordAnnotationResponse]
    phoneme_annotations: list[PhonemeAnnotationResponse]


class SegmentAlignmentResponse(SegmentAnnotationsResponse):
    backend_name: str
    checkpoint_name: str
    device_used: str


class RecordingAlignmentResponse(BaseModel):
    vocal_recording_id: int
    processing_status: str
    aligned_segment_count: int
    backend_name: str
    checkpoint_name: str
    device_used: str
    results: list[SegmentAlignmentResponse]
