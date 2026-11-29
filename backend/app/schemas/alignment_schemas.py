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
