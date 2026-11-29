import { useState, type FormEvent } from "react";
import {
  AlertTriangle,
  Check,
  ChevronDown,
  ChevronUp,
  Cpu,
  Layers,
  Pencil,
  Scissors,
  Trash2,
  Volume2,
  X,
} from "lucide-react";

import { buildRecordingAudioUrl } from "../../api/client";
import type {
  AudioSegmentSummary,
  AudioVariant,
  SegmentAnnotations,
  SegmentRecordingPayload,
  UpdateAudioSegmentPayload,
  UpdateVocalRecordingPayload,
  VocalRecordingSummary,
} from "../../types/domain";
import { AudioSegmentList } from "./AudioSegmentList";
import {
  formatChannelCount,
  formatDurationSeconds,
  formatFileSizeBytes,
  formatIsoTimestamp,
} from "./formatters";

interface VocalRecordingCardProps {
  vocalRecording: VocalRecordingSummary;
  segments: AudioSegmentSummary[];
  annotationsBySegmentId: Record<number, SegmentAnnotations>;
  outOfVocabularyWords: string[];
  g2pBackendName: string | null;
  isSubmitting: boolean;
  isSegmenting: boolean;
  isAligningRecording: boolean;
  aligningSegmentIds: Record<number, boolean>;
  updatingSegmentIds: Record<number, boolean>;
  onUpdateRecording: (
    vocalRecordingId: number,
    payload: UpdateVocalRecordingPayload,
  ) => Promise<boolean>;
  onDeleteRecording: (vocalRecordingId: number) => Promise<void>;
  onLoadSegments: (vocalRecordingId: number) => Promise<void>;
  onRunSegmentation: (
    vocalRecordingId: number,
    payload: SegmentRecordingPayload,
  ) => Promise<boolean>;
  onUpdateSegment: (
    vocalRecordingId: number,
    audioSegmentId: number,
    payload: UpdateAudioSegmentPayload,
  ) => Promise<boolean>;
  onRecomputeSegmentG2P: (
    vocalRecordingId: number,
    audioSegmentId: number,
  ) => Promise<boolean>;
  onLoadSegmentAnnotations: (audioSegmentId: number) => Promise<void>;
  onAlignSegment: (
    vocalRecordingId: number,
    audioSegmentId: number,
    recomputeG2P?: boolean,
  ) => Promise<boolean>;
  onAlignRecording: (vocalRecordingId: number) => Promise<boolean>;
  onOpenSegmentEditor: (vocalRecordingId: number, audioSegmentId: number) => void;
}

