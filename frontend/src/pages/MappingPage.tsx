import { useState, useEffect, useRef } from 'react';
import { CameraPreview } from '../components/CameraPreview';
import {
  startMapping,
  getMappingProgress,
  cancelMapping,
  getMappedPositions,
  downloadMappingHeader,
  updatePosition,
  normalizePositions,
  type MappingProgress,
  type LEDPosition
} from '../api/mapping';
import { getDroidCamStatus, startDroidCam, stopDroidCam, restartDroidCam } from '../api/droidcam';

export function MappingPage() {
  // Mapping configuration
  const [startIndex, setStartIndex] = useState(0);
  const [ledCount, setLedCount] = useState(10);
  const [captureDelay, setCaptureDelay] = useState(100);
  const [minBrightness, setMinBrightness] = useState(200);

  // Mapping state
  const [progress, setProgress] = useState<MappingProgress | null>(null);
  const [isRunning, setIsRunning] = useState(false);
  const [positions, setPositions] = useState<LEDPosition[]>([]);
  const [error, setError] = useState<string | null>(null);

  // Interactive overlay state
  const [showOverlay, setShowOverlay] = useState(false);
  const [draggingIndex, setDraggingIndex] = useState<number | null>(null);
  const overlayImageRef = useRef<HTMLImageElement>(null);

  // DroidCam connection state
  const [isReconnecting, setIsReconnecting] = useState(false);
  const [cameraConnected, setCameraConnected] = useState(false);
  const [autoConnect, setAutoConnect] = useState(false);

  // Poll for progress updates when mapping is running
  useEffect(() => {
    if (!isRunning) return;

    const interval = setInterval(async () => {
      try {
        const response = await getMappingProgress();
        if (response.progress) {
          setProgress(response.progress);
          setIsRunning(response.progress.is_running);

          // If mapping completed, fetch positions
          if (!response.progress.is_running && response.status === 'complete') {
            const positionsData = await getMappedPositions();
            setPositions(positionsData.positions);
          }
        }
      } catch (err) {
        console.error('Failed to get progress:', err);
      }
    }, 500); // Poll every 500ms

    return () => clearInterval(interval);
  }, [isRunning]);

  // Poll for camera status
  useEffect(() => {
    const checkStatus = async () => {
      try {
        const status = await getDroidCamStatus();
        setCameraConnected(status.is_running);
      } catch (err) {
        console.error('Failed to get camera status:', err);
      }
    };

    // Check immediately
    checkStatus();

    // Poll every 2 seconds
    const interval = setInterval(checkStatus, 2000);
    return () => clearInterval(interval);
  }, []);

  // Auto-connect when enabled
  useEffect(() => {
    const tryAutoConnect = async () => {
      if (autoConnect && !cameraConnected && !isReconnecting) {
        setIsReconnecting(true);
        setError(null);
        try {
          await startDroidCam();
          await new Promise(resolve => setTimeout(resolve, 1000));
        } catch (err) {
          console.error('Auto-connect failed:', err);
        } finally {
          setIsReconnecting(false);
        }
      }
    };

    tryAutoConnect();
  }, [autoConnect, cameraConnected, isReconnecting]);

  const handleStartMapping = async () => {
    try {
      setError(null);
      await startMapping({
        start_index: startIndex,
        count: ledCount,
        capture_delay_ms: captureDelay,
        min_brightness: minBrightness,
        r: 255,
        g: 255,
        b: 255
      });
      setIsRunning(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to start mapping');
    }
  };

  const handleCancelMapping = async () => {
    try {
      await cancelMapping();
      setIsRunning(false);
    } catch (err) {
      console.error('Failed to cancel mapping:', err);
    }
  };

  const handleExport = async () => {
    try {
      await downloadMappingHeader();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to export mapping');
    }
  };

  const handleViewPlot = (withStats: boolean = false) => {
    const statsParam = withStats ? '?stats=true' : '';
    window.open(`http://localhost:8001/mapping/plot${statsParam}`, '_blank');
  };

  const handleViewOverlay = () => {
    window.open('http://localhost:8001/mapping/overlay', '_blank');
  };

  const handleToggleInteractiveOverlay = () => {
    setShowOverlay(!showOverlay);
  };

  const handleMouseDown = (e: React.MouseEvent, index: number) => {
    e.preventDefault();
    setDraggingIndex(index);
  };

  const handleMouseMove = (e: React.MouseEvent<HTMLDivElement>) => {
    if (draggingIndex === null || !overlayImageRef.current) return;

    const rect = overlayImageRef.current.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;

    // Update position locally for immediate feedback
    setPositions(prev => prev.map(pos =>
      pos.index === draggingIndex ? { ...pos, x, y } : pos
    ));
  };

  const handleMouseUp = async () => {
    if (draggingIndex === null) return;

    // Find the updated position
    const updatedPos = positions.find(p => p.index === draggingIndex);
    if (updatedPos) {
      try {
        // Send update to backend
        await updatePosition(updatedPos.index, updatedPos.x, updatedPos.y);
      } catch (err) {
        console.error('Failed to update position:', err);
        setError(err instanceof Error ? err.message : 'Failed to update position');
      }
    }

    setDraggingIndex(null);
  };

  const handleNormalize = async () => {
    try {
      setError(null);
      const result = await normalizePositions();

      if (result.fixed_count > 0) {
        // Refresh positions from backend
        const positionsData = await getMappedPositions();
        setPositions(positionsData.positions);
        alert(`Fixed ${result.fixed_count} outlier(s):\n${result.outliers.map(o =>
          `LED ${o.index}: moved ${o.distance_moved.toFixed(1)}px`
        ).join('\n')}`);
      } else {
        alert('No outliers detected. All positions look good!');
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to normalize positions');
    }
  };

  const handleConnect = async () => {
    setIsReconnecting(true);
    setError(null);
    try {
      await startDroidCam();
      await new Promise(resolve => setTimeout(resolve, 1000));
    } catch (err) {
      console.error('Failed to connect DroidCam:', err);
      setError('Failed to connect DroidCam');
    } finally {
      setIsReconnecting(false);
    }
  };

  const handleDisconnect = async () => {
    setError(null);
    try {
      await stopDroidCam();
      setCameraConnected(false);
    } catch (err) {
      console.error('Failed to disconnect DroidCam:', err);
      setError('Failed to disconnect DroidCam');
    }
  };

  const handleReconnect = async () => {
    setIsReconnecting(true);
    setError(null);
    try {
      await restartDroidCam();
      await new Promise(resolve => setTimeout(resolve, 1000));
    } catch (err) {
      console.error('Failed to reconnect DroidCam:', err);
      setError('Failed to reconnect DroidCam');
    } finally {
      setIsReconnecting(false);
    }
  };

  return (
    <div className="min-h-screen bg-gray-900 p-8">
      <div className="max-w-7xl mx-auto">
        <header className="mb-8">
          <h1 className="text-4xl font-bold text-white mb-2">LED Auto-Mapper</h1>
          <p className="text-gray-400">
            Automatically map LED positions by lighting them one at a time
          </p>
        </header>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
          {/* Left Column: Camera Preview */}
          <div>
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-2xl font-semibold text-white">Live Preview</h2>
              <div className="flex items-center gap-3">
                {positions.length > 0 && (
                  <button
                    onClick={handleToggleInteractiveOverlay}
                    className={`px-4 py-2 rounded-lg font-semibold transition-colors ${
                      showOverlay
                        ? 'bg-orange-600 hover:bg-orange-700 text-white'
                        : 'bg-blue-600 hover:bg-blue-700 text-white'
                    }`}
                  >
                    {showOverlay ? 'Hide Overlay' : 'Edit Positions'}
                  </button>
                )}

                {/* Camera Controls */}
                <div className="flex items-center gap-2 px-3 py-2 bg-gray-800 rounded-lg border border-gray-700">
                  <div className="flex items-center gap-2">
                    <div className={`w-2 h-2 rounded-full ${cameraConnected ? 'bg-green-500' : 'bg-red-500'}`} />
                    <span className="text-sm text-gray-300">
                      {cameraConnected ? 'Connected' : 'Disconnected'}
                    </span>
                  </div>

                  <div className="h-4 w-px bg-gray-600 mx-1" />

                  {cameraConnected ? (
                    <button
                      onClick={handleDisconnect}
                      className="px-2 py-1 text-xs bg-red-600 hover:bg-red-700 text-white rounded transition-colors"
                    >
                      Disconnect
                    </button>
                  ) : (
                    <button
                      onClick={handleConnect}
                      disabled={isReconnecting}
                      className="px-2 py-1 text-xs bg-green-600 hover:bg-green-700 disabled:bg-gray-700 disabled:cursor-not-allowed text-white rounded transition-colors"
                    >
                      {isReconnecting ? 'Connecting...' : 'Connect'}
                    </button>
                  )}

                  <label className="flex items-center gap-1 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={autoConnect}
                      onChange={(e) => setAutoConnect(e.target.checked)}
                      className="w-3 h-3 rounded border-gray-600 bg-gray-700 text-blue-600 focus:ring-blue-500 focus:ring-offset-gray-800"
                    />
                    <span className="text-xs text-gray-400">Auto</span>
                  </label>
                </div>
              </div>
            </div>

            {!showOverlay ? (
              <CameraPreview refreshRate={100} />
            ) : (
              <div
                className="relative bg-gray-800 rounded-lg overflow-hidden cursor-crosshair"
                onMouseMove={handleMouseMove}
                onMouseUp={handleMouseUp}
                onMouseLeave={handleMouseUp}
              >
                <img
                  ref={overlayImageRef}
                  src={`http://localhost:8001/mapping/overlay?t=${Date.now()}`}
                  alt="LED positions overlay"
                  className="w-full h-auto pointer-events-none select-none"
                />
                <svg className="absolute inset-0 pointer-events-none" style={{ width: '100%', height: '100%' }}>
                  {positions.map((pos) => (
                    <g key={pos.index} style={{ pointerEvents: 'auto' }}>
                      <circle
                        cx={pos.x}
                        cy={pos.y}
                        r={15}
                        className={`transition-all ${
                          draggingIndex === pos.index
                            ? 'fill-yellow-400 stroke-yellow-600'
                            : 'fill-blue-500 fill-opacity-50 stroke-blue-600 hover:fill-blue-400'
                        } stroke-2 cursor-grab active:cursor-grabbing`}
                        onMouseDown={(e) => handleMouseDown(e, pos.index)}
                      />
                      <text
                        x={pos.x}
                        y={pos.y}
                        className="fill-white text-xs font-bold pointer-events-none select-none"
                        textAnchor="middle"
                        dominantBaseline="middle"
                      >
                        {pos.index}
                      </text>
                    </g>
                  ))}
                </svg>
                <div className="absolute top-2 left-2 px-3 py-1 bg-black/70 text-white text-sm rounded">
                  {draggingIndex !== null ? `Dragging LED ${draggingIndex}` : 'Click and drag LEDs to adjust'}
                </div>
              </div>
            )}

            {/* Mapped Positions Visualization */}
            {positions.length > 0 && (
              <div className="mt-4 p-4 bg-gray-800 rounded-lg">
                <h3 className="text-lg font-semibold text-white mb-2">
                  Mapped Positions ({positions.length} LEDs)
                </h3>
                <div className="max-h-64 overflow-y-auto">
                  <table className="w-full text-sm text-gray-300">
                    <thead className="text-xs uppercase bg-gray-700 sticky top-0">
                      <tr>
                        <th className="px-3 py-2">LED</th>
                        <th className="px-3 py-2">X</th>
                        <th className="px-3 py-2">Y</th>
                        <th className="px-3 py-2">Brightness</th>
                      </tr>
                    </thead>
                    <tbody>
                      {positions.map((pos) => (
                        <tr key={pos.index} className="border-b border-gray-700">
                          <td className="px-3 py-2 text-center">{pos.index}</td>
                          <td className="px-3 py-2 text-center">{pos.x.toFixed(1)}</td>
                          <td className="px-3 py-2 text-center">{pos.y.toFixed(1)}</td>
                          <td className="px-3 py-2 text-center">{pos.brightness.toFixed(0)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>

          {/* Right Column: Configuration and Control */}
          <div>
            <div className="mb-4">
              <h2 className="text-2xl font-semibold text-white">Configuration</h2>
            </div>

            {/* Configuration Form */}
            <div className="bg-gray-800 rounded-lg p-6 mb-6">
              <div className="space-y-4">
                <div>
                  <label className="block text-sm font-medium text-gray-300 mb-2">
                    Start LED Index
                  </label>
                  <input
                    type="number"
                    value={startIndex}
                    onChange={(e) => setStartIndex(parseInt(e.target.value) || 0)}
                    disabled={isRunning}
                    className="w-full px-4 py-2 bg-gray-700 text-white rounded border border-gray-600 focus:border-blue-500 focus:outline-none disabled:opacity-50"
                    min="0"
                  />
                </div>

                <div>
                  <label className="block text-sm font-medium text-gray-300 mb-2">
                    Number of LEDs
                  </label>
                  <input
                    type="number"
                    value={ledCount}
                    onChange={(e) => setLedCount(parseInt(e.target.value) || 10)}
                    disabled={isRunning}
                    className="w-full px-4 py-2 bg-gray-700 text-white rounded border border-gray-600 focus:border-blue-500 focus:outline-none disabled:opacity-50"
                    min="1"
                    max="1024"
                  />
                </div>

                <div>
                  <label className="block text-sm font-medium text-gray-300 mb-2">
                    Capture Delay (ms)
                  </label>
                  <input
                    type="number"
                    value={captureDelay}
                    onChange={(e) => setCaptureDelay(parseInt(e.target.value) || 100)}
                    disabled={isRunning}
                    className="w-full px-4 py-2 bg-gray-700 text-white rounded border border-gray-600 focus:border-blue-500 focus:outline-none disabled:opacity-50"
                    min="10"
                    max="5000"
                  />
                  <p className="text-xs text-gray-500 mt-1">
                    Time to wait after turning on LED before capture
                  </p>
                </div>

                <div>
                  <label className="block text-sm font-medium text-gray-300 mb-2">
                    Min Brightness Threshold
                  </label>
                  <input
                    type="number"
                    value={minBrightness}
                    onChange={(e) => setMinBrightness(parseInt(e.target.value) || 200)}
                    disabled={isRunning}
                    className="w-full px-4 py-2 bg-gray-700 text-white rounded border border-gray-600 focus:border-blue-500 focus:outline-none disabled:opacity-50"
                    min="0"
                    max="255"
                  />
                  <p className="text-xs text-gray-500 mt-1">
                    Minimum brightness to detect LED (0-255)
                  </p>
                </div>
              </div>
            </div>

            {/* Progress Indicator */}
            {progress && (
              <div className="bg-gray-800 rounded-lg p-6 mb-6">
                <h3 className="text-lg font-semibold text-white mb-4">Progress</h3>

                {/* Progress Bar */}
                <div className="mb-4">
                  <div className="flex justify-between text-sm text-gray-400 mb-2">
                    <span>
                      LED {progress.current_index} / {progress.total_leds}
                    </span>
                    <span>{progress.progress_percent.toFixed(0)}%</span>
                  </div>
                  <div className="w-full bg-gray-700 rounded-full h-4 overflow-hidden">
                    <div
                      className="bg-blue-600 h-4 transition-all duration-300"
                      style={{ width: `${progress.progress_percent}%` }}
                    />
                  </div>
                </div>

                {/* Stats */}
                <div className="grid grid-cols-2 gap-4 text-sm">
                  <div>
                    <span className="text-gray-400">Mapped:</span>
                    <span className="ml-2 text-green-400 font-semibold">
                      {progress.mapped_count}
                    </span>
                  </div>
                  <div>
                    <span className="text-gray-400">Failed:</span>
                    <span className="ml-2 text-red-400 font-semibold">
                      {progress.failed_count}
                    </span>
                  </div>
                </div>

                {/* Status */}
                <div className="mt-4 text-sm">
                  <span className="text-gray-400">Status: </span>
                  <span className={isRunning ? 'text-blue-400' : 'text-green-400'}>
                    {isRunning ? 'Running...' : 'Complete'}
                  </span>
                </div>
              </div>
            )}

            {/* Error Display */}
            {error && (
              <div className="bg-red-900 border border-red-700 rounded-lg p-4 mb-6">
                <p className="text-red-200">{error}</p>
              </div>
            )}

            {/* Control Buttons */}
            <div className="space-y-3">
              {!isRunning ? (
                <button
                  onClick={handleStartMapping}
                  className="w-full bg-blue-600 hover:bg-blue-700 text-white font-semibold py-3 px-6 rounded-lg transition-colors"
                >
                  Start Auto-Mapping
                </button>
              ) : (
                <button
                  onClick={handleCancelMapping}
                  className="w-full bg-red-600 hover:bg-red-700 text-white font-semibold py-3 px-6 rounded-lg transition-colors"
                >
                  Cancel Mapping
                </button>
              )}

              <button
                onClick={handleExport}
                disabled={positions.length === 0}
                className="w-full bg-green-600 hover:bg-green-700 disabled:bg-gray-600 disabled:cursor-not-allowed text-white font-semibold py-3 px-6 rounded-lg transition-colors"
              >
                Export C Header ({positions.length} LEDs)
              </button>

              <button
                onClick={handleNormalize}
                disabled={positions.length === 0}
                className="w-full bg-yellow-600 hover:bg-yellow-700 disabled:bg-gray-600 disabled:cursor-not-allowed text-white font-semibold py-3 px-6 rounded-lg transition-colors"
              >
                Auto-Fix Outliers
              </button>

              <button
                onClick={handleViewOverlay}
                disabled={positions.length === 0}
                className="w-full bg-cyan-600 hover:bg-cyan-700 disabled:bg-gray-600 disabled:cursor-not-allowed text-white font-semibold py-3 px-6 rounded-lg transition-colors"
              >
                View Camera Overlay
              </button>

              <button
                onClick={() => handleViewPlot(false)}
                disabled={positions.length === 0}
                className="w-full bg-purple-600 hover:bg-purple-700 disabled:bg-gray-600 disabled:cursor-not-allowed text-white font-semibold py-3 px-6 rounded-lg transition-colors"
              >
                View Position Plot
              </button>

              <button
                onClick={() => handleViewPlot(true)}
                disabled={positions.length === 0}
                className="w-full bg-indigo-600 hover:bg-indigo-700 disabled:bg-gray-600 disabled:cursor-not-allowed text-white font-semibold py-3 px-6 rounded-lg transition-colors"
              >
                View Plot + Stats
              </button>
            </div>
          </div>
        </div>

        {/* Instructions */}
        <div className="mt-8 p-6 bg-gray-800 rounded-lg border border-gray-700">
          <h3 className="text-lg font-semibold text-white mb-3">How It Works</h3>
          <ol className="list-decimal list-inside space-y-2 text-gray-300">
            <li>
              Ensure DroidCam is connected and the LED strip is powered at 192.168.2.133
            </li>
            <li>Configure the LED range you want to map (start index and count)</li>
            <li>
              Click "Start Auto-Mapping" - each LED will light up one at a time while the
              camera detects its position
            </li>
            <li>Watch the live preview to see LEDs lighting up as they're mapped</li>
            <li>When complete, export the position data as a C header file</li>
            <li>Use the exported file in your LED animation code for spatial effects</li>
          </ol>
        </div>
      </div>
    </div>
  );
}
