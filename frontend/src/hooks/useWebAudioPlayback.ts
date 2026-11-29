import { useCallback, useEffect, useRef, useState } from "react";

import { buildAudioSegmentStreamUrl } from "../api/client";

interface WebAudioPlaybackState {
  audioBuffer: AudioBuffer | null;
  isDecodingAudio: boolean;
  audioDecodeError: string | null;
  isPlaying: boolean;
  playheadSeconds: number;
  playRegion: (startSeconds: number, endSeconds: number) => Promise<void>;
  stopPlayback: () => void;
}

export function useWebAudioPlayback(audioSegmentId: number | null): WebAudioPlaybackState {
  const audioContextReference = useRef<AudioContext | null>(null);
  const activeSourceNodeReference = useRef<AudioBufferSourceNode | null>(null);
  const animationFrameReference = useRef<number | null>(null);
  const playbackAnchorContextTimeReference = useRef<number>(0);
  const playbackRegionStartReference = useRef<number>(0);
  const playbackRegionEndReference = useRef<number>(0);

  const [audioBuffer, setAudioBuffer] = useState<AudioBuffer | null>(null);
  const [isDecodingAudio, setIsDecodingAudio] = useState(false);
  const [audioDecodeError, setAudioDecodeError] = useState<string | null>(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [playheadSeconds, setPlayheadSeconds] = useState(0);

  const stopPlayback = useCallback(() => {
    if (animationFrameReference.current !== null) {
      cancelAnimationFrame(animationFrameReference.current);
      animationFrameReference.current = null;
    }
    const existingSourceNode = activeSourceNodeReference.current;
    if (existingSourceNode !== null) {
      activeSourceNodeReference.current = null;
      existingSourceNode.onended = null;
      try {
        existingSourceNode.stop();
      } catch {
        existingSourceNode.disconnect();
      }
      existingSourceNode.disconnect();
    }
    setIsPlaying(false);
  }, []);

  useEffect(() => {
    stopPlayback();
    setAudioBuffer(null);
    setAudioDecodeError(null);
    setPlayheadSeconds(0);

    if (audioSegmentId === null) {
      return;
    }

    const abortController = new AbortController();
    let isCancelled = false;

    async function loadAndDecodeAudio(): Promise<void> {
      setIsDecodingAudio(true);
      try {
        const audioUrl = buildAudioSegmentStreamUrl(audioSegmentId as number);
        const response = await fetch(audioUrl, { signal: abortController.signal });
        if (!response.ok) {
          throw new Error(`Failed to fetch segment WAV (HTTP ${response.status}).`);
        }
        const rawArrayBuffer = await response.arrayBuffer();
        if (isCancelled) {
          return;
        }
        if (audioContextReference.current === null) {
          audioContextReference.current = new AudioContext();
        }
        const decodedBuffer = await audioContextReference.current.decodeAudioData(
          rawArrayBuffer.slice(0),
        );
        if (isCancelled) {
          return;
        }
        setAudioBuffer(decodedBuffer);
        setIsDecodingAudio(false);
      } catch (error: unknown) {
        if (isCancelled) {
          return;
        }
        setIsDecodingAudio(false);
        setAudioDecodeError(
          error instanceof Error ? error.message : "Unable to decode segment WAV audio.",
        );
      }
    }

    void loadAndDecodeAudio();

    return () => {
      isCancelled = true;
      abortController.abort();
      stopPlayback();
    };
  }, [audioSegmentId, stopPlayback]);

  useEffect(() => {
    return () => {
      stopPlayback();
      const context = audioContextReference.current;
      audioContextReference.current = null;
      if (context !== null) {
        void context.close();
      }
    };
  }, [stopPlayback]);

  const playRegion = useCallback(
    async (startSeconds: number, endSeconds: number) => {
      if (audioBuffer === null) {
        return;
      }
      stopPlayback();

      if (audioContextReference.current === null) {
        audioContextReference.current = new AudioContext();
      }
      const audioContext = audioContextReference.current;
      if (audioContext.state === "suspended") {
        await audioContext.resume();
      }

      const clampedStart = Math.max(0, Math.min(audioBuffer.duration, startSeconds));
      const clampedEnd = Math.max(clampedStart, Math.min(audioBuffer.duration, endSeconds));
      const playbackDuration = clampedEnd - clampedStart;
      if (playbackDuration <= 0.002) {
        return;
      }

      const sourceNode = audioContext.createBufferSource();
      sourceNode.buffer = audioBuffer;
      sourceNode.connect(audioContext.destination);

      playbackAnchorContextTimeReference.current = audioContext.currentTime;
      playbackRegionStartReference.current = clampedStart;
      playbackRegionEndReference.current = clampedEnd;
      activeSourceNodeReference.current = sourceNode;
      setPlayheadSeconds(clampedStart);
      setIsPlaying(true);

      sourceNode.onended = () => {
        if (activeSourceNodeReference.current === sourceNode) {
          activeSourceNodeReference.current = null;
          if (animationFrameReference.current !== null) {
            cancelAnimationFrame(animationFrameReference.current);
            animationFrameReference.current = null;
          }
          setPlayheadSeconds(playbackRegionEndReference.current);
          setIsPlaying(false);
        }
      };

      sourceNode.start(0, clampedStart, playbackDuration);

      const updatePlayheadFrame = (): void => {
        if (activeSourceNodeReference.current !== sourceNode) {
          return;
        }
        const elapsedSeconds =
          audioContext.currentTime - playbackAnchorContextTimeReference.current;
        const currentSeconds = Math.min(
          playbackRegionEndReference.current,
          playbackRegionStartReference.current + elapsedSeconds,
        );
        setPlayheadSeconds(currentSeconds);
        if (currentSeconds < playbackRegionEndReference.current) {
          animationFrameReference.current = requestAnimationFrame(updatePlayheadFrame);
        }
      };
      animationFrameReference.current = requestAnimationFrame(updatePlayheadFrame);
    },
    [audioBuffer, stopPlayback],
  );

  return {
    audioBuffer,
    isDecodingAudio,
    audioDecodeError,
    isPlaying,
    playheadSeconds,
    playRegion,
    stopPlayback,
  };
}
