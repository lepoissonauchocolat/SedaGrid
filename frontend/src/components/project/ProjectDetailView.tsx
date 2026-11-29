import { useState, type FormEvent } from "react";
import {
  AudioLines,
  Check,
  Download,
  FolderOpen,
  Layers,
  Pencil,
  Trash2,
  X,
} from "lucide-react";

import type {
  AudioSegmentSummary,
  ProjectDetail,
  SegmentAnnotations,
  SegmentRecordingPayload,
  UpdateAudioSegmentPayload,
  UpdateProjectPayload,
  UpdateVocalRecordingPayload,
  UploadVocalRecordingPayload,
} from "../../types/domain";
import { ProjectExportModal } from "../export/ProjectExportModal";
import { formatIsoTimestamp } from "./formatters";
import { RecordingUploadForm } from "./RecordingUploadForm";
import { VocalRecordingCard } from "./VocalRecordingCard";

interface ProjectDetailViewProps {
  projectDetail: ProjectDetail | null;
  segmentsByRecordingId: Record<number, AudioSegmentSummary[]>;
  annotationsBySegmentId: Record<number, SegmentAnnotations>;
  outOfVocabularyWordsByRecordingId: Record<number, string[]>;
  g2pBackendByRecordingId: Record<number, string | null>;
  segmentingRecordingIds: Record<number, boolean>;
  aligningRecordingIds: Record<number, boolean>;
  aligningSegmentIds: Record<number, boolean>;
  updatingSegmentIds: Record<number, boolean>;
  targetSampleRateHertz: number;
  isLoadingProjectDetail: boolean;
  isSubmittingProject: boolean;
  isUploadingRecording: boolean;
  onOpenCreateModal: () => void;
  onUpdateProject: (payload: UpdateProjectPayload) => Promise<boolean>;
  onDeleteProject: (projectId: number) => Promise<void>;
  onUploadRecording: (payload: UploadVocalRecordingPayload) => Promise<boolean>;
  onUpdateRecording: (
    vocalRecordingId: number,
    payload: UpdateVocalRecordingPayload,
  ) => Promise<boolean>;
  onDeleteRecording: (vocalRecordingId: number) => Promise<void>;
  onLoadSegments: (vocalRecordingId: number) => Promise<void>;
  onRunSegmentation: (
    vocalRecordingId: number,
    payload: SegmentRecordingPayload,
  ) => Promise<boolean>;
  onUpdateSegment: (
    vocalRecordingId: number,
    audioSegmentId: number,
    payload: UpdateAudioSegmentPayload,
  ) => Promise<boolean>;
  onRecomputeSegmentG2P: (
    vocalRecordingId: number,
    audioSegmentId: number,
  ) => Promise<boolean>;
  onLoadSegmentAnnotations: (audioSegmentId: number) => Promise<void>;
  onAlignSegment: (
    vocalRecordingId: number,
    audioSegmentId: number,
    recomputeG2P?: boolean,
  ) => Promise<boolean>;
  onAlignRecording: (vocalRecordingId: number) => Promise<boolean>;
  onOpenSegmentEditor: (vocalRecordingId: number, audioSegmentId: number) => void;
}

