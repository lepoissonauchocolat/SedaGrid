import { useEffect, useRef, useState, type KeyboardEvent, type MouseEvent, type PointerEvent } from "react";

import {
  pixelXToTimeSeconds,
  timeSecondsToPixelX,
} from "../../stores/annotationEditorStore";
import type { AnnotationTierKind } from "../../types/domain";

export interface DisplayTierInterval {
  clientId: string;
  label: string;
  start_seconds: number;
  end_seconds: number;
}

interface InteractiveAnnotationTierProps {
  tierKind: AnnotationTierKind;
  tierTitle: string;
  tierAccentClass: string;
  intervals: DisplayTierInterval[];
  segmentDurationSeconds: number;
  viewportWidthPixels: number;
  viewportStartSeconds: number;
  viewportEndSeconds: number;
  pixelsPerSecond: number;
  playheadSeconds: number;
  isPlaying: boolean;
  cursorTimeSeconds: number | null;
  selectionStartSeconds: number | null;
  selectionEndSeconds: number | null;
  selectedIntervalIndex: number | null;
  onSelectInterval: (intervalIndex: number, clickedTimeSeconds: number) => void;
  onBeginBoundaryDrag: () => void;
  onUpdateBoundaryDrag: (boundaryIndex: number, candidateTimeSeconds: number) => void;
  onFinishBoundaryDrag: () => void;
  onUpdateIntervalLabel: (intervalIndex: number, nextLabelText: string) => void;
  onSplitAtTime: (splitTimeSeconds: number) => void;
  onMergeWithNeighbor: (intervalIndex: number, direction: "left" | "right") => void;
  onPlayInterval: (startSeconds: number, endSeconds: number) => void;
}

interface TierContextMenuState {
  intervalIndex: number;
  clientX: number;
  clientY: number;
  clickedTimeSeconds: number;
}

