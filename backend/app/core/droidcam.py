"""DroidCam connection manager with auto-restart capability"""
import subprocess
import logging
import signal
import os
import time
import socket
import threading
from typing import Optional

logger = logging.getLogger(__name__)


class DroidCamManager:
    """Manages DroidCam CLI connection with auto-restart"""

    def __init__(self, phone_ip: str = "192.168.2.39", port: int = 4747):
        """
        Initialize DroidCam manager

        Args:
            phone_ip: IP address of the phone running DroidCam
            port: Port number for DroidCam (default 4747)
        """
        self.phone_ip = phone_ip
        self.port = port
        self.process: Optional[subprocess.Popen] = None
        self.is_running = False
        self.polling_thread: Optional[threading.Thread] = None
        self.should_poll = False

    def start(self) -> bool:
        """
        Start DroidCam CLI connection

        Returns:
            True if started successfully, False otherwise
        """
        if self.is_running and self.process:
            logger.warning("DroidCam already running")
            return True

        try:
            # Stop any polling that might be active
            self.stop_polling()

            # Force kill any existing droidcam-cli processes first
            subprocess.run(["pkill", "-9", "droidcam-cli"], check=False)

            # Small delay to ensure process is fully terminated
            time.sleep(0.5)

            # Start droidcam-cli in background with stdout/stderr redirected to DEVNULL
            # This prevents blocking if the connection fails
            self.process = subprocess.Popen(
                ["droidcam-cli", self.phone_ip, str(self.port)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True  # Fully detach from parent
            )

            # Give it a moment to start, but don't wait for connection
            time.sleep(0.2)

            # Check if process is still alive (didn't immediately crash)
            if self.process.poll() is None:
                self.is_running = True
                logger.info(f"DroidCam process started: {self.phone_ip}:{self.port}")
                return True
            else:
                logger.error("DroidCam process crashed immediately")
                self.is_running = False
                return False

        except Exception as e:
            logger.error(f"Failed to start DroidCam: {e}")
            self.is_running = False
            return False

    def stop(self) -> bool:
        """
        Stop DroidCam CLI connection and any polling

        Returns:
            True if stopped successfully, False otherwise
        """
        try:
            # Stop polling first
            self.stop_polling()

            if self.process:
                try:
                    # Terminate the process
                    self.process.terminate()
                    self.process.wait(timeout=2)
                except Exception as e:
                    logger.warning(f"Failed to terminate process: {e}")
                    try:
                        self.process.kill()
                    except:
                        pass
                self.process = None

            # Force kill all droidcam-cli processes with -9
            subprocess.run(["pkill", "-9", "droidcam-cli"], check=False)

            self.is_running = False
            logger.info("DroidCam force killed")
            return True

        except Exception as e:
            logger.error(f"Failed to stop DroidCam: {e}")
            return False

    def restart(self) -> bool:
        """
        Restart DroidCam connection.
        Stops current connection and starts polling for camera availability.

        Returns:
            True (starts polling in background)
        """
        logger.info("Restarting DroidCam...")
        self.stop()

        # Wait for process to fully terminate
        time.sleep(0.5)

        # Check if camera is immediately available
        if self.is_port_reachable():
            logger.info("Camera port is immediately reachable, connecting now")
            return self.start()
        else:
            # Start polling for camera to become available
            logger.info("Camera not ready, starting polling...")
            self.start_polling()
            return True

    def check_status(self) -> bool:
        """
        Check if DroidCam process is still running

        Returns:
            True if running, False otherwise
        """
        try:
            result = subprocess.run(
                ["pgrep", "-f", "droidcam-cli"],
                capture_output=True,
                text=True
            )
            is_alive = result.returncode == 0
            self.is_running = is_alive
            return is_alive
        except Exception as e:
            logger.error(f"Failed to check DroidCam status: {e}")
            self.is_running = False
            return False

    def is_port_reachable(self, timeout: float = 1.0) -> bool:
        """
        Check if DroidCam port is reachable on the phone

        Args:
            timeout: Connection timeout in seconds

        Returns:
            True if port is reachable, False otherwise
        """
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(timeout)
            result = sock.connect_ex((self.phone_ip, self.port))
            sock.close()
            return result == 0
        except Exception as e:
            logger.debug(f"Port check failed: {e}")
            return False

    def _polling_loop(self):
        """Background thread that polls for camera availability and auto-connects"""
        logger.info("DroidCam polling started")

        while self.should_poll:
            # If not running, check if port is reachable
            if not self.is_running:
                if self.is_port_reachable():
                    logger.info(f"DroidCam port {self.phone_ip}:{self.port} is reachable, attempting connection...")
                    success = self.start()
                    if success:
                        logger.info("DroidCam connected successfully via polling")
                        self.should_poll = False
                        break
                    else:
                        logger.warning("Connection attempt failed, will retry in 5s")
                else:
                    logger.debug(f"DroidCam port {self.phone_ip}:{self.port} not reachable, will retry in 5s")

            # Wait 5 seconds before next poll
            time.sleep(5)

        logger.info("DroidCam polling stopped")

    def start_polling(self):
        """Start background polling for camera availability"""
        if self.polling_thread and self.polling_thread.is_alive():
            logger.warning("Polling already active")
            return

        self.should_poll = True
        self.polling_thread = threading.Thread(target=self._polling_loop, daemon=True)
        self.polling_thread.start()
        logger.info("Started DroidCam polling thread")

    def stop_polling(self):
        """Stop background polling"""
        self.should_poll = False
        if self.polling_thread:
            self.polling_thread.join(timeout=1)
        logger.info("Stopped DroidCam polling thread")


# Global DroidCam manager instance
_droidcam_manager: Optional[DroidCamManager] = None


def get_droidcam_manager(phone_ip: str = "192.168.2.39", port: int = 4747) -> DroidCamManager:
    """Get or create the global DroidCam manager instance"""
    global _droidcam_manager
    if _droidcam_manager is None:
        _droidcam_manager = DroidCamManager(phone_ip, port)
    return _droidcam_manager
