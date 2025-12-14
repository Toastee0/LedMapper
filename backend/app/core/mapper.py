"""LED Auto-Mapping Service

Automatically maps LED positions by lighting them one at a time
and detecting their position in the camera frame.
"""
import asyncio
import logging
from typing import List, Dict, Optional, Tuple
import numpy as np
import cv2

from .camera import get_camera
from .led_controller import get_led_controller

logger = logging.getLogger(__name__)


class LEDPosition:
    """Represents a detected LED position"""

    def __init__(self, index: int, x: float, y: float, brightness: float):
        self.index = index
        self.x = x
        self.y = y
        self.brightness = brightness

    def to_dict(self) -> dict:
        return {
            "index": self.index,
            "x": self.x,
            "y": self.y,
            "brightness": self.brightness
        }


class MappingProgress:
    """Tracks progress of LED mapping operation"""

    def __init__(self, total_leds: int):
        self.total_leds = total_leds
        self.current_index = 0
        self.positions: List[LEDPosition] = []
        self.failed_indices: List[int] = []
        self.is_running = False
        self.is_cancelled = False

    def to_dict(self) -> dict:
        return {
            "total_leds": self.total_leds,
            "current_index": self.current_index,
            "mapped_count": len(self.positions),
            "failed_count": len(self.failed_indices),
            "is_running": self.is_running,
            "is_cancelled": self.is_cancelled,
            "progress_percent": (self.current_index / self.total_leds * 100) if self.total_leds > 0 else 0
        }