export function InteractiveAnnotationTier({
  tierKind,
  tierTitle,
  tierAccentClass,
  intervals,
  segmentDurationSeconds,
  viewportWidthPixels,
  viewportStartSeconds,
  viewportEndSeconds,
  pixelsPerSecond,
  playheadSeconds,
  isPlaying,
  cursorTimeSeconds,
  selectionStartSeconds,
  selectionEndSeconds,
  selectedIntervalIndex,
  onSelectInterval,
  onBeginBoundaryDrag,
  onUpdateBoundaryDrag,
  onFinishBoundaryDrag,
  onUpdateIntervalLabel,
  onSplitAtTime,
  onMergeWithNeighbor,
  onPlayInterval,
}: InteractiveAnnotationTierProps) {
  const trackContainerReference = useRef<HTMLDivElement | null>(null);
  const activeBoundaryIndexReference = useRef<number | null>(null);

  const [editingIndex, setEditingIndex] = useState<number | null>(null);
  const [editingDraftLabel, setEditingDraftLabel] = useState("");
  const [contextMenuState, setContextMenuState] = useState<TierContextMenuState | null>(null);

  useEffect(() => {
    if (contextMenuState === null) {
      return;
    }
    const handleWindowClose = (): void => setContextMenuState(null);
    window.addEventListener("click", handleWindowClose);
    window.addEventListener("blur", handleWindowClose);
    return () => {
      window.removeEventListener("click", handleWindowClose);
      window.removeEventListener("blur", handleWindowClose);
    };
  }, [contextMenuState]);

  function resolveClientXToTime(clientX: number): number {
    const trackElement = trackContainerReference.current;
    if (trackElement === null) {
      return 0;
    }
    const boundingRect = trackElement.getBoundingClientRect();
    const localPixelX = clientX - boundingRect.left;
    return pixelXToTimeSeconds(
      localPixelX,
      viewportStartSeconds,
      pixelsPerSecond,
      segmentDurationSeconds,
    );
  }

  function handleBoundaryPointerDown(
    event: PointerEvent<HTMLDivElement>,
    boundaryIndex: number,
  ): void {
    if (event.button !== 0) {
      return;
    }
    event.stopPropagation();
    setContextMenuState(null);
    activeBoundaryIndexReference.current = boundaryIndex;
    onBeginBoundaryDrag();
    event.currentTarget.setPointerCapture(event.pointerId);
  }

  function handleBoundaryPointerMove(event: PointerEvent<HTMLDivElement>): void {
    const activeBoundaryIndex = activeBoundaryIndexReference.current;
    if (activeBoundaryIndex === null) {
      return;
    }
    event.stopPropagation();
    const candidateTimeSeconds = resolveClientXToTime(event.clientX);
    onUpdateBoundaryDrag(activeBoundaryIndex, candidateTimeSeconds);
  }

  function handleBoundaryPointerUp(event: PointerEvent<HTMLDivElement>): void {
    if (activeBoundaryIndexReference.current === null) {
      return;
    }
    event.stopPropagation();
    activeBoundaryIndexReference.current = null;
    onFinishBoundaryDrag();
    if (event.currentTarget.hasPointerCapture(event.pointerId)) {
      event.currentTarget.releasePointerCapture(event.pointerId);
    }
  }

  function handleCommitInlineLabel(): void {
    if (editingIndex !== null) {
      onUpdateIntervalLabel(editingIndex, editingDraftLabel);
      setEditingIndex(null);
    }
  }

  function handleInlineKeyDown(event: KeyboardEvent<HTMLInputElement>): void {
    if (event.key === "Enter") {
      event.preventDefault();
      handleCommitInlineLabel();
    } else if (event.key === "Escape") {
      event.preventDefault();
      setEditingIndex(null);
    }
  }

  function handleOpenContextMenu(
    event: MouseEvent<HTMLDivElement>,
    intervalIndex: number,
  ): void {
    event.preventDefault();
    event.stopPropagation();
    const clickedTimeSeconds = resolveClientXToTime(event.clientX);
    onSelectInterval(intervalIndex, clickedTimeSeconds);
    setContextMenuState({
      intervalIndex,
      clientX: event.clientX,
      clientY: event.clientY,
      clickedTimeSeconds,
    });
  }

  const selectionLeftX =
    selectionStartSeconds !== null && selectionEndSeconds !== null
      ? Math.max(
          0,
          timeSecondsToPixelX(selectionStartSeconds, viewportStartSeconds, pixelsPerSecond),
        )
      : null;
  const selectionRightX =
    selectionStartSeconds !== null && selectionEndSeconds !== null
      ? Math.min(
          viewportWidthPixels,
          timeSecondsToPixelX(selectionEndSeconds, viewportStartSeconds, pixelsPerSecond),
        )
      : null;

  const cursorX =
    cursorTimeSeconds !== null
      ? timeSecondsToPixelX(cursorTimeSeconds, viewportStartSeconds, pixelsPerSecond)
      : null;
  const playheadX =
    isPlaying || playheadSeconds > 0
      ? timeSecondsToPixelX(playheadSeconds, viewportStartSeconds, pixelsPerSecond)
      : null;

  return (
    <div className="flex border-b border-slate-800">
      <div className="flex w-24 shrink-0 flex-col justify-center border-r border-slate-800 bg-slate-900/80 px-2 py-2 text-right">
        <span className="text-[11px] font-semibold text-slate-200">{tierTitle}</span>
        <span className="font-mono text-[10px] text-slate-500">{intervals.length} items</span>
      </div>

      <div
        ref={trackContainerReference}
        style={{ width: `${viewportWidthPixels}px` }}
        className="relative h-14 min-w-0 flex-1 overflow-hidden bg-slate-950 select-none"
      >
        {selectionLeftX !== null &&
          selectionRightX !== null &&
          selectionRightX > selectionLeftX && (
            <div
              style={{
                left: `${selectionLeftX}px`,
                width: `${selectionRightX - selectionLeftX}px`,
              }}
              className="pointer-events-none absolute inset-y-0 z-10 bg-cyan-400/15"
            />
          )}

        {intervals.map((interval, intervalIndex) => {
          if (
            interval.end_seconds < viewportStartSeconds ||
            interval.start_seconds > viewportEndSeconds
          ) {
            return null;
          }
          const rawLeftX = timeSecondsToPixelX(
            interval.start_seconds,
            viewportStartSeconds,
            pixelsPerSecond,
          );
          const rawRightX = timeSecondsToPixelX(
            interval.end_seconds,
            viewportStartSeconds,
            pixelsPerSecond,
          );
          const clampedLeftX = Math.max(0, rawLeftX);
          const clampedRightX = Math.min(viewportWidthPixels, rawRightX);
          const boxWidthPixels = Math.max(0, clampedRightX - clampedLeftX);
          const isSilenceToken = interval.label === "SP" || interval.label === "AP";
          const isSelected = selectedIntervalIndex === intervalIndex;
          const isEditingThisBox = editingIndex === intervalIndex;
          const intervalDurationMilliseconds = (
            (interval.end_seconds - interval.start_seconds) *
            1000
          ).toFixed(0);

          return (
            <div
              key={interval.clientId}
              style={{
                left: `${clampedLeftX}px`,
                width: `${boxWidthPixels}px`,
              }}
              onClick={(event) => {
                const clickedTime = resolveClientXToTime(event.clientX);
                onSelectInterval(intervalIndex, clickedTime);
              }}
              onDoubleClick={(event) => {
                event.stopPropagation();
                setEditingDraftLabel(interval.label);
                setEditingIndex(intervalIndex);
              }}
              onContextMenu={(event) => handleOpenContextMenu(event, intervalIndex)}
              title={`${interval.label} (${interval.start_seconds.toFixed(3)}s – ${interval.end_seconds.toFixed(3)}s · ${intervalDurationMilliseconds}ms)`}
              className={`absolute inset-y-0.5 flex flex-col items-center justify-center overflow-hidden border-r border-slate-700/90 px-1 transition-colors ${
                isSelected
                  ? "bg-cyan-500/25 ring-1 ring-cyan-400/80 ring-inset"
                  : isSilenceToken
                    ? "bg-slate-900/70 hover:bg-slate-800/70"
                    : `${tierAccentClass} hover:brightness-125`
              }`}
            >
              {isEditingThisBox ? (
                <input
                  type="text"
                  value={editingDraftLabel}
                  onChange={(event) => setEditingDraftLabel(event.target.value)}
                  onBlur={handleCommitInlineLabel}
                  onKeyDown={handleInlineKeyDown}
                  autoFocus
                  className="w-full min-w-[28px] rounded border border-cyan-400 bg-slate-950 px-1 py-0.5 text-center font-mono text-xs text-slate-100 focus:outline-none"
                />
              ) : (
                <>
                  <span
                    className={`truncate font-mono text-xs font-semibold ${
                      isSilenceToken ? "text-slate-500" : "text-slate-100"
                    }`}
                  >
                    {boxWidthPixels >= 14 ? interval.label : ""}
                  </span>
                  {boxWidthPixels >= 42 && (
                    <span className="truncate font-mono text-[9px] text-slate-400">
                      {intervalDurationMilliseconds}ms
                    </span>
                  )}
                </>
              )}
            </div>
          );
        })}

        {intervals.slice(0, -1).map((interval, boundaryIndex) => {
          const boundaryPixelX = timeSecondsToPixelX(
            interval.end_seconds,
            viewportStartSeconds,
            pixelsPerSecond,
          );
          if (boundaryPixelX < -6 || boundaryPixelX > viewportWidthPixels + 6) {
            return null;
          }
          return (
            <div
              key={`boundary_${tierKind}_${interval.clientId}`}
              style={{ left: `${boundaryPixelX - 4}px` }}
              onPointerDown={(event) => handleBoundaryPointerDown(event, boundaryIndex)}
              onPointerMove={handleBoundaryPointerMove}
              onPointerUp={handleBoundaryPointerUp}
              title={`Drag boundary (${interval.end_seconds.toFixed(3)}s)`}
              className="group absolute inset-y-0 z-20 flex w-2 cursor-col-resize items-center justify-center"
            >
              <div className="h-full w-0.5 bg-slate-500/70 transition-colors group-hover:w-1 group-hover:bg-amber-400" />
            </div>
          );
        })}

        {cursorX !== null && cursorX >= 0 && cursorX <= viewportWidthPixels && (
          <div
            style={{ left: `${cursorX}px` }}
            className="pointer-events-none absolute inset-y-0 z-30 border-l border-dashed border-amber-400/90"
          />
        )}

        {playheadX !== null && playheadX >= 0 && playheadX <= viewportWidthPixels && (
          <div
            style={{ left: `${playheadX}px` }}
            className="pointer-events-none absolute inset-y-0 z-30 w-0.5 bg-rose-500"
          />
        )}
      </div>

      {contextMenuState !== null && (
        <div
          style={{
            left: `${contextMenuState.clientX}px`,
            top: `${contextMenuState.clientY}px`,
          }}
          onClick={(event) => event.stopPropagation()}
          className="fixed z-50 w-48 rounded-lg border border-slate-700 bg-slate-900 py-1 text-xs text-slate-200 shadow-2xl"
        >
          <button
            type="button"
            onClick={() => {
              const target = intervals[contextMenuState.intervalIndex];
              if (target !== undefined) {
                onPlayInterval(target.start_seconds, target.end_seconds);
              }
              setContextMenuState(null);
            }}
            className="block w-full px-3 py-1.5 text-left hover:bg-slate-800"
          >
            Play Interval
          </button>
          <button
            type="button"
            onClick={() => {
              const target = intervals[contextMenuState.intervalIndex];
              if (target !== undefined) {
                setEditingDraftLabel(target.label);
                setEditingIndex(contextMenuState.intervalIndex);
              }
              setContextMenuState(null);
            }}
            className="block w-full px-3 py-1.5 text-left hover:bg-slate-800"
          >
            Edit Label Inline
          </button>
          <button
            type="button"
            onClick={() => {
              onSplitAtTime(contextMenuState.clickedTimeSeconds);
              setContextMenuState(null);
            }}
            className="block w-full px-3 py-1.5 text-left hover:bg-slate-800"
          >
            Split at Click ({contextMenuState.clickedTimeSeconds.toFixed(3)}s)
          </button>
          <div className="my-1 border-t border-slate-800" />
          <button
            type="button"
            disabled={contextMenuState.intervalIndex === 0}
            onClick={() => {
              onMergeWithNeighbor(contextMenuState.intervalIndex, "left");
              setContextMenuState(null);
            }}
            className="block w-full px-3 py-1.5 text-left hover:bg-slate-800 disabled:opacity-40"
          >
            Merge with Previous
          </button>
          <button
            type="button"
            disabled={contextMenuState.intervalIndex >= intervals.length - 1}
            onClick={() => {
              onMergeWithNeighbor(contextMenuState.intervalIndex, "right");
              setContextMenuState(null);
            }}
            className="block w-full px-3 py-1.5 text-left hover:bg-slate-800 disabled:opacity-40"
          >
            Merge with Next
          </button>
          <div className="my-1 border-t border-slate-800" />
          <button
            type="button"
            onClick={() => {
              onUpdateIntervalLabel(contextMenuState.intervalIndex, "SP");
              setContextMenuState(null);
            }}
            className="block w-full px-3 py-1.5 text-left hover:bg-slate-800"
          >
            Mark as Silence (SP)
          </button>
          <button
            type="button"
            onClick={() => {
              onUpdateIntervalLabel(contextMenuState.intervalIndex, "AP");
              setContextMenuState(null);
            }}
            className="block w-full px-3 py-1.5 text-left hover:bg-slate-800"
          >
            Mark as Breath (AP)
          </button>
        </div>
      )}
    </div>
  );
}
