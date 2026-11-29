import { useEffect, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Download,
  FileArchive,
  RefreshCw,
  X,
} from "lucide-react";

import {
  downloadProjectExportZip,
  fetchProjectExportPreview,
} from "../../api/projectsApi";
import type { ExportFormat, ProjectExportPreview } from "../../types/domain";

interface ProjectExportModalProps {
  isOpen: boolean;
  projectId: number;
  projectName: string;
  onClose: () => void;
}

function triggerBrowserFileDownload(blob: Blob, filename: string): void {
  const objectUrl = URL.createObjectURL(blob);
  const anchorElement = document.createElement("a");
  anchorElement.href = objectUrl;
  anchorElement.download = filename;
  document.body.appendChild(anchorElement);
  anchorElement.click();
  anchorElement.remove();
  URL.revokeObjectURL(objectUrl);
}

export function ProjectExportModal({
  isOpen,
  projectId,
  projectName,
  onClose,
}: ProjectExportModalProps) {
  const [exportFormat, setExportFormat] = useState<ExportFormat>("combined");
  const [includeAllSegments, setIncludeAllSegments] = useState(false);
  const [exportPreview, setExportPreview] = useState<ProjectExportPreview | null>(null);
  const [isLoadingPreview, setIsLoadingPreview] = useState(false);
  const [isDownloadingArchive, setIsDownloadingArchive] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen) {
      return;
    }
    let isCancelled = false;

    async function loadPreview(): Promise<void> {
      setIsLoadingPreview(true);
      setErrorMessage(null);
      setSuccessMessage(null);
      try {
        const preview = await fetchProjectExportPreview(projectId, includeAllSegments);
        if (!isCancelled) {
          setExportPreview(preview);
          setIsLoadingPreview(false);
        }
      } catch (error: unknown) {
        if (!isCancelled) {
          setIsLoadingPreview(false);
          setErrorMessage(
            error instanceof Error
              ? error.message
              : "Failed to load pre-export validation preview.",
          );
        }
      }
    }

    void loadPreview();
    return () => {
      isCancelled = true;
    };
  }, [isOpen, projectId, includeAllSegments]);

  if (!isOpen) {
    return null;
  }

  async function handleRefreshPreview(): Promise<void> {
    setIsLoadingPreview(true);
    setErrorMessage(null);
    try {
      const preview = await fetchProjectExportPreview(projectId, includeAllSegments);
      setExportPreview(preview);
    } catch (error: unknown) {
      setErrorMessage(
        error instanceof Error
          ? error.message
          : "Failed to refresh pre-export validation preview.",
      );
    } finally {
      setIsLoadingPreview(false);
    }
  }

  async function handleDownloadExport(): Promise<void> {
    setIsDownloadingArchive(true);
    setErrorMessage(null);
    setSuccessMessage(null);
    try {
      const downloadedArchive = await downloadProjectExportZip(projectId, {
        export_format: exportFormat,
        include_all_segments: includeAllSegments,
      });
      triggerBrowserFileDownload(downloadedArchive.blob, downloadedArchive.filename);
      setSuccessMessage(`Export downloaded: ${downloadedArchive.filename}`);
    } catch (error: unknown) {
      setErrorMessage(
        error instanceof Error ? error.message : "Failed to generate export ZIP archive.",
      );
    } finally {
      setIsDownloadingArchive(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-xs">
      <div className="flex max-h-[88vh] w-full max-w-3xl flex-col rounded-xl border border-slate-800 bg-slate-900 shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 px-6 py-4">
          <div className="flex items-center gap-2.5">
            <FileArchive className="h-5 w-5 text-cyan-400" />
            <div>
              <h2 className="text-base font-semibold text-slate-100">
                Export Training Dataset — {projectName}
              </h2>
              <p className="mt-0.5 text-xs text-slate-400">
                Validates phoneme duration sums against WAV lengths (≤ 2 ms tolerance) before
                packaging SOFA full-label and Praat TextGrid files.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-800 hover:text-slate-200"
            aria-label="Close export modal"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto px-6 py-5">
          {errorMessage !== null && (
            <div className="flex items-start gap-2 rounded-lg border border-rose-500/40 bg-rose-950/50 px-3.5 py-2.5 text-xs text-rose-200">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
              <span>{errorMessage}</span>
            </div>
          )}

          {successMessage !== null && (
            <div className="flex items-start gap-2 rounded-lg border border-emerald-500/40 bg-emerald-950/50 px-3.5 py-2.5 text-xs text-emerald-200">
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
              <span>{successMessage}</span>
            </div>
          )}

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            {(
              [
                {
                  value: "combined",
                  title: "SOFA + Praat Bundle",
                  subtitle: "wavs/*.wav, transcriptions.csv, textgrids/*.TextGrid",
                },
                {
                  value: "sofa",
                  title: "SOFA Full-Label",
                  subtitle: "wavs/*.wav + UTF-8 transcriptions.csv",
                },
                {
                  value: "textgrid",
                  title: "Praat .TextGrid",
                  subtitle: "words + phones IntervalTiers per segment",
                },
              ] as const
            ).map((option) => (
              <button
                key={option.value}
                type="button"
                onClick={() => setExportFormat(option.value)}
                className={`rounded-xl border p-3 text-left transition ${
                  exportFormat === option.value
                    ? "border-cyan-500/70 bg-cyan-500/15"
                    : "border-slate-800 bg-slate-950/70 hover:border-slate-700"
                }`}
              >
                <div className="text-xs font-semibold text-slate-100">{option.title}</div>
                <div className="mt-1 font-mono text-[10px] text-slate-400">{option.subtitle}</div>
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 bg-slate-950/70 px-4 py-2.5">
            <label className="inline-flex items-center gap-2 text-xs text-slate-200">
              <input
                type="checkbox"
                checked={includeAllSegments}
                onChange={(event) => setIncludeAllSegments(event.target.checked)}
                className="rounded border-slate-600 bg-slate-900 text-cyan-500"
              />
              Include non-approved segments (default exports approved segments only)
            </label>

            <button
              type="button"
              disabled={isLoadingPreview}
              onClick={() => void handleRefreshPreview()}
              className="inline-flex items-center gap-1 rounded-md border border-slate-700 px-2.5 py-1 text-xs text-slate-300 hover:bg-slate-800 disabled:opacity-50"
            >
              <RefreshCw className={`h-3 w-3 ${isLoadingPreview ? "animate-spin" : ""}`} />
              Re-validate
            </button>
          </div>

          {exportPreview !== null && (
            <div className="space-y-3">
              <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                <div className="rounded-lg border border-slate-800 bg-slate-950/80 px-3 py-2">
                  <div className="text-[10px] text-slate-500 uppercase">Total Segments</div>
                  <div className="mt-0.5 font-mono text-sm font-semibold text-slate-100">
                    {exportPreview.total_segment_count}
                  </div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/80 px-3 py-2">
                  <div className="text-[10px] text-slate-500 uppercase">Approved</div>
                  <div className="mt-0.5 font-mono text-sm font-semibold text-emerald-300">
                    {exportPreview.approved_segment_count}
                  </div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/80 px-3 py-2">
                  <div className="text-[10px] text-slate-500 uppercase">Valid Candidates</div>
                  <div className="mt-0.5 font-mono text-sm font-semibold text-cyan-300">
                    {exportPreview.valid_segment_count}
                  </div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/80 px-3 py-2">
                  <div className="text-[10px] text-slate-500 uppercase">Validation Errors</div>
                  <div
                    className={`mt-0.5 font-mono text-sm font-semibold ${
                      exportPreview.invalid_segment_count > 0
                        ? "text-rose-400"
                        : "text-slate-300"
                    }`}
                  >
                    {exportPreview.invalid_segment_count}
                  </div>
                </div>
              </div>

              {exportPreview.segment_reports.length === 0 ? (
                <div className="rounded-lg border border-dashed border-slate-800 bg-slate-950/50 px-4 py-6 text-center text-xs text-slate-400">
                  {includeAllSegments
                    ? "No segments exist in this project yet."
                    : "No approved segments yet. Open segments in the Praat Editor to approve them, or toggle Include non-approved segments above."}
                </div>
              ) : (
                <div className="overflow-hidden rounded-lg border border-slate-800">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-800 bg-slate-950 text-[10px] tracking-wider text-slate-400 uppercase">
                      <tr>
                        <th className="px-3 py-2">Segment</th>
                        <th className="px-3 py-2">Status</th>
                        <th className="px-3 py-2">Phones</th>
                        <th className="px-3 py-2">WAV Dur</th>
                        <th className="px-3 py-2">Drift</th>
                        <th className="px-3 py-2">Validation</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/80 bg-slate-950/40">
                      {exportPreview.segment_reports.map((report) => (
                        <tr key={report.audio_segment_id}>
                          <td className="px-3 py-2 font-mono text-cyan-200">
                            {report.segment_name}
                          </td>
                          <td className="px-3 py-2 font-mono text-[10px] text-slate-300 uppercase">
                            {report.alignment_status}
                          </td>
                          <td className="px-3 py-2 font-mono text-slate-300">
                            {report.phoneme_count}
                          </td>
                          <td className="px-3 py-2 font-mono text-slate-300">
                            {report.wav_duration_seconds.toFixed(3)}s
                          </td>
                          <td className="px-3 py-2 font-mono text-slate-300">
                            {(report.duration_drift_seconds * 1000).toFixed(3)}ms
                          </td>
                          <td className="px-3 py-2">
                            {report.is_valid ? (
                              <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/15 px-2 py-0.5 text-[10px] font-medium text-emerald-300">
                                <CheckCircle2 className="h-3 w-3" />
                                Valid
                              </span>
                            ) : (
                              <span className="text-[11px] text-rose-300">
                                {report.validation_errors.join("; ")}
                              </span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
        </div>

        <div className="flex items-center justify-end gap-2.5 border-t border-slate-800 px-6 py-4">
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-slate-700 px-4 py-2 text-xs font-medium text-slate-300 hover:bg-slate-800"
          >
            Close
          </button>
          <button
            type="button"
            disabled={
              isDownloadingArchive ||
              isLoadingPreview ||
              exportPreview === null ||
              !exportPreview.can_export
            }
            onClick={() => void handleDownloadExport()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:cursor-not-allowed disabled:opacity-40"
          >
            <Download className="h-3.5 w-3.5" />
            {isDownloadingArchive ? "Packaging ZIP..." : "Download Export ZIP"}
          </button>
        </div>
      </div>
    </div>
  );
}
