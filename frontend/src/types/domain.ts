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
