import { useEffect, useRef, useState } from 'react';
import { getCameraFrameUrl, getCameraInfo } from '../api/camera';

interface CameraPreviewProps {
  refreshRate?: number; // milliseconds between frame updates
}

export function CameraPreview({ refreshRate = 100 }: CameraPreviewProps) {
  const [frameUrl, setFrameUrl] = useState<string>('');
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [dimensions, setDimensions] = useState<{ width: number; height: number } | null>(null);
  const [isConnected, setIsConnected] = useState(false);
  const [usingCachedFrame, setUsingCachedFrame] = useState(false);
  const intervalRef = useRef<number | null>(null);
  const statusIntervalRef = useRef<number | null>(null);

  useEffect(() => {
    // Poll camera status periodically
    const updateStatus = async () => {
      try {
        const info = await getCameraInfo();
        if (info.dimensions) {
          setDimensions(info.dimensions);
        }
        setIsConnected(info.is_open);
        setUsingCachedFrame(!info.is_open && info.has_cached_frame);
        setIsLoading(false);
        setError(null);
      } catch (err: any) {
        setError(err.message);
        setIsConnected(false);
        setIsLoading(false);
      }
    };

    // Initial status check
    updateStatus();

    // Poll status every 2 seconds
    statusIntervalRef.current = window.setInterval(updateStatus, 2000);

    // Start refreshing frames
    const updateFrame = () => {
      setFrameUrl(getCameraFrameUrl());
    };

    updateFrame(); // Initial frame
    intervalRef.current = window.setInterval(updateFrame, refreshRate);

    return () => {
      if (intervalRef.current) {
        clearInterval(intervalRef.current);
      }
      if (statusIntervalRef.current) {
        clearInterval(statusIntervalRef.current);
      }
    };
  }, [refreshRate]);

  if (isLoading) {
    return (
      <div className="flex items-center justify-center p-8 bg-gray-800 rounded-lg">
        <p className="text-gray-400">Loading camera...</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex items-center justify-center p-8 bg-red-900/20 border border-red-500 rounded-lg">
        <p className="text-red-400">Camera error: {error}</p>
      </div>
    );
  }

  return (
    <div className="space-y-2">
      {/* Warning banner when disconnected */}
      {!isConnected && (
        <div className="bg-yellow-900/50 border border-yellow-600 rounded-lg p-3">
          <div className="flex items-start gap-2">
            <svg className="w-5 h-5 text-yellow-400 flex-shrink-0 mt-0.5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
            </svg>
            <div className="flex-1">
              <p className="text-yellow-200 font-semibold text-sm">Camera Not Connected</p>
              <p className="text-yellow-300 text-xs mt-1">
                {usingCachedFrame
                  ? 'Showing cached frame. Connection lost - check if DroidCam is running on your phone.'
                  : 'No camera feed. Please ensure DroidCam app is open on your phone (192.168.2.39:4747) and click Reconnect.'}
              </p>
            </div>
          </div>
        </div>
      )}

      <div className="relative bg-gray-800 rounded-lg overflow-hidden">
        <img
          src={frameUrl}
          alt="Camera preview"
          className="w-full h-auto"
          onError={() => setError('Failed to load frame')}
        />

        {/* Connection status indicator */}
        <div className="absolute top-2 right-2 px-2 py-1 bg-black/60 text-white text-xs rounded flex items-center gap-2">
          <div className={`w-2 h-2 rounded-full ${
            isConnected ? 'bg-green-500 animate-pulse' :
            usingCachedFrame ? 'bg-yellow-500' :
            'bg-red-500'
          }`}></div>
          <span>
            {isConnected ? 'Connected' :
             usingCachedFrame ? 'Cached' :
             'Disconnected'}
          </span>
        </div>

        {/* Dimensions overlay */}
        {dimensions && (
          <div className="absolute bottom-2 right-2 px-2 py-1 bg-black/60 text-white text-xs rounded">
            {dimensions.width} × {dimensions.height}
          </div>
        )}
      </div>
    </div>
  );
}
