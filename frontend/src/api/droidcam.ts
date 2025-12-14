/**
 * DroidCam API client
 */

const API_BASE = 'http://localhost:8001';

export interface DroidCamStatus {
  is_running: boolean;
  phone_ip: string;
  port: number;
}

/**
 * Get DroidCam connection status
 */
export async function getDroidCamStatus(): Promise<DroidCamStatus> {
  const response = await fetch(`${API_BASE}/droidcam/status`);
  if (!response.ok) {
    throw new Error('Failed to get DroidCam status');
  }
  return response.json();
}

/**
 * Start DroidCam connection
 */
export async function startDroidCam(phoneIp = '192.168.2.39', port = 4747): Promise<void> {
  const response = await fetch(
    `${API_BASE}/droidcam/start?phone_ip=${phoneIp}&port=${port}`,
    { method: 'POST' }
  );
  if (!response.ok) {
    throw new Error('Failed to start DroidCam');
  }
}

/**
 * Stop DroidCam connection
 */
export async function stopDroidCam(): Promise<void> {
  const response = await fetch(`${API_BASE}/droidcam/stop`, { method: 'POST' });
  if (!response.ok) {
    throw new Error('Failed to stop DroidCam');
  }
}

/**
 * Restart DroidCam connection
 */
export async function restartDroidCam(): Promise<void> {
  const response = await fetch(`${API_BASE}/droidcam/restart`, { method: 'POST' });
  if (!response.ok) {
    throw new Error('Failed to restart DroidCam');
  }
}
