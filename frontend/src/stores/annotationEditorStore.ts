import { create } from "zustand";

import {
  alignSingleSegment,
  fetchSegmentAnnotations,
  saveSegmentAnnotations,
} from "../api/projectsApi";
import type {
  AlignmentStatus,
  AnnotationTierKind,
  AudioSegmentSummary,
  PhonemeAnnotationDraft,
  SegmentAnnotations,
  SpectrogramRenderParameters,
  WordAnnotationDraft,
} from "../types/domain";

export const MINIMUM_INTERVAL_DURATION_SECONDS = 0.005;
const MAXIMUM_HISTORY_ENTRIES = 100;
const MINIMUM_VISIBLE_WINDOW_SECONDS = 0.08;

let nextDraftClientSequence = 1;

function generateDraftClientIdentifier(prefix: string): string {
  const currentIdentifier = `${prefix}_${nextDraftClientSequence}`;
  nextDraftClientSequence += 1;
  return currentIdentifier;
}

export function timeSecondsToPixelX(
  timeSeconds: number,
  viewportStartSeconds: number,
  pixelsPerSecond: number,
): number {
  return (timeSeconds - viewportStartSeconds) * pixelsPerSecond;
}

export function pixelXToTimeSeconds(
  pixelX: number,
  viewportStartSeconds: number,
  pixelsPerSecond: number,
  segmentDurationSeconds: number,
): number {
  if (pixelsPerSecond <= 0) {
    return 0;
  }
  const unclampedSeconds = viewportStartSeconds + pixelX / pixelsPerSecond;
  return Math.max(0, Math.min(segmentDurationSeconds, unclampedSeconds));
}

interface AnnotationHistorySnapshot {
  wordIntervals: WordAnnotationDraft[];
  phonemeIntervals: PhonemeAnnotationDraft[];
}

function cloneWordIntervals(intervals: WordAnnotationDraft[]): WordAnnotationDraft[] {
  return intervals.map((interval) => ({ ...interval }));
}

function clonePhonemeIntervals(intervals: PhonemeAnnotationDraft[]): PhonemeAnnotationDraft[] {
  return intervals.map((interval) => ({ ...interval }));
}

function computePixelsPerSecond(
  viewportWidthPixels: number,
  viewportStartSeconds: number,
  viewportEndSeconds: number,
): number {
  const visibleDurationSeconds = Math.max(0.001, viewportEndSeconds - viewportStartSeconds);
  return Math.max(1, viewportWidthPixels) / visibleDurationSeconds;
}

function buildDraftsFromSegmentAnnotations(
  annotations: SegmentAnnotations,
): {
  wordIntervals: WordAnnotationDraft[];
  phonemeIntervals: PhonemeAnnotationDraft[];
} {
  const durationSeconds = Math.max(
    MINIMUM_INTERVAL_DURATION_SECONDS * 2,
    annotations.segment.duration_seconds,
  );
  const wordIntervals: WordAnnotationDraft[] =
    annotations.word_annotations.length > 0
      ? annotations.word_annotations.map((wordAnnotation) => ({
          clientId: generateDraftClientIdentifier("word"),
          word_text: wordAnnotation.word_text,
          start_seconds: wordAnnotation.start_seconds,
          end_seconds: wordAnnotation.end_seconds,
        }))
      : [
          {
            clientId: generateDraftClientIdentifier("word"),
            word_text: "SP",
            start_seconds: 0,
            end_seconds: durationSeconds,
          },
        ];

  const phonemeIntervals: PhonemeAnnotationDraft[] =
    annotations.phoneme_annotations.length > 0
      ? annotations.phoneme_annotations.map((phonemeAnnotation) => ({
          clientId: generateDraftClientIdentifier("phoneme"),
          phoneme_label: phonemeAnnotation.phoneme_label,
          start_seconds: phonemeAnnotation.start_seconds,
          end_seconds: phonemeAnnotation.end_seconds,
          phoneme_duration_seconds: phonemeAnnotation.phoneme_duration_seconds,
        }))
      : [
          {
            clientId: generateDraftClientIdentifier("phoneme"),
            phoneme_label: "SP",
            start_seconds: 0,
            end_seconds: durationSeconds,
            phoneme_duration_seconds: durationSeconds,
          },
        ];

  return { wordIntervals, phonemeIntervals };
}

