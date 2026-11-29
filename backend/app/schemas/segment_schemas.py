from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.project_schemas import AudioSegmentSummaryResponse


class SegmentRecordingRequest(BaseModel):
    min_segment_seconds: float | None = Field(default=None, gt=0.0, le=120.0)
    max_segment_seconds: float | None = Field(default=None, gt=0.0, le=120.0)
    run_g2p: bool = Field(default=True)


class SegmentRecordingResponse(BaseModel):
    vocal_recording_id: int
    processing_status: str
    segments: list[AudioSegmentSummaryResponse]
    g2p_backend_used: str | None
    out_of_vocabulary_words: list[str]
    manual_review_segment_count: int


class AudioSegmentUpdateRequest(BaseModel):
    lyric_text: str | None = Field(default=None, min_length=1)
    g2p_phoneme_sequence: str | None = None
    requires_manual_review: bool | None = None
    alignment_status: Literal["pending", "aligned", "in_review", "approved"] | None = None
    recompute_g2p: bool = Field(default=False)


class WordPronunciationResponse(BaseModel):
    word: str
    phonemes: list[str]
    from_cache: bool
    is_out_of_vocabulary: bool


class G2PConvertRequest(BaseModel):
    text: str = Field(min_length=1, max_length=100000)


class G2PConvertResponse(BaseModel):
    normalized_words: list[str]
    word_pronunciations: list[WordPronunciationResponse]
    phoneme_sequence: str
    out_of_vocabulary_words: list[str]
    backend_name: str
    cache_hit_count: int
    cache_miss_count: int


class SegmentG2PResponse(BaseModel):
    segment: AudioSegmentSummaryResponse
    conversion: G2PConvertResponse
