# LED Mapper Tool

Workshop tool for photographing LED installations and mapping their positions with CUDA-accelerated computer vision.

## Stack

**Backend:**
- FastAPI with uvicorn
- PyTorch 2.9.1 with CUDA 12.8
- OpenCV 4.10.0
- Python 3.12

**Frontend:**
- React 18 + TypeScript
- Vite
- Tailwind CSS
- Zustand

**Hardware:**
- RTX 3090 (24GB VRAM)
- ~9GB VRAM currently available

## Project Structure

```
ai_led_mapper/
├── backend/
│   ├── app/
│   │   ├── api/          # API endpoints
│   │   ├── core/         # CV and ML modules
│   │   ├── models/       # Data models
│   │   └── main.py       # FastAPI application
│   ├── requirements.txt
│   └── run.py            # Development server
├── frontend/
│   ├── src/              # React application
│   ├── package.json
│   └── vite.config.ts
└── venv/                 # Python virtual environment
```

## Setup

### Backend

1. Activate the virtual environment:
```bash
source venv/bin/activate
```

2. Install dependencies (already done):
```bash
cd backend
pip install -r requirements.txt
```

3. Run the backend server:
```bash
python run.py
```

Backend runs on **http://localhost:8001**

Health check: http://localhost:8001/health

### Frontend

1. Load nvm:
```bash
export NVM_DIR="$HOME/.nvm"
[ -s "$NVM_DIR/nvm.sh" ] && \. "$NVM_DIR/nvm.sh"
```

2. Install dependencies (already done):
```bash
cd frontend
npm install
```

3. Run the development server:
```bash
npm run dev
```

Frontend runs on **http://localhost:5173**

## Development Status

Initial setup complete:
- ✓ Backend server with FastAPI + CUDA support
- ✓ PyTorch 2.9.1 with RTX 3090 detected
- ✓ OpenCV 4.10.0 installed
- ✓ Frontend scaffolded with React + Vite + TypeScript
- ✓ Tailwind CSS configured
- ✓ Zustand state management installed

Next steps:
- Implement calibration checkerboard detection
- Integrate SAM 2 for LED detection
- Build canvas UI for image display and LED path building
- Implement grouping and C header export

## Notes

- Backend runs on port **8001** (8000 is in use by other services)
- Frontend CORS configured for localhost:5173
- OpenCV CUDA support currently disabled (can build from source if needed)
- Backend server currently running in background (PID in shell 07e6c8)