interface AnnotationEditorState {
  activeSegment: AudioSegmentSummary | null;
  segmentDurationSeconds: number;
  viewportWidthPixels: number;
  viewportStartSeconds: number;
  viewportEndSeconds: number;
  pixelsPerSecond: number;
  cursorTimeSeconds: number | null;
  selectionStartSeconds: number | null;
  selectionEndSeconds: number | null;
  selectedTier: AnnotationTierKind | null;
  selectedIntervalIndex: number | null;
  wordIntervals: WordAnnotationDraft[];
  phonemeIntervals: PhonemeAnnotationDraft[];
  undoStack: AnnotationHistorySnapshot[];
  redoStack: AnnotationHistorySnapshot[];
  pendingDragSnapshot: AnnotationHistorySnapshot | null;
  didDragMutateBoundary: boolean;
  spectrogramParameters: SpectrogramRenderParameters;
  isLoadingSegment: boolean;
  isSavingAnnotations: boolean;
  isRealigningSegment: boolean;
  hasUnsavedChanges: boolean;
  statusBannerMessage: string | null;
  errorMessage: string | null;
  loadSegmentForEditing: (audioSegmentId: number) => Promise<void>;
  resetEditorState: () => void;
  setViewportWidthPixels: (widthPixels: number) => void;
  zoomAroundTime: (zoomFactor: number, anchorTimeSeconds: number) => void;
  panBySeconds: (deltaSeconds: number) => void;
  setViewportStartSeconds: (nextStartSeconds: number) => void;
  resetViewportToFullSegment: () => void;
  setCursorTimeSeconds: (timeSeconds: number | null) => void;
  setSelectionRange: (startSeconds: number | null, endSeconds: number | null) => void;
  clearSelection: () => void;
  selectInterval: (tier: AnnotationTierKind | null, intervalIndex: number | null) => void;
  beginBoundaryDrag: () => void;
  updateBoundaryDrag: (
    tier: AnnotationTierKind,
    boundaryIndex: number,
    candidateTimeSeconds: number,
  ) => void;
  finishBoundaryDrag: () => void;
  updateIntervalLabel: (
    tier: AnnotationTierKind,
    intervalIndex: number,
    nextLabelText: string,
  ) => void;
  splitIntervalAtTime: (tier: AnnotationTierKind, splitTimeSeconds: number) => boolean;
  mergeIntervalWithNeighbor: (
    tier: AnnotationTierKind,
    intervalIndex: number,
    direction: "left" | "right",
  ) => boolean;
  undo: () => void;
  redo: () => void;
  updateSpectrogramParameters: (
    partialParameters: Partial<SpectrogramRenderParameters>,
  ) => void;
  saveCurrentAnnotations: (
    targetStatus?: AlignmentStatus,
  ) => Promise<SegmentAnnotations | null>;
  realignActiveSegment: (recomputeG2P?: boolean) => Promise<SegmentAnnotations | null>;
  clearFeedbackMessages: () => void;
}

function extractErrorText(error: unknown): string {
  if (error instanceof Error && error.message.trim().length > 0) {
    return error.message;
  }
  return "An unexpected editor error occurred.";
}

const DEFAULT_SPECTROGRAM_PARAMETERS: SpectrogramRenderParameters = {
  fftWindowSize: 1024,
  hopLengthSamples: 256,
  dynamicRangeDecibels: 70,
  maximumFrequencyHertz: 8000,
  colorMap: "praat_grayscale",
};