export function ProjectDetailView({
  projectDetail,
  segmentsByRecordingId,
  annotationsBySegmentId,
  outOfVocabularyWordsByRecordingId,
  g2pBackendByRecordingId,
  segmentingRecordingIds,
  aligningRecordingIds,
  aligningSegmentIds,
  updatingSegmentIds,
  targetSampleRateHertz,
  isLoadingProjectDetail,
  isSubmittingProject,
  isUploadingRecording,
  onOpenCreateModal,
  onUpdateProject,
  onDeleteProject,
  onUploadRecording,
  onUpdateRecording,
  onDeleteRecording,
  onLoadSegments,
  onRunSegmentation,
  onUpdateSegment,
  onRecomputeSegmentG2P,
  onLoadSegmentAnnotations,
  onAlignSegment,
  onAlignRecording,
  onOpenSegmentEditor,
}: ProjectDetailViewProps) {
  const [isEditingMetadata, setIsEditingMetadata] = useState(false);
  const [isExportModalOpen, setIsExportModalOpen] = useState(false);
  const [isConfirmingProjectDelete, setIsConfirmingProjectDelete] = useState(false);
  const [editedName, setEditedName] = useState("");
  const [editedDescription, setEditedDescription] = useState("");

  if (isLoadingProjectDetail && projectDetail === null) {
    return (
      <div className="flex flex-1 items-center justify-center p-10">
        <p className="text-sm text-slate-400">Loading project workspace...</p>
      </div>
    );
  }

  if (projectDetail === null) {
    return (
      <div className="flex flex-1 flex-col items-center justify-center p-10 text-center">
        <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-8 shadow-lg">
          <FolderOpen className="mx-auto h-10 w-10 text-cyan-400" />
          <h2 className="mt-4 text-lg font-semibold text-slate-100">
            Select or Create a Project
          </h2>
          <p className="mt-1.5 max-w-md text-sm text-slate-400">
            Start a SedaGrid project to upload vocal WAV files paired with Turkish song lyrics,
            normalize audio for SOFA, and prepare alignment datasets.
          </p>
          <button
            type="button"
            onClick={onOpenCreateModal}
            className="mt-5 rounded-lg bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950 transition hover:bg-cyan-400"
          >
            Create First Project
          </button>
        </div>
      </div>
    );
  }

  const activeProject = projectDetail;

  function handleOpenMetadataEditor(): void {
    setEditedName(activeProject.name);
    setEditedDescription(activeProject.description ?? "");
    setIsEditingMetadata(true);
  }

  async function handleSaveProjectMetadata(
    event: FormEvent<HTMLFormElement>,
  ): Promise<void> {
    event.preventDefault();
    const updatedSuccessfully = await onUpdateProject({
      name: editedName.trim(),
      description: editedDescription.trim().length > 0 ? editedDescription.trim() : null,
    });
    if (updatedSuccessfully) {
      setIsEditingMetadata(false);
    }
  }

  return (
    <main className="flex-1 overflow-y-auto p-6">
      <div className="mx-auto max-w-5xl space-y-6">
        <header className="rounded-xl border border-slate-800 bg-slate-900/70 p-5">
          {isEditingMetadata ? (
            <form onSubmit={handleSaveProjectMetadata} className="space-y-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">
                  Project Name
                </label>
                <input
                  type="text"
                  value={editedName}
                  onChange={(event) => setEditedName(event.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2 text-sm text-slate-100 focus:border-cyan-500 focus:outline-none"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">
                  Description
                </label>
                <textarea
                  rows={2}
                  value={editedDescription}
                  onChange={(event) => setEditedDescription(event.target.value)}
                  className="w-full resize-none rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2 text-sm text-slate-100 focus:border-cyan-500 focus:outline-none"
                />
              </div>
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setIsEditingMetadata(false)}
                  className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-300 hover:bg-slate-800"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={isSubmittingProject}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-500 px-3.5 py-1.5 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
                >
                  <Check className="h-3.5 w-3.5" />
                  Save Project
                </button>
              </div>
            </form>
          ) : (
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2.5">
                  <h1 className="text-xl font-bold tracking-tight text-slate-100">
                    {activeProject.name}
                  </h1>
                  <span className="rounded-md border border-slate-700 bg-slate-800 px-2 py-0.5 font-mono text-xs font-medium text-slate-300 uppercase">
                    {activeProject.language_code}
                  </span>
                </div>
                {activeProject.description !== null && activeProject.description.length > 0 && (
                  <p className="mt-1.5 text-sm text-slate-300">{activeProject.description}</p>
                )}
                <div className="mt-3 flex flex-wrap items-center gap-4 text-xs text-slate-400">
                  <span className="inline-flex items-center gap-1.5">
                    <AudioLines className="h-3.5 w-3.5 text-cyan-400" />
                    {activeProject.vocal_recording_count} vocal recordings
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <Layers className="h-3.5 w-3.5 text-amber-400" />
                    {activeProject.audio_segment_count} audio segments
                  </span>
                  <span>Updated {formatIsoTimestamp(activeProject.updated_at)}</span>
                </div>
              </div>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setIsExportModalOpen(true)}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500 px-3 py-1.5 text-xs font-semibold text-slate-950 transition hover:bg-emerald-400"
                >
                  <Download className="h-3.5 w-3.5" />
                  Export Dataset
                </button>
                <button
                  type="button"
                  onClick={handleOpenMetadataEditor}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-300 transition hover:bg-slate-800 hover:text-slate-100"
                >
                  <Pencil className="h-3.5 w-3.5" />
                  Edit Details
                </button>

                {isConfirmingProjectDelete ? (
                  <div className="flex items-center gap-1.5 rounded-lg border border-rose-500/40 bg-rose-950/60 px-2.5 py-1">
                    <span className="text-xs text-rose-200">Delete project?</span>
                    <button
                      type="button"
                      disabled={isSubmittingProject}
                      onClick={() => {
                        setIsConfirmingProjectDelete(false);
                        void onDeleteProject(activeProject.id);
                      }}
                      className="rounded bg-rose-600 px-2 py-0.5 text-xs font-semibold text-white hover:bg-rose-500 disabled:opacity-50"
                    >
                      Confirm
                    </button>
                    <button
                      type="button"
                      onClick={() => setIsConfirmingProjectDelete(false)}
                      className="rounded p-0.5 text-slate-300 hover:text-white"
                      aria-label="Cancel project deletion"
                    >
                      <X className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ) : (
                  <button
                    type="button"
                    onClick={() => setIsConfirmingProjectDelete(true)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-800 px-3 py-1.5 text-xs font-medium text-slate-400 transition hover:border-rose-500/40 hover:bg-rose-950/40 hover:text-rose-300"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    Delete
                  </button>
                )}
              </div>
            </div>
          )}
        </header>

        <RecordingUploadForm
          targetSampleRateHertz={targetSampleRateHertz}
          isUploading={isUploadingRecording}
          onUploadRecording={onUploadRecording}
        />

        <section className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold tracking-wide text-slate-300 uppercase">
              Vocal Recordings ({activeProject.vocal_recordings.length})
            </h2>
          </div>

          {activeProject.vocal_recordings.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-800 bg-slate-900/40 px-6 py-10 text-center">
              <p className="text-sm font-medium text-slate-300">
                No vocal recordings uploaded in this project yet.
              </p>
              <p className="mt-1 text-xs text-slate-500">
                Use the ingestion panel above to upload a .wav vocal track paired with Turkish song
                lyrics.
              </p>
            </div>
          ) : (
            <div className="space-y-3">
              {activeProject.vocal_recordings.map((vocalRecording) => (
                <VocalRecordingCard
                  key={vocalRecording.id}
                  vocalRecording={vocalRecording}
                  segments={segmentsByRecordingId[vocalRecording.id] ?? []}
                  annotationsBySegmentId={annotationsBySegmentId}
                  outOfVocabularyWords={
                    outOfVocabularyWordsByRecordingId[vocalRecording.id] ?? []
                  }
                  g2pBackendName={g2pBackendByRecordingId[vocalRecording.id] ?? null}
                  isSubmitting={isSubmittingProject}
                  isSegmenting={Boolean(segmentingRecordingIds[vocalRecording.id])}
                  isAligningRecording={Boolean(aligningRecordingIds[vocalRecording.id])}
                  aligningSegmentIds={aligningSegmentIds}
                  updatingSegmentIds={updatingSegmentIds}
                  onUpdateRecording={onUpdateRecording}
                  onDeleteRecording={onDeleteRecording}
                  onLoadSegments={onLoadSegments}
                  onRunSegmentation={onRunSegmentation}
                  onUpdateSegment={onUpdateSegment}
                  onRecomputeSegmentG2P={onRecomputeSegmentG2P}
                  onLoadSegmentAnnotations={onLoadSegmentAnnotations}
                  onAlignSegment={onAlignSegment}
                  onAlignRecording={onAlignRecording}
                  onOpenSegmentEditor={onOpenSegmentEditor}
                />
              ))}
            </div>
          )}
        </section>
      </div>

      <ProjectExportModal
        isOpen={isExportModalOpen}
        projectId={activeProject.id}
        projectName={activeProject.name}
        onClose={() => setIsExportModalOpen(false)}
      />
    </main>
  );
}
