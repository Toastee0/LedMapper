# LED Mapper Tool

## Philosophy

Build it right. Ship it fast. Hardware is not a constraint.

This is a workshop tool for one user (you) on a god-tier Linux box with:
- Bandwidth faster than an industrial facility deserves
- An RTX 3090 waiting to be useful
- No patience for half-measures

If a library solves the problem, use it. 50MB? Load it. CUDA acceleration? Send it. Real-time ML inference? The 3090 is bored.

## What This Tool Does

1. Photograph your LED installation — LEDs on, calibration checkerboard in frame
2. Tool auto-detects checkerboard → perspective correction + real-world scale
3. Tool detects LED hotspots via CV (or ML if we want to get fancy)
4. Click detected LEDs in chain order to define path
5. Group LEDs, assign IDs
6. Export C header

## Tech Stack

### Hardware
- **GPU:** RTX 3090 24GB VRAM
- **Storage:** 2TB local, dev cluster via 2.5Gbps link
- **Constraints:** None. Send it.

### Frontend
- **Framework:** React 18 + TypeScript
- **Build:** Vite
- **State:** Zustand
- **Styling:** Tailwind CSS
- **Canvas:** HTML5 Canvas for display layer
- **Comms:** REST for requests, WebSocket for real-time detection preview

### Backend (FastAPI + Python)
- **Framework:** FastAPI with uvicorn
- **CV:** OpenCV with CUDA backend
- **ML Runtime:** PyTorch 2.x with CUDA 12.x

### ML Models

**Calibration: OpenCV CUDA**
- `findChessboardCorners()` — checkerboard detection
- `getPerspectiveTransform()` / `warpPerspective()` — perspective correction
- Runs on GPU, sub-second for high-res images

**LED Detection: Segment Anything Model (SAM 2)**
- Zero training required
- Auto-mask mode finds all distinct objects/regions
- Filter masks by: brightness, circularity, size, aspect ratio
- Centroid of filtered masks = LED positions
- ~200ms inference on 3090

**Fallback: YOLO Fine-tune**
If SAM struggles with glass/brass/reflection chaos:
- YOLOv8-nano or YOLOv11-nano
- Fine-tune on 50-100 labeled images of your installations
- Label with Roboflow or Label Studio (afternoon of work)
- Train: ~1 hour on 3090
- Inference: <5ms per image

**Optional: Vision LLM**
If you want to get weird:
- Qwen2-VL or LLaVA 1.6 (fits in 24GB quantized)
- Prompt: "Return JSON coordinates of all visible LEDs"
- Slower but handles edge cases classical CV can't

### Architecture Diagram

```
┌─────────────────────────────────────────────────────────────┐
│                      FRONTEND (React)                       │
│   Image upload, canvas display, path building, grouping     │
└─────────────────────────┬───────────────────────────────────┘
                          │ REST / WebSocket
┌─────────────────────────▼───────────────────────────────────┐
│                  BACKEND (FastAPI + Python)                 │
│                                                             │
│  ┌─────────────────┐  ┌─────────────────┐  ┌─────────────┐ │
│  │  Calibration    │  │  LED Detection  │  │   Export    │ │
│  │  OpenCV CUDA    │  │  SAM 2          │  │   C header  │ │
│  │  checkerboard   │  │  (or YOLO)      │  │   JSON      │ │
│  └─────────────────┘  └─────────────────┘  └─────────────┘ │
│                              │                              │
│                    ┌─────────▼─────────┐                    │
│                    │   RTX 3090 24GB   │                    │
│                    │   CUDA 12.x       │                    │
│                    │   PyTorch 2.x     │                    │
│                    └───────────────────┘                    │
└─────────────────────────────────────────────────────────────┘
```

---

## Calibration Checkerboard

**Spec:** A4 paper, 7×9 grid, 25mm squares, 48 internal corners.

**Orientation marker:** Filled circle in bottom-right white square (breaks rotational symmetry).

