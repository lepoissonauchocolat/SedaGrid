import type { AudioVariant, SpectrogramRenderParameters } from "../types/domain";

interface FastApiErrorBody {
  detail?: string | Array<{ msg?: string }>;
}

export class ApiRequestError extends Error {
  public readonly statusCode: number;

  public constructor(message: string, statusCode: number) {
    super(message);
    this.name = "ApiRequestError";
    this.statusCode = statusCode;
  }
}

async function parseErrorMessage(response: Response): Promise<string> {
  try {
    const errorPayload = (await response.json()) as FastApiErrorBody;
    if (typeof errorPayload.detail === "string" && errorPayload.detail.trim().length > 0) {
      return errorPayload.detail;
    }
    if (Array.isArray(errorPayload.detail) && errorPayload.detail.length > 0) {
      const firstValidationMessage = errorPayload.detail[0]?.msg;
      if (firstValidationMessage) {
        return firstValidationMessage;
      }
    }
  } catch {
    return `Request failed with HTTP status ${response.status}.`;
  }
  return `Request failed with HTTP status ${response.status}.`;
}

export async function requestJson<ResponseType>(
  endpointPath: string,
  requestInit?: RequestInit,
): Promise<ResponseType> {
  const response = await fetch(endpointPath, requestInit);
  if (!response.ok) {
    const errorMessage = await parseErrorMessage(response);
    throw new ApiRequestError(errorMessage, response.status);
  }
  return (await response.json()) as ResponseType;
}

export async function requestNoContent(
  endpointPath: string,
  requestInit?: RequestInit,
): Promise<void> {
  const response = await fetch(endpointPath, requestInit);
  if (!response.ok) {
    const errorMessage = await parseErrorMessage(response);
    throw new ApiRequestError(errorMessage, response.status);
  }
}

export function buildRecordingAudioUrl(
  vocalRecordingId: number,
  variant: AudioVariant = "normalized",
): string {
  return `/api/recordings/${vocalRecordingId}/audio?variant=${variant}`;
}

export function buildAudioSegmentStreamUrl(audioSegmentId: number): string {
  return `/api/segments/${audioSegmentId}/audio`;
}

export function buildSegmentSpectrogramUrl(
  audioSegmentId: number,
  parameters: SpectrogramRenderParameters,
): string {
  const searchParameters = new URLSearchParams({
    fft_window_size: String(parameters.fftWindowSize),
    hop_length_samples: String(parameters.hopLengthSamples),
    dynamic_range_decibels: String(parameters.dynamicRangeDecibels),
    maximum_frequency_hertz: String(parameters.maximumFrequencyHertz),
    color_map: parameters.colorMap,
  });
  return `/api/segments/${audioSegmentId}/spectrogram?${searchParameters.toString()}`;
}
