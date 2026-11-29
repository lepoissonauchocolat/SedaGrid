import { useState } from "react";
import {
  CheckCircle2,
  Cpu,
  Maximize2,
  Merge,
  Pause,
  Play,
  Redo2,
  Save,
  Scissors,
  SlidersHorizontal,
  Square,
  Undo2,
  ZoomIn,
  ZoomOut,
} from "lucide-react";

import type {
  AnnotationTierKind,
  SpectrogramColorMap,
  SpectrogramRenderParameters,
} from "../../types/domain";

interface PlaybackControlBarProps {
  isPlaying: boolean;
  isDecodingAudio: boolean;
  playheadSeconds: number;
  segmentDurationSeconds: number;
  selectionStartSeconds: number | null;
  selectionEndSeconds: number | null;
  cursorTimeSeconds: number | null;
  selectedTier: AnnotationTierKind | null;
  selectedIntervalIndex: number | null;
  canMergeLeft: boolean;
  canMergeRight: boolean;
  canUndo: boolean;
  canRedo: boolean;
  hasUnsavedChanges: boolean;
  isSavingAnnotations: boolean;
  isRealigningSegment: boolean;
  alignmentStatus: string;
  spectrogramParameters: SpectrogramRenderParameters;
  onTogglePlay: () => void;
  onStopPlayback: () => void;
  onZoomIn: () => void;
  onZoomOut: () => void;
  onResetZoom: () => void;
  onSplitAtCursor: () => void;
  onMergeLeft: () => void;
  onMergeRight: () => void;
  onUndo: () => void;
  onRedo: () => void;
  onUpdateSpectrogramParameters: (
    partialParameters: Partial<SpectrogramRenderParameters>,
  ) => void;
  onSave: () => void;
  onApprove: () => void;
  onRealign: () => void;
}

