import { useState, type FormEvent } from "react";
import { AlertTriangle, Check, Pencil, RefreshCw, Sparkles } from "lucide-react";

import { buildAudioSegmentStreamUrl } from "../../api/client";
import type { AudioSegmentSummary, UpdateAudioSegmentPayload } from "../../types/domain";
import { formatDurationSeconds } from "./formatters";

interface AudioSegmentListProps {
  vocalRecordingId: number;
  segments: AudioSegmentSummary[];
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
}

interface AudioSegmentRowProps {
  vocalRecordingId: number;
  audioSegment: AudioSegmentSummary;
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
}

function AudioSegmentRow({
  vocalRecordingId,
  audioSegment,
  isUpdating,
  onUpdateSegment,
  onRecomputeSegmentG2P,
}: AudioSegmentRowProps) {
  const [isEditing, setIsEditing] = useState(false);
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

  const audioSegmentUrl = buildAudioSegmentStreamUrl(audioSegment.id);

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
          <span className="rounded-full border border-slate-700 bg-slate-900 px-2 py-0.5 font-mono text-[10px] text-slate-300 uppercase">
            {audioSegment.alignment_status}
          </span>
          {audioSegment.requires_manual_review && (
            <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/40 bg-amber-500/15 px-2 py-0.5 text-[11px] font-medium text-amber-300">
              <AlertTriangle className="h-3 w-3" />
              Manual Review
            </span>
          )}
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            disabled={isUpdating}
            onClick={() => void onRecomputeSegmentG2P(vocalRecordingId, audioSegment.id)}
            className="inline-flex items-center gap-1 rounded-md border border-slate-700 px-2 py-1 text-[11px] font-medium text-slate-300 transition hover:bg-slate-800 hover:text-cyan-200 disabled:opacity-50"
          >
            <RefreshCw className={`h-3 w-3 ${isUpdating ? "animate-spin" : ""}`} />
            Run G2P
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
    </div>
  );
}

export function AudioSegmentList({
  vocalRecordingId,
  segments,
  updatingSegmentIds,
  onUpdateSegment,
  onRecomputeSegmentG2P,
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
          isUpdating={Boolean(updatingSegmentIds[audioSegment.id])}
          onUpdateSegment={onUpdateSegment}
          onRecomputeSegmentG2P={onRecomputeSegmentG2P}
        />
      ))}
    </div>
  );
}
