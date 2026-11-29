import type { PhonemeAnnotationDraft } from "../../types/domain";
import {
  InteractiveAnnotationTier,
  type DisplayTierInterval,
} from "./InteractiveAnnotationTier";

interface PhonemeAnnotationTierProps {
  phonemeIntervals: PhonemeAnnotationDraft[];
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
  onUpdatePhonemeLabel: (intervalIndex: number, nextPhonemeLabel: string) => void;
  onSplitAtTime: (splitTimeSeconds: number) => void;
  onMergeWithNeighbor: (intervalIndex: number, direction: "left" | "right") => void;
  onPlayInterval: (startSeconds: number, endSeconds: number) => void;
}

export function PhonemeAnnotationTier({
  phonemeIntervals,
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
  onUpdatePhonemeLabel,
  onSplitAtTime,
  onMergeWithNeighbor,
  onPlayInterval,
}: PhonemeAnnotationTierProps) {
  const displayIntervals: DisplayTierInterval[] = phonemeIntervals.map((interval) => ({
    clientId: interval.clientId,
    label: interval.phoneme_label,
    start_seconds: interval.start_seconds,
    end_seconds: interval.end_seconds,
  }));

  return (
    <InteractiveAnnotationTier
      tierKind="phoneme"
      tierTitle="Phonemes"
      tierAccentClass="bg-emerald-950/60"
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
      onUpdateIntervalLabel={onUpdatePhonemeLabel}
      onSplitAtTime={onSplitAtTime}
      onMergeWithNeighbor={onMergeWithNeighbor}
      onPlayInterval={onPlayInterval}
    />
  );
}