class LEDMapper:
    """Auto-mapping service for LED positions"""

    def __init__(self):
        self.camera = get_camera()
        self.led_controller = get_led_controller()
        self.progress: Optional[MappingProgress] = None
        self.reference_frame: Optional[np.ndarray] = None  # Store frame for overlay visualization

    async def detect_brightest_spot(
        self,
        frame: np.ndarray,
        min_brightness: int = 200
    ) -> Optional[Tuple[float, float, float, float]]:
        """
        Detect the brightest spot in the frame with blob analysis.

        Args:
            frame: Input frame (BGR format)
            min_brightness: Minimum brightness threshold (0-255)

        Returns:
            Tuple of (x, y, brightness, compactness) or None if no bright spot found
            compactness: measure of how tight the blob is (higher = more compact)
        """
        if frame is None or frame.size == 0:
            return None

        # Convert to grayscale
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        # Apply Gaussian blur to reduce noise
        blurred = cv2.GaussianBlur(gray, (5, 5), 0)

        # Find the maximum brightness value and its location
        min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(blurred)

        if max_val < min_brightness:
            logger.warning(f"Brightest spot too dim: {max_val} < {min_brightness}")
            return None

        # Create binary mask of bright regions
        _, binary = cv2.threshold(blurred, int(max_val * 0.7), 255, cv2.THRESH_BINARY)

        # Find contours to analyze blob shape
        contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        compactness = 1.0
        if contours:
            # Find the contour containing the brightest point
            for contour in contours:
                if cv2.pointPolygonTest(contour, max_loc, False) >= 0:
                    # Calculate compactness: circularity metric
                    area = cv2.contourArea(contour)
                    perimeter = cv2.arcLength(contour, True)
                    if perimeter > 0:
                        # Compactness = 4π × area / perimeter²
                        # Perfect circle = 1.0, less compact shapes < 1.0
                        compactness = (4 * np.pi * area) / (perimeter ** 2)
                    break

        x, y = max_loc
        brightness = float(max_val)

        logger.info(f"Detected spot at ({x}, {y}) brightness={brightness:.0f} compactness={compactness:.3f}")

        return (float(x), float(y), brightness, compactness)

    async def map_single_led(
        self,
        index: int,
        capture_delay_ms: int = 100,
        min_brightness: int = 200,
        r: int = 255,
        g: int = 255,
        b: int = 255
    ) -> Optional[LEDPosition]:
        """
        Map a single LED position using dual-pass capture.

        Pass 1: Dim LED (25% brightness) for precise position (less bloom)
        Pass 2: Bright LED (100% brightness) for confidence check

        Merge centroids weighted by blob compactness.

        Args:
            index: LED index to map
            capture_delay_ms: Delay after turning on LED before capture
            min_brightness: Minimum brightness threshold for detection
            r, g, b: RGB color values for the LED

        Returns:
            LEDPosition if successful, None otherwise
        """
        try:
            # Pass 1: Dim capture for position accuracy
            dim_r, dim_g, dim_b = int(r * 0.25), int(g * 0.25), int(b * 0.25)

            success = await self.led_controller.set_single_led(index, dim_r, dim_g, dim_b)
            if not success:
                logger.error(f"Failed to turn on LED {index} (dim)")
                return None

            await asyncio.sleep(capture_delay_ms / 1000.0)
            frame_dim = self.camera.capture_frame()

            if frame_dim is None:
                logger.error(f"Failed to capture dim frame for LED {index}")
                return None

            result_dim = await self.detect_brightest_spot(frame_dim, int(min_brightness * 0.5))

            # Pass 2: Bright capture for confidence
            success = await self.led_controller.set_single_led(index, r, g, b)
            if not success:
                logger.error(f"Failed to turn on LED {index} (bright)")
                return None

            await asyncio.sleep(capture_delay_ms / 1000.0)
            frame_bright = self.camera.capture_frame()

            if frame_bright is None:
                logger.error(f"Failed to capture bright frame for LED {index}")
                return None

            result_bright = await self.detect_brightest_spot(frame_bright, min_brightness)

            # Merge results
            if result_dim is None and result_bright is None:
                logger.warning(f"No detection in either pass for LED {index}")
                return None

            # If only one pass detected, use that
            if result_dim is None:
                x, y, brightness, compactness = result_bright
                logger.info(f"LED {index}: bright-only detection")
            elif result_bright is None:
                x, y, brightness, compactness = result_dim
                logger.info(f"LED {index}: dim-only detection")
            else:
                # Both passes detected - merge weighted by compactness
                x_dim, y_dim, bright_dim, comp_dim = result_dim
                x_bright, y_bright, bright_bright, comp_bright = result_bright

                # Higher compactness = more weight (more trustworthy position)
                total_weight = comp_dim + comp_bright

                x = (x_dim * comp_dim + x_bright * comp_bright) / total_weight
                y = (y_dim * comp_dim + y_bright * comp_bright) / total_weight
                brightness = max(bright_dim, bright_bright)
                compactness = max(comp_dim, comp_bright)

                distance = np.sqrt((x_dim - x_bright)**2 + (y_dim - y_bright)**2)
                logger.info(
                    f"LED {index}: merged position, "
                    f"dim_comp={comp_dim:.3f}, bright_comp={comp_bright:.3f}, "
                    f"distance={distance:.1f}px"
                )

            return LEDPosition(index, x, y, brightness)

        except Exception as e:
            logger.error(f"Error mapping LED {index}: {e}")
            return None

    async def map_leds(
        self,
        start_index: int = 0,
        count: int = 10,
        capture_delay_ms: int = 100,
        min_brightness: int = 200,
        r: int = 255,
        g: int = 255,
        b: int = 255
    ) -> MappingProgress:
        """
        Map multiple LED positions automatically.

        Args:
            start_index: First LED index to map
            count: Number of LEDs to map
            capture_delay_ms: Delay after turning on LED before capture
            min_brightness: Minimum brightness threshold
            r, g, b: RGB color for LEDs

        Returns:
            MappingProgress object with results
        """
        # Initialize progress tracker
        self.progress = MappingProgress(count)
        self.progress.is_running = True

        logger.info(f"Starting LED mapping: {count} LEDs from index {start_index}")

        try:
            # Ensure camera is open
            if not self.camera.is_open:
                self.camera.open()

            # Clear all LEDs before starting
            await self.led_controller.clear_all()
            await asyncio.sleep(0.5)  # Wait for LEDs to turn off

            # Capture reference frame for overlay visualization
            self.reference_frame = self.camera.capture_frame()
            if self.reference_frame is not None:
                logger.info(f"Captured reference frame: {self.reference_frame.shape}")
            else:
                logger.warning("Failed to capture reference frame")

            # Map each LED
            for i in range(count):
                if self.progress.is_cancelled:
                    logger.info("Mapping cancelled by user")
                    break

                led_index = start_index + i
                self.progress.current_index = i + 1

                logger.info(f"Mapping LED {led_index} ({i + 1}/{count})")

                # Map the LED
                position = await self.map_single_led(
                    led_index,
                    capture_delay_ms,
                    min_brightness,
                    r, g, b
                )

                if position:
                    self.progress.positions.append(position)
                    logger.info(f"LED {led_index} mapped to ({position.x}, {position.y})")
                else:
                    self.progress.failed_indices.append(led_index)
                    logger.warning(f"Failed to map LED {led_index}")

            # Clear all LEDs when done
            await self.led_controller.clear_all()

        except Exception as e:
            logger.error(f"Error during LED mapping: {e}")
        finally:
            self.progress.is_running = False

        logger.info(
            f"Mapping complete: {len(self.progress.positions)}/{count} LEDs mapped, "
            f"{len(self.progress.failed_indices)} failed"
        )

        return self.progress

    def cancel_mapping(self):
        """Cancel the current mapping operation"""
        if self.progress and self.progress.is_running:
            self.progress.is_cancelled = True
            logger.info("Mapping cancellation requested")

    def get_progress(self) -> Optional[Dict]:
        """Get current mapping progress"""
        if self.progress is None:
            return None
        return self.progress.to_dict()

    def get_positions(self) -> List[Dict]:
        """Get all mapped LED positions"""
        if self.progress is None:
            return []
        return [pos.to_dict() for pos in self.progress.positions]

    def update_position(self, index: int, x: float, y: float) -> bool:
        """
        Update a specific LED position.

        Args:
            index: LED index to update
            x: New x coordinate
            y: New y coordinate

        Returns:
            True if successful, False otherwise
        """
        if self.progress is None or not self.progress.positions:
            return False

        # Find the position with this index
        for pos in self.progress.positions:
            if pos.index == index:
                pos.x = x
                pos.y = y
                logger.info(f"Updated LED {index} position to ({x:.1f}, {y:.1f})")
                return True

        logger.warning(f"LED {index} not found in positions")
        return False

    def normalize_positions(self) -> Dict:
        """
        Detect and fix outlier positions using neighboring LEDs.

        Uses distance-based outlier detection: if a LED is much farther from its neighbors
        than the median distance, interpolate its position from neighbors.

        Returns:
            Dict with 'fixed_count' and 'outliers' list
        """
        if self.progress is None or len(self.progress.positions) < 3:
            return {"fixed_count": 0, "outliers": []}

        positions = self.progress.positions
        n = len(positions)
        outliers = []

        # Calculate distances between consecutive LEDs
        distances = []
        for i in range(n - 1):
            dx = positions[i + 1].x - positions[i].x
            dy = positions[i + 1].y - positions[i].y
            dist = np.sqrt(dx**2 + dy**2)
            distances.append(dist)

        # Calculate median and threshold for outliers
        median_dist = np.median(distances)
        threshold = median_dist * 3.0  # 3x median is outlier

        logger.info(f"Median inter-LED distance: {median_dist:.1f}px, outlier threshold: {threshold:.1f}px")

        # Check each LED (except first and last)
        for i in range(1, n - 1):
            dist_prev = distances[i - 1]
            dist_next = distances[i]

            # If both neighbors are far away, this is likely an outlier
            if dist_prev > threshold or dist_next > threshold:
                # Interpolate from neighbors
                prev_pos = positions[i - 1]
                next_pos = positions[i + 1]

                old_x, old_y = positions[i].x, positions[i].y
                new_x = (prev_pos.x + next_pos.x) / 2.0
                new_y = (prev_pos.y + next_pos.y) / 2.0

                positions[i].x = new_x
                positions[i].y = new_y

                outliers.append({
                    "index": positions[i].index,
                    "old": {"x": old_x, "y": old_y},
                    "new": {"x": new_x, "y": new_y},
                    "distance_moved": np.sqrt((new_x - old_x)**2 + (new_y - old_y)**2)
                })

                logger.info(
                    f"Fixed outlier LED {positions[i].index}: "
                    f"({old_x:.1f}, {old_y:.1f}) -> ({new_x:.1f}, {new_y:.1f})"
                )

        # Special case: check first LED (index 0)
        if n > 2 and distances[0] > threshold:
            # Extrapolate from LED 1 and 2
            dx = positions[2].x - positions[1].x
            dy = positions[2].y - positions[1].y

            old_x, old_y = positions[0].x, positions[0].y
            new_x = positions[1].x - dx
            new_y = positions[1].y - dy

            positions[0].x = new_x
            positions[0].y = new_y

            outliers.append({
                "index": positions[0].index,
                "old": {"x": old_x, "y": old_y},
                "new": {"x": new_x, "y": new_y},
                "distance_moved": np.sqrt((new_x - old_x)**2 + (new_y - old_y)**2)
            })

            logger.info(
                f"Fixed outlier LED {positions[0].index} (first): "
                f"({old_x:.1f}, {old_y:.1f}) -> ({new_x:.1f}, {new_y:.1f})"
            )

        # Special case: check last LED
        if n > 2 and distances[-1] > threshold:
            # Extrapolate from second-to-last and third-to-last
            dx = positions[-2].x - positions[-3].x
            dy = positions[-2].y - positions[-3].y

            old_x, old_y = positions[-1].x, positions[-1].y
            new_x = positions[-2].x + dx
            new_y = positions[-2].y + dy

            positions[-1].x = new_x
            positions[-1].y = new_y

            outliers.append({
                "index": positions[-1].index,
                "old": {"x": old_x, "y": old_y},
                "new": {"x": new_x, "y": new_y},
                "distance_moved": np.sqrt((new_x - old_x)**2 + (new_y - old_y)**2)
            })

            logger.info(
                f"Fixed outlier LED {positions[-1].index} (last): "
                f"({old_x:.1f}, {old_y:.1f}) -> ({new_x:.1f}, {new_y:.1f})"
            )

        return {"fixed_count": len(outliers), "outliers": outliers}


# Singleton instance
_mapper: Optional[LEDMapper] = None


def get_mapper() -> LEDMapper:
    """Get or create the LED mapper singleton instance"""
    global _mapper

    if _mapper is None:
        _mapper = LEDMapper()

    return _mapper
