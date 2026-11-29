import { create } from "zustand";

import {
  createProject,
  deleteProject,
  deleteVocalRecording,
  fetchHealthStatus,
  fetchProjectDetail,
  fetchProjects,
  fetchRecordingSegments,
  recomputeSegmentG2P,
  segmentVocalRecording,
  updateAudioSegment,
  updateProject,
  updateVocalRecording,
  uploadVocalRecording,
} from "../api/projectsApi";
import type {
  AudioSegmentSummary,
  CreateProjectPayload,
  HealthStatus,
  ProjectDetail,
  ProjectSummary,
  SegmentRecordingPayload,
  UpdateAudioSegmentPayload,
  UpdateProjectPayload,
  UpdateVocalRecordingPayload,
  UploadVocalRecordingPayload,
} from "../types/domain";

interface ProjectWorkspaceState {
  projects: ProjectSummary[];
  selectedProjectId: number | null;
  selectedProjectDetail: ProjectDetail | null;
  segmentsByRecordingId: Record<number, AudioSegmentSummary[]>;
  outOfVocabularyWordsByRecordingId: Record<number, string[]>;
  g2pBackendByRecordingId: Record<number, string | null>;
  segmentingRecordingIds: Record<number, boolean>;
  updatingSegmentIds: Record<number, boolean>;
  healthStatus: HealthStatus | null;
  isLoadingProjects: boolean;
  isLoadingProjectDetail: boolean;
  isSubmittingProject: boolean;
  isUploadingRecording: boolean;
  errorMessage: string | null;
  loadWorkspace: () => Promise<void>;
  selectProject: (projectId: number) => Promise<void>;
  createNewProject: (payload: CreateProjectPayload) => Promise<boolean>;
  updateSelectedProject: (payload: UpdateProjectPayload) => Promise<boolean>;
  removeProject: (projectId: number) => Promise<void>;
  uploadRecordingToSelectedProject: (
    payload: UploadVocalRecordingPayload,
  ) => Promise<boolean>;
  updateRecordingInSelectedProject: (
    vocalRecordingId: number,
    payload: UpdateVocalRecordingPayload,
  ) => Promise<boolean>;
  removeRecordingFromSelectedProject: (vocalRecordingId: number) => Promise<void>;
  loadSegmentsForRecording: (vocalRecordingId: number) => Promise<void>;
  runSegmentationForRecording: (
    vocalRecordingId: number,
    payload: SegmentRecordingPayload,
  ) => Promise<boolean>;
  updateSegmentDetails: (
    vocalRecordingId: number,
    audioSegmentId: number,
    payload: UpdateAudioSegmentPayload,
  ) => Promise<boolean>;
  recomputeTurkishG2PForSegment: (
    vocalRecordingId: number,
    audioSegmentId: number,
  ) => Promise<boolean>;
  clearErrorMessage: () => void;
}

function extractReadableErrorMessage(error: unknown): string {
  if (error instanceof Error && error.message.trim().length > 0) {
    return error.message;
  }
  return "An unexpected network error occurred.";
}

