export interface HealthStatus {
  status: string;
  database_connected: boolean;
  target_sample_rate_hertz: number;
  storage_root_ready: boolean;
}

export interface WordAnnotation {
  id: number;
  audio_segment_id: number;
  interval_index: number;
  word_text: string;
  start_seconds: number;
  end_seconds: number;
  created_at: string;
  updated_at: string;
}

export interface PhonemeAnnotation {
  id: number;
  audio_segment_id: number;
  interval_index: number;
  phoneme_label: string;
  start_seconds: number;
  end_seconds: number;
  phoneme_duration_seconds: number;
  created_at: string;
  updated_at: string;
}

export interface AudioSegmentSummary {
  id: number;
  vocal_recording_id: number;
  segment_name: string;
  segment_index: number;
  segment_audio_relative_path: string;
  source_start_seconds: number;
  source_end_seconds: number;
  duration_seconds: number;
  lyric_text: string;
  g2p_phoneme_sequence: string | null;
  alignment_status: string;
  requires_manual_review: boolean;
  created_at: string;
  updated_at: string;
}

export interface VocalRecordingSummary {
  id: number;
  project_id: number;
  title: string;
  original_filename: string;
  original_audio_relative_path: string;
  normalized_audio_relative_path: string;
  original_sample_rate_hertz: number;
  original_channel_count: number;
  original_subtype: string;
  normalized_sample_rate_hertz: number;
  normalized_channel_count: number;
  normalized_subtype: string;
  duration_seconds: number;
  file_size_bytes: number;
  raw_lyrics_text: string;
  processing_status: string;
  audio_segment_count: number;
  created_at: string;
  updated_at: string;
}

export interface VocalRecordingDetail extends VocalRecordingSummary {
  audio_segments: AudioSegmentSummary[];
}

export interface ProjectSummary {
  id: number;
  name: string;
  description: string | null;
  language_code: string;
  vocal_recording_count: number;
  audio_segment_count: number;
  created_at: string;
  updated_at: string;
}

export interface ProjectDetail extends ProjectSummary {
  vocal_recordings: VocalRecordingSummary[];
}

export interface CreateProjectPayload {
  name: string;
  description: string | null;
  language_code: string;
}

export interface UpdateProjectPayload {
  name?: string;
  description?: string | null;
}

export interface UpdateVocalRecordingPayload {
  title?: string;
  raw_lyrics_text?: string;
}

export interface UploadVocalRecordingPayload {
  audioFile: File;
  title: string;
  lyricsText: string | null;
  lyricsFile: File | null;
}

export type AudioVariant = "normalized" | "original";

export type AlignmentStatus = "pending" | "aligned" | "in_review" | "approved";

export interface SegmentRecordingPayload {
  min_segment_seconds: number;
  max_segment_seconds: number;
  run_g2p: boolean;
}

export interface SegmentRecordingResult {
  vocal_recording_id: number;
  processing_status: string;
  segments: AudioSegmentSummary[];
  g2p_backend_used: string | null;
  out_of_vocabulary_words: string[];
  manual_review_segment_count: number;
}

export interface UpdateAudioSegmentPayload {
  lyric_text?: string;
  g2p_phoneme_sequence?: string | null;
  requires_manual_review?: boolean;
  alignment_status?: AlignmentStatus;
  recompute_g2p?: boolean;
}

export interface WordPronunciation {
  word: string;
  phonemes: string[];
  from_cache: boolean;
  is_out_of_vocabulary: boolean;
}

export interface G2PConversionResult {
  normalized_words: string[];
  word_pronunciations: WordPronunciation[];
  phoneme_sequence: string;
  out_of_vocabulary_words: string[];
  backend_name: string;
  cache_hit_count: number;
  cache_miss_count: number;
}

export interface SegmentG2PResult {
  segment: AudioSegmentSummary;
  conversion: G2PConversionResult;
}

export interface AlignmentConfiguration {
  backend_name: string;
  sofa_use_mock: boolean;
  sofa_language_config: string;
  sofa_output_format: string;
  sofa_device: string;
  sofa_checkpoint_filename: string;
  sofa_checkpoint_exists: boolean;
  sofa_dictionary_exists: boolean;
  sofa_repo_exists: boolean;
}

export interface AlignSegmentPayload {
  recompute_g2p: boolean;
}

export interface SegmentAnnotations {
  segment: AudioSegmentSummary;
  word_annotations: WordAnnotation[];
  phoneme_annotations: PhonemeAnnotation[];
}

export interface SegmentAlignmentResult extends SegmentAnnotations {
  backend_name: string;
  checkpoint_name: string;
  device_used: string;
}

export interface RecordingAlignmentResult {
  vocal_recording_id: number;
  processing_status: string;
  aligned_segment_count: number;
  backend_name: string;
  checkpoint_name: string;
  device_used: string;
  results: SegmentAlignmentResult[];
}

export type SpectrogramColorMap = "praat_grayscale" | "magma";

export type AnnotationTierKind = "word" | "phoneme";

export interface SpectrogramRenderParameters {
  fftWindowSize: number;
  hopLengthSamples: number;
  dynamicRangeDecibels: number;
  maximumFrequencyHertz: number;
  colorMap: SpectrogramColorMap;
}

export interface WordAnnotationDraft {
  clientId: string;
  word_text: string;
  start_seconds: number;
  end_seconds: number;
}

export interface PhonemeAnnotationDraft {
  clientId: string;
  phoneme_label: string;
  start_seconds: number;
  end_seconds: number;
  phoneme_duration_seconds: number;
}

export interface SaveSegmentAnnotationsPayload {
  word_annotations: Array<{
    word_text: string;
    start_seconds: number;
    end_seconds: number;
  }>;
  phoneme_annotations: Array<{
    phoneme_label: string;
    start_seconds: number;
    end_seconds: number;
  }>;
  alignment_status?: AlignmentStatus;
  requires_manual_review?: boolean;
}

export type ExportFormat = "sofa" | "textgrid" | "combined";

export interface SegmentExportValidation {
  audio_segment_id: number;
  segment_name: string;
  alignment_status: string;
  wav_duration_seconds: number;
  word_count: number;
  phoneme_count: number;
  phoneme_duration_sum_seconds: number;
  duration_drift_seconds: number;
  is_valid: boolean;
  validation_errors: string[];
}

export interface ProjectExportPreview {
  project_id: number;
  project_name: string;
  include_all_segments: boolean;
  total_segment_count: number;
  approved_segment_count: number;
  candidate_segment_count: number;
  valid_segment_count: number;
  invalid_segment_count: number;
  can_export: boolean;
  segment_reports: SegmentExportValidation[];
}

export interface ProjectExportPayload {
  export_format: ExportFormat;
  include_all_segments: boolean;
}
