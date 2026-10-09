from __future__ import annotations

import base64
import json
import os
import time
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env.local")
load_dotenv(ROOT / ".env")

app = FastAPI(title="RoomStudio Local API", version="0.2.0")
origins = [x.strip() for x in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if x.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=False, allow_methods=["GET", "POST"], allow_headers=["Content-Type", "Authorization"])

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}

class RoomItem(BaseModel):
    id: str
    name: str
    x: float = Field(ge=0)
    z: float = Field(ge=0)
    w: float = Field(gt=0, le=20)
    d: float = Field(gt=0, le=20)
    color: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")

class DesignRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=4000)
    style: str = Field(default="Scandinavian", max_length=100)
    roomType: str = Field(default="Living room", max_length=100)
    dimensions: dict[str, float]
    items: list[RoomItem] = Field(default_factory=list, max_length=100)
    sourceImage: str | None = None

def workflow_path() -> Path:
    configured = os.getenv("COMFYUI_WORKFLOW_PATH", "workflows/comfyui_api_workflow.json")
    path = Path(configured).expanduser()
    return path if path.is_absolute() else ROOT / path

@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "roomstudio-local-api"}

@app.get("/api/status")
def status() -> dict[str, Any]:
    workflow = workflow_path()
    return {
        "api": "ok",
        "datasetConfigured": bool(os.getenv("INTERIOR_DATASET_ROOT", "").strip()),
        "datasetExists": Path(os.getenv("INTERIOR_DATASET_ROOT", "")).expanduser().is_dir() if os.getenv("INTERIOR_DATASET_ROOT", "").strip() else False,
        "comfyuiUrl": os.getenv("COMFYUI_URL", "http://127.0.0.1:8188"),
        "workflowConfigured": workflow.is_file(),
        "workflowPath": str(workflow),
    }

@app.get("/api/dataset/status")
def dataset_status() -> dict[str, Any]:
    raw = os.getenv("INTERIOR_DATASET_ROOT", "").strip()
    if not raw:
        return {"configured": False, "message": "Set INTERIOR_DATASET_ROOT in .env.local."}
    root = Path(raw).expanduser()
    if not root.exists() or not root.is_dir():
        return {"configured": True, "exists": False, "path": str(root), "image_count": 0}
    categories: dict[str, int] = {}
    total = 0
    for child in sorted(root.iterdir()):
        if child.is_dir():
            count = sum(1 for p in child.rglob("*") if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS)
            if count:
                categories[child.name] = count
                total += count
    if not categories:
        total = sum(1 for p in root.rglob("*") if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS)
    return {"configured": True, "exists": True, "path": str(root), "image_count": total, "categories": categories}

