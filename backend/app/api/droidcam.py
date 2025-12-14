"""DroidCam control API endpoints"""
from fastapi import APIRouter
import logging

from ..core.droidcam import get_droidcam_manager

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/droidcam", tags=["droidcam"])


@router.get("/status")
async def get_status():
    """Get DroidCam connection status"""
    manager = get_droidcam_manager()
    is_running = manager.check_status()

    return {
        "is_running": is_running,
        "phone_ip": manager.phone_ip,
        "port": manager.port
    }


@router.post("/start")
async def start_droidcam(phone_ip: str = "192.168.2.39", port: int = 4747):
    """Start DroidCam connection with polling"""
    import asyncio
    manager = get_droidcam_manager(phone_ip, port)

    # Run start in executor to avoid blocking
    loop = asyncio.get_event_loop()

    # Check if port is immediately reachable
    port_reachable = await loop.run_in_executor(None, manager.is_port_reachable, 0.5)

    if port_reachable:
        # Port is reachable, start now
        success = await loop.run_in_executor(None, manager.start)
    else:
        # Port not reachable, start polling
        manager.start_polling()
        success = True

    return {
        "success": success,
        "is_running": manager.is_running,
        "phone_ip": manager.phone_ip,
        "port": manager.port
    }


@router.post("/stop")
async def stop_droidcam():
    """Stop DroidCam connection"""
    manager = get_droidcam_manager()
    success = manager.stop()

    return {
        "success": success,
        "is_running": manager.is_running
    }


@router.post("/restart")
async def restart_droidcam():
    """Restart DroidCam connection"""
    import asyncio
    manager = get_droidcam_manager()

    # Run restart in a background thread to avoid blocking
    loop = asyncio.get_event_loop()
    success = await loop.run_in_executor(None, manager.restart)

    return {
        "success": success,
        "is_running": manager.is_running,
        "phone_ip": manager.phone_ip,
        "port": manager.port
    }
