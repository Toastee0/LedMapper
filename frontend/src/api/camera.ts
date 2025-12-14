/**
 * Camera API client
 */

const API_BASE = 'http://localhost:8001';

export interface CameraInfo {
  device_id: number;
  is_open: boolean;
  has_cached_frame: boolean;
  dimensions: {
    width: number;
    height: number;
  } | null;
}

/**
 * Get camera information
 */
export async function getCameraInfo(): Promise<CameraInfo> {
  const response = await fetch(`${API_BASE}/camera/info`);
  if (!response.ok) {
    throw new Error('Failed to get camera info');
  }
  return response.json();
}

/**
 * Get camera frame URL (for live preview)
 */
export function getCameraFrameUrl(): string {
  // Add timestamp to prevent caching
  return `${API_BASE}/camera/capture?t=${Date.now()}`;
}

/**
 * Capture a single frame and return as blob
 */
export async function captureFrame(): Promise<Blob> {
  const response = await fetch(`${API_BASE}/camera/capture`);
  if (!response.ok) {
    throw new Error('Failed to capture frame');
  }
  return response.blob();
}

/**
 * Open camera device
 */
export async function openCamera(deviceId = 0): Promise<void> {
  const response = await fetch(`${API_BASE}/camera/open?device_id=${deviceId}`, {
    method: 'POST',
  });
  if (!response.ok) {
    throw new Error('Failed to open camera');
  }
}

/**
 * Close camera device
 */
export async function closeCamera(): Promise<void> {
  const response = await fetch(`${API_BASE}/camera/close`, {
    method: 'POST',
  });
  if (!response.ok) {
    throw new Error('Failed to close camera');
  }
}

/**
 * Set camera resolution
 */
export async function setResolution(width: number, height: number): Promise<void> {
  const response = await fetch(
    `${API_BASE}/camera/resolution?width=${width}&height=${height}`,
    { method: 'POST' }
  );
  if (!response.ok) {
    throw new Error('Failed to set resolution');
  }
}
