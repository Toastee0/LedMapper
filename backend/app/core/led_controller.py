"""LED Strip Controller Client

Communicates with ESP32C6 LED controller at 192.168.2.133
"""
import logging
from typing import Optional, Tuple
import aiohttp
from aiohttp import ClientTimeout

logger = logging.getLogger(__name__)


class LEDController:
    """Client for controlling LED strip via ESP32C6 web API"""

    def __init__(self, host: str = "192.168.2.133", port: int = 80):
        self.host = host
        self.port = port
        self.base_url = f"http://{host}:{port}"
        self.timeout = ClientTimeout(total=5.0)

    async def set_single_led(
        self,
        index: int,
        r: int = 255,
        g: int = 255,
        b: int = 255
    ) -> bool:
        """
        Light a single LED at the specified index with RGB color.
        All other LEDs are turned off.

        Args:
            index: LED index (0-based)
            r: Red value (0-255)
            g: Green value (0-255)
            b: Blue value (0-255)

        Returns:
            True if successful, False otherwise
        """
        try:
            url = f"{self.base_url}/led/single"
            params = {
                "index": index,
                "r": r,
                "g": g,
                "b": b
            }

            async with aiohttp.ClientSession(timeout=self.timeout) as session:
                async with session.get(url, params=params) as response:
                    if response.status == 200:
                        data = await response.json()
                        logger.info(f"LED {index} set to RGB({r},{g},{b})")
                        return data.get("success", False)
                    else:
                        logger.error(f"Failed to set LED {index}: HTTP {response.status}")
                        return False
        except Exception as e:
            logger.error(f"Error setting LED {index}: {e}")
            return False

    async def clear_all(self) -> bool:
        """
        Turn off all LEDs.

        Returns:
            True if successful, False otherwise
        """
        try:
            url = f"{self.base_url}/led/clear"

            async with aiohttp.ClientSession(timeout=self.timeout) as session:
                async with session.get(url) as response:
                    if response.status == 200:
                        logger.info("All LEDs cleared")
                        return True
                    else:
                        logger.error(f"Failed to clear LEDs: HTTP {response.status}")
                        return False
        except Exception as e:
            logger.error(f"Error clearing LEDs: {e}")
            return False

    async def test_sequence(
        self,
        count: int = 10,
        delay_ms: int = 200,
        r: int = 255,
        g: int = 255,
        b: int = 255
    ) -> bool:
        """
        Test LEDs by lighting them sequentially.

        Args:
            count: Number of LEDs to test
            delay_ms: Delay between LEDs in milliseconds
            r: Red value (0-255)
            g: Green value (0-255)
            b: Blue value (0-255)

        Returns:
            True if successful, False otherwise
        """
        try:
            url = f"{self.base_url}/led/test"
            params = {
                "count": count,
                "delay": delay_ms,
                "r": r,
                "g": g,
                "b": b
            }

            # Test sequence blocks on ESP32 side, so use longer timeout
            timeout = ClientTimeout(total=max(30, (count * delay_ms / 1000) + 5))

            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(url, params=params) as response:
                    if response.status == 200:
                        data = await response.json()
                        logger.info(f"Test sequence started: {count} LEDs")
                        return data.get("success", False)
                    else:
                        logger.error(f"Failed to start test sequence: HTTP {response.status}")
                        return False
        except Exception as e:
            logger.error(f"Error running test sequence: {e}")
            return False

    async def get_status(self) -> Optional[dict]:
        """
        Get current LED strip status.

        Returns:
            Status dict or None if failed
        """
        try:
            url = f"{self.base_url}/status"

            async with aiohttp.ClientSession(timeout=self.timeout) as session:
                async with session.get(url) as response:
                    if response.status == 200:
                        data = await response.json()
                        return data
                    else:
                        logger.error(f"Failed to get status: HTTP {response.status}")
                        return None
        except Exception as e:
            logger.error(f"Error getting status: {e}")
            return None

    async def set_mode(
        self,
        mode: str,
        color: str = "FF0000",
        speed: int = 50,
        brightness: int = 50
    ) -> bool:
        """
        Set animation mode (original endpoint for manual control).

        Args:
            mode: Animation mode (solid, rainbow, fire, etc.)
            color: Hex color string (e.g., "FF0000" for red)
            speed: Animation speed (1-100)
            brightness: Brightness (1-255)

        Returns:
            True if successful, False otherwise
        """
        try:
            url = f"{self.base_url}/control"
            params = {
                "mode": mode,
                "color": color,
                "speed": speed,
                "brightness": brightness
            }

            async with aiohttp.ClientSession(timeout=self.timeout) as session:
                async with session.get(url, params=params) as response:
                    if response.status == 200:
                        logger.info(f"Mode set to {mode}")
                        return True
                    else:
                        logger.error(f"Failed to set mode: HTTP {response.status}")
                        return False
        except Exception as e:
            logger.error(f"Error setting mode: {e}")
            return False


# Singleton instance
_led_controller: Optional[LEDController] = None


def get_led_controller(host: str = "192.168.2.133", port: int = 80) -> LEDController:
    """Get or create the LED controller singleton instance"""
    global _led_controller

    if _led_controller is None or _led_controller.host != host or _led_controller.port != port:
        _led_controller = LEDController(host, port)

    return _led_controller
