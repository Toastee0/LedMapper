# Camera Integration Module

## Purpose

Capture frames directly into LED Mapper without the phone-transfer-upload dance. Point your phone at the installation, see it live in the browser, click to grab a frame.

## Input Sources

### 1. RTSP/RTMP Streams
For IP cameras, OBS output, or any network video source.

```
rtsp://192.168.1.100:554/stream
rtmp://localhost:1935/live/workshop
```

**Backend handles this** — browsers can't do RTSP natively.

### 2. DroidCam (Android Phone as Webcam)
DroidCam exposes your phone camera as:
- **USB mode:** Shows as V4L2 device (`/dev/video*`)
- **WiFi mode:** HTTP MJPEG stream at `http://<phone-ip>:4747/video`
- **DroidCam client:** Creates virtual webcam device

All three work. WiFi MJPEG is simplest for our use case.

### 3. USB Webcam / V4L2 Device
Direct capture from any `/dev/video*` device.

### 4. Browser WebRTC (getUserMedia)
Fallback for laptops with built-in webcams. Native browser API, no backend needed.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         FRONTEND                                │
│  ┌─────────────┐    ┌─────────────┐    ┌─────────────────────┐ │
│  │ Live Preview│    │ Capture Btn │    │ Frame → LED Mapper  │ │
│  │ <video> tag │    │   [📷]      │    │ (sends to pipeline) │ │
│  └──────▲──────┘    └─────────────┘    └─────────────────────┘ │
│         │                                                       │
│         │ MJPEG / WebSocket / WebRTC                           │
└─────────┼───────────────────────────────────────────────────────┘
          │
┌─────────▼───────────────────────────────────────────────────────┐
│                         BACKEND                                 │
│                                                                 │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │                    CameraManager                         │   │
│  │                                                          │   │
│  │  sources:                                                │   │
│  │    - RTSPSource (ffmpeg subprocess)                     │   │
│  │    - RTMPSource (ffmpeg subprocess)                     │   │
│  │    - DroidCamSource (HTTP MJPEG fetch)                  │   │
│  │    - V4L2Source (OpenCV VideoCapture)                   │   │
│  │                                                          │   │
│  │  outputs:                                                │   │
│  │    - /api/camera/stream → MJPEG over HTTP               │   │
│  │    - /api/camera/frame → Single JPEG capture            │   │
│  │    - WebSocket → Base64 frames for lower latency        │   │
│  └─────────────────────────────────────────────────────────┘   │
│                              │                                  │
│                    ┌─────────▼─────────┐                       │
│                    │   Frame Buffer    │                       │
│                    │   (latest frame)  │                       │
│                    └───────────────────┘                       │
└─────────────────────────────────────────────────────────────────┘
```

---

## Backend Endpoints

### GET /api/camera/sources
List available camera sources.

```json
{
  "sources": [
    {"id": "v4l2-0", "type": "v4l2", "name": "/dev/video0", "status": "available"},
    {"id": "v4l2-2", "type": "v4l2", "name": "/dev/video2", "status": "available"},
    {"id": "droidcam", "type": "droidcam", "name": "DroidCam WiFi", "url": "http://192.168.1.50:4747/video", "status": "connected"},
    {"id": "rtsp-1", "type": "rtsp", "name": "Workshop Cam", "url": "rtsp://192.168.1.100:554/stream", "status": "available"}
  ]
}
```

### POST /api/camera/connect
Connect to a camera source.

```json
{
  "source_id": "droidcam",
  "options": {
    "resolution": [1920, 1080],
    "fps": 30
  }
}
```

### GET /api/camera/stream
Returns MJPEG stream. Browser displays directly in `<img>` tag.

```html
<img src="/api/camera/stream" />
```

### GET /api/camera/frame
Capture single frame, return as JPEG.

```json
{
  "image": "data:image/jpeg;base64,...",
  "timestamp": "2025-12-13T15:42:00Z",
  "resolution": [1920, 1080],
  "source": "droidcam"
}
```

This is the frame that gets sent to the calibration/detection pipeline.

### WebSocket /ws/camera
For lower-latency preview. Streams base64 JPEG frames.

```json
{"type": "frame", "data": "base64...", "timestamp": 1702481520000}
```

---

## DroidCam Integration

### WiFi Mode (Recommended)
1. Install DroidCam on Android phone
2. Connect phone to same network as workstation
3. Open DroidCam app → shows IP and port (default: 4747)
4. LED Mapper backend connects to `http://<phone-ip>:4747/video`

**MJPEG endpoint:** `http://<ip>:4747/mjpegfeed`
**Single frame:** `http://<ip>:4747/shot.jpg`

### USB Mode
1. Connect phone via USB
2. Run DroidCam client on Linux: `droidcam-cli`
3. Creates `/dev/video*` device
4. Backend uses V4L2 capture

### Backend Implementation
```python
import aiohttp

class DroidCamSource:
    def __init__(self, ip: str, port: int = 4747):
        self.base_url = f"http://{ip}:{port}"
        self.mjpeg_url = f"{self.base_url}/mjpegfeed"
        self.frame_url = f"{self.base_url}/shot.jpg"
    
    async def get_frame(self) -> bytes:
        async with aiohttp.ClientSession() as session:
            async with session.get(self.frame_url) as resp:
                return await resp.read()
    
    async def stream_frames(self):
        """Generator yielding MJPEG frames"""
        async with aiohttp.ClientSession() as session:
            async with session.get(self.mjpeg_url) as resp:
                buffer = b""
                async for chunk in resp.content.iter_any():
                    buffer += chunk
                    # Parse MJPEG boundaries
                    while b"\xff\xd8" in buffer and b"\xff\xd9" in buffer:
                        start = buffer.find(b"\xff\xd8")
                        end = buffer.find(b"\xff\xd9", start) + 2
                        if end > start:
                            yield buffer[start:end]
                            buffer = buffer[end:]
```