export function PlaybackControlBar({
  isPlaying,
  isDecodingAudio,
  playheadSeconds,
  segmentDurationSeconds,
  selectionStartSeconds,
  selectionEndSeconds,
  cursorTimeSeconds,
  selectedTier,
  selectedIntervalIndex,
  canMergeLeft,
  canMergeRight,
  canUndo,
  canRedo,
  hasUnsavedChanges,
  isSavingAnnotations,
  isRealigningSegment,
  alignmentStatus,
  spectrogramParameters,
  onTogglePlay,
  onStopPlayback,
  onZoomIn,
  onZoomOut,
  onResetZoom,
  onSplitAtCursor,
  onMergeLeft,
  onMergeRight,
  onUndo,
  onRedo,
  onUpdateSpectrogramParameters,
  onSave,
  onApprove,
  onRealign,
}: PlaybackControlBarProps) {
  const [isSpectrogramPanelOpen, setIsSpectrogramPanelOpen] = useState(false);

  const hasSelection =
    selectionStartSeconds !== null &&
    selectionEndSeconds !== null &&
    selectionEndSeconds > selectionStartSeconds;

  return (
    <div className="border-b border-slate-800 bg-slate-900/90 px-4 py-2.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            disabled={isDecodingAudio}
            onClick={onTogglePlay}
            className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-500 px-3 py-1.5 text-xs font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:opacity-50"
            title="Play or pause selection / full segment (Space)"
          >
            {isPlaying ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
            {isPlaying ? "Pause" : hasSelection ? "Play Region" : "Play"}
          </button>

          <button
            type="button"
            disabled={!isPlaying}
            onClick={onStopPlayback}
            className="rounded-lg border border-slate-700 p-1.5 text-slate-300 transition hover:bg-slate-800 disabled:opacity-40"
            title="Stop playback"
            aria-label="Stop playback"
          >
            <Square className="h-3.5 w-3.5" />
          </button>

          <div className="rounded-lg border border-slate-800 bg-slate-950 px-2.5 py-1 font-mono text-xs text-slate-200">
            {playheadSeconds.toFixed(3)}s / {segmentDurationSeconds.toFixed(3)}s
          </div>

          {hasSelection && selectionStartSeconds !== null && selectionEndSeconds !== null && (
            <div className="rounded-lg border border-cyan-500/30 bg-cyan-950/40 px-2.5 py-1 font-mono text-[11px] text-cyan-200">
              Sel: {selectionStartSeconds.toFixed(3)}s – {selectionEndSeconds.toFixed(3)}s (
              {(selectionEndSeconds - selectionStartSeconds).toFixed(3)}s)
            </div>
          )}

          <div className="mx-1 h-5 w-px bg-slate-800" />

          <button
            type="button"
            onClick={onZoomIn}
            className="rounded-lg border border-slate-700 p-1.5 text-slate-300 transition hover:bg-slate-800"
            title="Zoom in (Ctrl + Wheel)"
            aria-label="Zoom in"
          >
            <ZoomIn className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={onZoomOut}
            className="rounded-lg border border-slate-700 p-1.5 text-slate-300 transition hover:bg-slate-800"
            title="Zoom out (Ctrl + Wheel)"
            aria-label="Zoom out"
          >
            <ZoomOut className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={onResetZoom}
            className="rounded-lg border border-slate-700 p-1.5 text-slate-300 transition hover:bg-slate-800"
            title="Fit full segment"
            aria-label="Fit full segment"
          >
            <Maximize2 className="h-3.5 w-3.5" />
          </button>

          <div className="mx-1 h-5 w-px bg-slate-800" />

          <button
            type="button"
            disabled={cursorTimeSeconds === null}
            onClick={onSplitAtCursor}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-800 disabled:opacity-40"
            title="Split interval at cursor position"
          >
            <Scissors className="h-3.5 w-3.5 text-amber-400" />
            Split ({selectedTier ?? "phoneme"})
          </button>

          <button
            type="button"
            disabled={selectedTier === null || selectedIntervalIndex === null || !canMergeLeft}
            onClick={onMergeLeft}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2 py-1.5 text-xs font-medium text-slate-300 transition hover:bg-slate-800 disabled:opacity-40"
            title="Merge selected interval with previous neighbor"
          >
            <Merge className="h-3.5 w-3.5" />
            Merge Left
          </button>

          <button
            type="button"
            disabled={selectedTier === null || selectedIntervalIndex === null || !canMergeRight}
            onClick={onMergeRight}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2 py-1.5 text-xs font-medium text-slate-300 transition hover:bg-slate-800 disabled:opacity-40"
            title="Merge selected interval with next neighbor"
          >
            <Merge className="h-3.5 w-3.5" />
            Merge Right
          </button>

          <div className="mx-1 h-5 w-px bg-slate-800" />

          <button
            type="button"
            disabled={!canUndo}
            onClick={onUndo}
            className="rounded-lg border border-slate-700 p-1.5 text-slate-300 transition hover:bg-slate-800 disabled:opacity-40"
            title="Undo (Ctrl+Z)"
            aria-label="Undo"
          >
            <Undo2 className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            disabled={!canRedo}
            onClick={onRedo}
            className="rounded-lg border border-slate-700 p-1.5 text-slate-300 transition hover:bg-slate-800 disabled:opacity-40"
            title="Redo (Ctrl+Y)"
            aria-label="Redo"
          >
            <Redo2 className="h-3.5 w-3.5" />
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            onClick={() => setIsSpectrogramPanelOpen((previousValue) => !previousValue)}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition ${
              isSpectrogramPanelOpen
                ? "border-cyan-500/60 bg-cyan-500/15 text-cyan-200"
                : "border-slate-700 text-slate-300 hover:bg-slate-800"
            }`}
          >
            <SlidersHorizontal className="h-3.5 w-3.5" />
            Spectrogram
          </button>

          <button
            type="button"
            disabled={isRealigningSegment || isSavingAnnotations}
            onClick={onRealign}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 px-2.5 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-800 disabled:opacity-50"
          >
            <Cpu className={`h-3.5 w-3.5 text-cyan-400 ${isRealigningSegment ? "animate-pulse" : ""}`} />
            {isRealigningSegment ? "Re-aligning..." : "Re-align SOFA"}
          </button>

          <button
            type="button"
            disabled={isSavingAnnotations}
            onClick={onSave}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition disabled:opacity-50 ${
              hasUnsavedChanges
                ? "bg-amber-400 text-slate-950 hover:bg-amber-300"
                : "border border-slate-700 bg-slate-800 text-slate-200 hover:bg-slate-700"
            }`}
            title="Save annotations (Ctrl+S)"
          >
            <Save className="h-3.5 w-3.5" />
            {isSavingAnnotations ? "Saving..." : hasUnsavedChanges ? "Save*" : "Save"}
          </button>

          <button
            type="button"
            disabled={isSavingAnnotations}
            onClick={onApprove}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition disabled:opacity-50 ${
              alignmentStatus === "approved" && !hasUnsavedChanges
                ? "border border-emerald-500/40 bg-emerald-500/20 text-emerald-200"
                : "bg-emerald-500 text-slate-950 hover:bg-emerald-400"
            }`}
          >
            <CheckCircle2 className="h-3.5 w-3.5" />
            {alignmentStatus === "approved" && !hasUnsavedChanges ? "Approved" : "Approve"}
          </button>
        </div>
      </div>

      {isSpectrogramPanelOpen && (
        <div className="mt-2.5 flex flex-wrap items-center gap-4 rounded-lg border border-slate-800 bg-slate-950/90 px-3.5 py-2 text-xs text-slate-300">
          <label className="inline-flex items-center gap-1.5">
            FFT Window
            <select
              value={spectrogramParameters.fftWindowSize}
              onChange={(event) => {
                const nextWindowSize = Number(event.target.value);
                onUpdateSpectrogramParameters({
                  fftWindowSize: nextWindowSize,
                  hopLengthSamples: Math.min(
                    spectrogramParameters.hopLengthSamples,
                    nextWindowSize,
                  ),
                });
              }}
              className="rounded border border-slate-700 bg-slate-900 px-2 py-0.5 font-mono text-xs text-slate-100"
            >
              <option value={256}>256</option>
              <option value={512}>512</option>
              <option value={1024}>1024</option>
              <option value={2048}>2048</option>
            </select>
          </label>

          <label className="inline-flex items-center gap-1.5">
            Hop
            <select
              value={spectrogramParameters.hopLengthSamples}
              onChange={(event) =>
                onUpdateSpectrogramParameters({
                  hopLengthSamples: Number(event.target.value),
                })
              }
              className="rounded border border-slate-700 bg-slate-900 px-2 py-0.5 font-mono text-xs text-slate-100"
            >
              <option value={64}>64</option>
              <option value={128}>128</option>
              <option value={256}>256</option>
              <option value={512}>512</option>
            </select>
          </label>

          <label className="inline-flex items-center gap-1.5">
            Dynamic Range
            <input
              type="range"
              min={30}
              max={100}
              step={5}
              value={spectrogramParameters.dynamicRangeDecibels}
              onChange={(event) =>
                onUpdateSpectrogramParameters({
                  dynamicRangeDecibels: Number(event.target.value),
                })
              }
              className="w-24 accent-cyan-400"
            />
            <span className="w-10 font-mono text-cyan-300">
              {spectrogramParameters.dynamicRangeDecibels} dB
            </span>
          </label>

          <label className="inline-flex items-center gap-1.5">
            Max Freq
            <select
              value={spectrogramParameters.maximumFrequencyHertz}
              onChange={(event) =>
                onUpdateSpectrogramParameters({
                  maximumFrequencyHertz: Number(event.target.value),
                })
              }
              className="rounded border border-slate-700 bg-slate-900 px-2 py-0.5 font-mono text-xs text-slate-100"
            >
              <option value={5000}>5000 Hz</option>
              <option value={8000}>8000 Hz</option>
              <option value={12000}>12000 Hz</option>
              <option value={16000}>16000 Hz</option>
            </select>
          </label>

          <label className="inline-flex items-center gap-1.5">
            Palette
            <select
              value={spectrogramParameters.colorMap}
              onChange={(event) =>
                onUpdateSpectrogramParameters({
                  colorMap: event.target.value as SpectrogramColorMap,
                })
              }
              className="rounded border border-slate-700 bg-slate-900 px-2 py-0.5 font-mono text-xs text-slate-100"
            >
              <option value="praat_grayscale">Praat Grayscale</option>
              <option value="magma">Magma</option>
            </select>
          </label>
        </div>
      )}
    </div>
  );
}
