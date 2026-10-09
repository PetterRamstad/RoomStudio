# RoomStudio

A local-first AI interior design and 3D room planning workspace. The frontend runs in a browser, while the API and AI inference run on your own PC. Vercel can host the static frontend, but it does not host your local GPU process.

## Requirements

- Windows 10/11, macOS, or Linux
- Node.js 20+
- Python 3.11+
- Git
- A WebGL-capable browser for the 3D view
- Optional: ComfyUI for local image generation

## Windows setup

Open PowerShell in the repository directory:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\setup.ps1
```

The setup creates a virtual environment, installs backend and frontend dependencies, scans for existing model files/packages, and creates `.env.local` if missing. It does not download huge model weights without an explicit request.

Configure your existing dataset in `.env.local`:

```env
INTERIOR_DATASET_ROOT=D:/your/path/to/interior-dataset
VITE_API_BASE_URL=http://127.0.0.1:8000
```

Start both services:

```powershell
.\scripts\run.ps1
```

Or start them manually in two terminals:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app:app --reload --host 127.0.0.1 --port 8000
npm run dev
```

Open http://localhost:5173. API health is at http://127.0.0.1:8000/health and interactive API documentation is at http://127.0.0.1:8000/docs.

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

## What works now

- Editable room dimensions and furniture properties
- Interactive Three.js 3D scene and orbit controls
- Draggable 2D floor plan
- Add/remove furniture, adjust colors and positions
- Export the room layout as JSON
- Backend health and local dataset inventory endpoints
- Optional ComfyUI API workflow integration for image generation
- CI checks for frontend build and backend tests

The room is currently assembled from simple geometry. Realistic furniture models, accurate floor-plan parsing, and production-grade placement constraints are follow-up features.

## Connect local AI image generation

The API supports a ComfyUI workflow. Follow [workflows/README.md](workflows/README.md) to export a workflow in API format and configure the prompt node ID. Until a workflow is configured, the UI still works as a 3D editor and the generate action returns an actionable configuration message.

Settings in `.env.local`:
- `COMFYUI_URL=http://127.0.0.1:8188`
- `COMFYUI_WORKFLOW_PATH=workflows/comfyui_api_workflow.json`
- `COMFYUI_PROMPT_NODE_ID=<node id>`
- `COMFYUI_IMAGE_NODE_ID=<optional image-loader node id>`
- `COMFYUI_TIMEOUT_SECONDS=240`

Test the connection with `GET /api/status`. This does not download or install ComfyUI itself. Your installed ComfyUI, checkpoints, custom nodes, and workflow are reused.

## Model and dataset policy

Run `python scripts/model_manager.py inventory` before downloading weights. A detected file is only a candidate until its config/checkpoint pairing passes a smoke test. Download models explicitly and follow their licenses. Your dataset stays at its configured local path and is never committed. Public dataset downloads are opt-in because licensing, disk size, and intended use differ.

## Vercel deployment

Deploy the Vite project as a static frontend with build command `npm run build` and output directory `dist`. Set `VITE_API_BASE_URL` to a secure HTTPS endpoint that can reach your local API. A deployed site cannot use its own visitor's `localhost` to reach your PC. Use a private VPN or authenticated tunnel, and never expose an unauthenticated ComfyUI or SwarmUI API directly to the public internet.

## Security and Git hygiene

Do not commit `.env.local`, user images, dataset contents, model weights, generated output, or the machine-specific ComfyUI workflow. Review model and dataset licenses before research or commercial use.
