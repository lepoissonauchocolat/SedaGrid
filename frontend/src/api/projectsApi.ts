import type {
  AlignmentConfiguration,
  AlignSegmentPayload,
  AudioSegmentSummary,
  CreateProjectPayload,
  HealthStatus,
  ProjectDetail,
  ProjectExportPayload,
  ProjectExportPreview,
  ProjectSummary,
  RecordingAlignmentResult,
  SaveSegmentAnnotationsPayload,
  SegmentAlignmentResult,
  SegmentAnnotations,
  SegmentG2PResult,
  SegmentRecordingPayload,
  SegmentRecordingResult,
  UpdateAudioSegmentPayload,
  UpdateProjectPayload,
  UpdateVocalRecordingPayload,
  UploadVocalRecordingPayload,
  VocalRecordingDetail,
} from "../types/domain";
import {
  requestDownloadBlob,
  requestJson,
  requestNoContent,
  type DownloadedBlobResult,
} from "./client";

export function fetchHealthStatus(): Promise<HealthStatus> {
  return requestJson<HealthStatus>("/api/health");
}

export function fetchProjects(): Promise<ProjectSummary[]> {
  return requestJson<ProjectSummary[]>("/api/projects");
}

export function createProject(
  payload: CreateProjectPayload,
): Promise<ProjectSummary> {
  return requestJson<ProjectSummary>("/api/projects", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
}

export function fetchProjectDetail(projectId: number): Promise<ProjectDetail> {
  return requestJson<ProjectDetail>(`/api/projects/${projectId}`);
}

export function updateProject(
  projectId: number,
  payload: UpdateProjectPayload,
): Promise<ProjectDetail> {
  return requestJson<ProjectDetail>(`/api/projects/${projectId}`, {
    method: "PATCH",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
}

export function deleteProject(projectId: number): Promise<void> {
  return requestNoContent(`/api/projects/${projectId}`, {
    method: "DELETE",
  });
}

export function uploadVocalRecording(
  projectId: number,
  payload: UploadVocalRecordingPayload,
): Promise<VocalRecordingDetail> {
  const formData = new FormData();
  formData.append("audio_file", payload.audioFile);
  if (payload.title.trim().length > 0) {
    formData.append("title", payload.title.trim());
  }
  if (payload.lyricsFile !== null) {
    formData.append("lyrics_file", payload.lyricsFile);
  } else if (payload.lyricsText !== null) {
    formData.append("lyrics_text", payload.lyricsText);
  }
  return requestJson<VocalRecordingDetail>(`/api/projects/${projectId}/recordings`, {
    method: "POST",
    body: formData,
  });
}

export function updateVocalRecording(
  vocalRecordingId: number,
  payload: UpdateVocalRecordingPayload,
): Promise<VocalRecordingDetail> {
  return requestJson<VocalRecordingDetail>(`/api/recordings/${vocalRecordingId}`, {
    method: "PATCH",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
}

export function deleteVocalRecording(vocalRecordingId: number): Promise<void> {
  return requestNoContent(`/api/recordings/${vocalRecordingId}`, {
    method: "DELETE",
  });
}

export function segmentVocalRecording(
  vocalRecordingId: number,
  payload: SegmentRecordingPayload,
): Promise<SegmentRecordingResult> {
  return requestJson<SegmentRecordingResult>(
    `/api/recordings/${vocalRecordingId}/segment`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
    },
  );
}

export function fetchRecordingSegments(
  vocalRecordingId: number,
): Promise<AudioSegmentSummary[]> {
  return requestJson<AudioSegmentSummary[]>(
    `/api/recordings/${vocalRecordingId}/segments`,
  );
}

export function updateAudioSegment(
  audioSegmentId: number,
  payload: UpdateAudioSegmentPayload,
): Promise<AudioSegmentSummary> {
  return requestJson<AudioSegmentSummary>(`/api/segments/${audioSegmentId}`, {
    method: "PATCH",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
}

export function recomputeSegmentG2P(
  audioSegmentId: number,
): Promise<SegmentG2PResult> {
  return requestJson<SegmentG2PResult>(`/api/segments/${audioSegmentId}/g2p`, {
    method: "POST",
  });
}

export function fetchAlignmentConfiguration(): Promise<AlignmentConfiguration> {
  return requestJson<AlignmentConfiguration>("/api/alignment/configuration");
}

export function fetchSegmentAnnotations(
  audioSegmentId: number,
): Promise<SegmentAnnotations> {
  return requestJson<SegmentAnnotations>(
    `/api/segments/${audioSegmentId}/annotations`,
  );
}

export function saveSegmentAnnotations(
  audioSegmentId: number,
  payload: SaveSegmentAnnotationsPayload,
): Promise<SegmentAnnotations> {
  return requestJson<SegmentAnnotations>(
    `/api/segments/${audioSegmentId}/annotations`,
    {
      method: "PUT",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
    },
  );
}

export function alignSingleSegment(
  audioSegmentId: number,
  payload: AlignSegmentPayload = { recompute_g2p: false },
): Promise<SegmentAlignmentResult> {
  return requestJson<SegmentAlignmentResult>(
    `/api/segments/${audioSegmentId}/align`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
    },
  );
}

export function alignAllRecordingSegments(
  vocalRecordingId: number,
  payload: AlignSegmentPayload = { recompute_g2p: false },
): Promise<RecordingAlignmentResult> {
  return requestJson<RecordingAlignmentResult>(
    `/api/recordings/${vocalRecordingId}/align`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
    },
  );
}

export function fetchProjectExportPreview(
  projectId: number,
  includeAllSegments: boolean,
): Promise<ProjectExportPreview> {
  const queryString = new URLSearchParams({
    include_all_segments: String(includeAllSegments),
  }).toString();
  return requestJson<ProjectExportPreview>(
    `/api/projects/${projectId}/export/preview?${queryString}`,
  );
}

export function downloadProjectExportZip(
  projectId: number,
  payload: ProjectExportPayload,
): Promise<DownloadedBlobResult> {
  return requestDownloadBlob(
    `/api/projects/${projectId}/export`,
    `project_${projectId}_${payload.export_format}_export.zip`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
    },
  );
}
