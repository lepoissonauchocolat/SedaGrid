import { useEffect, useState } from "react";
import { Activity, AlertCircle, AudioWaveform, Cpu, X } from "lucide-react";

import { AnnotationWorkspace } from "./components/editor/AnnotationWorkspace";
import { CreateProjectModal } from "./components/project/CreateProjectModal";
import { ProjectDetailView } from "./components/project/ProjectDetailView";
import { ProjectListSidebar } from "./components/project/ProjectListSidebar";
import { useProjectWorkspaceStore } from "./stores/projectStore";

interface ActiveEditorTarget {
  vocalRecordingId: number;
  audioSegmentId: number;
}

export function App() {
  const [isCreateModalOpen, setIsCreateModalOpen] = useState(false);
  const [activeEditorTarget, setActiveEditorTarget] = useState<ActiveEditorTarget | null>(
    null,
  );

  const projects = useProjectWorkspaceStore((state) => state.projects);
  const selectedProjectId = useProjectWorkspaceStore((state) => state.selectedProjectId);
  const selectedProjectDetail = useProjectWorkspaceStore((state) => state.selectedProjectDetail);
  const segmentsByRecordingId = useProjectWorkspaceStore((state) => state.segmentsByRecordingId);
  const annotationsBySegmentId = useProjectWorkspaceStore((state) => state.annotationsBySegmentId);
  const outOfVocabularyWordsByRecordingId = useProjectWorkspaceStore(
    (state) => state.outOfVocabularyWordsByRecordingId,
  );
  const g2pBackendByRecordingId = useProjectWorkspaceStore(
    (state) => state.g2pBackendByRecordingId,
  );
  const segmentingRecordingIds = useProjectWorkspaceStore(
    (state) => state.segmentingRecordingIds,
  );
  const aligningRecordingIds = useProjectWorkspaceStore((state) => state.aligningRecordingIds);
  const aligningSegmentIds = useProjectWorkspaceStore((state) => state.aligningSegmentIds);
  const updatingSegmentIds = useProjectWorkspaceStore((state) => state.updatingSegmentIds);
  const healthStatus = useProjectWorkspaceStore((state) => state.healthStatus);
  const alignmentConfiguration = useProjectWorkspaceStore(
    (state) => state.alignmentConfiguration,
  );
  const isLoadingProjects = useProjectWorkspaceStore((state) => state.isLoadingProjects);
  const isLoadingProjectDetail = useProjectWorkspaceStore(
    (state) => state.isLoadingProjectDetail,
  );
  const isSubmittingProject = useProjectWorkspaceStore((state) => state.isSubmittingProject);
  const isUploadingRecording = useProjectWorkspaceStore((state) => state.isUploadingRecording);
  const errorMessage = useProjectWorkspaceStore((state) => state.errorMessage);
  const loadWorkspace = useProjectWorkspaceStore((state) => state.loadWorkspace);
  const selectProject = useProjectWorkspaceStore((state) => state.selectProject);
  const createNewProject = useProjectWorkspaceStore((state) => state.createNewProject);
  const updateSelectedProject = useProjectWorkspaceStore((state) => state.updateSelectedProject);
  const removeProject = useProjectWorkspaceStore((state) => state.removeProject);
  const uploadRecordingToSelectedProject = useProjectWorkspaceStore(
    (state) => state.uploadRecordingToSelectedProject,
  );
  const updateRecordingInSelectedProject = useProjectWorkspaceStore(
    (state) => state.updateRecordingInSelectedProject,
  );
  const removeRecordingFromSelectedProject = useProjectWorkspaceStore(
    (state) => state.removeRecordingFromSelectedProject,
  );
  const loadSegmentsForRecording = useProjectWorkspaceStore(
    (state) => state.loadSegmentsForRecording,
  );
  const runSegmentationForRecording = useProjectWorkspaceStore(
    (state) => state.runSegmentationForRecording,
  );
  const updateSegmentDetails = useProjectWorkspaceStore((state) => state.updateSegmentDetails);
  const recomputeTurkishG2PForSegment = useProjectWorkspaceStore(
    (state) => state.recomputeTurkishG2PForSegment,
  );
  const loadAnnotationsForSegment = useProjectWorkspaceStore(
    (state) => state.loadAnnotationsForSegment,
  );
  const runAlignmentForSegment = useProjectWorkspaceStore(
    (state) => state.runAlignmentForSegment,
  );
  const runAlignmentForRecording = useProjectWorkspaceStore(
    (state) => state.runAlignmentForRecording,
  );
  const syncSavedSegmentAnnotations = useProjectWorkspaceStore(
    (state) => state.syncSavedSegmentAnnotations,
  );
  const clearErrorMessage = useProjectWorkspaceStore((state) => state.clearErrorMessage);

  useEffect(() => {
    void loadWorkspace();
  }, [loadWorkspace]);

  const targetSampleRateHertz = healthStatus?.target_sample_rate_hertz ?? 44100;

  return (
    <div className="flex min-h-screen flex-col bg-slate-950 text-slate-100">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 bg-slate-950/90 px-5 py-3">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-cyan-500/15 text-cyan-400 ring-1 ring-cyan-500/30">
            <AudioWaveform className="h-4 w-4" />
          </div>
          <div>
            <span className="text-sm font-bold tracking-tight text-slate-100">SedaGrid</span>
            <span className="ml-2 text-xs text-slate-400">
              Turkish Singing Voice Annotation Pipeline
            </span>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          {alignmentConfiguration !== null && (
            <span className="inline-flex items-center gap-1.5 rounded-full border border-cyan-500/30 bg-cyan-500/10 px-2.5 py-1 font-mono text-cyan-200">
              <Cpu className="h-3 w-3" />
              SOFA: {alignmentConfiguration.sofa_checkpoint_filename} (
              {alignmentConfiguration.sofa_language_config})
            </span>
          )}
          <span
            className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 font-mono ${
              healthStatus?.database_connected
                ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                : "border-amber-500/30 bg-amber-500/10 text-amber-300"
            }`}
          >
            <Activity className="h-3 w-3" />
            {healthStatus?.database_connected
              ? `API Ready · ${targetSampleRateHertz} Hz`
              : "Connecting to API..."}
          </span>
        </div>
      </header>

      {errorMessage !== null && (
        <div className="flex items-center justify-between gap-3 border-b border-rose-500/30 bg-rose-950/60 px-5 py-2.5 text-sm text-rose-200">
          <div className="flex items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0 text-rose-400" />
            <span>{errorMessage}</span>
          </div>
          <button
            type="button"
            onClick={clearErrorMessage}
            className="rounded p-1 text-rose-300 hover:bg-rose-900/60 hover:text-white"
            aria-label="Dismiss error"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      )}

      {activeEditorTarget !== null ? (
        <AnnotationWorkspace
          audioSegmentId={activeEditorTarget.audioSegmentId}
          siblingSegments={segmentsByRecordingId[activeEditorTarget.vocalRecordingId] ?? []}
          onCloseWorkspace={() => setActiveEditorTarget(null)}
          onSelectSiblingSegment={(nextSegmentId) =>
            setActiveEditorTarget({
              vocalRecordingId: activeEditorTarget.vocalRecordingId,
              audioSegmentId: nextSegmentId,
            })
          }
          onAnnotationsPersisted={(annotations) =>
            syncSavedSegmentAnnotations(activeEditorTarget.vocalRecordingId, annotations)
          }
        />
      ) : (
        <div className="flex flex-1 flex-col overflow-hidden lg:flex-row">
          <ProjectListSidebar
            projects={projects}
            selectedProjectId={selectedProjectId}
            isLoadingProjects={isLoadingProjects}
            onSelectProject={(projectId) => void selectProject(projectId)}
            onOpenCreateModal={() => setIsCreateModalOpen(true)}
            onRefreshProjects={() => void loadWorkspace()}
          />

          <ProjectDetailView
            projectDetail={selectedProjectDetail}
            segmentsByRecordingId={segmentsByRecordingId}
            annotationsBySegmentId={annotationsBySegmentId}
            outOfVocabularyWordsByRecordingId={outOfVocabularyWordsByRecordingId}
            g2pBackendByRecordingId={g2pBackendByRecordingId}
            segmentingRecordingIds={segmentingRecordingIds}
            aligningRecordingIds={aligningRecordingIds}
            aligningSegmentIds={aligningSegmentIds}
            updatingSegmentIds={updatingSegmentIds}
            targetSampleRateHertz={targetSampleRateHertz}
            isLoadingProjectDetail={isLoadingProjectDetail}
            isSubmittingProject={isSubmittingProject}
            isUploadingRecording={isUploadingRecording}
            onOpenCreateModal={() => setIsCreateModalOpen(true)}
            onUpdateProject={updateSelectedProject}
            onDeleteProject={removeProject}
            onUploadRecording={uploadRecordingToSelectedProject}
            onUpdateRecording={updateRecordingInSelectedProject}
            onDeleteRecording={removeRecordingFromSelectedProject}
            onLoadSegments={loadSegmentsForRecording}
            onRunSegmentation={runSegmentationForRecording}
            onUpdateSegment={updateSegmentDetails}
            onRecomputeSegmentG2P={recomputeTurkishG2PForSegment}
            onLoadSegmentAnnotations={loadAnnotationsForSegment}
            onAlignSegment={runAlignmentForSegment}
            onAlignRecording={runAlignmentForRecording}
            onOpenSegmentEditor={(vocalRecordingId, audioSegmentId) =>
              setActiveEditorTarget({ vocalRecordingId, audioSegmentId })
            }
          />
        </div>
      )}

      <CreateProjectModal
        isOpen={isCreateModalOpen}
        isSubmitting={isSubmittingProject}
        onClose={() => setIsCreateModalOpen(false)}
        onCreateProject={createNewProject}
      />
    </div>
  );
}

export default App;
