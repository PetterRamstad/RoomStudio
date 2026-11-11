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

## Persistent room-object lifecycle

The detection and segmentation endpoints are connected to the additive `room_objects` table.

1. `POST /api/vision/detect` runs Grounding DINO against the room's immutable source asset.
2. Each valid candidate is persisted with a stable UUID, source asset ID, pixel-coordinate bounding box, confidence, category, model metadata, prompt, and pipeline version.
3. Repeated scans of the same source image reconcile candidates against existing detections with the same label and a bounding-box IoU of at least 0.65. This preserves IDs when boxes shift slightly while avoiding automatic merging of clearly separate instances.
4. The response includes `objectId` on every candidate and a persisted `objects` collection. The UI uses this ID when requesting segmentation.
5. `POST /api/vision/segment` accepts the optional `objectId`. When supplied, the backend loads the stored bounding box rather than trusting a changed client box, verifies that the object belongs to the room's current source asset, and persists the normalized binary mask.
6. For a linked object, the backend also creates a transparent PNG cutout from the original source photo and updates the object's mask/cutout asset references plus segmentation confidence, model, and job metadata.
7. `GET /api/rooms/{room_id}/objects` returns the persisted objects after a page reload or API restart. The workflow panel now displays the saved object and segmentation state.

Segmentation remains a proposal, not an approval. The UI still requires the user to inspect the mask before using it for inpainting. Existing manual-mask routes and older segmentation requests without `objectId` remain supported. Assets are room-scoped and the object API rejects references to assets from another room.

### Object-pipeline regression tests

The deterministic tests use temporary SQLite databases, synthetic images, and a mocked vision model. They cover repeated-detection ID stability, mask/cutout persistence, and cross-room object rejection without loading model weights:

```powershell
.\\.venv\\Scripts\\python.exe -m pytest tests/test_room_objects.py tests/test_vision_object_persistence.py tests/test_semantic_retrieval.py tests/test_preference_learning.py -q
```

These tests verify persistence and API orchestration, not Grounding DINO/SAM2 inference quality or GPU compatibility. Run `scripts/smoke_test_vision.py` separately after the local model configuration is ready.

## Hardware note

The target local machine for this implementation has an NVIDIA RTX 4070 with 12 GB VRAM and 32 GB system RAM. This is suitable for testing the pipeline, but available VRAM depends on the selected Grounding DINO and SAM2 variants, precision, image resolution, and whether another model such as SDXL is resident in SwarmUI. Start with one model stage at a time: DINO detection, then SAM2 segmentation, then SwarmUI inpainting. Close or unload other GPU-heavy models if CUDA out-of-memory errors occur. Do not assume that the full pipeline can keep all models resident simultaneously.

## Current implementation boundary

The backend now exposes optional lazy-loaded Grounding DINO detection and SAM2 box-prompt segmentation at `/api/vision/detect` and `/api/vision/segment`. Each call requires a saved room project. Detection responses include candidate bounding boxes and confidence scores; segmentation writes a binary PNG mask as a room asset and returns its confidence/area metadata. The UI displays candidate boxes and a mask preview so the user can review the proposed target.

Configuration/package checks do not prove inference is working. A successful local smoke test with the exact configured model and checkpoint pair is still required. Unsupported SAM2 APIs, missing weights and inference errors return explicit status/errors. Manual mask painting and `POST /api/rooms/{room_id}/masks` remain the fallback; saved masks are validated to ensure their dimensions match the stored source image.

The stored-mask replacement route loads the original normalized room asset and the mask asset from the same room, checks mask ownership and plausible mask coverage, calls the existing SwarmUI inpainting path, and saves an immutable design output/version. The generated image can still differ outside the mask; review it visually and do not claim pixel-perfect preservation.


## Final local acceptance test

Run this only after the model inventory and checkpoint/configuration paths have been checked. These commands are for Windows PowerShell from the RoomStudio repository root.

1. Update the working branch and install the locked dependencies:

   ```powershell
   git fetch origin
   git switch feature/object-pipeline-persistence
   git pull --ff-only origin feature/object-pipeline-persistence
   npm ci
   .\\.venv\\Scripts\\python.exe -m pip install -r backend\\requirements.txt
   ```

2. Inventory the local models. Confirm that the Grounding DINO config/checkpoint and SAM2 config/checkpoint are a matching set before using them:

   ```powershell
   .\\.venv\\Scripts\\python.exe scripts\\model_manager.py inventory
   ```

3. Set the actual paths in `.env.local`, restart the API, and check:

   - `http://127.0.0.1:8000/api/vision/status`
   - `http://127.0.0.1:8000/api/dependencies/status`

   A ready/configured status is not proof that the weights load successfully.

4. With the API running, execute a real inference test using a local room image:

   ```powershell
   .\\.venv\\Scripts\\python.exe scripts\\smoke_test_vision.py "D:\\path\\to\\room.jpg" --prompt "sofa ."
   ```

   If bearer authentication is enabled, set `$env:ROOMSTUDIO_API_TOKEN` in the same PowerShell session first. The script saves the binary mask and, when available, the transparent cutout under `outputs/vision-smoke-test`. Inspect both files visually.

5. In the UI, open the test room and verify that the detected object has a stable object ID, the mask/cutout status is shown, and the object remains after a page reload and API restart. Run detection again on the same room and confirm that matching candidates reuse their existing object IDs.

6. Only after the mask is visually correct, test the furniture-replacement/inpainting flow. Confirm that the output is saved as a new design version and inspect the full image for changes outside the intended mask.

7. Run the deterministic regression suite again:

   ```powershell
   .\\.venv\\Scripts\\python.exe -m compileall -q backend scripts
   .\\.venv\\Scripts\\python.exe -m pytest -q
   npm run build
   ```

The automated tests do not replace this local test: CI mocks model inference and cannot validate your installed CUDA/PyTorch stack, checkpoint compatibility, VRAM use, or segmentation quality.
