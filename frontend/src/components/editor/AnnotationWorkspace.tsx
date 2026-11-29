import { useCallback, useEffect, useRef, type WheelEvent } from "react";
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  X,
} from "lucide-react";

import { useWebAudioPlayback } from "../../hooks/useWebAudioPlayback";
import {
  pixelXToTimeSeconds,
  useAnnotationEditorStore,
} from "../../stores/annotationEditorStore";
import type { AudioSegmentSummary, SegmentAnnotations } from "../../types/domain";
import { PhonemeAnnotationTier } from "./PhonemeAnnotationTier";
import { PlaybackControlBar } from "./PlaybackControlBar";
import { SpectrogramTrack } from "./SpectrogramTrack";
import { WaveformTrack } from "./WaveformTrack";
import { WordAnnotationTier } from "./WordAnnotationTier";

interface AnnotationWorkspaceProps {
  audioSegmentId: number;
  siblingSegments: AudioSegmentSummary[];
  onCloseWorkspace: () => void;
  onSelectSiblingSegment: (audioSegmentId: number) => void;
  onAnnotationsPersisted: (annotations: SegmentAnnotations) => void;
}

function isEditableKeyboardTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) {
    return false;
  }
  const tagName = target.tagName.toUpperCase();
  return (
    tagName === "INPUT" ||
    tagName === "TEXTAREA" ||
    tagName === "SELECT" ||
    target.isContentEditable
  );
}

