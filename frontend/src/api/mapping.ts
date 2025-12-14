/**
 * LED Mapping API client
 */

const API_BASE = 'http://localhost:8001';

export interface MappingStartRequest {
  start_index: number;
  count: number;
  capture_delay_ms?: number;
  min_brightness?: number;
  r?: number;
  g?: number;
  b?: number;
}

export interface MappingProgress {
  total_leds: number;
  current_index: number;
  mapped_count: number;
  failed_count: number;
  is_running: boolean;
  is_cancelled: boolean;
  progress_percent: number;
}

export interface LEDPosition {
  index: number;
  x: number;
  y: number;
  brightness: number;
}

export interface MappingProgressResponse {
  status: 'idle' | 'running' | 'complete';
  progress: MappingProgress | null;
}

export interface MappingPositionsResponse {
  positions: LEDPosition[];
  count: number;
}

export interface MappingExportResponse {
  success: boolean;
  header: string;
  count: number;
}

/**
 * Start LED auto-mapping process
 */
export async function startMapping(request: MappingStartRequest): Promise<void> {
  const response = await fetch(`${API_BASE}/mapping/start`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(request)
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'Unknown error' }));
    throw new Error(error.detail || 'Failed to start mapping');
  }
}

/**
 * Get current mapping progress
 */
export async function getMappingProgress(): Promise<MappingProgressResponse> {
  const response = await fetch(`${API_BASE}/mapping/progress`);

  if (!response.ok) {
    throw new Error('Failed to get mapping progress');
  }

  return response.json();
}

/**
 * Cancel the current mapping operation
 */
export async function cancelMapping(): Promise<void> {
  const response = await fetch(`${API_BASE}/mapping/cancel`, {
    method: 'POST'
  });

  if (!response.ok) {
    throw new Error('Failed to cancel mapping');
  }
}

/**
 * Get all mapped LED positions
 */
export async function getMappedPositions(): Promise<MappingPositionsResponse> {
  const response = await fetch(`${API_BASE}/mapping/positions`);

  if (!response.ok) {
    throw new Error('Failed to get mapped positions');
  }

  return response.json();
}

/**
 * Export mapped positions as C header file
 */
export async function exportMapping(): Promise<MappingExportResponse> {
  const response = await fetch(`${API_BASE}/mapping/export`, {
    method: 'POST'
  });

  if (!response.ok) {
    throw new Error('Failed to export mapping');
  }

  return response.json();
}

/**
 * Download C header file
 */
export async function downloadMappingHeader(): Promise<void> {
  const data = await exportMapping();

  const blob = new Blob([data.header], { type: 'text/plain' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = `led_position_map_${Date.now()}.h`;
  link.click();
  URL.revokeObjectURL(url);
}

/**
 * Update a single LED position
 */
export async function updatePosition(index: number, x: number, y: number): Promise<void> {
  const response = await fetch(`${API_BASE}/mapping/update_position`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ index, x, y })
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'Unknown error' }));
    throw new Error(error.detail || 'Failed to update position');
  }
}

/**
 * Normalize positions - detect and fix outliers
 */
export async function normalizePositions(): Promise<{ fixed_count: number; outliers: any[] }> {
  const response = await fetch(`${API_BASE}/mapping/normalize`, {
    method: 'POST'
  });

  if (!response.ok) {
    throw new Error('Failed to normalize positions');
  }

  return response.json();
}
