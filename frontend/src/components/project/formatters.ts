export function formatDurationSeconds(durationSeconds: number): string {
  const totalSeconds = Math.max(0, durationSeconds);
  const minutes = Math.floor(totalSeconds / 60);
  const remainingSeconds = totalSeconds - minutes * 60;
  if (minutes === 0) {
    return `${remainingSeconds.toFixed(2)}s`;
  }
  const paddedSeconds = remainingSeconds.toFixed(1).padStart(4, "0");
  return `${minutes}m ${paddedSeconds}s`;
}

export function formatFileSizeBytes(fileSizeBytes: number): string {
  if (fileSizeBytes < 1024) {
    return `${fileSizeBytes} B`;
  }
  const kilobytes = fileSizeBytes / 1024;
  if (kilobytes < 1024) {
    return `${kilobytes.toFixed(1)} KB`;
  }
  const megabytes = kilobytes / 1024;
  return `${megabytes.toFixed(2)} MB`;
}

export function formatChannelCount(channelCount: number): string {
  if (channelCount === 1) {
    return "Mono";
  }
  if (channelCount === 2) {
    return "Stereo";
  }
  return `${channelCount} ch`;
}

export function formatIsoTimestamp(timestampString: string): string {
  const parsedDate = new Date(timestampString);
  if (Number.isNaN(parsedDate.getTime())) {
    return timestampString;
  }
  return parsedDate.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}
