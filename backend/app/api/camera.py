"""Camera API endpoints"""
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse, Response
import cv2
import io
import numpy as np
from typing import Optional
import logging

from ..core.camera import get_camera, release_camera

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/camera", tags=["camera"])


@router.get("/info")
async def get_camera_info():
    """Get camera information and connection status"""
    camera = get_camera()

    if not camera.is_open:
        camera.open()

    dimensions = camera.get_frame_dimensions()
    has_last_frame = camera.last_frame is not None

    return {
        "device_id": camera.device_id,
        "is_open": camera.is_open,
        "has_cached_frame": has_last_frame,
        "dimensions": {
            "width": dimensions[0] if dimensions else None,
            "height": dimensions[1] if dimensions else None
        } if dimensions else None
    }


@router.get("/capture")
async def capture_frame():
    """Capture a single frame from the camera as JPEG"""
    camera = get_camera()

    frame = camera.capture_frame()
    if frame is None:
        raise HTTPException(status_code=500, detail="Failed to capture frame")

    # Encode frame as JPEG
    _, buffer = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 90])
    io_buf = io.BytesIO(buffer)

    return Response(
        content=io_buf.getvalue(),
        media_type="image/jpeg",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0"
        }
    )


@router.post("/open")
async def open_camera(device_id: int = 0):
    """Open camera device"""
    camera = get_camera(device_id)
    success = camera.open()

    if not success:
        raise HTTPException(status_code=500, detail="Failed to open camera")

    return {"status": "opened", "device_id": device_id}


@router.post("/close")
async def close_camera():
    """Close camera device"""
    release_camera()
    return {"status": "closed"}


@router.post("/resolution")
async def set_resolution(width: int, height: int):
    """Set camera resolution"""
    camera = get_camera()
    success = camera.set_resolution(width, height)

    if not success:
        raise HTTPException(status_code=500, detail="Failed to set resolution")

    return {"width": width, "height": height}
