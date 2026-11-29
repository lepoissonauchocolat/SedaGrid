import type { WordAnnotationDraft } from "../../types/domain";
import {
  InteractiveAnnotationTier,
  type DisplayTierInterval,
} from "./InteractiveAnnotationTier";

interface WordAnnotationTierProps {
  wordIntervals: WordAnnotationDraft[];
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
  onUpdateWordLabel: (intervalIndex: number, nextWordText: string) => void;
  onSplitAtTime: (splitTimeSeconds: number) => void;
  onMergeWithNeighbor: (intervalIndex: number, direction: "left" | "right") => void;
  onPlayInterval: (startSeconds: number, endSeconds: number) => void;
}

export function WordAnnotationTier({
  wordIntervals,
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
  onUpdateWordLabel,
  onSplitAtTime,
  onMergeWithNeighbor,
  onPlayInterval,
}: WordAnnotationTierProps) {
  const displayIntervals: DisplayTierInterval[] = wordIntervals.map((interval) => ({
    clientId: interval.clientId,
    label: interval.word_text,
    start_seconds: interval.start_seconds,
    end_seconds: interval.end_seconds,
  }));

  return (
    <InteractiveAnnotationTier
      tierKind="word"
      tierTitle="Words"
      tierAccentClass="bg-sky-950/60"
      intervals={displayIntervals}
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
      selectedIntervalIndex={selectedIntervalIndex}
      onSelectInterval={onSelectInterval}
      onBeginBoundaryDrag={onBeginBoundaryDrag}
      onUpdateBoundaryDrag={onUpdateBoundaryDrag}
      onFinishBoundaryDrag={onFinishBoundaryDrag}
      onUpdateIntervalLabel={onUpdateWordLabel}
      onSplitAtTime={onSplitAtTime}
      onMergeWithNeighbor={onMergeWithNeighbor}
      onPlayInterval={onPlayInterval}
    />
  );
}
