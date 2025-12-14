"""LED Mapper FastAPI Application"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import torch
import cv2
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logging.getLogger("app.core.mapper").setLevel(logging.INFO)
logging.getLogger("app.core.led_controller").setLevel(logging.INFO)

from .api.camera import router as camera_router
from .api.droidcam import router as droidcam_router
from .api.led import router as led_router
from .api.mapping import router as mapping_router

app = FastAPI(
    title="LED Mapper API",
    description="Backend for LED installation mapping tool",
    version="0.1.0"
)

# Include routers
app.include_router(camera_router)
app.include_router(droidcam_router)
app.include_router(led_router)
app.include_router(mapping_router)

# CORS middleware for frontend communication
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],  # Vite default port
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def startup_event():
    """Initialize GPU and check CUDA availability on startup"""
    cuda_available = torch.cuda.is_available()
    if cuda_available:
        device_name = torch.cuda.get_device_name(0)
        print(f"CUDA available: {device_name}")
        print(f"PyTorch version: {torch.__version__}")
        print(f"CUDA version: {torch.version.cuda}")
    else:
        print("WARNING: CUDA not available, using CPU")

    # Check OpenCV CUDA support
    opencv_cuda = cv2.cuda.getCudaEnabledDeviceCount() > 0
    print(f"OpenCV CUDA support: {opencv_cuda}")
    print(f"OpenCV version: {cv2.__version__}")


@app.get("/")
async def root():
    """Root endpoint"""
    return {"message": "LED Mapper API", "version": "0.1.0"}


@app.get("/health")
async def health_check():
    """Health check endpoint with system info"""
    cuda_available = torch.cuda.is_available()
    opencv_cuda = cv2.cuda.getCudaEnabledDeviceCount() > 0

    gpu_info = {}
    if cuda_available:
        gpu_info = {
            "device_name": torch.cuda.get_device_name(0),
            "memory_allocated": torch.cuda.memory_allocated(0),
            "memory_reserved": torch.cuda.memory_reserved(0),
        }

    return {
        "status": "healthy",
        "cuda_available": cuda_available,
        "opencv_cuda": opencv_cuda,
        "pytorch_version": torch.__version__,
        "opencv_version": cv2.__version__,
        "gpu_info": gpu_info if cuda_available else None
    }
