import { useState, type FormEvent } from "react";
import {
  AlertTriangle,
  AudioWaveform,
  Check,
  ChevronDown,
  ChevronUp,
  Cpu,
  Pencil,
  RefreshCw,
  Sparkles,
} from "lucide-react";

import { buildAudioSegmentStreamUrl } from "../../api/client";
import type {
  AudioSegmentSummary,
  SegmentAnnotations,
  UpdateAudioSegmentPayload,
} from "../../types/domain";
import { formatDurationSeconds } from "./formatters";

interface AudioSegmentListProps {
  vocalRecordingId: number;
  segments: AudioSegmentSummary[];
  annotationsBySegmentId: Record<number, SegmentAnnotations>;
  aligningSegmentIds: Record<number, boolean>;
  updatingSegmentIds: Record<number, boolean>;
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
  onOpenEditor: (vocalRecordingId: number, audioSegmentId: number) => void;
}

interface AudioSegmentRowProps {
  vocalRecordingId: number;
  audioSegment: AudioSegmentSummary;
  segmentAnnotations: SegmentAnnotations | undefined;
  isAligning: boolean;
  isUpdating: boolean;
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
  onOpenEditor: (vocalRecordingId: number, audioSegmentId: number) => void;
}

function AudioSegmentRow({
  vocalRecordingId,
  audioSegment,
  segmentAnnotations,
  isAligning,
  isUpdating,
  onUpdateSegment,
  onRecomputeSegmentG2P,
  onLoadSegmentAnnotations,
  onAlignSegment,
  onOpenEditor,
}: AudioSegmentRowProps) {
  const [isEditing, setIsEditing] = useState(false);
  const [isAnnotationsExpanded, setIsAnnotationsExpanded] = useState(false);
  const [editedLyricText, setEditedLyricText] = useState(audioSegment.lyric_text);
  const [editedPhonemeSequence, setEditedPhonemeSequence] = useState(
    audioSegment.g2p_phoneme_sequence ?? "",
  );
  const [recomputeG2POnSave, setRecomputeG2POnSave] = useState(true);

  function handleBeginEditing(): void {
    setEditedLyricText(audioSegment.lyric_text);
    setEditedPhonemeSequence(audioSegment.g2p_phoneme_sequence ?? "");
    setRecomputeG2POnSave(true);
    setIsEditing(true);
  }

  async function handleSaveSegment(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    const updatedSuccessfully = await onUpdateSegment(vocalRecordingId, audioSegment.id, {
      lyric_text: editedLyricText.trim(),
      g2p_phoneme_sequence: recomputeG2POnSave
        ? undefined
        : editedPhonemeSequence.trim() || null,
      recompute_g2p: recomputeG2POnSave,
    });
    if (updatedSuccessfully) {
      setIsEditing(false);
    }
  }

  async function handleAlignClick(): Promise<void> {
    const alignedSuccessfully = await onAlignSegment(
      vocalRecordingId,
      audioSegment.id,
      false,
    );
    if (alignedSuccessfully) {
      setIsAnnotationsExpanded(true);
    }
  }

  async function handleToggleAnnotations(): Promise<void> {
    const nextExpanded = !isAnnotationsExpanded;
    setIsAnnotationsExpanded(nextExpanded);
    if (nextExpanded && segmentAnnotations === undefined) {
      await onLoadSegmentAnnotations(audioSegment.id);
    }
  }

  const audioSegmentUrl = buildAudioSegmentStreamUrl(audioSegment.id);
  const isSegmentAligned = audioSegment.alignment_status !== "pending";
  const wordAnnotations = segmentAnnotations?.word_annotations ?? [];
  const phonemeAnnotations = segmentAnnotations?.phoneme_annotations ?? [];

  return (
    <div className="rounded-lg border border-slate-800 bg-slate-950/80 p-3.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-mono text-xs font-semibold text-cyan-300">
            {audioSegment.segment_name}
          </span>
          <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[11px] text-slate-300">
            {audioSegment.source_start_seconds.toFixed(2)}s –{" "}
            {audioSegment.source_end_seconds.toFixed(2)}s (
            {formatDurationSeconds(audioSegment.duration_seconds)})
          </span>
          <span
            className={`rounded-full border px-2 py-0.5 font-mono text-[10px] uppercase ${
              isSegmentAligned
                ? "border-cyan-500/40 bg-cyan-500/15 text-cyan-200"
                : "border-slate-700 bg-slate-900 text-slate-300"
            }`}
          >
            {audioSegment.alignment_status}
          </span>
          {audioSegment.requires_manual_review && (
            <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/40 bg-amber-500/15 px-2 py-0.5 text-[11px] font-medium text-amber-300">
              <AlertTriangle className="h-3 w-3" />
              Manual Review
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            disabled={isUpdating || isAligning}
            onClick={() => void onRecomputeSegmentG2P(vocalRecordingId, audioSegment.id)}
            className="inline-flex items-center gap-1 rounded-md border border-slate-700 px-2 py-1 text-[11px] font-medium text-slate-300 transition hover:bg-slate-800 hover:text-cyan-200 disabled:opacity-50"
          >
            <RefreshCw className={`h-3 w-3 ${isUpdating ? "animate-spin" : ""}`} />
            Run G2P
          </button>
          <button
            type="button"
            disabled={isAligning || isUpdating}
            onClick={() => void handleAlignClick()}
            className="inline-flex items-center gap-1 rounded-md bg-cyan-500/90 px-2.5 py-1 text-[11px] font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:opacity-50"
          >
            <Cpu className={`h-3 w-3 ${isAligning ? "animate-pulse" : ""}`} />
            {isAligning ? "Aligning..." : isSegmentAligned ? "Re-align SOFA" : "Align SOFA"}
          </button>
          <button
            type="button"
            onClick={() => onOpenEditor(vocalRecordingId, audioSegment.id)}
            className="inline-flex items-center gap-1 rounded-md bg-emerald-500/90 px-2.5 py-1 text-[11px] font-semibold text-slate-950 transition hover:bg-emerald-400"
          >
            <AudioWaveform className="h-3 w-3" />
            Open Editor
          </button>
          {!isEditing && (
            <button
              type="button"
              onClick={handleBeginEditing}
              className="inline-flex items-center gap-1 rounded-md border border-slate-700 px-2 py-1 text-[11px] font-medium text-slate-300 transition hover:bg-slate-800 hover:text-slate-100"
            >
              <Pencil className="h-3 w-3" />
              Edit
            </button>
          )}
        </div>
      </div>

      <audio
        key={audioSegmentUrl}
        controls
        preload="none"
        src={audioSegmentUrl}
        className="mt-2.5 h-9 w-full"
      />

      {isEditing ? (
        <form onSubmit={handleSaveSegment} className="mt-3 space-y-2.5">
          <div>
            <label className="mb-1 block text-[11px] font-medium text-slate-400">
              Segment Lyrics
            </label>
            <textarea
              rows={2}
              value={editedLyricText}
              onChange={(event) => setEditedLyricText(event.target.value)}
              className="w-full resize-y rounded-md border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-100 focus:border-cyan-500 focus:outline-none"
            />
          </div>

          <label className="inline-flex items-center gap-2 text-xs text-slate-300">
            <input
              type="checkbox"
              checked={recomputeG2POnSave}
              onChange={(event) => setRecomputeG2POnSave(event.target.checked)}
              className="rounded border-slate-600 bg-slate-900 text-cyan-500"
            />
            Recompute Turkish G2P automatically on save
          </label>

          {!recomputeG2POnSave && (
            <div>
              <label className="mb-1 block text-[11px] font-medium text-slate-400">
                Phoneme Sequence
              </label>
              <input
                type="text"
                value={editedPhonemeSequence}
                onChange={(event) => setEditedPhonemeSequence(event.target.value)}
                className="w-full rounded-md border border-slate-700 bg-slate-900 px-2.5 py-1.5 font-mono text-xs text-slate-100 focus:border-cyan-500 focus:outline-none"
              />
            </div>
          )}

          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setIsEditing(false)}
              className="rounded-md border border-slate-700 px-2.5 py-1 text-xs text-slate-300 hover:bg-slate-800"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isUpdating}
              className="inline-flex items-center gap-1 rounded-md bg-cyan-500 px-3 py-1 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
            >
              <Check className="h-3 w-3" />
              Save Segment
            </button>
          </div>
        </form>
      ) : (
        <div className="mt-2.5 space-y-1.5">
          <div className="rounded-md bg-slate-900/90 px-2.5 py-1.5 text-xs text-slate-200">
            <span className="mr-2 font-semibold text-slate-400">Lyrics:</span>
            {audioSegment.lyric_text}
          </div>
          <div className="rounded-md bg-slate-900/90 px-2.5 py-1.5 font-mono text-[11px] text-emerald-300">
            <span className="mr-2 inline-flex items-center gap-1 font-sans text-xs font-semibold text-slate-400">
              <Sparkles className="h-3 w-3 text-emerald-400" />
              G2P:
            </span>
            {audioSegment.g2p_phoneme_sequence ?? "Not computed yet"}
          </div>
        </div>
      )}

      {isSegmentAligned && (
        <div className="mt-2.5 border-t border-slate-800/80 pt-2">
          <button
            type="button"
            onClick={() => void handleToggleAnnotations()}
            className="flex w-full items-center justify-between text-left text-[11px] font-medium text-cyan-300 transition hover:text-cyan-200"
          >
            <span>
              Aligned Tiers Preview{" "}
              {segmentAnnotations !== undefined
                ? `(${wordAnnotations.length} word intervals · ${phonemeAnnotations.length} phoneme intervals)`
                : ""}
            </span>
            {isAnnotationsExpanded ? (
              <ChevronUp className="h-3.5 w-3.5" />
            ) : (
              <ChevronDown className="h-3.5 w-3.5" />
            )}
          </button>

          {isAnnotationsExpanded && (
            <div className="mt-2 space-y-2 rounded-md border border-slate-800 bg-slate-900/80 p-2.5">
              {segmentAnnotations === undefined ? (
                <p className="text-xs text-slate-400">Loading aligned intervals...</p>
              ) : (
                <>
                  <div>
                    <div className="mb-1 text-[10px] font-semibold tracking-wider text-slate-400 uppercase">
                      Word Tier
                    </div>
                    <div className="flex flex-wrap gap-1">
                      {wordAnnotations.map((wordInterval) => (
                        <span
                          key={wordInterval.id}
                          className={`rounded border px-1.5 py-0.5 font-mono text-[11px] ${
                            wordInterval.word_text === "SP" || wordInterval.word_text === "AP"
                              ? "border-slate-700 bg-slate-950 text-slate-500"
                              : "border-cyan-500/30 bg-cyan-950/40 text-cyan-200"
                          }`}
                          title={`${wordInterval.start_seconds.toFixed(3)}s – ${wordInterval.end_seconds.toFixed(3)}s`}
                        >
                          {wordInterval.word_text}{" "}
                          <span className="text-[10px] text-slate-400">
                            ({(wordInterval.end_seconds - wordInterval.start_seconds).toFixed(2)}s)
                          </span>
                        </span>
                      ))}
                    </div>
                  </div>

                  <div>
                    <div className="mb-1 text-[10px] font-semibold tracking-wider text-slate-400 uppercase">
                      Phoneme Tier
                    </div>
                    <div className="flex flex-wrap gap-1">
                      {phonemeAnnotations.map((phonemeInterval) => (
                        <span
                          key={phonemeInterval.id}
                          className={`rounded border px-1.5 py-0.5 font-mono text-[10px] ${
                            phonemeInterval.phoneme_label === "SP" ||
                            phonemeInterval.phoneme_label === "AP"
                              ? "border-slate-800 bg-slate-950 text-slate-500"
                              : "border-emerald-500/30 bg-emerald-950/30 text-emerald-300"
                          }`}
                          title={`${phonemeInterval.start_seconds.toFixed(3)}s – ${phonemeInterval.end_seconds.toFixed(3)}s (${(phonemeInterval.phoneme_duration_seconds * 1000).toFixed(0)}ms)`}
                        >
                          {phonemeInterval.phoneme_label}
                          <span className="ml-1 text-[9px] text-slate-400">
                            {(phonemeInterval.phoneme_duration_seconds * 1000).toFixed(0)}ms
                          </span>
                        </span>
                      ))}
                    </div>
                  </div>
                </>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export function AudioSegmentList({
  vocalRecordingId,
  segments,
  annotationsBySegmentId,
  aligningSegmentIds,
  updatingSegmentIds,
  onUpdateSegment,
  onRecomputeSegmentG2P,
  onLoadSegmentAnnotations,
  onAlignSegment,
  onOpenEditor,
}: AudioSegmentListProps) {
  if (segments.length === 0) {
    return null;
  }

  return (
    <div className="mt-3 space-y-2.5">
      {segments.map((audioSegment) => (
        <AudioSegmentRow
          key={audioSegment.id}
          vocalRecordingId={vocalRecordingId}
          audioSegment={audioSegment}
          segmentAnnotations={annotationsBySegmentId[audioSegment.id]}
          isAligning={Boolean(aligningSegmentIds[audioSegment.id])}
          isUpdating={Boolean(updatingSegmentIds[audioSegment.id])}
          onUpdateSegment={onUpdateSegment}
          onRecomputeSegmentG2P={onRecomputeSegmentG2P}
          onLoadSegmentAnnotations={onLoadSegmentAnnotations}
          onAlignSegment={onAlignSegment}
          onOpenEditor={onOpenEditor}
        />
      ))}
    </div>
  );
}