export const useProjectWorkspaceStore = create<ProjectWorkspaceState>((set, get) => ({
  projects: [],
  selectedProjectId: null,
  selectedProjectDetail: null,
  segmentsByRecordingId: {},
  outOfVocabularyWordsByRecordingId: {},
  g2pBackendByRecordingId: {},
  segmentingRecordingIds: {},
  updatingSegmentIds: {},
  healthStatus: null,
  isLoadingProjects: false,
  isLoadingProjectDetail: false,
  isSubmittingProject: false,
  isUploadingRecording: false,
  errorMessage: null,

  loadWorkspace: async () => {
    set({ isLoadingProjects: true, errorMessage: null });
    try {
      const [healthStatus, projects] = await Promise.all([
        fetchHealthStatus().catch(() => null),
        fetchProjects(),
      ]);
      const currentSelectedProjectId = get().selectedProjectId;
      const nextSelectedProjectId =
        currentSelectedProjectId !== null &&
        projects.some((project) => project.id === currentSelectedProjectId)
          ? currentSelectedProjectId
          : (projects[0]?.id ?? null);

      set({
        healthStatus,
        projects,
        selectedProjectId: nextSelectedProjectId,
        isLoadingProjects: false,
      });

      if (nextSelectedProjectId !== null) {
        await get().selectProject(nextSelectedProjectId);
      } else {
        set({ selectedProjectDetail: null });
      }
    } catch (error: unknown) {
      set({
        isLoadingProjects: false,
        errorMessage: extractReadableErrorMessage(error),
      });
    }
  },

  selectProject: async (projectId: number) => {
    set({
      selectedProjectId: projectId,
      isLoadingProjectDetail: true,
      errorMessage: null,
    });
    try {
      const projectDetail = await fetchProjectDetail(projectId);
      set({
        selectedProjectDetail: projectDetail,
        isLoadingProjectDetail: false,
      });
    } catch (error: unknown) {
      set({
        isLoadingProjectDetail: false,
        errorMessage: extractReadableErrorMessage(error),
      });
    }
  },

  createNewProject: async (payload: CreateProjectPayload) => {
    set({ isSubmittingProject: true, errorMessage: null });
    try {
      const createdProject = await createProject(payload);
      const updatedProjects = await fetchProjects();
      set({
        projects: updatedProjects,
        isSubmittingProject: false,
      });
      await get().selectProject(createdProject.id);
      return true;
    } catch (error: unknown) {
      set({
        isSubmittingProject: false,
        errorMessage: extractReadableErrorMessage(error),
      });
      return false;
    }
  },

  updateSelectedProject: async (payload: UpdateProjectPayload) => {
    const activeProjectId = get().selectedProjectId;
    if (activeProjectId === null) {
      return false;
    }
    set({ isSubmittingProject: true, errorMessage: null });
    try {
      const updatedDetail = await updateProject(activeProjectId, payload);
      const updatedProjects = await fetchProjects();
      set({
        projects: updatedProjects,
        selectedProjectDetail: updatedDetail,
        isSubmittingProject: false,
      });
      return true;
    } catch (error: unknown) {
      set({
        isSubmittingProject: false,
        errorMessage: extractReadableErrorMessage(error),
      });
      return false;
    }
  },

  removeProject: async (projectId: number) => {
    set({ isSubmittingProject: true, errorMessage: null });
    try {
      await deleteProject(projectId);
      const updatedProjects = await fetchProjects();
      const nextSelectedProjectId = updatedProjects[0]?.id ?? null;
      set({
        projects: updatedProjects,
        selectedProjectId: nextSelectedProjectId,
        selectedProjectDetail: null,
        isSubmittingProject: false,
      });
      if (nextSelectedProjectId !== null) {
        await get().selectProject(nextSelectedProjectId);
      }
    } catch (error: unknown) {
      set({
        isSubmittingProject: false,
        errorMessage: extractReadableErrorMessage(error),
      });
    }
  },

  uploadRecordingToSelectedProject: async (payload: UploadVocalRecordingPayload) => {
    const activeProjectId = get().selectedProjectId;
    if (activeProjectId === null) {
      return false;
    }
    set({ isUploadingRecording: true, errorMessage: null });
    try {
      await uploadVocalRecording(activeProjectId, payload);
      const [updatedProjects, updatedDetail] = await Promise.all([
        fetchProjects(),
        fetchProjectDetail(activeProjectId),
      ]);
      set({
        projects: updatedProjects,
        selectedProjectDetail: updatedDetail,
        isUploadingRecording: false,
      });
      return true;
    } catch (error: unknown) {
      set({
        isUploadingRecording: false,
        errorMessage: extractReadableErrorMessage(error),
      });
      return false;
    }
  },

  updateRecordingInSelectedProject: async (
    vocalRecordingId: number,
    payload: UpdateVocalRecordingPayload,
  ) => {
    const activeProjectId = get().selectedProjectId;
    if (activeProjectId === null) {
      return false;
    }
    set({ isSubmittingProject: true, errorMessage: null });
    try {
      await updateVocalRecording(vocalRecordingId, payload);
      const updatedDetail = await fetchProjectDetail(activeProjectId);
      set({
        selectedProjectDetail: updatedDetail,
        isSubmittingProject: false,
      });
      return true;
    } catch (error: unknown) {
      set({
        isSubmittingProject: false,
        errorMessage: extractReadableErrorMessage(error),
      });
      return false;
    }
  },

  removeRecordingFromSelectedProject: async (vocalRecordingId: number) => {
    const activeProjectId = get().selectedProjectId;
    if (activeProjectId === null) {
      return;
    }
    set({ isSubmittingProject: true, errorMessage: null });
    try {
      await deleteVocalRecording(vocalRecordingId);
      const [updatedProjects, updatedDetail] = await Promise.all([
        fetchProjects(),
        fetchProjectDetail(activeProjectId),
      ]);
      set((previousState) => {
        const remainingSegments = { ...previousState.segmentsByRecordingId };
        delete remainingSegments[vocalRecordingId];
        return {
          projects: updatedProjects,
          selectedProjectDetail: updatedDetail,
          segmentsByRecordingId: remainingSegments,
          isSubmittingProject: false,
        };
      });
    } catch (error: unknown) {
      set({
        isSubmittingProject: false,
        errorMessage: extractReadableErrorMessage(error),
      });
    }
  },

  loadSegmentsForRecording: async (vocalRecordingId: number) => {
    try {
      const segments = await fetchRecordingSegments(vocalRecordingId);
      set((previousState) => ({
        segmentsByRecordingId: {
          ...previousState.segmentsByRecordingId,
          [vocalRecordingId]: segments,
        },
      }));
    } catch (error: unknown) {
      set({ errorMessage: extractReadableErrorMessage(error) });
    }
  },

  runSegmentationForRecording: async (
    vocalRecordingId: number,
    payload: SegmentRecordingPayload,
  ) => {
    const activeProjectId = get().selectedProjectId;
    set((previousState) => ({
      segmentingRecordingIds: {
        ...previousState.segmentingRecordingIds,
        [vocalRecordingId]: true,
      },
      errorMessage: null,
    }));
    try {
      const segmentationResult = await segmentVocalRecording(vocalRecordingId, payload);
      const [updatedProjects, updatedDetail] = await Promise.all([
        fetchProjects(),
        activeProjectId !== null ? fetchProjectDetail(activeProjectId) : Promise.resolve(null),
      ]);
      set((previousState) => ({
        projects: updatedProjects,
        selectedProjectDetail: updatedDetail ?? previousState.selectedProjectDetail,
        segmentsByRecordingId: {
          ...previousState.segmentsByRecordingId,
          [vocalRecordingId]: segmentationResult.segments,
        },
        outOfVocabularyWordsByRecordingId: {
          ...previousState.outOfVocabularyWordsByRecordingId,
          [vocalRecordingId]: segmentationResult.out_of_vocabulary_words,
        },
        g2pBackendByRecordingId: {
          ...previousState.g2pBackendByRecordingId,
          [vocalRecordingId]: segmentationResult.g2p_backend_used,
        },
        segmentingRecordingIds: {
          ...previousState.segmentingRecordingIds,
          [vocalRecordingId]: false,
        },
      }));
      return true;
    } catch (error: unknown) {
      set((previousState) => ({
        segmentingRecordingIds: {
          ...previousState.segmentingRecordingIds,
          [vocalRecordingId]: false,
        },
        errorMessage: extractReadableErrorMessage(error),
      }));
      return false;
    }
  },

  updateSegmentDetails: async (
    vocalRecordingId: number,
    audioSegmentId: number,
    payload: UpdateAudioSegmentPayload,
  ) => {
    set((previousState) => ({
      updatingSegmentIds: {
        ...previousState.updatingSegmentIds,
        [audioSegmentId]: true,
      },
      errorMessage: null,
    }));
    try {
      const updatedSegment = await updateAudioSegment(audioSegmentId, payload);
      set((previousState) => {
        const existingSegments = previousState.segmentsByRecordingId[vocalRecordingId] ?? [];
        return {
          segmentsByRecordingId: {
            ...previousState.segmentsByRecordingId,
            [vocalRecordingId]: existingSegments.map((segment) =>
              segment.id === audioSegmentId ? updatedSegment : segment,
            ),
          },
          updatingSegmentIds: {
            ...previousState.updatingSegmentIds,
            [audioSegmentId]: false,
          },
        };
      });
      return true;
    } catch (error: unknown) {
      set((previousState) => ({
        updatingSegmentIds: {
          ...previousState.updatingSegmentIds,
          [audioSegmentId]: false,
        },
        errorMessage: extractReadableErrorMessage(error),
      }));
      return false;
    }
  },

  recomputeTurkishG2PForSegment: async (
    vocalRecordingId: number,
    audioSegmentId: number,
  ) => {
    set((previousState) => ({
      updatingSegmentIds: {
        ...previousState.updatingSegmentIds,
        [audioSegmentId]: true,
      },
      errorMessage: null,
    }));
    try {
      const g2pResult = await recomputeSegmentG2P(audioSegmentId);
      set((previousState) => {
        const existingSegments = previousState.segmentsByRecordingId[vocalRecordingId] ?? [];
        return {
          segmentsByRecordingId: {
            ...previousState.segmentsByRecordingId,
            [vocalRecordingId]: existingSegments.map((segment) =>
              segment.id === audioSegmentId ? g2pResult.segment : segment,
            ),
          },
          outOfVocabularyWordsByRecordingId: {
            ...previousState.outOfVocabularyWordsByRecordingId,
            [vocalRecordingId]: g2pResult.conversion.out_of_vocabulary_words,
          },
          g2pBackendByRecordingId: {
            ...previousState.g2pBackendByRecordingId,
            [vocalRecordingId]: g2pResult.conversion.backend_name,
          },
          updatingSegmentIds: {
            ...previousState.updatingSegmentIds,
            [audioSegmentId]: false,
          },
        };
      });
      return true;
    } catch (error: unknown) {
      set((previousState) => ({
        updatingSegmentIds: {
          ...previousState.updatingSegmentIds,
          [audioSegmentId]: false,
        },
        errorMessage: extractReadableErrorMessage(error),
      }));
      return false;
    }
  },

  clearErrorMessage: () => {
    set({ errorMessage: null });
  },
}));