**Detection pipeline:**
```python
gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
found, corners = cv2.findChessboardCorners(gray, (6, 8), None)
if found:
    corners = cv2.cornerSubPix(gray, corners, (11,11), (-1,-1), criteria)
    # Known: 6x8 internal corners, 25mm spacing
    # Build destination points for top-down view
    # getPerspectiveTransform() → homography matrix
    # warpPerspective() → corrected image
    # Scale: pixels per 25mm now known
```

**Fallback:** User clicks two known points, enters distance. Tool calculates scale without perspective correction. Good enough for flat-ish installations.

---

## LED Detection Pipeline

### Overview
SAM 2 (Segment Anything Model) does the heavy lifting. No training required, handles arbitrary LED installations out of the box.

### Step 1: Load Image & Correct Perspective
```python
# If checkerboard detected, warp to top-down view
if calibration.homography is not None:
    img = cv2.warpPerspective(img, calibration.homography, (w, h))
```

### Step 2: Run SAM Auto-Mask
```python
from segment_anything import sam_model_registry, SamAutomaticMaskGenerator

sam = sam_model_registry["vit_h"](checkpoint="sam_vit_h_4b8939.pth")
sam.to(device="cuda")

mask_generator = SamAutomaticMaskGenerator(
    model=sam,
    points_per_side=32,           # Dense sampling for small LEDs
    pred_iou_thresh=0.86,
    stability_score_thresh=0.92,
    min_mask_region_area=10,      # Don't miss tiny LEDs
)

masks = mask_generator.generate(img)
# Returns list of dicts with 'segmentation', 'area', 'bbox', etc.
```

### Step 3: Filter Masks for LED Candidates
```python
led_candidates = []

for mask in masks:
    segmentation = mask['segmentation']
    area = mask['area']
    
    # Size filter (LEDs are small, reject huge regions)
    if area < min_area or area > max_area:
        continue
    
    # Brightness filter (LEDs are bright)
    masked_pixels = img[segmentation]
    mean_brightness = np.mean(masked_pixels)
    if mean_brightness < brightness_threshold:
        continue
    
    # Circularity filter (LEDs are roughly circular hotspots)
    contours, _ = cv2.findContours(
        segmentation.astype(np.uint8), 
        cv2.RETR_EXTERNAL, 
        cv2.CHAIN_APPROX_SIMPLE
    )
    if contours:
        perimeter = cv2.arcLength(contours[0], True)
        circularity = 4 * np.pi * area / (perimeter ** 2) if perimeter > 0 else 0
        if circularity < 0.3:  # Not circular enough
            continue
    
    # Calculate centroid
    M = cv2.moments(segmentation.astype(np.uint8))
    if M["m00"] > 0:
        cx = M["m10"] / M["m00"]
        cy = M["m01"] / M["m00"]
        
        led_candidates.append({
            "x": cx,
            "y": cy,
            "area": area,
            "brightness": mean_brightness,
            "circularity": circularity
        })
```

### Step 4: Return Candidates
```json
{
  "candidates": [
    {"id": 0, "x": 142.3, "y": 89.7, "area": 45, "brightness": 0.92},
    {"id": 1, "x": 149.1, "y": 91.2, "area": 52, "brightness": 0.88},
    ...
  ],
  "detection_time_ms": 187,
  "model": "sam_vit_h"
}
```

### Tuning Parameters (Exposed to UI)
- `min_area` / `max_area` — size range for valid LEDs
- `brightness_threshold` — minimum brightness to qualify
- `circularity_threshold` — how round must the blob be
- User adjusts sliders, backend re-filters (fast, no re-inference needed)

### Fallback: YOLO
If SAM detection rate is <90% on your installations:
1. Export missed detections as training data
2. Label with Roboflow (~2 hours for 100 images)
3. Fine-tune YOLOv8-nano (1 hour on 3090)
4. Add YOLO endpoint, switch frontend to use it
5. Inference drops to <5ms

---

## User Interaction

### Canvas Layers (bottom to top)
1. **Image:** Perspective-corrected photo
2. **Detection overlay:** Candidate LEDs as hollow circles
3. **Path overlay:** Lines connecting assigned LEDs
4. **UI elements:** Selection highlights, group colors, index labels

