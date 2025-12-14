"""LED Controller API endpoints"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
import logging

from ..core.led_controller import get_led_controller

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/led", tags=["led"])


class LEDSingleRequest(BaseModel):
    """Request to light a single LED"""
    index: int
    r: int = 255
    g: int = 255
    b: int = 255


class LEDTestRequest(BaseModel):
    """Request to test LED sequence"""
    count: int = 10
    delay_ms: int = 200
    r: int = 255
    g: int = 255
    b: int = 255


class LEDModeRequest(BaseModel):
    """Request to set animation mode"""
    mode: str
    color: str = "FF0000"
    speed: int = 50
    brightness: int = 50


@router.post("/single")
async def set_single_led(request: LEDSingleRequest):
    """
    Light a single LED at the specified index.
    All other LEDs are turned off.
    """
    controller = get_led_controller()
    success = await controller.set_single_led(
        request.index,
        request.r,
        request.g,
        request.b
    )

    if not success:
        raise HTTPException(status_code=500, detail="Failed to control LED")

    return {
        "success": True,
        "index": request.index,
        "r": request.r,
        "g": request.g,
        "b": request.b
    }


@router.post("/clear")
async def clear_all_leds():
    """Turn off all LEDs"""
    controller = get_led_controller()
    success = await controller.clear_all()

    if not success:
        raise HTTPException(status_code=500, detail="Failed to clear LEDs")

    return {"success": True, "message": "All LEDs cleared"}


@router.post("/test")
async def test_led_sequence(request: LEDTestRequest):
    """
    Test LEDs by lighting them sequentially.
    Note: This blocks on the ESP32 side during the test.
    """
    controller = get_led_controller()
    success = await controller.test_sequence(
        request.count,
        request.delay_ms,
        request.r,
        request.g,
        request.b
    )

    if not success:
        raise HTTPException(status_code=500, detail="Failed to start test sequence")

    return {
        "success": True,
        "message": f"Testing {request.count} LEDs",
        "count": request.count,
        "delay_ms": request.delay_ms
    }


@router.get("/status")
async def get_led_status():
    """Get current LED strip status from ESP32"""
    controller = get_led_controller()
    status = await controller.get_status()

    if status is None:
        raise HTTPException(status_code=500, detail="Failed to get LED status")

    return status


@router.post("/mode")
async def set_animation_mode(request: LEDModeRequest):
    """
    Set LED strip animation mode.
    This is the original control method for manual animation control.
    """
    controller = get_led_controller()
    success = await controller.set_mode(
        request.mode,
        request.color,
        request.speed,
        request.brightness
    )

    if not success:
        raise HTTPException(status_code=500, detail="Failed to set mode")

    return {
        "success": True,
        "mode": request.mode,
        "color": request.color,
        "speed": request.speed,
        "brightness": request.brightness
    }
