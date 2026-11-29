import { useEffect, useRef, type PointerEvent } from "react";

import {
  pixelXToTimeSeconds,
  timeSecondsToPixelX,
} from "../../stores/annotationEditorStore";

interface WaveformTrackProps {
  audioBuffer: AudioBuffer | null;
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
  onSelectRange: (startSeconds: number | null, endSeconds: number | null) => void;
  onCursorClick: (timeSeconds: number) => void;
}

const WAVEFORM_TRACK_HEIGHT_PIXELS = 132;
const TIME_RULER_HEIGHT_PIXELS = 22;

function computeRulerTickStepSeconds(visibleDurationSeconds: number): number {
  const candidateSteps = [0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1.0, 2.0, 5.0];
  for (const stepSeconds of candidateSteps) {
    if (visibleDurationSeconds / stepSeconds <= 14) {
      return stepSeconds;
    }
  }
  return 5.0;
}

export function WaveformTrack({
  audioBuffer,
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
  onSelectRange,
  onCursorClick,
}: WaveformTrackProps) {
  const canvasReference = useRef<HTMLCanvasElement | null>(null);
  const dragAnchorTimeReference = useRef<number | null>(null);

  useEffect(() => {
    const canvasElement = canvasReference.current;
    if (canvasElement === null) {
      return;
    }
    const devicePixelRatio = window.devicePixelRatio || 1;
    const targetWidth = Math.max(1, viewportWidthPixels);
    const targetHeight = WAVEFORM_TRACK_HEIGHT_PIXELS;

    canvasElement.width = Math.round(targetWidth * devicePixelRatio);
    canvasElement.height = Math.round(targetHeight * devicePixelRatio);

    const renderingContext = canvasElement.getContext("2d");
    if (renderingContext === null) {
      return;
    }
    renderingContext.setTransform(devicePixelRatio, 0, 0, devicePixelRatio, 0, 0);

    renderingContext.fillStyle = "#090f1d";
    renderingContext.fillRect(0, 0, targetWidth, targetHeight);

    renderingContext.fillStyle = "#0f172a";
    renderingContext.fillRect(0, 0, targetWidth, TIME_RULER_HEIGHT_PIXELS);
    renderingContext.strokeStyle = "#1e293b";
    renderingContext.lineWidth = 1;
    renderingContext.beginPath();
    renderingContext.moveTo(0, TIME_RULER_HEIGHT_PIXELS + 0.5);
    renderingContext.lineTo(targetWidth, TIME_RULER_HEIGHT_PIXELS + 0.5);
    renderingContext.stroke();

    const visibleSpan = Math.max(0.001, viewportEndSeconds - viewportStartSeconds);
    const tickStepSeconds = computeRulerTickStepSeconds(visibleSpan);
    const firstTickSeconds = Math.ceil(viewportStartSeconds / tickStepSeconds) * tickStepSeconds;

    renderingContext.font = "10px ui-monospace, SFMono-Regular, Menlo, monospace";
    renderingContext.fillStyle = "#94a3b8";
    renderingContext.strokeStyle = "#1e293b";

    for (
      let tickTime = firstTickSeconds;
      tickTime <= viewportEndSeconds + 1e-6;
      tickTime += tickStepSeconds
    ) {
      const pixelX = timeSecondsToPixelX(tickTime, viewportStartSeconds, pixelsPerSecond);
      if (pixelX < -2 || pixelX > targetWidth + 2) {
        continue;
      }
      renderingContext.beginPath();
      renderingContext.moveTo(pixelX + 0.5, TIME_RULER_HEIGHT_PIXELS - 5);
      renderingContext.lineTo(pixelX + 0.5, targetHeight);
      renderingContext.stroke();
      const precision = tickStepSeconds < 0.1 ? 2 : 1;
      renderingContext.fillText(`${tickTime.toFixed(precision)}s`, pixelX + 3, 14);
    }

    const waveTopY = TIME_RULER_HEIGHT_PIXELS + 4;
    const waveHeight = targetHeight - waveTopY - 4;
    const waveCenterY = waveTopY + waveHeight * 0.5;

    renderingContext.strokeStyle = "#1e293b";
    renderingContext.beginPath();
    renderingContext.moveTo(0, waveCenterY + 0.5);
    renderingContext.lineTo(targetWidth, waveCenterY + 0.5);
    renderingContext.stroke();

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
        renderingContext.fillStyle = "rgba(34, 211, 238, 0.16)";
        renderingContext.fillRect(
          selectionLeftX,
          TIME_RULER_HEIGHT_PIXELS,
          selectionRightX - selectionLeftX,
          targetHeight - TIME_RULER_HEIGHT_PIXELS,
        );
      }
    }

    if (audioBuffer !== null) {
      const channelSamples = audioBuffer.getChannelData(0);
      const sampleRateHertz = audioBuffer.sampleRate;
      const totalSamples = channelSamples.length;
      const halfAmplitudePixels = waveHeight * 0.46;

      renderingContext.strokeStyle = "#38bdf8";
      renderingContext.lineWidth = 1;
      renderingContext.beginPath();

      for (let pixelColumn = 0; pixelColumn < targetWidth; pixelColumn += 1) {
        const columnStartTime = viewportStartSeconds + pixelColumn / pixelsPerSecond;
        const columnEndTime = viewportStartSeconds + (pixelColumn + 1) / pixelsPerSecond;
        const startSampleIndex = Math.max(
          0,
          Math.min(totalSamples - 1, Math.floor(columnStartTime * sampleRateHertz)),
        );
        const endSampleIndex = Math.max(
          startSampleIndex + 1,
          Math.min(totalSamples, Math.ceil(columnEndTime * sampleRateHertz)),
        );

        let minimumSample = 1.0;
        let maximumSample = -1.0;
        const sampleStride = Math.max(1, Math.floor((endSampleIndex - startSampleIndex) / 64));
        for (
          let sampleIndex = startSampleIndex;
          sampleIndex < endSampleIndex;
          sampleIndex += sampleStride
        ) {
          const sampleValue = channelSamples[sampleIndex] ?? 0;
          if (sampleValue < minimumSample) {
            minimumSample = sampleValue;
          }
          if (sampleValue > maximumSample) {
            maximumSample = sampleValue;
          }
        }
        const highY = waveCenterY - maximumSample * halfAmplitudePixels;
        const lowY = waveCenterY - minimumSample * halfAmplitudePixels;
        renderingContext.moveTo(pixelColumn + 0.5, highY);
        renderingContext.lineTo(pixelColumn + 0.5, Math.max(highY + 1, lowY));
      }
      renderingContext.stroke();
    }

    if (cursorTimeSeconds !== null) {
      const cursorX = timeSecondsToPixelX(
        cursorTimeSeconds,
        viewportStartSeconds,
        pixelsPerSecond,
      );
      if (cursorX >= 0 && cursorX <= targetWidth) {
        renderingContext.strokeStyle = "rgba(251, 191, 36, 0.85)";
        renderingContext.lineWidth = 1;
        renderingContext.setLineDash([3, 3]);
        renderingContext.beginPath();
        renderingContext.moveTo(cursorX + 0.5, TIME_RULER_HEIGHT_PIXELS);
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
    audioBuffer,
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

  return (
    <div className="flex border-b border-slate-800">
      <div className="flex w-24 shrink-0 flex-col justify-between border-r border-slate-800 bg-slate-900/80 px-2 py-2 text-right font-mono text-[10px] text-slate-400">
        <span className="font-sans text-[11px] font-semibold text-slate-300">Waveform</span>
        <span>+1.0</span>
        <span>0.0</span>
        <span>-1.0</span>
      </div>
      <div className="relative min-w-0 flex-1 select-none">
        <canvas
          ref={canvasReference}
          onPointerDown={handlePointerDown}
          onPointerMove={handlePointerMove}
          onPointerUp={handlePointerUp}
          style={{ width: `${viewportWidthPixels}px`, height: `${WAVEFORM_TRACK_HEIGHT_PIXELS}px` }}
          className="block cursor-crosshair"
        />
      </div>
    </div>
  );
}
