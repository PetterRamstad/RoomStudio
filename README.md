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


## Optional spatial-view model evaluation

RoomStudio has an experimental InSpatio readiness endpoint at `GET /api/spatial/inspatio/status`. It checks the local repository, expected source/config files, checkpoint directories, and the separately configured inference Python path without importing PyTorch or loading model weights. This is **inventory only**, not an inference integration. The endpoint intentionally reports `integrationImplemented: false` until an isolated worker and an end-to-end smoke test are added.

For the research comparison and setup checklist, see [Spatial model integration evaluation](docs/SPATIAL_MODEL_INTEGRATION.md). Do not install InSpatio into RoomStudio's API environment or download checkpoints automatically during app setup.

## Dataset layout

Set `INTERIOR_DATASET_ROOT` to the parent directory containing the room-category folders (for example `bathroom/`, `bedroom/`, `living_room/`, and `mixed/`). Dataset contents remain local and are never committed to Git.

## Model and dataset policy

Run `python scripts/model_manager.py inventory` before downloading weights. A detected file is only a candidate until its config/checkpoint pairing passes a smoke test. Download models explicitly and follow their licenses. The local dataset is not copied or trained on automatically.

## Vercel deployment

Deploy the Vite project as a static frontend with build command `npm run build` and output directory `dist`. A deployed site cannot use its visitor's `localhost` to reach your PC. Set `VITE_API_BASE_URL` to a secure HTTPS endpoint reachable from the browser, and use a private VPN or authenticated tunnel. Never expose an unauthenticated SwarmUI API directly to the public internet.

## Security and Git hygiene

Do not commit `.env.local`, user images, dataset contents, model weights, or generated output. Keep SwarmUI bound to localhost or behind a secured private network.