### Workflow

**Phase 1: Import & Calibrate**
- Drag-drop image
- Auto-detect checkerboard (or manual two-point calibration)
- Display corrected image

**Phase 2: Detect LEDs**
- Select color mode (red/green/blue/white/custom)
- Adjust threshold slider if needed
- Detected candidates appear as yellow hollow circles
- Status bar: "Detected 147 LED candidates"

**Phase 3: Build Path**
- Click near a candidate → snaps to nearest unassigned LED
- LED turns green (assigned), gets index number
- Line drawn from previous LED
- Continue clicking in chain order
- Undo: Ctrl+Z removes last assignment
- Skip: If LED not detected, click empty space → manual point (red, marked as "inferred")

**Phase 4: Group & Label**
- Shift+click two LEDs → select range between them
- Or click+drag to lasso select
- Press G → create group, enter ID (e.g., "hex_top_right")
- Groups listed in sidebar with index range and LED count
- Groups can overlap

**Phase 5: Export**
- Click Export → download C header file
- Also save project JSON for later editing

### Keyboard Shortcuts
| Key | Action |
|-----|--------|
| G | Create group from selection |
| Delete | Remove selected LEDs from path |
| Ctrl+Z | Undo last action |
| Ctrl+Shift+Z | Redo |
| Ctrl+S | Save project |
| Space+Drag | Pan |
| Scroll | Zoom |
| Tab | Cycle through unassigned candidates |
| Escape | Clear selection |
| M | Add manual point at cursor |

---

## Export Format

```c
// LED Map: honeycomb_v1
// Generated: 2025-12-13T14:32:00
// Source: honeycomb_photo.jpg
// Scale: 1px = 0.18mm (calibrated)
// Total LEDs: 132

#ifndef LED_MAP_HONEYCOMB_V1_H
#define LED_MAP_HONEYCOMB_V1_H

#include <stdint.h>

typedef struct {
    uint16_t start_index;
    uint16_t length;
    const char* id;
} led_segment_t;

static const led_segment_t LED_SEGMENTS[] = {
    {0, 24, "hex_center"},
    {24, 18, "hex_top"},
    {42, 18, "hex_top_right"},
    {60, 18, "hex_bottom_right"},
    {78, 18, "hex_bottom"},
    {96, 18, "hex_bottom_left"},
    {114, 18, "hex_top_left"},
};

#define LED_SEGMENT_COUNT 7
#define LED_TOTAL_COUNT 132

// Optional: Physical coordinates (mm from origin)
// Useful for spatial effects, distance calculations
#ifdef LED_MAP_INCLUDE_COORDS
static const float LED_X_MM[] = {12.3, 19.2, 26.1, ...};
static const float LED_Y_MM[] = {45.0, 45.1, 45.3, ...};
#endif

#endif // LED_MAP_HONEYCOMB_V1_H
```

Optional exports:
- JSON (for web animation tools)
- Python dict
- CSV (x, y, index, group)

---

## Project Save Format

```json
{
  "version": "1.0",
  "name": "honeycomb_v1",
  "created": "2025-12-13T14:32:00Z",
  "modified": "2025-12-13T15:45:00Z",
  "image": {
    "filename": "honeycomb_photo.jpg",
    "dataUrl": "data:image/jpeg;base64,...",
    "width": 4032,
    "height": 3024
  },
  "calibration": {
    "method": "checkerboard",
    "scale_px_per_mm": 5.52,
    "homography": [[...], [...], [...]],
    "origin": {"x": 100, "y": 150}
  },
  "detection": {
    "color_mode": "white",
    "hsv_range": {"h": [0, 180], "s": [0, 50], "v": [200, 255]},
    "min_area": 10,
    "max_area": 500
  },
  "candidates": [
    {"id": 0, "x": 142.3, "y": 89.7, "status": "assigned"},
    {"id": 1, "x": 149.1, "y": 91.2, "status": "assigned"},
    {"id": 2, "x": 200.0, "y": 300.0, "status": "rejected"}
  ],
  "path": [0, 1, 3, 4, 5],
  "manual_points": [
    {"x": 180.0, "y": 95.0, "after_index": 2}
  ],
  "groups": [
    {"id": "hex_center", "start": 0, "length": 24},
    {"id": "hex_top", "start": 24, "length": 18}
  ]
}
```