export function AnnotationWorkspace({
  audioSegmentId,
  siblingSegments,
  onCloseWorkspace,
  onSelectSiblingSegment,
  onAnnotationsPersisted,
}: AnnotationWorkspaceProps) {
  const timelineViewportReference = useRef<HTMLDivElement | null>(null);

  const activeSegment = useAnnotationEditorStore((state) => state.activeSegment);
  const segmentDurationSeconds = useAnnotationEditorStore(
    (state) => state.segmentDurationSeconds,
  );
  const viewportWidthPixels = useAnnotationEditorStore((state) => state.viewportWidthPixels);
  const viewportStartSeconds = useAnnotationEditorStore((state) => state.viewportStartSeconds);
  const viewportEndSeconds = useAnnotationEditorStore((state) => state.viewportEndSeconds);
  const pixelsPerSecond = useAnnotationEditorStore((state) => state.pixelsPerSecond);
  const cursorTimeSeconds = useAnnotationEditorStore((state) => state.cursorTimeSeconds);
  const selectionStartSeconds = useAnnotationEditorStore(
    (state) => state.selectionStartSeconds,
  );
  const selectionEndSeconds = useAnnotationEditorStore((state) => state.selectionEndSeconds);
  const selectedTier = useAnnotationEditorStore((state) => state.selectedTier);
  const selectedIntervalIndex = useAnnotationEditorStore(
    (state) => state.selectedIntervalIndex,
  );
  const wordIntervals = useAnnotationEditorStore((state) => state.wordIntervals);
  const phonemeIntervals = useAnnotationEditorStore((state) => state.phonemeIntervals);
  const undoStack = useAnnotationEditorStore((state) => state.undoStack);
  const redoStack = useAnnotationEditorStore((state) => state.redoStack);
  const spectrogramParameters = useAnnotationEditorStore(
    (state) => state.spectrogramParameters,
  );
  const isLoadingSegment = useAnnotationEditorStore((state) => state.isLoadingSegment);
  const isSavingAnnotations = useAnnotationEditorStore((state) => state.isSavingAnnotations);
  const isRealigningSegment = useAnnotationEditorStore((state) => state.isRealigningSegment);
  const hasUnsavedChanges = useAnnotationEditorStore((state) => state.hasUnsavedChanges);
  const statusBannerMessage = useAnnotationEditorStore((state) => state.statusBannerMessage);
  const errorMessage = useAnnotationEditorStore((state) => state.errorMessage);

  const loadSegmentForEditing = useAnnotationEditorStore(
    (state) => state.loadSegmentForEditing,
  );
  const resetEditorState = useAnnotationEditorStore((state) => state.resetEditorState);
  const setViewportWidthPixels = useAnnotationEditorStore(
    (state) => state.setViewportWidthPixels,
  );
  const zoomAroundTime = useAnnotationEditorStore((state) => state.zoomAroundTime);
  const panBySeconds = useAnnotationEditorStore((state) => state.panBySeconds);
  const setViewportStartSeconds = useAnnotationEditorStore(
    (state) => state.setViewportStartSeconds,
  );
  const resetViewportToFullSegment = useAnnotationEditorStore(
    (state) => state.resetViewportToFullSegment,
  );
  const setCursorTimeSeconds = useAnnotationEditorStore((state) => state.setCursorTimeSeconds);
  const setSelectionRange = useAnnotationEditorStore((state) => state.setSelectionRange);
  const selectInterval = useAnnotationEditorStore((state) => state.selectInterval);
  const beginBoundaryDrag = useAnnotationEditorStore((state) => state.beginBoundaryDrag);
  const updateBoundaryDrag = useAnnotationEditorStore((state) => state.updateBoundaryDrag);
  const finishBoundaryDrag = useAnnotationEditorStore((state) => state.finishBoundaryDrag);
  const updateIntervalLabel = useAnnotationEditorStore((state) => state.updateIntervalLabel);
  const splitIntervalAtTime = useAnnotationEditorStore((state) => state.splitIntervalAtTime);
  const mergeIntervalWithNeighbor = useAnnotationEditorStore(
    (state) => state.mergeIntervalWithNeighbor,
  );
  const undo = useAnnotationEditorStore((state) => state.undo);
  const redo = useAnnotationEditorStore((state) => state.redo);
  const updateSpectrogramParameters = useAnnotationEditorStore(
    (state) => state.updateSpectrogramParameters,
  );
  const saveCurrentAnnotations = useAnnotationEditorStore(
    (state) => state.saveCurrentAnnotations,
  );
  const realignActiveSegment = useAnnotationEditorStore((state) => state.realignActiveSegment);
  const clearFeedbackMessages = useAnnotationEditorStore(
    (state) => state.clearFeedbackMessages,
  );

  const {
    audioBuffer,
    isDecodingAudio,
    audioDecodeError,
    isPlaying,
    playheadSeconds,
    playRegion,
    stopPlayback,
  } = useWebAudioPlayback(audioSegmentId);

  useEffect(() => {
    void loadSegmentForEditing(audioSegmentId);
  }, [audioSegmentId, loadSegmentForEditing]);

  useEffect(() => {
    return () => {
      resetEditorState();
    };
  }, [resetEditorState]);

  useEffect(() => {
    const containerElement = timelineViewportReference.current;
    if (containerElement === null) {
      return;
    }
    const updateWidthFromContainer = (): void => {
      const measuredTrackWidth = containerElement.clientWidth - 96;
      if (measuredTrackWidth > 120) {
        setViewportWidthPixels(measuredTrackWidth);
      }
    };
    updateWidthFromContainer();
    const resizeObserver = new ResizeObserver(updateWidthFromContainer);
    resizeObserver.observe(containerElement);
    return () => {
      resizeObserver.disconnect();
    };
  }, [setViewportWidthPixels, activeSegment]);

  const handleTogglePlay = useCallback(() => {
    if (isPlaying) {
      stopPlayback();
      return;
    }
    if (
      selectionStartSeconds !== null &&
      selectionEndSeconds !== null &&
      selectionEndSeconds > selectionStartSeconds
    ) {
      void playRegion(selectionStartSeconds, selectionEndSeconds);
      return;
    }
    void playRegion(0, segmentDurationSeconds);
  }, [
    isPlaying,
    stopPlayback,
    selectionStartSeconds,
    selectionEndSeconds,
    playRegion,
    segmentDurationSeconds,
  ]);

  const handleSave = useCallback(async () => {
    const saved = await saveCurrentAnnotations();
    if (saved !== null) {
      onAnnotationsPersisted(saved);
    }
  }, [saveCurrentAnnotations, onAnnotationsPersisted]);

  const handleApprove = useCallback(async () => {
    const saved = await saveCurrentAnnotations("approved");
    if (saved !== null) {
      onAnnotationsPersisted(saved);
    }
  }, [saveCurrentAnnotations, onAnnotationsPersisted]);

  const handleRealign = useCallback(async () => {
    stopPlayback();
    const realigned = await realignActiveSegment(false);
    if (realigned !== null) {
      onAnnotationsPersisted(realigned);
    }
  }, [stopPlayback, realignActiveSegment, onAnnotationsPersisted]);

  useEffect(() => {
    const handleGlobalKeyDown = (event: globalThis.KeyboardEvent): void => {
      if (isEditableKeyboardTarget(event.target)) {
        return;
      }
      if (event.code === "Space") {
        event.preventDefault();
        handleTogglePlay();
        return;
      }
      const isModifierPressed = event.ctrlKey || event.metaKey;
      if (!isModifierPressed) {
        return;
      }
      const lowerKey = event.key.toLowerCase();
      if (lowerKey === "s") {
        event.preventDefault();
        void handleSave();
      } else if (lowerKey === "z" && event.shiftKey) {
        event.preventDefault();
        redo();
      } else if (lowerKey === "z") {
        event.preventDefault();
        undo();
      } else if (lowerKey === "y") {
        event.preventDefault();
        redo();
      }
    };
    window.addEventListener("keydown", handleGlobalKeyDown);
    return () => {
      window.removeEventListener("keydown", handleGlobalKeyDown);
    };
  }, [handleTogglePlay, handleSave, undo, redo]);

  function handleTimelineWheel(event: WheelEvent<HTMLDivElement>): void {
    if (event.ctrlKey || event.metaKey) {
      event.preventDefault();
      const containerElement = timelineViewportReference.current;
      const boundingRect = containerElement?.getBoundingClientRect();
      const localTrackPixelX =
        boundingRect !== undefined ? Math.max(0, event.clientX - boundingRect.left - 96) : 0;
      const anchorTime = pixelXToTimeSeconds(
        localTrackPixelX,
        viewportStartSeconds,
        pixelsPerSecond,
        segmentDurationSeconds,
      );
      const zoomFactor = event.deltaY < 0 ? 1.35 : 1 / 1.35;
      zoomAroundTime(zoomFactor, anchorTime);
      return;
    }
    if (event.shiftKey || Math.abs(event.deltaX) > Math.abs(event.deltaY)) {
      event.preventDefault();
      const rawPixelDelta = event.deltaX !== 0 ? event.deltaX : event.deltaY;
      const deltaSeconds = rawPixelDelta / Math.max(1, pixelsPerSecond);
      panBySeconds(deltaSeconds);
    }
  }

  const currentSiblingIndex = siblingSegments.findIndex(
    (segment) => segment.id === audioSegmentId,
  );
  const previousSiblingSegment =
    currentSiblingIndex > 0 ? siblingSegments[currentSiblingIndex - 1] : undefined;
  const nextSiblingSegment =
    currentSiblingIndex >= 0 && currentSiblingIndex < siblingSegments.length - 1
      ? siblingSegments[currentSiblingIndex + 1]
      : undefined;

  const visibleSpanSeconds = Math.max(0.001, viewportEndSeconds - viewportStartSeconds);
  const maximumScrollStartSeconds = Math.max(0, segmentDurationSeconds - visibleSpanSeconds);

  const activeTierIntervalCount =
    selectedTier === "word" ? wordIntervals.length : phonemeIntervals.length;
  const canMergeLeft = selectedIntervalIndex !== null && selectedIntervalIndex > 0;
  const canMergeRight =
    selectedIntervalIndex !== null && selectedIntervalIndex < activeTierIntervalCount - 1;

  function handleNavigateAway(navigationAction: () => void): void {
    if (
      hasUnsavedChanges &&
      !window.confirm("You have unsaved annotation edits. Discard them and leave?")
    ) {
      return;
    }
    stopPlayback();
    navigationAction();
  }

  return (
    <section className="flex flex-1 flex-col overflow-hidden bg-slate-950">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 bg-slate-900 px-4 py-2.5">
        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={() => handleNavigateAway(onCloseWorkspace)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 px-2.5 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-800"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Project
          </button>

          <div>
            <div className="flex items-center gap-2">
              <h2 className="font-mono text-sm font-bold text-cyan-300">
                {activeSegment?.segment_name ?? `Segment #${audioSegmentId}`}
              </h2>
              {activeSegment !== null && (
                <span className="rounded-full border border-slate-700 bg-slate-800 px-2 py-0.5 font-mono text-[10px] text-slate-200 uppercase">
                  {activeSegment.alignment_status}
                </span>
              )}
              {hasUnsavedChanges && (
                <span className="rounded-full border border-amber-500/40 bg-amber-500/15 px-2 py-0.5 text-[10px] font-medium text-amber-300">
                  Unsaved Changes
                </span>
              )}
            </div>
            {activeSegment !== null && (
              <p className="mt-0.5 max-w-2xl truncate text-xs text-slate-400">
                {activeSegment.lyric_text}
              </p>
            )}
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            disabled={previousSiblingSegment === undefined}
            onClick={() => {
              if (previousSiblingSegment !== undefined) {
                handleNavigateAway(() => onSelectSiblingSegment(previousSiblingSegment.id));
              }
            }}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1.5 text-xs text-slate-300 transition hover:bg-slate-800 disabled:opacity-40"
          >
            <ChevronLeft className="h-3.5 w-3.5" />
            Prev
          </button>
          <button
            type="button"
            disabled={nextSiblingSegment === undefined}
            onClick={() => {
              if (nextSiblingSegment !== undefined) {
                handleNavigateAway(() => onSelectSiblingSegment(nextSiblingSegment.id));
              }
            }}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1.5 text-xs text-slate-300 transition hover:bg-slate-800 disabled:opacity-40"
          >
            Next
            <ChevronRight className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      <PlaybackControlBar
        isPlaying={isPlaying}
        isDecodingAudio={isDecodingAudio}
        playheadSeconds={playheadSeconds}
        segmentDurationSeconds={segmentDurationSeconds}
        selectionStartSeconds={selectionStartSeconds}
        selectionEndSeconds={selectionEndSeconds}
        cursorTimeSeconds={cursorTimeSeconds}
        selectedTier={selectedTier}
        selectedIntervalIndex={selectedIntervalIndex}
        canMergeLeft={canMergeLeft}
        canMergeRight={canMergeRight}
        canUndo={undoStack.length > 0}
        canRedo={redoStack.length > 0}
        hasUnsavedChanges={hasUnsavedChanges}
        isSavingAnnotations={isSavingAnnotations}
        isRealigningSegment={isRealigningSegment}
        alignmentStatus={activeSegment?.alignment_status ?? "pending"}
        spectrogramParameters={spectrogramParameters}
        onTogglePlay={handleTogglePlay}
        onStopPlayback={stopPlayback}
        onZoomIn={() =>
          zoomAroundTime(
            1.6,
            cursorTimeSeconds ?? 0.5 * (viewportStartSeconds + viewportEndSeconds),
          )
        }
        onZoomOut={() =>
          zoomAroundTime(
            1 / 1.6,
            cursorTimeSeconds ?? 0.5 * (viewportStartSeconds + viewportEndSeconds),
          )
        }
        onResetZoom={resetViewportToFullSegment}
        onSplitAtCursor={() => {
          if (cursorTimeSeconds !== null) {
            splitIntervalAtTime(selectedTier ?? "phoneme", cursorTimeSeconds);
          }
        }}
        onMergeLeft={() => {
          if (selectedTier !== null && selectedIntervalIndex !== null) {
            mergeIntervalWithNeighbor(selectedTier, selectedIntervalIndex, "left");
          }
        }}
        onMergeRight={() => {
          if (selectedTier !== null && selectedIntervalIndex !== null) {
            mergeIntervalWithNeighbor(selectedTier, selectedIntervalIndex, "right");
          }
        }}
        onUndo={undo}
        onRedo={redo}
        onUpdateSpectrogramParameters={updateSpectrogramParameters}
        onSave={() => void handleSave()}
        onApprove={() => void handleApprove()}
        onRealign={() => void handleRealign()}
      />

      {(errorMessage !== null || audioDecodeError !== null) && (
        <div className="flex items-center justify-between border-b border-rose-500/30 bg-rose-950/60 px-4 py-2 text-xs text-rose-200">
          <div className="flex items-center gap-2">
            <AlertCircle className="h-3.5 w-3.5 text-rose-400" />
            <span>{errorMessage ?? audioDecodeError}</span>
          </div>
          <button
            type="button"
            onClick={clearFeedbackMessages}
            className="rounded p-0.5 text-rose-300 hover:text-white"
            aria-label="Dismiss message"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {statusBannerMessage !== null && (
        <div className="flex items-center justify-between border-b border-emerald-500/30 bg-emerald-950/50 px-4 py-2 text-xs text-emerald-200">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
            <span>{statusBannerMessage}</span>
          </div>
          <button
            type="button"
            onClick={clearFeedbackMessages}
            className="rounded p-0.5 text-emerald-300 hover:text-white"
            aria-label="Dismiss status"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {isLoadingSegment ? (
        <div className="flex flex-1 items-center justify-center p-10 text-sm text-slate-400">
          Loading synchronized Praat tracks...
        </div>
      ) : (
        <div className="flex flex-1 flex-col overflow-y-auto">
          <div
            ref={timelineViewportReference}
            onWheel={handleTimelineWheel}
            className="w-full"
          >
            <WaveformTrack
              audioBuffer={audioBuffer}
              segmentDurationSeconds={segmentDurationSeconds}
              viewportWidthPixels={viewportWidthPixels}
              viewportStartSeconds={viewportStartSeconds}
              viewportEndSeconds={viewportEndSeconds}
              pixelsPerSecond={pixelsPerSecond}
              playheadSeconds={playheadSeconds}
              isPlaying={isPlaying}
              cursorTimeSeconds={cursorTimeSeconds}
              selectionStartSeconds={selectionStartSeconds}
              selectionEndSeconds={selectionEndSeconds}
              onSelectRange={setSelectionRange}
              onCursorClick={setCursorTimeSeconds}
            />

            <SpectrogramTrack
              audioSegmentId={audioSegmentId}
              segmentDurationSeconds={segmentDurationSeconds}
              spectrogramParameters={spectrogramParameters}
              viewportWidthPixels={viewportWidthPixels}
              viewportStartSeconds={viewportStartSeconds}
              viewportEndSeconds={viewportEndSeconds}
              pixelsPerSecond={pixelsPerSecond}
              playheadSeconds={playheadSeconds}
              isPlaying={isPlaying}
              cursorTimeSeconds={cursorTimeSeconds}
              selectionStartSeconds={selectionStartSeconds}
              selectionEndSeconds={selectionEndSeconds}
              onSelectRange={setSelectionRange}
              onCursorClick={setCursorTimeSeconds}
            />

            <WordAnnotationTier
              wordIntervals={wordIntervals}
              segmentDurationSeconds={segmentDurationSeconds}
              viewportWidthPixels={viewportWidthPixels}
              viewportStartSeconds={viewportStartSeconds}
              viewportEndSeconds={viewportEndSeconds}
              pixelsPerSecond={pixelsPerSecond}
              playheadSeconds={playheadSeconds}
              isPlaying={isPlaying}
              cursorTimeSeconds={cursorTimeSeconds}
              selectionStartSeconds={selectionStartSeconds}
              selectionEndSeconds={selectionEndSeconds}
              selectedIntervalIndex={selectedTier === "word" ? selectedIntervalIndex : null}
              onSelectInterval={(intervalIndex, clickedTime) => {
                selectInterval("word", intervalIndex);
                setCursorTimeSeconds(clickedTime);
              }}
              onBeginBoundaryDrag={beginBoundaryDrag}
              onUpdateBoundaryDrag={(boundaryIndex, candidateTime) =>
                updateBoundaryDrag("word", boundaryIndex, candidateTime)
              }
              onFinishBoundaryDrag={finishBoundaryDrag}
              onUpdateWordLabel={(intervalIndex, nextText) =>
                updateIntervalLabel("word", intervalIndex, nextText)
              }
              onSplitAtTime={(splitTime) => splitIntervalAtTime("word", splitTime)}
              onMergeWithNeighbor={(intervalIndex, direction) =>
                mergeIntervalWithNeighbor("word", intervalIndex, direction)
              }
              onPlayInterval={(startSeconds, endSeconds) =>
                void playRegion(startSeconds, endSeconds)
              }
            />

            <PhonemeAnnotationTier
              phonemeIntervals={phonemeIntervals}
              segmentDurationSeconds={segmentDurationSeconds}
              viewportWidthPixels={viewportWidthPixels}
              viewportStartSeconds={viewportStartSeconds}
              viewportEndSeconds={viewportEndSeconds}
              pixelsPerSecond={pixelsPerSecond}
              playheadSeconds={playheadSeconds}
              isPlaying={isPlaying}
              cursorTimeSeconds={cursorTimeSeconds}
              selectionStartSeconds={selectionStartSeconds}
              selectionEndSeconds={selectionEndSeconds}
              selectedIntervalIndex={selectedTier === "phoneme" ? selectedIntervalIndex : null}
              onSelectInterval={(intervalIndex, clickedTime) => {
                selectInterval("phoneme", intervalIndex);
                setCursorTimeSeconds(clickedTime);
              }}
              onBeginBoundaryDrag={beginBoundaryDrag}
              onUpdateBoundaryDrag={(boundaryIndex, candidateTime) =>
                updateBoundaryDrag("phoneme", boundaryIndex, candidateTime)
              }
              onFinishBoundaryDrag={finishBoundaryDrag}
              onUpdatePhonemeLabel={(intervalIndex, nextLabel) =>
                updateIntervalLabel("phoneme", intervalIndex, nextLabel)
              }
              onSplitAtTime={(splitTime) => splitIntervalAtTime("phoneme", splitTime)}
              onMergeWithNeighbor={(intervalIndex, direction) =>
                mergeIntervalWithNeighbor("phoneme", intervalIndex, direction)
              }
              onPlayInterval={(startSeconds, endSeconds) =>
                void playRegion(startSeconds, endSeconds)
              }
            />
          </div>

          <div className="flex items-center gap-3 border-b border-slate-800 bg-slate-900/70 px-4 py-2 text-xs text-slate-400">
            <span className="w-20 shrink-0 text-right font-mono text-[10px]">
              {viewportStartSeconds.toFixed(2)}s – {viewportEndSeconds.toFixed(2)}s
            </span>
            <input
              type="range"
              min={0}
              max={maximumScrollStartSeconds}
              step={Math.max(0.005, visibleSpanSeconds / 200)}
              value={viewportStartSeconds}
              disabled={maximumScrollStartSeconds <= 0.001}
              onChange={(event) => setViewportStartSeconds(Number(event.target.value))}
              className="flex-1 accent-cyan-400 disabled:opacity-30"
              aria-label="Pan timeline horizontally"
            />
            <span className="shrink-0 font-mono text-[10px] text-slate-400">
              {Math.round(pixelsPerSecond)} px/s
            </span>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 text-[11px] text-slate-500">
            <span>
              Drag waveform/spectrogram to select · <kbd className="rounded bg-slate-800 px-1 text-slate-300">Space</kbd> Play/Pause ·{" "}
              <kbd className="rounded bg-slate-800 px-1 text-slate-300">Ctrl+Wheel</kbd> Zoom ·{" "}
              <kbd className="rounded bg-slate-800 px-1 text-slate-300">Shift+Wheel</kbd> Pan · Double-click box to edit · Right-click to split/merge
            </span>
            <span>
              <kbd className="rounded bg-slate-800 px-1 text-slate-300">Ctrl+Z</kbd> /{" "}
              <kbd className="rounded bg-slate-800 px-1 text-slate-300">Ctrl+Y</kbd> Undo/Redo ·{" "}
              <kbd className="rounded bg-slate-800 px-1 text-slate-300">Ctrl+S</kbd> Save
            </span>
          </div>
        </div>
      )}
    </section>
  );
}