export const useAnnotationEditorStore = create<AnnotationEditorState>((set, get) => ({
  activeSegment: null,
  segmentDurationSeconds: 1,
  viewportWidthPixels: 960,
  viewportStartSeconds: 0,
  viewportEndSeconds: 1,
  pixelsPerSecond: 960,
  cursorTimeSeconds: 0,
  selectionStartSeconds: null,
  selectionEndSeconds: null,
  selectedTier: null,
  selectedIntervalIndex: null,
  wordIntervals: [],
  phonemeIntervals: [],
  undoStack: [],
  redoStack: [],
  pendingDragSnapshot: null,
  didDragMutateBoundary: false,
  spectrogramParameters: { ...DEFAULT_SPECTROGRAM_PARAMETERS },
  isLoadingSegment: false,
  isSavingAnnotations: false,
  isRealigningSegment: false,
  hasUnsavedChanges: false,
  statusBannerMessage: null,
  errorMessage: null,

  loadSegmentForEditing: async (audioSegmentId: number) => {
    set({
      isLoadingSegment: true,
      errorMessage: null,
      statusBannerMessage: null,
    });
    try {
      const annotations = await fetchSegmentAnnotations(audioSegmentId);
      const durationSeconds = Math.max(0.05, annotations.segment.duration_seconds);
      const { wordIntervals, phonemeIntervals } = buildDraftsFromSegmentAnnotations(annotations);
      const widthPixels = get().viewportWidthPixels;
      set({
        activeSegment: annotations.segment,
        segmentDurationSeconds: durationSeconds,
        viewportStartSeconds: 0,
        viewportEndSeconds: durationSeconds,
        pixelsPerSecond: computePixelsPerSecond(widthPixels, 0, durationSeconds),
        cursorTimeSeconds: 0,
        selectionStartSeconds: null,
        selectionEndSeconds: null,
        selectedTier: null,
        selectedIntervalIndex: null,
        wordIntervals,
        phonemeIntervals,
        undoStack: [],
        redoStack: [],
        pendingDragSnapshot: null,
        didDragMutateBoundary: false,
        isLoadingSegment: false,
        hasUnsavedChanges: false,
      });
    } catch (error: unknown) {
      set({
        isLoadingSegment: false,
        errorMessage: extractErrorText(error),
      });
    }
  },

  resetEditorState: () => {
    set({
      activeSegment: null,
      wordIntervals: [],
      phonemeIntervals: [],
      undoStack: [],
      redoStack: [],
      pendingDragSnapshot: null,
      didDragMutateBoundary: false,
      selectionStartSeconds: null,
      selectionEndSeconds: null,
      selectedTier: null,
      selectedIntervalIndex: null,
      hasUnsavedChanges: false,
      statusBannerMessage: null,
      errorMessage: null,
    });
  },

  setViewportWidthPixels: (widthPixels: number) => {
    const safeWidth = Math.max(200, Math.round(widthPixels));
    const { viewportStartSeconds, viewportEndSeconds } = get();
    set({
      viewportWidthPixels: safeWidth,
      pixelsPerSecond: computePixelsPerSecond(
        safeWidth,
        viewportStartSeconds,
        viewportEndSeconds,
      ),
    });
  },

  zoomAroundTime: (zoomFactor: number, anchorTimeSeconds: number) => {
    const {
      segmentDurationSeconds,
      viewportStartSeconds,
      viewportEndSeconds,
      viewportWidthPixels,
    } = get();
    const currentSpan = viewportEndSeconds - viewportStartSeconds;
    const minWindow = Math.min(segmentDurationSeconds, MINIMUM_VISIBLE_WINDOW_SECONDS);
    const nextSpan = Math.max(
      minWindow,
      Math.min(segmentDurationSeconds, currentSpan / zoomFactor),
    );
    const clampedAnchor = Math.max(
      viewportStartSeconds,
      Math.min(viewportEndSeconds, anchorTimeSeconds),
    );
    const anchorRatio = currentSpan > 0 ? (clampedAnchor - viewportStartSeconds) / currentSpan : 0.5;
    let nextStart = clampedAnchor - anchorRatio * nextSpan;
    let nextEnd = nextStart + nextSpan;
    if (nextStart < 0) {
      nextStart = 0;
      nextEnd = nextSpan;
    }
    if (nextEnd > segmentDurationSeconds) {
      nextEnd = segmentDurationSeconds;
      nextStart = Math.max(0, segmentDurationSeconds - nextSpan);
    }
    set({
      viewportStartSeconds: nextStart,
      viewportEndSeconds: nextEnd,
      pixelsPerSecond: computePixelsPerSecond(viewportWidthPixels, nextStart, nextEnd),
    });
  },

  panBySeconds: (deltaSeconds: number) => {
    const {
      segmentDurationSeconds,
      viewportStartSeconds,
      viewportEndSeconds,
      viewportWidthPixels,
    } = get();
    const currentSpan = viewportEndSeconds - viewportStartSeconds;
    const maxStart = Math.max(0, segmentDurationSeconds - currentSpan);
    const nextStart = Math.max(0, Math.min(maxStart, viewportStartSeconds + deltaSeconds));
    const nextEnd = nextStart + currentSpan;
    set({
      viewportStartSeconds: nextStart,
      viewportEndSeconds: nextEnd,
      pixelsPerSecond: computePixelsPerSecond(viewportWidthPixels, nextStart, nextEnd),
    });
  },

  setViewportStartSeconds: (requestedStartSeconds: number) => {
    const { segmentDurationSeconds, viewportStartSeconds, viewportEndSeconds, viewportWidthPixels } =
      get();
    const currentSpan = viewportEndSeconds - viewportStartSeconds;
    const maxStart = Math.max(0, segmentDurationSeconds - currentSpan);
    const nextStart = Math.max(0, Math.min(maxStart, requestedStartSeconds));
    const nextEnd = nextStart + currentSpan;
    set({
      viewportStartSeconds: nextStart,
      viewportEndSeconds: nextEnd,
      pixelsPerSecond: computePixelsPerSecond(viewportWidthPixels, nextStart, nextEnd),
    });
  },

  resetViewportToFullSegment: () => {
    const { segmentDurationSeconds, viewportWidthPixels } = get();
    set({
      viewportStartSeconds: 0,
      viewportEndSeconds: segmentDurationSeconds,
      pixelsPerSecond: computePixelsPerSecond(viewportWidthPixels, 0, segmentDurationSeconds),
    });
  },

  setCursorTimeSeconds: (timeSeconds: number | null) => {
    set({ cursorTimeSeconds: timeSeconds });
  },

  setSelectionRange: (startSeconds: number | null, endSeconds: number | null) => {
    if (startSeconds === null || endSeconds === null) {
      set({ selectionStartSeconds: null, selectionEndSeconds: null });
      return;
    }
    const orderedStart = Math.min(startSeconds, endSeconds);
    const orderedEnd = Math.max(startSeconds, endSeconds);
    if (orderedEnd - orderedStart < 0.002) {
      set({
        selectionStartSeconds: null,
        selectionEndSeconds: null,
        cursorTimeSeconds: orderedStart,
      });
      return;
    }
    set({
      selectionStartSeconds: orderedStart,
      selectionEndSeconds: orderedEnd,
      cursorTimeSeconds: orderedStart,
    });
  },

  clearSelection: () => {
    set({ selectionStartSeconds: null, selectionEndSeconds: null });
  },

  selectInterval: (tier: AnnotationTierKind | null, intervalIndex: number | null) => {
    set({ selectedTier: tier, selectedIntervalIndex: intervalIndex });
  },

  beginBoundaryDrag: () => {
    const { wordIntervals, phonemeIntervals } = get();
    set({
      pendingDragSnapshot: {
        wordIntervals: cloneWordIntervals(wordIntervals),
        phonemeIntervals: clonePhonemeIntervals(phonemeIntervals),
      },
      didDragMutateBoundary: false,
    });
  },

  updateBoundaryDrag: (
    tier: AnnotationTierKind,
    boundaryIndex: number,
    candidateTimeSeconds: number,
  ) => {
    if (tier === "word") {
      const currentWords = get().wordIntervals;
      const leftInterval = currentWords[boundaryIndex];
      const rightInterval = currentWords[boundaryIndex + 1];
      if (leftInterval === undefined || rightInterval === undefined) {
        return;
      }
      const lowerBound = leftInterval.start_seconds + MINIMUM_INTERVAL_DURATION_SECONDS;
      const upperBound = rightInterval.end_seconds - MINIMUM_INTERVAL_DURATION_SECONDS;
      if (lowerBound > upperBound) {
        return;
      }
      const clampedBoundary = Math.max(lowerBound, Math.min(upperBound, candidateTimeSeconds));
      const updatedWords = currentWords.map((interval, index) => {
        if (index === boundaryIndex) {
          return { ...interval, end_seconds: clampedBoundary };
        }
        if (index === boundaryIndex + 1) {
          return { ...interval, start_seconds: clampedBoundary };
        }
        return interval;
      });
      set({
        wordIntervals: updatedWords,
        cursorTimeSeconds: clampedBoundary,
        didDragMutateBoundary: true,
        hasUnsavedChanges: true,
        statusBannerMessage: null,
      });
      return;
    }

    const currentPhonemes = get().phonemeIntervals;
    const leftInterval = currentPhonemes[boundaryIndex];
    const rightInterval = currentPhonemes[boundaryIndex + 1];
    if (leftInterval === undefined || rightInterval === undefined) {
      return;
    }
    const lowerBound = leftInterval.start_seconds + MINIMUM_INTERVAL_DURATION_SECONDS;
    const upperBound = rightInterval.end_seconds - MINIMUM_INTERVAL_DURATION_SECONDS;
    if (lowerBound > upperBound) {
      return;
    }
    const clampedBoundary = Math.max(lowerBound, Math.min(upperBound, candidateTimeSeconds));
    const updatedPhonemes = currentPhonemes.map((interval, index) => {
      if (index === boundaryIndex) {
        return {
          ...interval,
          end_seconds: clampedBoundary,
          phoneme_duration_seconds: clampedBoundary - interval.start_seconds,
        };
      }
      if (index === boundaryIndex + 1) {
        return {
          ...interval,
          start_seconds: clampedBoundary,
          phoneme_duration_seconds: interval.end_seconds - clampedBoundary,
        };
      }
      return interval;
    });
    set({
      phonemeIntervals: updatedPhonemes,
      cursorTimeSeconds: clampedBoundary,
      didDragMutateBoundary: true,
      hasUnsavedChanges: true,
      statusBannerMessage: null,
    });
  },

  finishBoundaryDrag: () => {
    const { pendingDragSnapshot, didDragMutateBoundary, undoStack } = get();
    if (pendingDragSnapshot !== null && didDragMutateBoundary) {
      const nextUndoStack = [...undoStack, pendingDragSnapshot].slice(-MAXIMUM_HISTORY_ENTRIES);
      set({
        undoStack: nextUndoStack,
        redoStack: [],
        pendingDragSnapshot: null,
        didDragMutateBoundary: false,
      });
      return;
    }
    set({
      pendingDragSnapshot: null,
      didDragMutateBoundary: false,
    });
  },

  updateIntervalLabel: (
    tier: AnnotationTierKind,
    intervalIndex: number,
    nextLabelText: string,
  ) => {
    const cleanedLabel = nextLabelText.trim() || "SP";
    const { wordIntervals, phonemeIntervals, undoStack } = get();

    if (tier === "word") {
      const targetInterval = wordIntervals[intervalIndex];
      if (targetInterval === undefined || targetInterval.word_text === cleanedLabel) {
        return;
      }
      const snapshot: AnnotationHistorySnapshot = {
        wordIntervals: cloneWordIntervals(wordIntervals),
        phonemeIntervals: clonePhonemeIntervals(phonemeIntervals),
      };
      const updatedWords = wordIntervals.map((interval, index) =>
        index === intervalIndex ? { ...interval, word_text: cleanedLabel } : interval,
      );
      set({
        wordIntervals: updatedWords,
        undoStack: [...undoStack, snapshot].slice(-MAXIMUM_HISTORY_ENTRIES),
        redoStack: [],
        hasUnsavedChanges: true,
        statusBannerMessage: null,
      });
      return;
    }

    const targetInterval = phonemeIntervals[intervalIndex];
    if (targetInterval === undefined || targetInterval.phoneme_label === cleanedLabel) {
      return;
    }
    const snapshot: AnnotationHistorySnapshot = {
      wordIntervals: cloneWordIntervals(wordIntervals),
      phonemeIntervals: clonePhonemeIntervals(phonemeIntervals),
    };
    const updatedPhonemes = phonemeIntervals.map((interval, index) =>
      index === intervalIndex ? { ...interval, phoneme_label: cleanedLabel } : interval,
    );
    set({
      phonemeIntervals: updatedPhonemes,
      undoStack: [...undoStack, snapshot].slice(-MAXIMUM_HISTORY_ENTRIES),
      redoStack: [],
      hasUnsavedChanges: true,
      statusBannerMessage: null,
    });
  },

  splitIntervalAtTime: (tier: AnnotationTierKind, splitTimeSeconds: number) => {
    const { wordIntervals, phonemeIntervals, undoStack } = get();
    const snapshot: AnnotationHistorySnapshot = {
      wordIntervals: cloneWordIntervals(wordIntervals),
      phonemeIntervals: clonePhonemeIntervals(phonemeIntervals),
    };

    if (tier === "word") {
      const targetIndex = wordIntervals.findIndex(
        (interval) =>
          splitTimeSeconds > interval.start_seconds + MINIMUM_INTERVAL_DURATION_SECONDS &&
          splitTimeSeconds < interval.end_seconds - MINIMUM_INTERVAL_DURATION_SECONDS,
      );
      if (targetIndex < 0) {
        set({
          errorMessage:
            "Move the cursor at least 5 ms inside an interval before splitting.",
        });
        return false;
      }
      const targetInterval = wordIntervals[targetIndex];
      if (targetInterval === undefined) {
        return false;
      }
      const leftHalf: WordAnnotationDraft = {
        ...targetInterval,
        end_seconds: splitTimeSeconds,
      };
      const rightHalf: WordAnnotationDraft = {
        clientId: generateDraftClientIdentifier("word"),
        word_text: "SP",
        start_seconds: splitTimeSeconds,
        end_seconds: targetInterval.end_seconds,
      };
      const updatedWords = [
        ...wordIntervals.slice(0, targetIndex),
        leftHalf,
        rightHalf,
        ...wordIntervals.slice(targetIndex + 1),
      ];
      set({
        wordIntervals: updatedWords,
        selectedTier: "word",
        selectedIntervalIndex: targetIndex + 1,
        undoStack: [...undoStack, snapshot].slice(-MAXIMUM_HISTORY_ENTRIES),
        redoStack: [],
        hasUnsavedChanges: true,
        errorMessage: null,
        statusBannerMessage: null,
      });
      return true;
    }

    const targetIndex = phonemeIntervals.findIndex(
      (interval) =>
        splitTimeSeconds > interval.start_seconds + MINIMUM_INTERVAL_DURATION_SECONDS &&
        splitTimeSeconds < interval.end_seconds - MINIMUM_INTERVAL_DURATION_SECONDS,
    );
    if (targetIndex < 0) {
      set({
        errorMessage:
          "Move the cursor at least 5 ms inside an interval before splitting.",
      });
      return false;
    }
    const targetInterval = phonemeIntervals[targetIndex];
    if (targetInterval === undefined) {
      return false;
    }
    const leftHalf: PhonemeAnnotationDraft = {
      ...targetInterval,
      end_seconds: splitTimeSeconds,
      phoneme_duration_seconds: splitTimeSeconds - targetInterval.start_seconds,
    };
    const rightHalf: PhonemeAnnotationDraft = {
      clientId: generateDraftClientIdentifier("phoneme"),
      phoneme_label: "SP",
      start_seconds: splitTimeSeconds,
      end_seconds: targetInterval.end_seconds,
      phoneme_duration_seconds: targetInterval.end_seconds - splitTimeSeconds,
    };
    const updatedPhonemes = [
      ...phonemeIntervals.slice(0, targetIndex),
      leftHalf,
      rightHalf,
      ...phonemeIntervals.slice(targetIndex + 1),
    ];
    set({
      phonemeIntervals: updatedPhonemes,
      selectedTier: "phoneme",
      selectedIntervalIndex: targetIndex + 1,
      undoStack: [...undoStack, snapshot].slice(-MAXIMUM_HISTORY_ENTRIES),
      redoStack: [],
      hasUnsavedChanges: true,
      errorMessage: null,
      statusBannerMessage: null,
    });
    return true;
  },

  mergeIntervalWithNeighbor: (
    tier: AnnotationTierKind,
    intervalIndex: number,
    direction: "left" | "right",
  ) => {
    const { wordIntervals, phonemeIntervals, undoStack } = get();
    const firstIndex = direction === "left" ? intervalIndex - 1 : intervalIndex;
    const secondIndex = firstIndex + 1;
    const snapshot: AnnotationHistorySnapshot = {
      wordIntervals: cloneWordIntervals(wordIntervals),
      phonemeIntervals: clonePhonemeIntervals(phonemeIntervals),
    };

    if (tier === "word") {
      if (firstIndex < 0 || secondIndex >= wordIntervals.length) {
        return false;
      }
      const leftInterval = wordIntervals[firstIndex];
      const rightInterval = wordIntervals[secondIndex];
      if (leftInterval === undefined || rightInterval === undefined) {
        return false;
      }
      const keptLabel =
        direction === "left" ? leftInterval.word_text : rightInterval.word_text;
      const mergedInterval: WordAnnotationDraft = {
        clientId: leftInterval.clientId,
        word_text: keptLabel,
        start_seconds: leftInterval.start_seconds,
        end_seconds: rightInterval.end_seconds,
      };
      const updatedWords = [
        ...wordIntervals.slice(0, firstIndex),
        mergedInterval,
        ...wordIntervals.slice(secondIndex + 1),
      ];
      set({
        wordIntervals: updatedWords,
        selectedTier: "word",
        selectedIntervalIndex: firstIndex,
        undoStack: [...undoStack, snapshot].slice(-MAXIMUM_HISTORY_ENTRIES),
        redoStack: [],
        hasUnsavedChanges: true,
        errorMessage: null,
        statusBannerMessage: null,
      });
      return true;
    }

    if (firstIndex < 0 || secondIndex >= phonemeIntervals.length) {
      return false;
    }
    const leftInterval = phonemeIntervals[firstIndex];
    const rightInterval = phonemeIntervals[secondIndex];
    if (leftInterval === undefined || rightInterval === undefined) {
      return false;
    }
    const keptLabel =
      direction === "left" ? leftInterval.phoneme_label : rightInterval.phoneme_label;
    const mergedInterval: PhonemeAnnotationDraft = {
      clientId: leftInterval.clientId,
      phoneme_label: keptLabel,
      start_seconds: leftInterval.start_seconds,
      end_seconds: rightInterval.end_seconds,
      phoneme_duration_seconds: rightInterval.end_seconds - leftInterval.start_seconds,
    };
    const updatedPhonemes = [
      ...phonemeIntervals.slice(0, firstIndex),
      mergedInterval,
      ...phonemeIntervals.slice(secondIndex + 1),
    ];
    set({
      phonemeIntervals: updatedPhonemes,
      selectedTier: "phoneme",
      selectedIntervalIndex: firstIndex,
      undoStack: [...undoStack, snapshot].slice(-MAXIMUM_HISTORY_ENTRIES),
      redoStack: [],
      hasUnsavedChanges: true,
      errorMessage: null,
      statusBannerMessage: null,
    });
    return true;
  },

  undo: () => {
    const { undoStack, redoStack, wordIntervals, phonemeIntervals } = get();
    if (undoStack.length === 0) {
      return;
    }
    const previousSnapshot = undoStack[undoStack.length - 1];
    if (previousSnapshot === undefined) {
      return;
    }
    const currentSnapshot: AnnotationHistorySnapshot = {
      wordIntervals: cloneWordIntervals(wordIntervals),
      phonemeIntervals: clonePhonemeIntervals(phonemeIntervals),
    };
    set({
      wordIntervals: cloneWordIntervals(previousSnapshot.wordIntervals),
      phonemeIntervals: clonePhonemeIntervals(previousSnapshot.phonemeIntervals),
      undoStack: undoStack.slice(0, -1),
      redoStack: [...redoStack, currentSnapshot].slice(-MAXIMUM_HISTORY_ENTRIES),
      hasUnsavedChanges: true,
      statusBannerMessage: null,
    });
  },

  redo: () => {
    const { undoStack, redoStack, wordIntervals, phonemeIntervals } = get();
    if (redoStack.length === 0) {
      return;
    }
    const nextSnapshot = redoStack[redoStack.length - 1];
    if (nextSnapshot === undefined) {
      return;
    }
    const currentSnapshot: AnnotationHistorySnapshot = {
      wordIntervals: cloneWordIntervals(wordIntervals),
      phonemeIntervals: clonePhonemeIntervals(phonemeIntervals),
    };
    set({
      wordIntervals: cloneWordIntervals(nextSnapshot.wordIntervals),
      phonemeIntervals: clonePhonemeIntervals(nextSnapshot.phonemeIntervals),
      undoStack: [...undoStack, currentSnapshot].slice(-MAXIMUM_HISTORY_ENTRIES),
      redoStack: redoStack.slice(0, -1),
      hasUnsavedChanges: true,
      statusBannerMessage: null,
    });
  },

  updateSpectrogramParameters: (partialParameters: Partial<SpectrogramRenderParameters>) => {
    set((previousState) => ({
      spectrogramParameters: {
        ...previousState.spectrogramParameters,
        ...partialParameters,
      },
    }));
  },

  saveCurrentAnnotations: async (targetStatus?: AlignmentStatus) => {
    const { activeSegment, wordIntervals, phonemeIntervals } = get();
    if (activeSegment === null) {
      return null;
    }
    set({
      isSavingAnnotations: true,
      errorMessage: null,
      statusBannerMessage: null,
    });
    try {
      const savedAnnotations = await saveSegmentAnnotations(activeSegment.id, {
        word_annotations: wordIntervals.map((interval) => ({
          word_text: interval.word_text,
          start_seconds: interval.start_seconds,
          end_seconds: interval.end_seconds,
        })),
        phoneme_annotations: phonemeIntervals.map((interval) => ({
          phoneme_label: interval.phoneme_label,
          start_seconds: interval.start_seconds,
          end_seconds: interval.end_seconds,
        })),
        alignment_status: targetStatus,
      });
      const rebuiltDrafts = buildDraftsFromSegmentAnnotations(savedAnnotations);
      set({
        activeSegment: savedAnnotations.segment,
        wordIntervals: rebuiltDrafts.wordIntervals,
        phonemeIntervals: rebuiltDrafts.phonemeIntervals,
        isSavingAnnotations: false,
        hasUnsavedChanges: false,
        statusBannerMessage:
          targetStatus === "approved"
            ? "Annotations saved and segment approved."
            : "Annotations saved to database.",
      });
      return savedAnnotations;
    } catch (error: unknown) {
      set({
        isSavingAnnotations: false,
        errorMessage: extractErrorText(error),
      });
      return null;
    }
  },

  realignActiveSegment: async (recomputeG2P: boolean = false) => {
    const { activeSegment, wordIntervals, phonemeIntervals, undoStack } = get();
    if (activeSegment === null) {
      return null;
    }
    const previousSnapshot: AnnotationHistorySnapshot = {
      wordIntervals: cloneWordIntervals(wordIntervals),
      phonemeIntervals: clonePhonemeIntervals(phonemeIntervals),
    };
    set({
      isRealigningSegment: true,
      errorMessage: null,
      statusBannerMessage: null,
    });
    try {
      const alignmentResult = await alignSingleSegment(activeSegment.id, {
        recompute_g2p: recomputeG2P,
      });
      const rebuiltDrafts = buildDraftsFromSegmentAnnotations(alignmentResult);
      set({
        activeSegment: alignmentResult.segment,
        wordIntervals: rebuiltDrafts.wordIntervals,
        phonemeIntervals: rebuiltDrafts.phonemeIntervals,
        undoStack: [...undoStack, previousSnapshot].slice(-MAXIMUM_HISTORY_ENTRIES),
        redoStack: [],
        isRealigningSegment: false,
        hasUnsavedChanges: false,
        statusBannerMessage: `Aligned with ${alignmentResult.checkpoint_name} (${alignmentResult.device_used}).`,
      });
      return alignmentResult;
    } catch (error: unknown) {
      set({
        isRealigningSegment: false,
        errorMessage: extractErrorText(error),
      });
      return null;
    }
  },

  clearFeedbackMessages: () => {
    set({ errorMessage: null, statusBannerMessage: null });
  },
}));