---

## RTSP/RTMP via FFmpeg

Browsers can't handle RTSP. Backend transcodes to MJPEG.

```python
import subprocess
import asyncio

class RTSPSource:
    def __init__(self, url: str):
        self.url = url
        self.process = None
    
    async def start(self):
        # FFmpeg: RTSP → raw frames → pipe
        self.process = await asyncio.create_subprocess_exec(
            "ffmpeg",
            "-rtsp_transport", "tcp",
            "-i", self.url,
            "-f", "image2pipe",
            "-vcodec", "mjpeg",
            "-q:v", "5",
            "-r", "15",  # 15 fps for preview
            "-",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL
        )
    
    async def read_frame(self) -> bytes:
        # Read JPEG from pipe
        # (simplified — real impl needs JPEG boundary parsing)
        pass
```

---

## V4L2 Direct Capture

For USB webcams or DroidCam USB mode.

```python
import cv2

class V4L2Source:
    def __init__(self, device: str = "/dev/video0"):
        self.device = device
        self.cap = None
    
    def connect(self, width: int = 1920, height: int = 1080):
        self.cap = cv2.VideoCapture(self.device, cv2.CAP_V4L2)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        self.cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*'MJPG'))
    
    def get_frame(self) -> bytes:
        ret, frame = self.cap.read()
        if ret:
            _, jpeg = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 90])
            return jpeg.tobytes()
        return None
    
    def release(self):
        if self.cap:
            self.cap.release()
```

---

## Frontend UI

### Camera Panel (collapsible)
```
┌─────────────────────────────────────────────────────────────────┐
│ 📷 CAMERA                                              [▼ Hide] │
├─────────────────────────────────────────────────────────────────┤
│  Source: [DroidCam WiFi        ▼]  [🔄 Refresh]  [Connect]     │
│                                                                 │
│  ┌───────────────────────────────────────────────────────────┐ │
│  │                                                           │ │
│  │                    LIVE PREVIEW                           │ │
│  │                    (MJPEG stream)                         │ │
│  │                                                           │ │
│  │                                                           │ │
│  └───────────────────────────────────────────────────────────┘ │
│                                                                 │
│  [    📸 CAPTURE FRAME    ]        Resolution: 1920x1080       │
│                                    Latency: 45ms               │
└─────────────────────────────────────────────────────────────────┘
```

### Workflow
1. Open Camera panel
2. Select source from dropdown (auto-discovers available sources)
3. Click Connect → live preview appears
4. Position phone/camera to frame installation + checkerboard
5. Click **Capture Frame**
6. Frame sent directly to calibration pipeline
7. Camera panel collapses, main canvas shows captured image

---

## Auto-Discovery

### V4L2 Devices
```python
import glob

def discover_v4l2():
    devices = []
    for dev in glob.glob("/dev/video*"):
        try:
            cap = cv2.VideoCapture(dev)
            if cap.isOpened():
                devices.append({"type": "v4l2", "path": dev})
                cap.release()
        except:
            pass
    return devices
```

### DroidCam
Check known ports on local subnet:
```python
import socket
import asyncio

async def discover_droidcam(subnet: str = "192.168.1"):
    found = []
    for i in range(1, 255):
        ip = f"{subnet}.{i}"
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(ip, 4747),
                timeout=0.1
            )
            writer.close()
            found.append({"type": "droidcam", "ip": ip, "port": 4747})
        except:
            pass
    return found
```

Or just let user enter the IP shown in DroidCam app.

---

## Configuration File

Save camera sources for quick reconnection:

```json
{
  "cameras": [
    {
      "id": "phone",
      "name": "Workshop Phone",
      "type": "droidcam",
      "ip": "192.168.1.50",
      "port": 4747,
      "default": true
    },
    {
      "id": "ceiling",
      "name": "Ceiling Cam",
      "type": "rtsp",
      "url": "rtsp://192.168.1.100:554/stream"
    },
    {
      "id": "usb",
      "name": "USB Webcam",
      "type": "v4l2",
      "device": "/dev/video0"
    }
  ]
}
```

---

## Dependencies

### Python Backend
```
aiohttp          # DroidCam HTTP fetch
opencv-python    # V4L2 capture, frame encoding
ffmpeg           # System package for RTSP/RTMP
```

### System
```bash
# FFmpeg for stream transcoding
sudo apt install ffmpeg

# V4L2 utils for debugging
sudo apt install v4l-utils

# List video devices
v4l2-ctl --list-devices
```

---

## Implementation Priority

### Phase 1: DroidCam WiFi
- Simplest integration
- Most likely use case (phone in hand, pointing at workbench)
- Just HTTP MJPEG fetch

### Phase 2: V4L2
- USB webcams
- DroidCam USB mode
- Any Linux-compatible camera

### Phase 3: RTSP/RTMP
- IP cameras
- OBS output
- More complex (FFmpeg subprocess management)

---

## Notes

- DroidCam free version has watermark — DroidCam Pro ($5) removes it
- Phone should be on same network as workstation for WiFi mode
- Consider adding "capture with countdown" for hands-free operation
- Future: QR code display for easy phone connection setup
- Future: Multiple camera views for complex installations