@app.post("/api/design/generate")
async def generate_design(request: DesignRequest) -> dict[str, Any]:
    """Run an exported ComfyUI API workflow on the local machine."""
    path = workflow_path()
    if not path.is_file():
        raise HTTPException(
            status_code=503,
            detail=f"ComfyUI workflow is not configured. Export a workflow in API format and save it to {path}, then configure COMFYUI_PROMPT_NODE_ID. The editor still works without image generation.",
        )
    try:
        workflow = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=500, detail=f"Could not read ComfyUI workflow: {exc}") from exc
    if not isinstance(workflow, dict) or not workflow:
        raise HTTPException(status_code=400, detail="The ComfyUI API workflow must be a non-empty JSON object.")

    prompt_node = os.getenv("COMFYUI_PROMPT_NODE_ID", "").strip()
    if not prompt_node:
        raise HTTPException(status_code=503, detail="Set COMFYUI_PROMPT_NODE_ID to the node ID in your ComfyUI API workflow.")
    node = workflow.get(prompt_node)
    if not isinstance(node, dict) or not isinstance(node.get("inputs"), dict):
        raise HTTPException(status_code=400, detail=f"Prompt node {prompt_node!r} is not present in the workflow.")
    prompt_text = f"{request.prompt}\nRoom type: {request.roomType}. Style: {request.style}. Room dimensions: {request.dimensions}. Furniture layout: {json.dumps([item.model_dump() for item in request.items])}"
    prompt_input = "text" if "text" in node["inputs"] else "prompt" if "prompt" in node["inputs"] else None
    if prompt_input is None:
        raise HTTPException(status_code=400, detail=f"Prompt node {prompt_node} must have a 'text' or 'prompt' input.")
    node["inputs"][prompt_input] = prompt_text

    base = os.getenv("COMFYUI_URL", "http://127.0.0.1:8188").rstrip("/")
    timeout_seconds = max(30, min(int(os.getenv("COMFYUI_TIMEOUT_SECONDS", "240")), 1800))
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(30.0, read=timeout_seconds)) as client:
            if request.sourceImage and request.sourceImage.startswith("data:image/"):
                image_node_id = os.getenv("COMFYUI_IMAGE_NODE_ID", "").strip()
                if image_node_id:
                    image_node = workflow.get(image_node_id)
                    if not isinstance(image_node, dict) or not isinstance(image_node.get("inputs"), dict) or "image" not in image_node["inputs"]:
                        raise HTTPException(status_code=400, detail=f"Image node {image_node_id} must have an 'image' input.")
                    try:
                        header, encoded = request.sourceImage.split(",", 1)
                        suffix = ".png" if "png" in header else ".webp" if "webp" in header else ".jpg"
                        raw_image = base64.b64decode(encoded, validate=True)
                    except Exception as exc:
                        raise HTTPException(status_code=400, detail="Uploaded image data URL is invalid.") from exc
                    upload = await client.post(f"{base}/upload/image", files={"image": (f"room-reference{suffix}", raw_image, header.split(";")[0].replace("data:", ""))}, data={"overwrite": "true"})
                    upload.raise_for_status()
                    image_node["inputs"]["image"] = upload.json()["name"]
            submitted = await client.post(f"{base}/prompt", json={"prompt": workflow})
            submitted.raise_for_status()
            prompt_id = submitted.json().get("prompt_id")
            if not prompt_id:
                raise HTTPException(status_code=502, detail="ComfyUI did not return a prompt_id.")
            deadline = time.monotonic() + timeout_seconds
            history: dict[str, Any] = {}
            while time.monotonic() < deadline:
                await __import__("asyncio").sleep(1.0)
                poll = await client.get(f"{base}/history/{prompt_id}")
                poll.raise_for_status()
                payload = poll.json()
                history = payload.get(prompt_id, {}) if isinstance(payload, dict) else {}
                outputs = history.get("outputs", {})
                image_record = next((img for output in outputs.values() for img in output.get("images", [])), None)
                if image_record:
                    view = await client.get(f"{base}/view", params={"filename": image_record["filename"], "subfolder": image_record.get("subfolder", ""), "type": image_record.get("type", "output")})
                    view.raise_for_status()
                    mime = view.headers.get("content-type", "image/png").split(";")[0]
                    return {"imageDataUrl": f"data:{mime};base64,{base64.b64encode(view.content).decode('ascii')}", "message": "Generated with the configured local ComfyUI workflow.", "promptId": prompt_id}
                if history.get("status", {}).get("status_str") == "error":
                    raise HTTPException(status_code=502, detail="ComfyUI reported a workflow error. Check the ComfyUI console for node-level details.")
            raise HTTPException(status_code=504, detail=f"ComfyUI generation exceeded {timeout_seconds} seconds. Prompt ID: {prompt_id}")
    except HTTPException:
        raise
    except httpx.ConnectError as exc:
        raise HTTPException(status_code=503, detail=f"Cannot connect to ComfyUI at {base}. Start ComfyUI and verify COMFYUI_URL.") from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=502, detail=f"ComfyUI returned HTTP {exc.response.status_code}: {exc.response.text[:500]}") from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"ComfyUI request failed: {exc}") from exc
