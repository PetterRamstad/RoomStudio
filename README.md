# RoomStudio

A local-first AI interior design and 3D room planning workspace. The frontend runs in a browser, while the API and AI inference run on your own PC. Vercel can host the static frontend, but it does not host your local GPU process.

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
INTERIOR_DATASET_ROOT=D:/your/path/to/interior-dataset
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

- Editable room dimensions and furniture properties
- Interactive Three.js 3D scene and orbit controls
- Draggable 2D floor plan
- Add/remove furniture, adjust colors and positions
- Export the room layout as JSON
- Backend health and local dataset inventory endpoints
- Native SwarmUI API integration for text-to-image generation
- Manual mask painting on an uploaded room photo and SwarmUI inpainting request for targeted furniture replacement
- CI checks for frontend build and backend tests

The room is currently assembled from simple geometry. The 3D objects are not yet linked to furniture pixels in an uploaded photo. Manual mask painting is the current bridge between the room photo and the inpainting request.

## Furniture replacement workflow

1. Upload a photo of the real room.
2. Paint red over the furniture item you want to replace, without painting walls/floor or surrounding furniture.
3. Describe the replacement in the design brief, e.g. “replace the marked sofa with a compact light beige linen sofa”.
4. Click **Replace marked furniture**.
5. Review the result and adjust the mask/prompt if the generated result changes areas outside the target.

The backend calls SwarmUI's native `/API/GetNewSession` and `/API/GenerateText2Image` routes. It passes the source image as `initimage` and the user-painted white-on-black mask as `maskimage`, then fetches the generated image from the returned `View/...` path. No ComfyUI workflow export is required.

**Limitations:** mask-based inpainting is not pixel-perfect. The current implementation uses manual masking; Grounding DINO/SAM2 automatic furniture segmentation, confidence checks, iterative mask refinement, and measurable preservation tests are follow-up work. The local dataset is inventoried, not used for training automatically.


## Optional spatial-view exploration with InSpatio

RoomStudio has an experimental, subprocess-based InSpatio-World 1.5 worker. It keeps InSpatio's Python/CUDA dependencies separate from the FastAPI environment and runs one inference at a time. Upload a room photo in the UI, then use **Explore room viewpoints** to queue a job and preview the returned MP4.

Configure these values in `.env.local` (replace all example paths with your actual paths):

```env
INSPATIO_WORLD_ROOT=D:/AI/inspatio-world-v1.5
INSPATIO_WORLD_PYTHON=D:/AI/inspatio-env/python.exe
INSPATIO_SCENE_TEMPLATE=D:/AI/inspatio-world-v1.5/examples/image_example_00
INSPATIO_OUTPUT_ROOT=
INSPATIO_QUEUE_SIZE=3
INSPATIO_TIMEOUT_SECONDS=1800
```

**Important:** `INSPATIO_SCENE_TEMPLATE` must be a valid prepared single-image scene from the official InSpatio-World 1.5 checkout. The current adapter replaces its `input/view_00.png` with the uploaded image but reuses the template's depth/camera metadata. For meaningful results, prepare a matching scene/depth metadata for each test image or replace the adapter's preparation step with the official depth-estimation preparation workflow. The example path above is a wiring placeholder, not a claim that arbitrary photos are already prepared correctly.

Endpoints:
- `GET /api/spatial/inspatio/status`: worker configuration and queue status.
- `POST /api/spatial/inspatio/jobs`: queue a job with `sourceImage` (base64 image data URL) and `trajectory` (`orbit`, `zoom`, or `static`).
- `GET /api/spatial/inspatio/jobs/{job_id}`: inspect state, elapsed time, errors, and log tail.
- `GET /api/spatial/inspatio/jobs/{job_id}/result`: stream the completed MP4.

Jobs are held in memory, so restarting FastAPI clears job status. Input and output artifacts are written under the ignored `outputs/inspatio/` directory by default. Do not expose the local API publicly without authentication. The first UI exposes preset labels only; upstream's example scene uses its configured camera trajectory, so actual orbit/zoom trajectory generation is a follow-up task.

Keep the current SwarmUI image-generation and furniture-replacement routes independent of InSpatio. For model setup and license details, see [Spatial model integration evaluation](docs/SPATIAL_MODEL_INTEGRATION.md).

## Dataset layout

Set `INTERIOR_DATASET_ROOT` to the parent directory containing the room-category folders (for example `bathroom/`, `bedroom/`, `living_room/`, and `mixed/`). Dataset contents remain local and are never committed to Git.

## Model and dataset policy

Run `python scripts/model_manager.py inventory` before downloading weights. A detected file is only a candidate until its config/checkpoint pairing passes a smoke test. Download models explicitly and follow their licenses. The local dataset is not copied or trained on automatically.

## Vercel deployment

Deploy the Vite project as a static frontend with build command `npm run build` and output directory `dist`. A deployed site cannot use its visitor's `localhost` to reach your PC. Set `VITE_API_BASE_URL` to a secure HTTPS endpoint reachable from the browser, and use a private VPN or authenticated tunnel. Never expose an unauthenticated SwarmUI API directly to the public internet.

## Security and Git hygiene

Do not commit `.env.local`, user images, dataset contents, model weights, or generated output. Keep SwarmUI bound to localhost or behind a secured private network.
