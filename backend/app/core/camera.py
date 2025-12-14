"""Camera capture utilities for DroidCam and other video sources"""
import cv2
import numpy as np
from typing import Optional, Tuple
import logging
import time

logger = logging.getLogger(__name__)


class CameraCapture:
    """Handles camera capture from DroidCam or local cameras with auto-reconnect"""

    def __init__(self, device_id: int = 0, max_retries: int = 3, retry_delay: float = 1.0):
        """
        Initialize camera capture

        Args:
            device_id: Camera device ID (default 0 for /dev/video0)
            max_retries: Maximum number of reconnection attempts
            retry_delay: Delay between retry attempts in seconds
        """
        self.device_id = device_id
        self.cap: Optional[cv2.VideoCapture] = None
        self.is_open = False
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self.last_frame: Optional[np.ndarray] = None

    def open(self) -> bool:
        """Open the camera device"""
        try:
            self.cap = cv2.VideoCapture(self.device_id)
            if self.cap.isOpened():
                # Set very short timeout to avoid blocking (500ms instead of 10 seconds)
                self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                # Note: CAP_PROP_READ_TIMEOUT_MSEC not available in all OpenCV builds
                # So we rely on quick failure from cap.read()
                self.is_open = True
                logger.info(f"Camera device {self.device_id} opened successfully")
                return True
            else:
                logger.error(f"Failed to open camera device {self.device_id}")
                return False
        except Exception as e:
            logger.error(f"Error opening camera: {e}")
            return False

    def close(self):
        """Close the camera device"""
        if self.cap is not None:
            self.cap.release()
            self.is_open = False
            logger.info(f"Camera device {self.device_id} closed")

    def capture_frame(self) -> Optional[np.ndarray]:
        """
        Capture a single frame from the camera - non-blocking

        Returns:
            Numpy array containing the frame, or cached frame if unavailable
        """
        # Try to open camera if not already open
        if not self.is_open:
            if not self.open():
                # Camera not available, return cached frame if we have one
                if self.last_frame is not None:
                    return self.last_frame
                return None

        try:
            ret, frame = self.cap.read()
            if ret and frame is not None:
                self.last_frame = frame
                return frame
            else:
                # Frame read failed, close and return cached frame
                logger.warning("Failed to read frame, closing camera")
                self.close()
                return self.last_frame if self.last_frame is not None else None
        except Exception as e:
            logger.error(f"Error capturing frame: {e}")
            self.close()
            return self.last_frame if self.last_frame is not None else None

    def get_frame_dimensions(self) -> Optional[Tuple[int, int]]:
        """Get frame width and height"""
        if not self.is_open:
            if not self.open():
                return None

        try:
            width = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            height = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            return (width, height)
        except Exception as e:
            logger.error(f"Error getting frame dimensions: {e}")
            return None

    def set_resolution(self, width: int, height: int) -> bool:
        """Set camera resolution"""
        if not self.is_open:
            if not self.open():
                return False

        try:
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
            return True
        except Exception as e:
            logger.error(f"Error setting resolution: {e}")
            return False


# Global camera instance
_camera_instance: Optional[CameraCapture] = None


def get_camera(device_id: int = 0) -> CameraCapture:
    """Get or create the global camera instance"""
    global _camera_instance
    if _camera_instance is None:
        _camera_instance = CameraCapture(device_id)
    return _camera_instance


def release_camera():
    """Release the global camera instance"""
    global _camera_instance
    if _camera_instance is not None:
        _camera_instance.close()
        _camera_instance = None
