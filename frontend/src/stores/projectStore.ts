import { create } from "zustand";

import {
  createProject,
  deleteProject,
  deleteVocalRecording,
  fetchHealthStatus,
  fetchProjectDetail,
  fetchProjects,
  updateProject,
  updateVocalRecording,
  uploadVocalRecording,
} from "../api/projectsApi";
import type {
  CreateProjectPayload,
  HealthStatus,
  ProjectDetail,
  ProjectSummary,
  UpdateProjectPayload,
  UpdateVocalRecordingPayload,
  UploadVocalRecordingPayload,
} from "../types/domain";

interface ProjectWorkspaceState {
  projects: ProjectSummary[];
  selectedProjectId: number | null;
  selectedProjectDetail: ProjectDetail | null;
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
      set({
        projects: updatedProjects,
        selectedProjectDetail: updatedDetail,
        isSubmittingProject: false,
      });
    } catch (error: unknown) {
      set({
        isSubmittingProject: false,
        errorMessage: extractReadableErrorMessage(error),
      });
    }
  },

  clearErrorMessage: () => {
    set({ errorMessage: null });
  },
}));
