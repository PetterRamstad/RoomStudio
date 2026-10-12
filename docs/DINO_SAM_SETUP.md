# Grounding DINO and SAM integration plan

## Why both models are useful

RoomStudio's furniture-replacement pipeline should separate detection, segmentation, and generation:

1. Grounding DINO receives a room photo and text labels such as `sofa`, `armchair`, or `coffee table`. It returns candidate bounding boxes and confidence scores.
2. The UI displays those candidates so the user can choose the exact object.
3. SAM/SAM 2 receives the selected box (and optionally user clicks) to predict a pixel-level object mask.
4. The UI overlays the mask and lets the user refine it.
5. The backend passes the original photo and approved mask to a compatible SwarmUI inpainting route/workflow.
6. RoomStudio compares the result with the original and warns that some changes outside the mask are possible.

Detection boxes alone are not suitable inpainting masks. SAM is needed to follow the object's shape more closely. A user review remains important because object segmentation can include cushions, omit thin legs, or include nearby objects.

## Inventory existing models before installing anything

Run this in PowerShell from the RoomStudio repository root:

```powershell
.\.venv\Scripts\python.exe scripts\model_manager.py inventory
```

This scans known model roots and reports likely checkpoint/config files and installed Python packages. It does not download models. The scan is heuristic, so a listed file is only a candidate until the exact model family and config/checkpoint pairing are confirmed.

If the files are stored somewhere unusual, set these paths in `.env.local`:

```env
MODEL_ROOT=D:/path/to/your/models
GROUNDING_DINO_CONFIG=D:/path/to/groundingdino/config.py
GROUNDING_DINO_CHECKPOINT=D:/path/to/groundingdino/checkpoint.pth
SAM2_CONFIG=D:/path/to/sam2/config.yaml
SAM2_CHECKPOINT=D:/path/to/sam2/checkpoint.pt
```

Use the actual paths and filenames that exist on your machine. Do not assume the filenames above are installed. Restart the API after changing environment variables.

## Version and compatibility rules

- Grounding DINO needs its model config and checkpoint to match the architecture. A checkpoint path by itself is not enough.
- SAM 2 needs a checkpoint compatible with the installed SAM 2 code and the correct model configuration.
- Package metadata alone does not prove that a checkpoint loads. The next implementation step should run a small CPU/GPU smoke test against one room image and report clear errors.
- Avoid installing another copy until the existing model inventory has been checked.
- Do not load large vision models at API import time. Load them lazily on the first vision request, cache the initialized predictor, and expose readiness/error status through the API.
- Run the segmentation stage at the input image's native dimensions; resize masks back to the original image dimensions before sending them to inpainting.

## Hardware note

The RTX 4090 is capable hardware for this pipeline, but actual VRAM usage depends on model variants, precision, input resolution, and whether SDXL is still loaded in SwarmUI. Avoid keeping multiple large models resident unnecessarily. A sequential pipeline (DINO detection, SAM segmentation, then SwarmUI inpainting) is the safer first implementation.

## Current implementation boundary

The backend now exposes optional lazy-loaded Grounding DINO detection and SAM2 box-prompt segmentation at `/api/vision/detect` and `/api/vision/segment`. Each call requires a saved room project. Detection responses include candidate bounding boxes and confidence scores; segmentation writes a binary PNG mask as a room asset and returns its confidence/area metadata. The UI displays candidate boxes and a mask preview so the user can review the proposed target.

Configuration/package checks do not prove inference is working. A successful local smoke test with the exact configured model and checkpoint pair is still required. Unsupported SAM2 APIs, missing weights and inference errors return explicit status/errors. Manual mask painting and `POST /api/rooms/{room_id}/masks` remain the fallback; saved masks are validated to ensure their dimensions match the stored source image.

The stored-mask replacement route loads the original normalized room asset and the mask asset from the same room, checks mask ownership and plausible mask coverage, calls the existing SwarmUI inpainting path, and saves an immutable design output/version. The generated image can still differ outside the mask; review it visually and do not claim pixel-perfect preservation.
