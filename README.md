# AI Room Studio

A local-first AI interior design and 3D room-planning workbench. The Vercel-hosted frontend is optional; image generation, vision models, dataset indexing, and the orchestration API are intended to run on the user's own PC/GPU.

## Features in this starter
- React + TypeScript + Vite frontend.
- Interactive Three.js room preview.
- Editable 2D floor plan with draggable furniture.
- Furniture properties, room dimensions, and JSON export.
- Local model inventory and setup scripts that check existing installs/caches before downloading.
- External dataset path configuration. Large/private local datasets are never copied into Git.
- Optional Hugging Face dataset download by explicit dataset ID.
- Model downloads are opt-in and gated models are not silently downloaded.

## Quick start (Windows)
1. Install Git, Node.js 20+, and Python 3.11+.
2. Extract this project and open PowerShell in its root.
3. Run:

   ```powershell
   Set-ExecutionPolicy -Scope Process Bypass
   .\scripts\setup.ps1
   ```

4. Edit `.env.local` to point at your local dataset and API.
5. Start the frontend with `npm run dev`.

`setup.ps1` checks tools, creates a Python virtual environment, installs backend dependencies, scans configured model directories and Hugging Face caches, and installs frontend dependencies. It does not automatically download multi-gigabyte model weights unless you explicitly request it.

## Quick start (Linux/macOS)
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
python scripts/model_manager.py inventory
npm install
npm run dev
```

## Local dataset integration

Your dataset remains on your PC. Copy `.env.example` to `.env.local` and set an absolute path:

```env
INTERIOR_DATASET_ROOT=D:/datasets/interior-design
```

The expected categories can match the existing project layout:
```
dataset/
├── bathroom/
├── bedroom/
├── childrens_room/
├── dining_room/
├── hallway_entrance/
├── home_office/
├── kitchen/
├── living_room/
├── mixed/
└── other_interior/
```

The app/backend can scan images in this directory without copying them into the repository. Dataset images, model weights, caches, and generated outputs are excluded by `.gitignore`. Keep a separate `dataset-manifest.json` containing paths, sizes, hashes, labels, and licensing metadata if reproducible indexing is needed. Do not commit personal/private images or images whose license does not permit redistribution.

## Model installation policy

The manager detects:
- paths supplied in environment variables;
- common local model folders;
- Hugging Face Hub cache snapshots;
- installed Python packages and versions.

It does not assume that a file with a familiar name is compatible. For each model, review the inventory and validate its model/config/checkpoint pairing. Downloads are explicit because some model repositories require accepting a license or authenticating with Hugging Face.

```powershell
python scripts/model_manager.py inventory
python scripts/model_manager.py install --model grounding-dino-tiny
python scripts/model_manager.py install --model sam2.1-hiera-small
# Only if you deliberately want a new copy despite a detected candidate:
python scripts/model_manager.py install --model sam2.1-hiera-small --force-download
```

Use `python scripts/model_manager.py install --help` for supported models. To enable gated FLUX downloads, first accept the model's terms on Hugging Face and log in with `hf auth login`, then use the explicit model identifier documented by its repository. Never store tokens in `.env.local` committed to Git.

## Dataset downloads

The project does not download a huge image dataset by default. A training dataset is not required to run pretrained inference, and public datasets have different licenses, terms, and download sizes.

You can download a Hugging Face dataset explicitly:
```powershell
python scripts/dataset_manager.py --dataset-id <owner/dataset-name> --output data/external
```
The script records the dataset ID and local location. Review the dataset card/license before using it. To reuse your existing PC dataset, set `INTERIOR_DATASET_ROOT`; no download is needed.

## Backend
The initial API is a FastAPI scaffold. It provides `/health` and `/api/dataset/status`. Image generation adapter integration is intentionally separate from the frontend, so ComfyUI/SwarmUI workflows can be changed without rewriting the UI.

## Vercel + local GPU
Deploy only the frontend to Vercel. Configure `VITE_API_BASE_URL` to a secure HTTPS API endpoint reachable from the browser. Do not point a public Vercel deployment at `localhost`; that refers to the visitor's device. Do not expose unauthenticated ComfyUI or SwarmUI ports directly to the internet. Put an authenticated API/proxy and job queue in front of the local model services.

## Data and model licensing
- Follow each checkpoint's model card and license.
- Follow each dataset's license, privacy requirements, and redistribution rules.
- Keep all secrets, user photos, model weights, generated results, and local dataset files out of Git.
- Review licenses before using assets or outputs commercially.