export function VocalRecordingCard({
  vocalRecording,
  segments,
  annotationsBySegmentId,
  outOfVocabularyWords,
  g2pBackendName,
  isSubmitting,
  isSegmenting,
  isAligningRecording,
  aligningSegmentIds,
  updatingSegmentIds,
  onUpdateRecording,
  onDeleteRecording,
  onLoadSegments,
  onRunSegmentation,
  onUpdateSegment,
  onRecomputeSegmentG2P,
  onLoadSegmentAnnotations,
  onAlignSegment,
  onAlignRecording,
  onOpenSegmentEditor,
}: VocalRecordingCardProps) {
  const [selectedAudioVariant, setSelectedAudioVariant] = useState<AudioVariant>("normalized");
  const [isLyricsExpanded, setIsLyricsExpanded] = useState(false);
  const [isSegmentsExpanded, setIsSegmentsExpanded] = useState(false);
  const [isEditingRecording, setIsEditingRecording] = useState(false);
  const [isConfirmingDelete, setIsConfirmingDelete] = useState(false);
  const [editedTitle, setEditedTitle] = useState(vocalRecording.title);
  const [editedLyricsText, setEditedLyricsText] = useState(vocalRecording.raw_lyrics_text);
  const [minSegmentSeconds, setMinSegmentSeconds] = useState("10");
  const [maxSegmentSeconds, setMaxSegmentSeconds] = useState("15");
  const [runTurkishG2P, setRunTurkishG2P] = useState(true);

  async function handleSaveEdits(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    const updatedSuccessfully = await onUpdateRecording(vocalRecording.id, {
      title: editedTitle.trim(),
      raw_lyrics_text: editedLyricsText,
    });
    if (updatedSuccessfully) {
      setIsEditingRecording(false);
    }
  }

  function handleOpenEditMode(): void {
    setEditedTitle(vocalRecording.title);
    setEditedLyricsText(vocalRecording.raw_lyrics_text);
    setIsLyricsExpanded(true);
    setIsEditingRecording(true);
  }

  async function handleToggleSegmentsPanel(): Promise<void> {
    const nextExpandedState = !isSegmentsExpanded;
    setIsSegmentsExpanded(nextExpandedState);
    if (nextExpandedState && vocalRecording.audio_segment_count > 0 && segments.length === 0) {
      await onLoadSegments(vocalRecording.id);
    }
  }

  async function handleTriggerSegmentation(): Promise<void> {
    const parsedMinSeconds = Number(minSegmentSeconds);
    const parsedMaxSeconds = Number(maxSegmentSeconds);
    const segmentedSuccessfully = await onRunSegmentation(vocalRecording.id, {
      min_segment_seconds: Number.isFinite(parsedMinSeconds) ? parsedMinSeconds : 10,
      max_segment_seconds: Number.isFinite(parsedMaxSeconds) ? parsedMaxSeconds : 15,
      run_g2p: runTurkishG2P,
    });
    if (segmentedSuccessfully) {
      setIsSegmentsExpanded(true);
    }
  }

  const audioStreamUrl = buildRecordingAudioUrl(vocalRecording.id, selectedAudioVariant);

  return (
    <article className="rounded-xl border border-slate-800 bg-slate-900/80 p-5 transition hover:border-slate-700">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h4 className="truncate text-base font-semibold text-slate-100">
              {vocalRecording.title}
            </h4>
            <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 font-mono text-[11px] font-medium text-emerald-300 uppercase">
              {vocalRecording.processing_status}
            </span>
            <span className="rounded-full border border-slate-700 bg-slate-800/80 px-2.5 py-0.5 font-mono text-[11px] text-slate-300">
              {vocalRecording.audio_segment_count} segments
            </span>
          </div>
          <p className="mt-1 font-mono text-xs text-slate-400">
            {vocalRecording.original_filename} · {formatFileSizeBytes(vocalRecording.file_size_bytes)}{" "}
            · Uploaded {formatIsoTimestamp(vocalRecording.created_at)}
          </p>
        </div>

        <div className="flex items-center gap-1.5">
          {!isEditingRecording && (
            <button
              type="button"
              onClick={handleOpenEditMode}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 px-2.5 py-1.5 text-xs font-medium text-slate-300 transition hover:bg-slate-800 hover:text-slate-100"
            >
              <Pencil className="h-3.5 w-3.5" />
              Edit
            </button>
          )}
          {isConfirmingDelete ? (
            <div className="flex items-center gap-1 rounded-lg border border-rose-500/40 bg-rose-950/60 px-2 py-1">
              <span className="text-xs text-rose-200">Delete?</span>
              <button
                type="button"
                disabled={isSubmitting}
                onClick={() => void onDeleteRecording(vocalRecording.id)}
                className="rounded bg-rose-600 px-2 py-0.5 text-xs font-semibold text-white hover:bg-rose-500 disabled:opacity-50"
              >
                Confirm
              </button>
              <button
                type="button"
                onClick={() => setIsConfirmingDelete(false)}
                className="rounded p-0.5 text-slate-300 hover:text-white"
                aria-label="Cancel deletion"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          ) : (
            <button
              type="button"
              onClick={() => setIsConfirmingDelete(true)}
              className="rounded-lg border border-slate-800 p-1.5 text-slate-400 transition hover:border-rose-500/40 hover:bg-rose-950/40 hover:text-rose-300"
              aria-label="Delete recording"
              title="Delete recording"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
      </div>

      <div className="mt-4 grid grid-cols-1 gap-2.5 sm:grid-cols-3">
        <div className="rounded-lg border border-slate-800 bg-slate-950/70 px-3 py-2">
          <div className="text-[10px] font-medium tracking-wider text-slate-500 uppercase">
            Duration
          </div>
          <div className="mt-0.5 font-mono text-sm font-semibold text-slate-100">
            {formatDurationSeconds(vocalRecording.duration_seconds)}
          </div>
        </div>
        <div className="rounded-lg border border-slate-800 bg-slate-950/70 px-3 py-2">
          <div className="text-[10px] font-medium tracking-wider text-slate-500 uppercase">
            Original Source WAV
          </div>
          <div className="mt-0.5 font-mono text-xs text-slate-300">
            {vocalRecording.original_sample_rate_hertz} Hz ·{" "}
            {formatChannelCount(vocalRecording.original_channel_count)} ·{" "}
            {vocalRecording.original_subtype}
          </div>
        </div>
        <div className="rounded-lg border border-cyan-500/25 bg-cyan-950/20 px-3 py-2">
          <div className="text-[10px] font-medium tracking-wider text-cyan-400 uppercase">
            Normalized Working Copy
          </div>
          <div className="mt-0.5 font-mono text-xs text-cyan-200">
            {vocalRecording.normalized_sample_rate_hertz} Hz ·{" "}
            {formatChannelCount(vocalRecording.normalized_channel_count)} ·{" "}
            {vocalRecording.normalized_subtype}
          </div>
        </div>
      </div>

      <div className="mt-4 rounded-lg border border-slate-800 bg-slate-950/70 p-3">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-300">
            <Volume2 className="h-3.5 w-3.5 text-cyan-400" />
            Audio Preview
          </span>
          <div className="inline-flex rounded-md border border-slate-800 bg-slate-900 p-0.5 text-[11px]">
            <button
              type="button"
              onClick={() => setSelectedAudioVariant("normalized")}
              className={`rounded px-2 py-0.5 font-medium transition ${
                selectedAudioVariant === "normalized"
                  ? "bg-slate-800 text-cyan-300"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              Normalized
            </button>
            <button
              type="button"
              onClick={() => setSelectedAudioVariant("original")}
              className={`rounded px-2 py-0.5 font-medium transition ${
                selectedAudioVariant === "original"
                  ? "bg-slate-800 text-cyan-300"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              Original
            </button>
          </div>
        </div>
        <audio key={audioStreamUrl} controls preload="none" src={audioStreamUrl} className="w-full" />
      </div>

      <div className="mt-4 rounded-lg border border-slate-800 bg-slate-950/60 p-3.5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2 text-xs text-slate-300">
            <Scissors className="h-3.5 w-3.5 text-amber-400" />
            <span className="font-semibold">Word-Safe Segmentation</span>
            <label className="inline-flex items-center gap-1 text-slate-400">
              Min
              <input
                type="number"
                min={2}
                max={60}
                step={0.5}
                value={minSegmentSeconds}
                onChange={(event) => setMinSegmentSeconds(event.target.value)}
                className="w-16 rounded border border-slate-700 bg-slate-900 px-1.5 py-0.5 font-mono text-xs text-slate-100 focus:border-cyan-500 focus:outline-none"
              />
              s
            </label>
            <label className="inline-flex items-center gap-1 text-slate-400">
              Max
              <input
                type="number"
                min={2}
                max={60}
                step={0.5}
                value={maxSegmentSeconds}
                onChange={(event) => setMaxSegmentSeconds(event.target.value)}
                className="w-16 rounded border border-slate-700 bg-slate-900 px-1.5 py-0.5 font-mono text-xs text-slate-100 focus:border-cyan-500 focus:outline-none"
              />
              s
            </label>
            <label className="inline-flex items-center gap-1.5 text-slate-300">
              <input
                type="checkbox"
                checked={runTurkishG2P}
                onChange={(event) => setRunTurkishG2P(event.target.checked)}
                className="rounded border-slate-600 bg-slate-900 text-cyan-500"
              />
              Run Turkish G2P
            </label>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={isSegmenting || isAligningRecording}
              onClick={() => void handleTriggerSegmentation()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-amber-400 px-3.5 py-1.5 text-xs font-semibold text-slate-950 transition hover:bg-amber-300 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <Scissors className="h-3.5 w-3.5" />
              {isSegmenting
                ? "Segmenting..."
                : vocalRecording.audio_segment_count > 0
                  ? "Re-segment Recording"
                  : "Segment Recording"}
            </button>

            {vocalRecording.audio_segment_count > 0 && (
              <button
                type="button"
                disabled={isAligningRecording || isSegmenting}
                onClick={async () => {
                  const alignedSuccessfully = await onAlignRecording(vocalRecording.id);
                  if (alignedSuccessfully) {
                    setIsSegmentsExpanded(true);
                  }
                }}
                className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-500 px-3.5 py-1.5 text-xs font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <Cpu className={`h-3.5 w-3.5 ${isAligningRecording ? "animate-pulse" : ""}`} />
                {isAligningRecording ? "Aligning Segments..." : "Align All (SOFA)"}
              </button>
            )}
          </div>
        </div>

        {g2pBackendName !== null && (
          <p className="mt-2 font-mono text-[11px] text-slate-400">
            Last G2P backend: <span className="text-emerald-300">{g2pBackendName}</span>
          </p>
        )}

        {outOfVocabularyWords.length > 0 && (
          <div className="mt-2.5 flex items-start gap-2 rounded-lg border border-amber-500/40 bg-amber-950/40 px-3 py-2 text-xs text-amber-200">
            <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-400" />
            <span>
              Out-of-vocabulary words flagged by Turkish G2P:{" "}
              <span className="font-mono">{outOfVocabularyWords.join(", ")}</span>
            </span>
          </div>
        )}

        {vocalRecording.audio_segment_count > 0 && (
          <div className="mt-3 border-t border-slate-800 pt-2.5">
            <button
              type="button"
              onClick={() => void handleToggleSegmentsPanel()}
              className="flex w-full items-center justify-between text-left text-xs font-medium text-slate-300 transition hover:text-cyan-300"
            >
              <span className="inline-flex items-center gap-1.5">
                <Layers className="h-3.5 w-3.5 text-amber-400" />
                Generated Segments ({vocalRecording.audio_segment_count})
              </span>
              {isSegmentsExpanded ? (
                <ChevronUp className="h-4 w-4" />
              ) : (
                <ChevronDown className="h-4 w-4" />
              )}
            </button>
            {isSegmentsExpanded && (
              <AudioSegmentList
                vocalRecordingId={vocalRecording.id}
                segments={segments}
                annotationsBySegmentId={annotationsBySegmentId}
                aligningSegmentIds={aligningSegmentIds}
                updatingSegmentIds={updatingSegmentIds}
                onUpdateSegment={onUpdateSegment}
                onRecomputeSegmentG2P={onRecomputeSegmentG2P}
                onLoadSegmentAnnotations={onLoadSegmentAnnotations}
                onAlignSegment={onAlignSegment}
                onOpenEditor={onOpenSegmentEditor}
              />
            )}
          </div>
        )}
      </div>

      <div className="mt-4 border-t border-slate-800 pt-3">
        {isEditingRecording ? (
          <form onSubmit={handleSaveEdits} className="space-y-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">
                Recording Title
              </label>
              <input
                type="text"
                value={editedTitle}
                onChange={(event) => setEditedTitle(event.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-slate-100 focus:border-cyan-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">
                Lyrics Text (UTF-8)
              </label>
              <textarea
                rows={6}
                value={editedLyricsText}
                onChange={(event) => setEditedLyricsText(event.target.value)}
                className="w-full resize-y rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm leading-relaxed text-slate-100 focus:border-cyan-500 focus:outline-none"
              />
            </div>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setIsEditingRecording(false)}
                className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-300 hover:bg-slate-800"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={isSubmitting}
                className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-500 px-3.5 py-1.5 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
              >
                <Check className="h-3.5 w-3.5" />
                Save Changes
              </button>
            </div>
          </form>
        ) : (
          <div>
            <button
              type="button"
              onClick={() => setIsLyricsExpanded((previousState) => !previousState)}
              className="flex w-full items-center justify-between text-left text-xs font-medium text-slate-300 transition hover:text-cyan-300"
            >
              <span>
                Stored Turkish Lyrics ({vocalRecording.raw_lyrics_text.split("\n").length} lines)
              </span>
              {isLyricsExpanded ? (
                <ChevronUp className="h-4 w-4" />
              ) : (
                <ChevronDown className="h-4 w-4" />
              )}
            </button>
            {isLyricsExpanded && (
              <pre className="mt-2.5 max-h-64 overflow-y-auto rounded-lg border border-slate-800 bg-slate-950/90 p-3.5 font-sans text-sm leading-relaxed whitespace-pre-wrap text-slate-200">
                {vocalRecording.raw_lyrics_text}
              </pre>
            )}
          </div>
        )}
      </div>
    </article>
  );
}