---

## UI Layout

```
┌─────────────────────────────────────────────────────────────────────┐
│  LED Mapper    [Import] [Save] [Export]          [⚙ Settings]      │
├─────────────────────────────────────────────────────┬───────────────┤
│                                                     │ DETECTION     │
│                                                     │ Min size ──●──│
│                                                     │ Max size ──●──│
│                                                     │ Brightness ●──│
│                 CANVAS                              │ Circularity●──│
│                                                     │ [Re-filter]   │
│         (corrected image + LED overlays)           │───────────────│
│                                                     │ GROUPS        │
│     ○ ○ ○ ○ ○  (unassigned candidates)            │ ┌───────────┐ │
│     ● ● ● ●    (assigned path)                     │ │hex_center │ │
│     ─────────  (path lines)                        │ │ 0-23 (24) │ │
│                                                     │ ├───────────┤ │
│                                                     │ │hex_top    │ │
│                                                     │ │ 24-41 (18)│ │
│                                                     │ ├───────────┤ │
│                                                     │ │ + Add     │ │
│                                                     │ └───────────┘ │
├─────────────────────────────────────────────────────┴───────────────┤
│  Detected: 147 │ Mapped: 132 │ Scale: 5.52 px/mm │ SAM: 187ms     │
└─────────────────────────────────────────────────────────────────────┘
```

---

## Calibration Checkerboard File

Included in repo: `calibration_checkerboard_a4.svg`

- 7×9 grid, 25mm squares
- 48 internal corners
- Orientation dot in bottom-right
- 100mm verification ruler
- "Print at 100%" instruction

---

---

## Development Plan

### Day 1: Backend Foundation
- FastAPI scaffold with uvicorn
- CUDA/PyTorch environment setup
- Health check endpoint
- Image upload endpoint (stores temporarily, returns ID)

### Day 2: Calibration Pipeline
- OpenCV CUDA checkerboard detection endpoint
- Perspective correction
- Return homography matrix + scale
- Manual fallback endpoint (two-point calibration)

### Day 3: SAM Integration
- Load SAM vit_h model
- Auto-mask generation endpoint
- LED candidate filtering logic
- Return filtered candidates as JSON
- WebSocket for progress updates on large images

### Day 4: Frontend Core
- React + Vite + TypeScript scaffold
- Image drag-drop upload
- Canvas with pan/zoom (use react-zoom-pan-pinch or similar)
- Display perspective-corrected image
- Fetch and display LED candidates as overlay

### Day 5: Path Building UI
- Click-to-assign interaction
- Snap to nearest unassigned candidate
- Path lines between assigned LEDs
- Undo/redo stack
- Manual point placement for missed LEDs

### Day 6: Grouping & Export
- Shift+click range selection
- Group creation with ID naming
- Sidebar group list with edit/delete
- C header export endpoint
- Project save/load (JSON)

### Day 7: Polish & Edge Cases
- Keyboard shortcuts
- Touch support for workshop tablet
- Threshold adjustment sliders (re-filter without re-inference)
- Error handling and loading states
- README and setup docs

### Future Enhancements
- YOLO fine-tune pipeline if SAM accuracy insufficient
- Vision LLM for complex scenes
- Multi-strip support (separate index chains)
- Animation preview mode (send test patterns to real hardware)
- Batch processing for multiple installations

---

## Notes

- Big click targets — fat fingers, workbench mouse
- High contrast UI — visible under bright workshop lights
- Auto-save to localStorage — browsers crash
- Performant with hundreds of LEDs — virtualize if needed
- This is YOUR tool — optimize for your workflow, not hypothetical users
