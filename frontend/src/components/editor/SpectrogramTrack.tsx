import { useEffect, useRef, useState, type PointerEvent } from "react";

import { buildSegmentSpectrogramUrl } from "../../api/client";
import {
  pixelXToTimeSeconds,
  timeSecondsToPixelX,
} from "../../stores/annotationEditorStore";
import type { SpectrogramRenderParameters } from "../../types/domain";

interface SpectrogramTrackProps {
  audioSegmentId: number;
  segmentDurationSeconds: number;
  spectrogramParameters: SpectrogramRenderParameters;
  viewportWidthPixels: number;
  viewportStartSeconds: number;
  viewportEndSeconds: number;
  pixelsPerSecond: number;
  playheadSeconds: number;
  isPlaying: boolean;
  cursorTimeSeconds: number | null;
  selectionStartSeconds: number | null;
  selectionEndSeconds: number | null;
  onSelectRange: (startSeconds: number | null, endSeconds: number | null) => void;
  onCursorClick: (timeSeconds: number) => void;
}

const SPECTROGRAM_TRACK_HEIGHT_PIXELS = 176;

export function SpectrogramTrack({
  audioSegmentId,
  segmentDurationSeconds,
  spectrogramParameters,
  viewportWidthPixels,
  viewportStartSeconds,
  viewportEndSeconds,
  pixelsPerSecond,
  playheadSeconds,
  isPlaying,
  cursorTimeSeconds,
  selectionStartSeconds,
  selectionEndSeconds,
  onSelectRange,
  onCursorClick,
}: SpectrogramTrackProps) {
  const canvasReference = useRef<HTMLCanvasElement | null>(null);
  const dragAnchorTimeReference = useRef<number | null>(null);
  const [loadedImage, setLoadedImage] = useState<HTMLImageElement | null>(null);
  const [isLoadingImage, setIsLoadingImage] = useState(false);

  const spectrogramImageUrl = buildSegmentSpectrogramUrl(
    audioSegmentId,
    spectrogramParameters,
  );

  useEffect(() => {
    let isCancelled = false;
    setIsLoadingImage(true);
    const imageElement = new Image();
    imageElement.onload = () => {
      if (!isCancelled) {
        setLoadedImage(imageElement);
        setIsLoadingImage(false);
      }
    };
    imageElement.onerror = () => {
      if (!isCancelled) {
        setLoadedImage(null);
        setIsLoadingImage(false);
      }
    };
    imageElement.src = spectrogramImageUrl;

    return () => {
      isCancelled = true;
    };
  }, [spectrogramImageUrl]);

  useEffect(() => {
    const canvasElement = canvasReference.current;
    if (canvasElement === null) {
      return;
    }
    const devicePixelRatio = window.devicePixelRatio || 1;
    const targetWidth = Math.max(1, viewportWidthPixels);
    const targetHeight = SPECTROGRAM_TRACK_HEIGHT_PIXELS;

    canvasElement.width = Math.round(targetWidth * devicePixelRatio);
    canvasElement.height = Math.round(targetHeight * devicePixelRatio);

    const renderingContext = canvasElement.getContext("2d");
    if (renderingContext === null) {
      return;
    }
    renderingContext.setTransform(devicePixelRatio, 0, 0, devicePixelRatio, 0, 0);

    renderingContext.fillStyle = "#090f1d";
    renderingContext.fillRect(0, 0, targetWidth, targetHeight);

    if (loadedImage !== null && segmentDurationSeconds > 0) {
      const startRatio = Math.max(0, Math.min(1, viewportStartSeconds / segmentDurationSeconds));
      const endRatio = Math.max(startRatio, Math.min(1, viewportEndSeconds / segmentDurationSeconds));
      const sourceX = startRatio * loadedImage.naturalWidth;
      const sourceWidth = Math.max(1, (endRatio - startRatio) * loadedImage.naturalWidth);
      renderingContext.imageSmoothingEnabled = true;
      renderingContext.drawImage(
        loadedImage,
        sourceX,
        0,
        sourceWidth,
        loadedImage.naturalHeight,
        0,
        0,
        targetWidth,
        targetHeight,
      );
    }

    if (
      selectionStartSeconds !== null &&
      selectionEndSeconds !== null &&
      selectionEndSeconds > selectionStartSeconds
    ) {
      const selectionLeftX = Math.max(
        0,
        timeSecondsToPixelX(selectionStartSeconds, viewportStartSeconds, pixelsPerSecond),
      );
      const selectionRightX = Math.min(
        targetWidth,
        timeSecondsToPixelX(selectionEndSeconds, viewportStartSeconds, pixelsPerSecond),
      );
      if (selectionRightX > selectionLeftX) {
        renderingContext.fillStyle = "rgba(34, 211, 238, 0.22)";
        renderingContext.fillRect(
          selectionLeftX,
          0,
          selectionRightX - selectionLeftX,
          targetHeight,
        );
      }
    }

    if (cursorTimeSeconds !== null) {
      const cursorX = timeSecondsToPixelX(
        cursorTimeSeconds,
        viewportStartSeconds,
        pixelsPerSecond,
      );
      if (cursorX >= 0 && cursorX <= targetWidth) {
        renderingContext.strokeStyle = "rgba(251, 191, 36, 0.9)";
        renderingContext.lineWidth = 1;
        renderingContext.setLineDash([3, 3]);
        renderingContext.beginPath();
        renderingContext.moveTo(cursorX + 0.5, 0);
        renderingContext.lineTo(cursorX + 0.5, targetHeight);
        renderingContext.stroke();
        renderingContext.setLineDash([]);
      }
    }

    if (isPlaying || playheadSeconds > 0) {
      const playheadX = timeSecondsToPixelX(
        playheadSeconds,
        viewportStartSeconds,
        pixelsPerSecond,
      );
      if (playheadX >= 0 && playheadX <= targetWidth) {
        renderingContext.strokeStyle = "#f43f5e";
        renderingContext.lineWidth = 1.5;
        renderingContext.beginPath();
        renderingContext.moveTo(playheadX, 0);
        renderingContext.lineTo(playheadX, targetHeight);
        renderingContext.stroke();
      }
    }
  }, [
    loadedImage,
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
  ]);

  function resolvePointerTime(event: PointerEvent<HTMLCanvasElement>): number {
    const boundingRect = event.currentTarget.getBoundingClientRect();
    const localPixelX = event.clientX - boundingRect.left;
    return pixelXToTimeSeconds(
      localPixelX,
      viewportStartSeconds,
      pixelsPerSecond,
      segmentDurationSeconds,
    );
  }

  function handlePointerDown(event: PointerEvent<HTMLCanvasElement>): void {
    if (event.button !== 0) {
      return;
    }
    const clickedTime = resolvePointerTime(event);
    dragAnchorTimeReference.current = clickedTime;
    onCursorClick(clickedTime);
    onSelectRange(null, null);
    event.currentTarget.setPointerCapture(event.pointerId);
  }

  function handlePointerMove(event: PointerEvent<HTMLCanvasElement>): void {
    if (dragAnchorTimeReference.current === null) {
      return;
    }
    const currentTime = resolvePointerTime(event);
    onSelectRange(dragAnchorTimeReference.current, currentTime);
  }

  function handlePointerUp(event: PointerEvent<HTMLCanvasElement>): void {
    if (dragAnchorTimeReference.current === null) {
      return;
    }
    const endTime = resolvePointerTime(event);
    const startTime = dragAnchorTimeReference.current;
    dragAnchorTimeReference.current = null;
    if (Math.abs(endTime - startTime) >= 0.005) {
      onSelectRange(startTime, endTime);
    } else {
      onCursorClick(endTime);
      onSelectRange(null, null);
    }
    if (event.currentTarget.hasPointerCapture(event.pointerId)) {
      event.currentTarget.releasePointerCapture(event.pointerId);
    }
  }

  const midpointFrequencyKilohertz = (
    spectrogramParameters.maximumFrequencyHertz / 2000
  ).toFixed(1);
  const maximumFrequencyKilohertz = (
    spectrogramParameters.maximumFrequencyHertz / 1000
  ).toFixed(1);

  return (
    <div className="flex border-b border-slate-800">
      <div className="flex w-24 shrink-0 flex-col justify-between border-r border-slate-800 bg-slate-900/80 px-2 py-2 text-right font-mono text-[10px] text-slate-400">
        <span className="font-sans text-[11px] font-semibold text-slate-300">Spectrogram</span>
        <span>{maximumFrequencyKilohertz} kHz</span>
        <span>{midpointFrequencyKilohertz} kHz</span>
        <span>0.0 kHz</span>
      </div>
      <div className="relative min-w-0 flex-1 select-none">
        <canvas
          ref={canvasReference}
          onPointerDown={handlePointerDown}
          onPointerMove={handlePointerMove}
          onPointerUp={handlePointerUp}
          style={{
            width: `${viewportWidthPixels}px`,
            height: `${SPECTROGRAM_TRACK_HEIGHT_PIXELS}px`,
          }}
          className="block cursor-crosshair"
        />
        {isLoadingImage && (
          <div className="pointer-events-none absolute top-2 right-2 rounded bg-slate-950/80 px-2 py-0.5 font-mono text-[10px] text-slate-300">
            Rendering STFT...
          </div>
        )}
      </div>
    </div>
  );
}
