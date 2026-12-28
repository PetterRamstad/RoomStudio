# RoomStudio

RoomStudio is a room planner and AI furniture-replacement tool: you plan a room in 3D and 2D, upload a photo of the real room, mark a piece of furniture and get an edited image back. It is a working prototype with documented limits. Stack: React, TypeScript and Three.js in the browser; Python, FastAPI and SQLite on the backend; SwarmUI/SDXL for inpainting and Meta DINOv3 for vision.

<!-- TODO-IMAGE: 3D room view in the Planner workspace with furniture placed -->

Case study: [RoomStudio case study](https://github.com/PetterRamstad/portfolio/blob/main/projects/roomstudio.md)

The frontend runs in a browser, while the API and AI inference run on your own PC. Vercel can host the static frontend, but it does not host your local GPU process.

Current phased implementation status and remaining validation gates are recorded in [Phase 0–7 implementation report](docs/PHASE_IMPLEMENTATION_REPORT.md). Later additions are tracked in [improvement implementation status](docs/IMPROVEMENT_IMPLEMENTATION_STATUS.md), with a [manual regression smoke-test checklist](docs/SMOKE_TEST_CHECKLIST.md).

## Requirements

- Windows 10/11, macOS, or Linux
- Node.js 20+
- Python 3.11+
- Git
- A WebGL-capable browser for the 3D view
- SwarmUI installed and running locally (default: `http://127.0.0.1:7801`)

## Windows setup

Open PowerShell in the repository directory:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\setup.ps1
```

The setup creates a virtual environment, installs backend and frontend dependencies, scans for existing model files/packages, and creates `.env.local` if missing. It does not download large model weights without an explicit request.

Configure your existing dataset and SwarmUI in `.env.local`:

```env
INTERIOR_DATASET_ROOT=/path/to/interior-dataset
VITE_API_BASE_URL=http://127.0.0.1:8000
SWARMUI_URL=http://127.0.0.1:7801
SWARMUI_MODEL=OfficialStableDiffusion/sd_xl_base_1.0
SWARMUI_TIMEOUT_SECONDS=600
```

Use the actual local dataset path on your machine. RoomStudio checks the directory and counts images without copying or uploading the dataset.

Start both services:

```powershell
.\scripts\run.ps1
```

Or start them manually in two terminals:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app:app --reload --host 127.0.0.1 --port 8000
npm run dev
```

Open http://localhost:5173. API health is at http://127.0.0.1:8000/health, connection/dataset status at http://127.0.0.1:8000/api/status and http://127.0.0.1:8000/api/dataset/status, and interactive API documentation at http://127.0.0.1:8000/docs.

## Linux/macOS

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
cp .env.example .env.local
npm install
npm run dev
```

Run the API in a second terminal after activating the environment:

```bash
python -m uvicorn backend.app:app --reload --host 127.0.0.1 --port 8000
```

## What works

- Separate Planner and Furniture editor workspaces. Switching workspaces preserves the underlying room and editing state.
- Editable room dimensions and furniture properties, with autosave in the browser and undo/redo
- 3D view with recognisable furniture, drag to move, and walls that step aside for the camera
- 2D floor plan with drag, snapping, distances to the walls and keyboard control (arrow keys, `R` to rotate, `Delete`)
- Add, rename, rotate, duplicate and remove furniture, with a warning when pieces overlap
- Save and open room layouts as JSON, and export the room as GLB, from the **Files** dialog
- Backend health and local dataset inventory endpoints
- Native SwarmUI API integration for text-to-image generation
- Manual mask painting on an uploaded room photo and SwarmUI inpainting request for targeted furniture replacement
- Mask Undo/Redo, adjustable overlay opacity, fit-to-view, zoom and pan tools
- Before/after result reveal, keyboard-accessible image preview, and explicit positive/negative preference feedback
- CPU-only image quality diagnostic metrics for changes outside the mask and approximate target-color adherence
- CI checks for frontend build and backend tests

### Frontend layout

- `src/App.tsx`: header, workspace switch and autosave
- `src/project.ts`: the saved project format
- `src/features/planner/`: 3D view, floor plan and panels. `layout.ts` holds all layout rules without React
- `src/features/editor/`: photo, mask, result review and the server tools
- `src/features/files/`: layout files and GLB import/export
- `src/components/`, `src/styles/`: shared parts and design tokens

See [UI improvements](docs/UI_IMPROVEMENTS.md) for the reasoning and what is left.

The room is currently assembled from simple geometry. The 3D objects are not yet linked to furniture pixels in an uploaded photo. Manual mask painting is the current bridge between the room photo and the inpainting request.

## Persistent room workflow, vision and catalog

RoomStudio now has a local SQLite store for room projects, assets, processing jobs, product records, preference feedback, design versions, and bounded agent workflow runs. Source photos and model outputs are stored as files under the ignored artifact root, while API responses expose opaque IDs rather than local paths.

Set optional local storage values in `.env.local` if you do not want to use the defaults:

```env
# Defaults: data/roomstudio.sqlite3 and outputs/roomstudio/
# ROOMSTUDIO_DB_PATH=/path/to/RoomStudioData/roomstudio.sqlite3
# ROOMSTUDIO_ARTIFACT_ROOT=/path/to/RoomStudioData/artifacts
ROOMSTUDIO_MAX_UPLOAD_BYTES=15728640
ROOMSTUDIO_VISION_DEVICE=auto
```

Main local endpoints:
- `POST /api/rooms` and `GET /api/rooms`: ingest and list room projects.
- `GET /api/rooms/{room_id}/assets/{asset_id}`: stream an asset only when it belongs to that room.
- `GET /api/vision/status`: configuration and package readiness for Meta DINOv3 ViT-L/16 and dino.txt.
- `GET /api/dependencies/status`: reports SwarmUI HTTP reachability, vision package/checkpoint configuration, and InSpatio source/checkpoint path status. It does not run expensive inference and does not prove output quality.
- `POST /api/vision/detect` then `POST /api/vision/segment`: propose furniture boxes and save reviewable masks.
- `POST /api/rooms/{room_id}/masks`: save a user-painted black/white mask with source-dimension checks.
- `GET/POST /api/catalog/products`: view or add sourced catalog entries with optional URLs and verified dimensions.
- `GET /api/catalog/recommendations` and `POST /api/preferences/{profile_id}/feedback`: rank catalog products and update a transparent preference vector from user choices.
- `scripts/import_furniture_catalog.py`: validate a sourced CSV in dry-run mode, then explicitly opt in to importing valid rows. See [Furniture catalog import](docs/FURNITURE_CATALOG.md).
- `GET /api/rooms/{room_id}/design-versions`: list saved replacement versions.
- `POST /api/agent/workflows`, `POST /api/agent/workflows/{run_id}/approve`, and `POST /api/agent/workflows/{run_id}/execute`: create, approve and explicitly execute a registered replacement workflow.
- `POST /api/rooms/{room_id}/replace`: inpaint from a stored source image, reviewed mask asset and selected catalog product, then save the output as a new design version.

Meta DINOv3/dino.txt is an optional local vision runtime. Accept Meta's DINOv3 license, obtain the ViT-L/16 backbone, dino.txt head and vocabulary, then follow [DINOv3 setup](docs/DINOV3_SETUP.md). Readiness checks do not prove that the weights load or produce useful masks. The manual mask editor remains available when DINOv3 is not configured.

### Preference recommender and bounded design agent

The first recommender is intentionally transparent and content-based. It learns signed weights for style tags, materials/colors and product categories from explicit comparison feedback. “Prefer this” increases a feature's weight, while “Dislike” and “Not interested” decrease it. Feedback events remain stored separately from the derived vector, and reset deactivates active events without deleting their history. The first five recommendations are reordered deterministically to avoid near-duplicate products when other relevant candidates exist; all ranked candidates remain available after the visible round. This is a simple metadata heuristic, not a learned ranking model. It does not train on the room image dataset implicitly. Product dimensions may be left unknown, but must be explicitly verified before they can be treated as verified constraints.

The design agent currently uses a registered, deterministic tool workflow. It prepares a replacement plan, records a deterministic critic/risk review and an input verifier result, requires user approval, and then atomically claims the workflow before executing the stored-mask inpainting action. Failed/interrupted runs are recorded. It cannot access an arbitrary filesystem path or run shell commands. The agent does not start GPU work merely because a plan is created or approved.

RoomStudio defaults to `ROOMSTUDIO_DEPLOYMENT_MODE=local`: API and asset routes accept only loopback clients, even if Uvicorn was accidentally bound to a non-local interface. Local mode may optionally use `ROOMSTUDIO_API_TOKEN`. For a remote/private-network deployment, set `ROOMSTUDIO_DEPLOYMENT_MODE=remote`, configure a long random `ROOMSTUDIO_API_TOKEN`, and provide explicit allowed origins in `CORS_ORIGINS`. Remote mode refuses to start without a token or with wildcard CORS. Requests then require `Authorization: Bearer <token>`; enter it in the UI only for the current browser session. It is not persisted or bundled into the static build. CORS is not authentication, and this bearer-token gate is not a substitute for HTTPS, a private access layer, or network-level rate limiting.

## Furniture replacement workflow

1. Upload a photo of the real room.
2. Paint red over the furniture item you want to replace, without painting walls/floor or surrounding furniture.
3. Say what you are replacing, then describe the new piece, e.g. “a compact light beige linen sofa”.
4. Click **Replace marked furniture**.
5. Review the result and adjust the mask/prompt if the generated result changes areas outside the target.

The backend calls SwarmUI's native `/API/GetNewSession` and `/API/GenerateText2Image` routes. It passes the source image as `initimage` and the user-painted white-on-black mask as `maskimage`, then fetches the generated image from the returned `View/...` path. No ComfyUI workflow export is required.

**Limitations:** mask-based inpainting is not pixel-perfect. DINOv3/dino.txt proposals are optional, depend on local model availability, and must be reviewed before use. Manual painting remains available if detection or segmentation fails. The local dataset is inventoried, not used for training automatically.


## Optional spatial-view exploration with InSpatio

RoomStudio includes an experimental subprocess worker for InSpatio-World 1.5. It keeps InSpatio's Python/CUDA dependencies separate from FastAPI and runs one inference at a time. Upload a room photo and open **Viewpoint video** under More tools to queue a job and preview the returned MP4.

Configure these values in `.env.local` using the actual paths on your machine:

```env
INSPATIO_WORLD_ROOT=/path/to/inspatio-world-v1.5
INSPATIO_WORLD_PYTHON=/path/to/inspatio-env/python.exe
INSPATIO_SCENE_TEMPLATE=/path/to/inspatio-world-v1.5/examples/image_example_00
INSPATIO_OUTPUT_ROOT=
INSPATIO_QUEUE_SIZE=3
INSPATIO_TIMEOUT_SECONDS=1800
```

The template needs `scene.json` and `input/view_00.png`; its video frame count and FPS define the preview length. RoomStudio resizes the uploaded photo to the upstream 832x480 input size, then runs `scripts/prepare_inspatio_scene.py` in the isolated InSpatio environment. That preparation invokes the InSpatio checkout's Depth Anything 3 pipeline to estimate a fresh depth map, intrinsics, source camera pose and depth metadata for the uploaded image. It does not reuse the template's depth map for a different photograph.

The worker writes distinct target camera matrices for the `orbit`, `zoom`, and `static` options, runs inference with the freshly prepared scene, stores job state in SQLite and copies the output video into the room's managed artifact store. Completed job status and video assets can be looked up after an API restart. Jobs that were running during a restart are marked interrupted/failed, not silently resumed.

**Limitations:** these viewpoints are exploratory generative views, not metrically accurate room reconstruction or an editable mesh. Monocular depth and camera motion are estimates, and should be evaluated for changing furniture appearance or hallucinated details. The end-to-end preparation and inference path still requires a local smoke test with your actual InSpatio checkout, checkpoint, and GPU environment before it can be considered verified.

Endpoints:
- `GET /api/spatial/inspatio/status`: worker configuration and queue readiness.
- `POST /api/spatial/inspatio/jobs`: queue a job with `sourceImage`, `trajectory`, and optional `roomId` / `roomType`.
- `GET /api/spatial/inspatio/jobs/{job_id}`: inspect state, attempts, elapsed time, errors, logs, and related room/asset IDs.
- `POST /api/spatial/inspatio/jobs/{job_id}/retry`: explicitly retry a failed job by reusing its job record and original room asset.
- `GET /api/spatial/inspatio/jobs/{job_id}/result`: stream the completed MP4.

Keep the current SwarmUI furniture-replacement routes independent of InSpatio. For model selection and license considerations, see [Spatial model integration evaluation](docs/SPATIAL_MODEL_INTEGRATION.md).





### Optional API bearer authentication

Generate a long random token, store it only in backend `.env.local`, and restart FastAPI:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Copy the generated value to `ROOMSTUDIO_API_TOKEN=...` in the backend `.env.local`. Enter the same value into the RoomStudio UI's password field. The field is held in browser memory only and is cleared on refresh. Never use a `VITE_*` variable for the server token because Vite embeds such values into client assets.

For the default local mode, the backend checks that the connecting client uses a loopback address. If a frontend on another device needs to call the API, configure remote mode and secure the endpoint instead of weakening the local-only policy. Remote mode requires a bearer token and explicit `CORS_ORIGINS`. The backend also rejects requests above `ROOMSTUDIO_MAX_REQUEST_BYTES` (default 45 MiB) when a Content-Length header is present, and validates encoded image length before decoding against `ROOMSTUDIO_MAX_UPLOAD_BYTES` (default 15 MiB per image). Request and upload limits are safety bounds, not rate limiting.

### Opt-in local model smoke tests

After starting the local API and configuring your existing model environments, run the relevant check from the RoomStudio Python environment. These scripts do not download or install model weights and can trigger real GPU inference. When bearer authentication is enabled, also set the same token in your current PowerShell session before running them:

```powershell
$env:ROOMSTUDIO_API_TOKEN = "<same private token configured in backend .env.local>"
```

```powershell
# DINOv3/dino.txt furniture proposals, segmentation mask, and human review
.\.venv\Scripts\python.exe scripts\smoke_test_vision.py /path/to/room.jpg --prompt "sofa ."

# SwarmUI/SDXL inpainting from a source image and same-size white-edit/black-preserve mask
.\.venv\Scripts\python.exe scripts\smoke_test_swarmui_inpaint.py /path/to/room.jpg /path/to/mask.png

# Isolated InSpatio depth/camera preparation and viewpoint-video inference
.\.venv\Scripts\python.exe scripts\smoke_test_inspatio.py /path/to/room.jpg --trajectory orbit
```

Results default to the ignored `outputs/` directory. The vision script picks the highest-confidence candidate for its first automated segmentation, so review the saved mask before replacement. The InSpatio script polls a persistent job and prints the retry URL on failure. Passing a script is evidence for that particular local model/configuration only, not proof of general quality.

## Inpainting quality regression metrics

Run the CPU-only diagnostic script on a fixed source image, its white-edit/black-preserve mask, and a generated output:

```bash
python scripts/evaluate_inpainting_quality.py source.jpg mask.png generated.png \
  --target-color "#006400" \
  --model "OfficialStableDiffusion/sd_xl_base_1.0" \
  --seed "unknown" \
  --prompt "Replace the masked sofa with a distinctly dark green three-seat sofa" \
  --json-out outputs/evaluation/run-001.json
```

The report records mask coverage, mean absolute RGB difference and the changed-pixel ratio outside the mask, average RGB in the edited region, optional target-color distance, source/output sizes, and run metadata. If output dimensions differ from the source, the tool resizes the output for metric comparison and marks that fact in the JSON. These measurements can flag regressions, but are not semantic quality scores. Lighting, alignment, shadows, resampling and image-model variation affect the values. Keep the inputs, model/prompt/seed metadata and configuration consistent between runs, and inspect the images visually.

## Dataset layout

Set `INTERIOR_DATASET_ROOT` to the parent directory containing the room-category folders (for example `bathroom/`, `bedroom/`, `living_room/`, and `mixed/`). Dataset contents remain local and are never committed to Git.

## Model and dataset policy

Run `python scripts/model_manager.py inventory` to check the configured DINOv3 code and weight paths. Obtain weights explicitly and follow Meta's DINOv3 license and vocabulary terms. See [DINOv3 setup](docs/DINOV3_SETUP.md). The local dataset is not copied or trained on automatically.

## Vercel deployment

Deploy the Vite project as a static frontend with build command `npm run build` and output directory `dist`. A deployed site cannot use its visitor's `localhost` to reach your PC. Set `VITE_API_BASE_URL` to a secure HTTPS endpoint reachable from the browser, and use a private VPN or authenticated tunnel. Never expose an unauthenticated SwarmUI API directly to the public internet.

## Security and Git hygiene

Do not commit `.env.local`, user images, dataset contents, model weights, or generated output. Keep SwarmUI bound to localhost or behind a secured private network.

## End-to-end tests (Playwright)

Browser tests live in `e2e/` and run against the Vite dev server with the backend fully mocked (`page.route`), so no API, SwarmUI or GPU is needed.

```bash
npm ci
npx playwright install chromium   # one-time browser download
npm run test:e2e
```

Notes: the photo tools, connection status and result review are only shown in the Furniture editor workspace. Fonts are bundled with the app, so nothing is requested from Google Fonts.


## Check everything

`scripts/check.py` runs the same steps as CI (`compileall`, `pytest`, `npm run build`) and prints one PASS/FAIL line per step. Every step runs even if an earlier one fails. It never installs anything: run `npm ci` first, and set up the Python environment (Windows: `scripts/setup.ps1`; Linux/macOS: see the "Linux/macOS" section above, then activate the venv). Launch it with the project's virtualenv Python.

```powershell
.\.venv\Scripts\python.exe scripts\check.py
```

```bash
python scripts/check.py
```

Options: `--dry-run` prints the commands without running them; `--e2e` also runs `npm run test:e2e` (needs Chromium from `npx playwright install chromium`). The E2E step runs with `CI=1`, so a server already on 127.0.0.1:5173 makes it fail instead of being reused, a flaky test gets one retry (and then passes silently), and a committed `test.only` fails the run. Exit codes: 0 all passed, 1 a step failed, 2 a prerequisite is missing (nothing ran).
