import { useRef, useState, type ChangeEvent, type DragEvent, type FormEvent } from "react";
import { FileAudio, FileText, Upload } from "lucide-react";

import type { UploadVocalRecordingPayload } from "../../types/domain";
import { formatFileSizeBytes } from "./formatters";

interface RecordingUploadFormProps {
  targetSampleRateHertz: number;
  isUploading: boolean;
  onUploadRecording: (payload: UploadVocalRecordingPayload) => Promise<boolean>;
}

type LyricsInputMode = "paste" | "file";

export function RecordingUploadForm({
  targetSampleRateHertz,
  isUploading,
  onUploadRecording,
}: RecordingUploadFormProps) {
  const audioInputReference = useRef<HTMLInputElement | null>(null);
  const lyricsFileInputReference = useRef<HTMLInputElement | null>(null);

  const [selectedAudioFile, setSelectedAudioFile] = useState<File | null>(null);
  const [recordingTitle, setRecordingTitle] = useState("");
  const [lyricsInputMode, setLyricsInputMode] = useState<LyricsInputMode>("paste");
  const [pastedLyricsText, setPastedLyricsText] = useState("");
  const [selectedLyricsFile, setSelectedLyricsFile] = useState<File | null>(null);
  const [isDraggingAudio, setIsDraggingAudio] = useState(false);
  const [validationError, setValidationError] = useState<string | null>(null);

  function applySelectedAudioFile(candidateFile: File | null): void {
    if (candidateFile === null) {
      return;
    }
    if (!candidateFile.name.toLowerCase().endsWith(".wav")) {
      setValidationError("Please select a valid .wav audio file.");
      return;
    }
    setValidationError(null);
    setSelectedAudioFile(candidateFile);
    if (recordingTitle.trim().length === 0) {
      const derivedStem = candidateFile.name.replace(/\.wav$/i, "");
      setRecordingTitle(derivedStem);
    }
  }

  function handleAudioInputChange(event: ChangeEvent<HTMLInputElement>): void {
    const firstFile = event.target.files?.[0] ?? null;
    applySelectedAudioFile(firstFile);
  }

  function handleAudioDrop(event: DragEvent<HTMLDivElement>): void {
    event.preventDefault();
    setIsDraggingAudio(false);
    const droppedFile = event.dataTransfer.files?.[0] ?? null;
    applySelectedAudioFile(droppedFile);
  }

  function handleLyricsFileChange(event: ChangeEvent<HTMLInputElement>): void {
    const firstFile = event.target.files?.[0] ?? null;
    if (firstFile === null) {
      setSelectedLyricsFile(null);
      return;
    }
    if (!firstFile.name.toLowerCase().endsWith(".txt")) {
      setValidationError("Lyrics upload must be a UTF-8 .txt file.");
      return;
    }
    setValidationError(null);
    setSelectedLyricsFile(firstFile);
  }

  async function handleFormSubmit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    if (selectedAudioFile === null) {
      setValidationError("Select a vocal .wav recording before uploading.");
      return;
    }
    if (lyricsInputMode === "file" && selectedLyricsFile === null) {
      setValidationError("Select a .txt lyrics file or switch to Paste Lyrics.");
      return;
    }
    if (lyricsInputMode === "paste" && pastedLyricsText.trim().length === 0) {
      setValidationError("Enter the song lyrics before uploading.");
      return;
    }

    setValidationError(null);
    const uploadedSuccessfully = await onUploadRecording({
      audioFile: selectedAudioFile,
      title: recordingTitle.trim(),
      lyricsText: lyricsInputMode === "paste" ? pastedLyricsText : null,
      lyricsFile: lyricsInputMode === "file" ? selectedLyricsFile : null,
    });

    if (uploadedSuccessfully) {
      setSelectedAudioFile(null);
      setRecordingTitle("");
      setPastedLyricsText("");
      setSelectedLyricsFile(null);
      if (audioInputReference.current !== null) {
        audioInputReference.current.value = "";
      }
      if (lyricsFileInputReference.current !== null) {
        lyricsFileInputReference.current.value = "";
      }
    }
  }

  return (
    <section className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-4">
        <div>
          <h3 className="text-sm font-semibold text-slate-100">
            Ingest Vocal Recording &amp; Lyrics
          </h3>
          <p className="mt-0.5 text-xs text-slate-400">
            Original WAV is preserved unmodified alongside a standardized working copy (PCM 16-bit,
            mono, {targetSampleRateHertz} Hz).
          </p>
        </div>
        <span className="rounded-full border border-cyan-500/30 bg-cyan-500/10 px-2.5 py-0.5 font-mono text-[11px] text-cyan-300">
          Target: {targetSampleRateHertz} Hz · Mono · PCM_16
        </span>
      </div>

      <form onSubmit={handleFormSubmit} className="mt-4 space-y-4">
        {validationError !== null && (
          <div className="rounded-lg border border-rose-500/40 bg-rose-950/50 px-3.5 py-2.5 text-sm text-rose-200">
            {validationError}
          </div>
        )}

        <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
          <div className="space-y-3">
            <div>
              <span className="mb-1.5 block text-xs font-medium tracking-wide text-slate-300 uppercase">
                Vocal Audio (.wav)
              </span>
              <div
                onDragOver={(event) => {
                  event.preventDefault();
                  setIsDraggingAudio(true);
                }}
                onDragLeave={() => setIsDraggingAudio(false)}
                onDrop={handleAudioDrop}
                onClick={() => audioInputReference.current?.click()}
                role="button"
                tabIndex={0}
                onKeyDown={(event) => {
                  if (event.key === "Enter" || event.key === " ") {
                    event.preventDefault();
                    audioInputReference.current?.click();
                  }
                }}
                className={`flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-4 py-6 text-center transition ${
                  isDraggingAudio
                    ? "border-cyan-400 bg-cyan-500/10"
                    : selectedAudioFile !== null
                      ? "border-emerald-500/50 bg-emerald-950/20"
                      : "border-slate-700 bg-slate-950/60 hover:border-slate-600"
                }`}
              >
                <input
                  ref={audioInputReference}
                  type="file"
                  accept=".wav,audio/wav"
                  onChange={handleAudioInputChange}
                  className="hidden"
                />
                <FileAudio
                  className={`h-7 w-7 ${
                    selectedAudioFile !== null ? "text-emerald-400" : "text-slate-400"
                  }`}
                />
                {selectedAudioFile !== null ? (
                  <div className="mt-2">
                    <p className="text-sm font-medium text-emerald-200">{selectedAudioFile.name}</p>
                    <p className="mt-0.5 font-mono text-xs text-slate-400">
                      {formatFileSizeBytes(selectedAudioFile.size)} · Click to replace
                    </p>
                  </div>
                ) : (
                  <div className="mt-2">
                    <p className="text-sm font-medium text-slate-200">
                      Drop a WAV file here or browse
                    </p>
                    <p className="mt-0.5 text-xs text-slate-500">
                      Supports any sample rate or channel count; auto-normalized on ingest
                    </p>
                  </div>
                )}
              </div>
            </div>

            <div>
              <label
                htmlFor="recording-title-input"
                className="mb-1.5 block text-xs font-medium tracking-wide text-slate-300 uppercase"
              >
                Recording Title
              </label>
              <input
                id="recording-title-input"
                type="text"
                value={recordingTitle}
                onChange={(event) => setRecordingTitle(event.target.value)}
                placeholder="Defaults to WAV filename stem"
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2 text-sm text-slate-100 placeholder-slate-500 focus:border-cyan-500 focus:outline-none"
              />
            </div>
          </div>

          <div className="flex flex-col">
            <div className="mb-1.5 flex items-center justify-between">
              <span className="text-xs font-medium tracking-wide text-slate-300 uppercase">
                Song Lyrics (UTF-8)
              </span>
              <div className="inline-flex rounded-lg border border-slate-700 bg-slate-950 p-0.5 text-xs">
                <button
                  type="button"
                  onClick={() => setLyricsInputMode("paste")}
                  className={`rounded-md px-2.5 py-1 font-medium transition ${
                    lyricsInputMode === "paste"
                      ? "bg-slate-800 text-cyan-300"
                      : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  Paste Text
                </button>
                <button
                  type="button"
                  onClick={() => setLyricsInputMode("file")}
                  className={`rounded-md px-2.5 py-1 font-medium transition ${
                    lyricsInputMode === "file"
                      ? "bg-slate-800 text-cyan-300"
                      : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  Upload .txt
                </button>
              </div>
            </div>

            {lyricsInputMode === "paste" ? (
              <textarea
                rows={7}
                value={pastedLyricsText}
                onChange={(event) => setPastedLyricsText(event.target.value)}
                placeholder={"İstanbul akşamında yağmur çiselerken\nIşıklar vurur eski Boğaz sularına..."}
                className="min-h-[170px] w-full flex-1 resize-y rounded-xl border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm leading-relaxed text-slate-100 placeholder-slate-500 focus:border-cyan-500 focus:outline-none"
              />
            ) : (
              <div
                onClick={() => lyricsFileInputReference.current?.click()}
                role="button"
                tabIndex={0}
                onKeyDown={(event) => {
                  if (event.key === "Enter" || event.key === " ") {
                    event.preventDefault();
                    lyricsFileInputReference.current?.click();
                  }
                }}
                className={`flex min-h-[170px] flex-1 cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-4 py-6 text-center transition ${
                  selectedLyricsFile !== null
                    ? "border-emerald-500/50 bg-emerald-950/20"
                    : "border-slate-700 bg-slate-950/60 hover:border-slate-600"
                }`}
              >
                <input
                  ref={lyricsFileInputReference}
                  type="file"
                  accept=".txt,text/plain"
                  onChange={handleLyricsFileChange}
                  className="hidden"
                />
                <FileText
                  className={`h-7 w-7 ${
                    selectedLyricsFile !== null ? "text-emerald-400" : "text-slate-400"
                  }`}
                />
                {selectedLyricsFile !== null ? (
                  <div className="mt-2">
                    <p className="text-sm font-medium text-emerald-200">
                      {selectedLyricsFile.name}
                    </p>
                    <p className="mt-0.5 font-mono text-xs text-slate-400">
                      {formatFileSizeBytes(selectedLyricsFile.size)} · Click to replace
                    </p>
                  </div>
                ) : (
                  <div className="mt-2">
                    <p className="text-sm font-medium text-slate-200">
                      Select a UTF-8 .txt lyrics file
                    </p>
                    <p className="mt-0.5 text-xs text-slate-500">
                      Preserves Turkish Unicode characters (İ, ı, ğ, ş, ö, ü, ç)
                    </p>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>

        <div className="flex justify-end border-t border-slate-800 pt-4">
          <button
            type="submit"
            disabled={isUploading}
            className="inline-flex items-center gap-2 rounded-lg bg-cyan-500 px-5 py-2 text-sm font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Upload className="h-4 w-4" />
            {isUploading ? "Uploading & Normalizing..." : "Upload & Normalize Recording"}
          </button>
        </div>
      </form>
    </section>
  );
}
