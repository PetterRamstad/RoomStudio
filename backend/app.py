from __future__ import annotations

import base64
import hmac
import ipaddress
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx
from PIL import Image, UnidentifiedImageError
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env.local")
load_dotenv(ROOT / ".env")

from backend.services.inspatio_worker import worker, TRAJECTORIES
from backend.services.local_paths import interpreter_available, resolve_local_path
from backend.services.vision import VisionService
from backend.routes.roomstudio import router as roomstudio_router, room_store as _room_store
from backend.services.workflow import REGISTERED_TOOLS

def validate_deployment_configuration() -> None:
    """Fail closed when a remotely reachable deployment is missing API protection."""
    mode = os.getenv("ROOMSTUDIO_DEPLOYMENT_MODE", "local").strip().lower()
    if mode not in {"local", "remote"}:
        raise RuntimeError("ROOMSTUDIO_DEPLOYMENT_MODE must be either 'local' or 'remote'.")

    if mode == "remote":
        if not os.getenv("ROOMSTUDIO_API_TOKEN", "").strip():
            raise RuntimeError(
                "ROOMSTUDIO_DEPLOYMENT_MODE=remote requires ROOMSTUDIO_API_TOKEN. "
                "Do not expose the API publicly without authentication."
            )
        origins = [x.strip() for x in os.getenv("CORS_ORIGINS", "").split(",") if x.strip()]
        if not origins or "*" in origins:
            raise RuntimeError(
                "Remote mode requires explicit CORS_ORIGINS entries and does not allow '*'. "
                "CORS is not authentication."
            )


def _is_loopback_client(request: Request) -> bool:
    """Allow only localhost callers in local mode, even if the server was bound widely."""
    if request.client is None:
        return False
    host = request.client.host
    # Starlette's in-process test client uses this synthetic peer name.
    if host == "testclient":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class APIKeyMiddleware(BaseHTTPMiddleware):
    """Apply the configured bearer-token policy to APIs and asset downloads."""

    async def dispatch(self, request: Request, call_next):
        if request.method != "OPTIONS":
            remote_mode = os.getenv("ROOMSTUDIO_DEPLOYMENT_MODE", "local").strip().lower() == "remote"
            if not remote_mode and not _is_loopback_client(request):
                return JSONResponse(
                    status_code=403,
                    content={"detail": "RoomStudio is in local-only mode. Use remote deployment mode with authentication for remote clients."},
                )

            expected = os.getenv("ROOMSTUDIO_API_TOKEN", "").strip()
            if expected or remote_mode:
                authorization = request.headers.get("authorization", "")
                scheme, separator, provided = authorization.partition(" ")
                if (not separator or scheme.lower() != "bearer"
                        or not hmac.compare_digest(provided.strip(), expected)):
                    return JSONResponse(
                        status_code=401,
                        content={"detail": "Missing or invalid API bearer token."},
                    )
        return await call_next(request)


class RequestSizeLimitMiddleware(BaseHTTPMiddleware):
    """Reject oversized JSON/image requests before FastAPI parses and decodes them."""

    async def dispatch(self, request: Request, call_next):
        raw_limit = os.getenv("ROOMSTUDIO_MAX_REQUEST_BYTES", str(45 * 1024 * 1024))
        try:
            max_bytes = max(1, int(raw_limit))
        except ValueError:
            max_bytes = 45 * 1024 * 1024
        declared_length = request.headers.get("content-length")
        if declared_length:
            try:
                content_length = int(declared_length)
            except ValueError:
                return JSONResponse(status_code=400, content={"detail": "Invalid Content-Length header."})
            if content_length < 0:
                return JSONResponse(status_code=400, content={"detail": "Invalid Content-Length header."})
            if content_length > max_bytes:
                return JSONResponse(
                    status_code=413,
                    content={"detail": f"Request body exceeds the configured {max_bytes}-byte limit."},
                )
        return await call_next(request)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Validate deployment security configuration when the API starts."""
    validate_deployment_configuration()
    yield


app = FastAPI(title="RoomStudio Local API", version="0.4.0", lifespan=lifespan)
origins = [x.strip() for x in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if x.strip()]
app.include_router(roomstudio_router)
app.add_middleware(APIKeyMiddleware)
app.add_middleware(RequestSizeLimitMiddleware)
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=False, allow_methods=["GET", "POST", "PATCH", "OPTIONS"], allow_headers=["Content-Type", "Authorization"])

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}
DEFAULT_SWARMUI_URL = "http://127.0.0.1:7801"
DEFAULT_MODEL = "OfficialStableDiffusion/sd_xl_base_1.0"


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
    dimensions: dict[str, float] = Field(default_factory=dict)
    items: list[RoomItem] = Field(default_factory=list, max_length=100)
    sourceImage: str | None = None
    maskImage: str | None = None
    targetFurniture: str = Field(default="furniture", max_length=120)


class StoredRoomReplacementRequest(BaseModel):
    maskAssetId: str = Field(min_length=1, max_length=64)
    productId: str = Field(min_length=1, max_length=120)
    prompt: str = Field(min_length=1, max_length=4000)
    style: str = Field(default="Scandinavian", max_length=100)
    roomType: str = Field(default="Living room", max_length=100)
    targetFurniture: str = Field(default="furniture", min_length=1, max_length=120)
    dimensions: dict[str, float] = Field(default_factory=dict)


def swarmui_url() -> str:
    return os.getenv("SWARMUI_URL", DEFAULT_SWARMUI_URL).rstrip("/")


def dataset_info() -> dict[str, Any]:
    raw = os.getenv("INTERIOR_DATASET_ROOT", "").strip()
    if not raw:
        return {"datasetConfigured": False, "datasetExists": False}
    root = Path(raw).expanduser()
    return {
        "datasetConfigured": True,
        "datasetExists": root.is_dir(),
        "datasetPath": str(root),
    }


def _data_url(value: str, field_name: str) -> str:
    if not value.startswith("data:image/") or "," not in value:
        raise HTTPException(status_code=400, detail=f"{field_name} must be an image data URL.")
    try:
        header, encoded = value.split(",", 1)
        if ";base64" not in header:
            raise HTTPException(status_code=400, detail=f"{field_name} must use base64 encoding.")
        try:
            max_upload_bytes = max(1, int(os.getenv("ROOMSTUDIO_MAX_UPLOAD_BYTES", str(15 * 1024 * 1024))))
        except ValueError:
            max_upload_bytes = 15 * 1024 * 1024
        # Reject before allocating decoded bytes. Base64 expands binary data by roughly 4/3.
        if len(encoded) > ((max_upload_bytes + 2) // 3) * 4:
            raise HTTPException(
                status_code=413,
                detail=f"{field_name} exceeds the configured {max_upload_bytes}-byte upload limit.",
            )
        decoded = base64.b64decode(encoded, validate=True)
        if len(decoded) > max_upload_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"{field_name} exceeds the configured {max_upload_bytes}-byte upload limit.",
            )
    except HTTPException:
        raise
    except (ValueError, base64.binascii.Error) as exc:
        raise HTTPException(status_code=400, detail=f"{field_name} is not valid base64 image data.") from exc
    return value


def _image_dimensions(value: str, field_name: str) -> tuple[int, int]:
    """Decode an image data URL and return its pixel dimensions safely."""
    try:
        _header, encoded = value.split(",", 1)
        raw = base64.b64decode(encoded, validate=True)
        with Image.open(BytesIO(raw)) as image:
            width, height = image.size
            image.verify()
    except (ValueError, base64.binascii.Error, UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise HTTPException(
            status_code=400,
            detail=f"{field_name} could not be decoded as a valid image.",
        ) from exc

    if width < 1 or height < 1 or width * height > 40_000_000:
        raise HTTPException(
            status_code=400,
            detail=f"{field_name} has invalid dimensions or exceeds the 40-megapixel limit.",
        )
    return width, height


def _inpainting_output_dimensions(source_width: int, source_height: int) -> tuple[int, int]:
    """Choose SDXL-friendly dimensions close to the source aspect ratio.

    Candidate dimensions use 64-pixel steps, are at most 1152 pixels on either
    side, and stay within roughly one megapixel to keep GPU memory bounded.
    """
    if source_width < 1 or source_height < 1:
        raise ValueError("Source image dimensions must be positive.")

    source_aspect = source_width / source_height
    candidates: list[tuple[float, int, int, int]] = []
    for width in range(384, 1153, 64):
        for height in range(384, 1153, 64):
            area = width * height
            if area > 1024 * 1024:
                continue
            aspect_error = abs((width / height) / source_aspect - 1.0)
            candidates.append((aspect_error, area, width, height))

    # Prefer the largest image that keeps aspect-ratio distortion below 2.5%.
    close_matches = [item for item in candidates if item[0] <= 0.025]
    if close_matches:
        selected = max(close_matches, key=lambda item: (item[1], -item[0]))
    else:
        # For unusual panoramas, prioritize the closest possible aspect ratio.
        best_error = min(item[0] for item in candidates)
        close_matches = [item for item in candidates if item[0] <= best_error + 0.005]
        selected = max(close_matches, key=lambda item: (item[1], -item[0]))

    return selected[2], selected[3]


def _session_cookie() -> dict[str, str]:
    token = os.getenv("SWARMUI_TOKEN", "").strip()
    return {"swarm_token": token} if token else {}


async def _generate_with_swarmui(request: DesignRequest) -> dict[str, Any]:
    base = swarmui_url()
    timeout_seconds = max(30, min(int(os.getenv("SWARMUI_TIMEOUT_SECONDS", "600")), 1800))
    model = os.getenv("SWARMUI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
    try:
        inpaint_creativity = float(os.getenv("SWARMUI_INPAINT_CREATIVITY", "0.90"))
    except ValueError:
        inpaint_creativity = 0.90
    inpaint_creativity = max(0.6, min(inpaint_creativity, 1.0))
    try:
        inpaint_steps = int(os.getenv("SWARMUI_INPAINT_STEPS", "35"))
    except ValueError:
        inpaint_steps = 35
    inpaint_steps = max(20, min(inpaint_steps, 50))
    prompt = (
        f"{request.prompt}\nRoom type: {request.roomType}. Style: {request.style}. "
        f"Room dimensions: {request.dimensions}."
    )
    payload: dict[str, Any] = {
        "images": 1,
        "prompt": prompt,
        "negativeprompt": "blurry, distorted architecture, warped furniture, duplicate furniture, text, watermark",
        "model": model,
        "width": 1024,
        "height": 1024,
        "steps": 25,
        "cfgscale": 7.0,
        "seed": -1,
    }

    if request.sourceImage:
        _data_url(request.sourceImage, "sourceImage")
        if not request.maskImage:
            raise HTTPException(
                status_code=400,
                detail="To preserve the room while replacing furniture, paint a mask over the target furniture first.",
            )
        _data_url(request.maskImage, "maskImage")

        source_width, source_height = _image_dimensions(request.sourceImage, "sourceImage")
        mask_width, mask_height = _image_dimensions(request.maskImage, "maskImage")
        if (source_width, source_height) != (mask_width, mask_height):
            raise HTTPException(
                status_code=400,
                detail=(
                    "The source photo and mask must have identical dimensions. "
                    f"Source is {source_width}x{source_height}; mask is {mask_width}x{mask_height}. "
                    "Recreate the mask after uploading the current source photo."
                ),
            )

        payload["width"], payload["height"] = _inpainting_output_dimensions(source_width, source_height)
        prompt += (
            f"\nFurniture replacement objective: replace the entire masked {request.targetFurniture} "
            "with the specific replacement described in the user's design brief. Treat explicit color, "
            "upholstery material, silhouette, and seat-count instructions as requirements, not suggestions. "
            "Apply the requested color to the actual main upholstery surfaces: backrest, seat cushions, "
            "arms, and upholstered base where visible. Do not satisfy the color request by changing only "
            "throw pillows, accent cushions, piping, or small decorative details. The main body upholstery "
            "must clearly show the requested color and must not retain the original upholstery color. "
            "Edit every part of the target that is covered by the white mask. "
            "Preserve the camera view, room architecture, windows, walls, floor, lighting, and all "
            "unmasked furniture. Do not redesign the room."
        )
        payload["negativeprompt"] += (
            ", unchanged target furniture, unchanged original upholstery, color applied only to throw "
            "pillows, color applied only to decorative cushions, original upholstery color retained"
        )
        payload.update({
            "prompt": prompt,
            "initimage": request.sourceImage,
            "maskimage": request.maskImage,
            # More denoising helps clearly specified changes such as upholstery color.
            # Composite masking still preserves the area outside the selected mask.
            "initimagecreativity": inpaint_creativity,
            "steps": inpaint_steps,
            "cfgscale": 8.0,
            "maskblur": 6,
            "maskgrow": 4,
            "initimagerecompositemask": True,
        })
    else:
        layout = [
            {"name": item.name, "x": item.x, "z": item.z, "width": item.w, "depth": item.d}
            for item in request.items
        ]
        payload["prompt"] += f" Furniture and decor layout: {layout}."

    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(30.0, read=timeout_seconds),
            cookies=_session_cookie(),
        ) as client:
            session_response = await client.post(f"{base}/API/GetNewSession", json={})
            session_response.raise_for_status()
            session_data = session_response.json()
            session_id = session_data.get("session_id")
            if not session_id:
                raise HTTPException(
                    status_code=502,
                    detail=f"SwarmUI did not return a session ID: {session_data.get('error', 'unknown response')}",
                )

            payload["session_id"] = session_id
            response = await client.post(f"{base}/API/GenerateText2Image", json=payload)
            response.raise_for_status()
            generated = response.json()
            if generated.get("error") or generated.get("error_id"):
                raise HTTPException(
                    status_code=502,
                    detail=f"SwarmUI generation error: {generated.get('error') or generated.get('error_id')}",
                )
            images = generated.get("images")
            if not isinstance(images, list) or not images:
                raise HTTPException(status_code=502, detail="SwarmUI returned no generated images.")

            image_result = images[0]
            if isinstance(image_result, dict):
                image_result = image_result.get("image") or image_result.get("path")
            if not isinstance(image_result, str):
                raise HTTPException(status_code=502, detail="SwarmUI returned an unsupported image result.")
            if image_result.startswith("data:image/"):
                image_data_url = image_result
            else:
                parsed = urlparse(image_result)
                if parsed.scheme or parsed.netloc or ".." in parsed.path.split("/"):
                    raise HTTPException(status_code=502, detail="SwarmUI returned an unsafe image path.")
                image_path = image_result.lstrip("/")
                if not image_path.startswith("View/"):
                    raise HTTPException(status_code=502, detail="SwarmUI returned an unexpected image path.")
                image_response = await client.get(f"{base}/{image_path}")
                image_response.raise_for_status()
                mime = image_response.headers.get("content-type", "image/png").split(";", 1)[0]
                image_data_url = f"data:{mime};base64,{base64.b64encode(image_response.content).decode('ascii')}"

            mode = "furniture-replacement" if request.sourceImage and request.maskImage else "text-to-image"
            message = (
                "SwarmUI generated an inpainted result using your furniture mask. Review the result for changes outside the mask."
                if mode == "furniture-replacement"
                else "Generated with your local SwarmUI model."
            )
            return {"imageDataUrl": image_data_url, "message": message, "mode": mode, "model": model}
    except HTTPException:
        raise
    except httpx.ConnectError as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Cannot connect to SwarmUI at {base}. Start SwarmUI and verify SWARMUI_URL.",
        ) from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"SwarmUI returned HTTP {exc.response.status_code}: {exc.response.text[:500]}",
        ) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"SwarmUI request failed: {exc}") from exc


def inspatio_world_status() -> dict[str, Any]:
    """Report local InSpatio-World files without importing or loading heavy ML packages."""
    raw_root = os.getenv("INSPATIO_WORLD_ROOT", "").strip()
    if not raw_root:
        return {
            "configured": False,
            "state": "not_configured",
            "integrationImplemented": True,
            "message": "Set INSPATIO_WORLD_ROOT to an isolated InSpatio-World 1.5 checkout to inspect its local readiness.",
        }

    root = resolve_local_path(raw_root)
    if root is None:
        return {"configured": False, "state": "not_configured", "integrationImplemented": True}
    if not root.is_dir():
        return {
            "configured": True,
            "state": "repository_missing",
            "integrationImplemented": False,
            "repositoryRoot": str(root),
            "message": "INSPATIO_WORLD_ROOT does not point to an existing directory.",
        }

    required_sources = [
        root / "run_scene_inference.py",
        root / "pipeline" / "depth_estimation.py",
        root / "configs" / "inference_1.3b.yaml",
    ]
    missing_sources = [str(path) for path in required_sources if not path.is_file()]
    required_weights = [
        root / "checkpoints" / "InSpatio-World-1.3B" / "InSpatio-World-1.5-1.3B.safetensors",
        root / "checkpoints" / "Wan2.1-T2V-1.3B",
        root / "checkpoints" / "depth",
    ]
    missing_weights = [
        str(path) for path in required_weights
        if not (path.is_file() if path.suffix else path.is_dir())
    ]

    python_raw = os.getenv("INSPATIO_WORLD_PYTHON", "").strip()
    python_path = resolve_local_path(python_raw)
    python_available = interpreter_available(python_raw)

    if missing_sources:
        state = "source_incomplete"
    elif missing_weights:
        state = "weights_incomplete"
    elif not python_available:
        state = "python_not_configured"
    else:
        state = "ready_for_smoke_test"

    return {
        "configured": True,
        "state": state,
        "integrationImplemented": True,
        "repositoryRoot": str(root),
        "inferencePythonConfigured": bool(python_raw),
        "inferencePythonExists": python_available,
        "missingSourceFiles": missing_sources,
        "missingWeightPaths": missing_weights,
        "message": (
            "File checks only. Run an inference smoke test before integrating or exposing this model in the UI."
            if state == "ready_for_smoke_test"
            else "InSpatio is not yet ready for a smoke test. See docs/SPATIAL_MODEL_INTEGRATION.md."
        ),
    }


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "roomstudio-local-api"}


@app.get("/api/dependencies/status")
async def dependency_status() -> dict[str, Any]:
    """Report local dependency reachability without creating sessions or starting inference."""
    vision = VisionService.status()
    spatial = worker.status()
    base = swarmui_url()
    swarm_state: dict[str, Any]
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(3.0, connect=2.0), follow_redirects=True) as client:
            response = await client.get(base)
        swarm_state = {
            "state": "reachable" if response.status_code < 500 else "http_error",
            "statusCode": response.status_code,
            "message": "SwarmUI HTTP endpoint responded. This does not prove generation or inpainting works.",
        }
    except httpx.HTTPError as exc:
        swarm_state = {
            "state": "unreachable",
            "message": f"Could not reach SwarmUI base URL: {type(exc).__name__}.",
        }
    return {
        "localApi": {"state": "reachable"},
        "swarmui": swarm_state,
        "vision": vision,
        "inspatio": spatial,
        "checkedAt": datetime.now(timezone.utc).isoformat(),
        "note": "File/package checks and HTTP reachability are not model inference smoke tests.",
    }


@app.get("/api/status")
def status() -> dict[str, Any]:
    return {
        "api": "ok",
        "swarmuiUrl": swarmui_url(),
        "swarmuiModel": os.getenv("SWARMUI_MODEL", DEFAULT_MODEL),
        "swarmuiTokenConfigured": bool(os.getenv("SWARMUI_TOKEN", "").strip()),
        **dataset_info(),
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


@app.get("/api/spatial/inspatio/status")
def spatial_inspatio_status() -> dict[str, Any]:
    """Return worker configuration and queue status without loading model weights."""
    return {**worker.status(), "integrationImplemented": True}


class InSpatioJobRequest(BaseModel):
    sourceImage: str = Field(min_length=32, max_length=21_000_000)
    trajectory: str = Field(default="orbit", pattern=r"^(orbit|zoom|static)$")
    roomId: str | None = Field(default=None, max_length=64)
    roomType: str = Field(default="Living room", max_length=100)
    inputSource: str = Field(default="original", pattern=r"^(original|generated)$")


@app.post("/api/spatial/inspatio/jobs", status_code=202)
def create_inspatio_job(request: InSpatioJobRequest) -> dict[str, Any]:
    """Queue a viewpoint exploration job using the separate InSpatio Python environment."""
    try:
        job = worker.submit(request.sourceImage, request.trajectory, request.roomId, request.roomType, request.inputSource)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except OverflowError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return job


@app.get("/api/spatial/inspatio/jobs/{job_id}")
def get_inspatio_job(job_id: str) -> dict[str, Any]:
    job = worker.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="InSpatio job was not found in persistent storage.")
    return job.public()


@app.post("/api/spatial/inspatio/jobs/{job_id}/retry", status_code=202)
def retry_inspatio_job(job_id: str) -> dict[str, Any]:
    """Explicitly retry a failed job using the exact persisted input asset."""
    try:
        return worker.retry(job_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except OverflowError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.get("/api/spatial/inspatio/jobs/{job_id}/result")
def get_inspatio_result(job_id: str) -> Response:
    job = worker.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="InSpatio job was not found in persistent storage.")
    path = worker.result_path(job_id)
    if not path:
        if job.state in {"queued", "running"}:
            raise HTTPException(status_code=409, detail="InSpatio job has not completed.")
        raise HTTPException(status_code=404, detail=job.error or "No result video was produced.")
    return FileResponse(path, media_type="video/mp4", filename=f"inspatio-{job_id}.mp4")




async def _generate_stored_room_replacement(
    room_id: str, request: StoredRoomReplacementRequest
) -> dict[str, Any]:
    """Inpaint a persisted room using a mask asset owned by that room and save a new version."""
    store = _room_store()
    room = store.get_room(room_id)
    if room is None or room.get("sourceAsset") is None:
        raise HTTPException(status_code=404, detail="Room or source image was not found.")
    product = store.get_product(request.productId)
    if product is None or not product.get("enabled", True):
        raise HTTPException(status_code=404, detail="Active catalog product was not found.")

    mask_asset = next(
        (asset for asset in room.get("assets", [])
         if asset["id"] == request.maskAssetId and asset["kind"] == "segmentation-mask"
         and asset["mimeType"] == "image/png"),
        None,
    )
    if mask_asset is None:
        raise HTTPException(
            status_code=400,
            detail="maskAssetId must be a reviewed PNG segmentation mask belonging to this room.",
        )
    try:
        source_path = store.get_asset_path(room_id, room["sourceAsset"]["id"])
        mask_path = store.get_asset_path(room_id, mask_asset["id"])
    except (KeyError, FileNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    from io import BytesIO
    from PIL import Image, UnidentifiedImageError

    try:
        with Image.open(source_path) as source:
            source.verify()
        with Image.open(source_path) as source:
            source_width, source_height = source.size
        with Image.open(mask_path) as mask:
            mask.verify()
        with Image.open(mask_path) as mask:
            mask_width, mask_height = mask.size
            grayscale = mask.convert("L")
            mask_histogram = grayscale.histogram()
            total_pixels = mask_width * mask_height
            white_pixels = sum(mask_histogram[1:])
            black_pixels = mask_histogram[0]
        if (source_width, source_height) != (mask_width, mask_height):
            raise HTTPException(status_code=400, detail="Mask dimensions must match the stored source image.")
        if not total_pixels or white_pixels == 0 or black_pixels == 0:
            raise HTTPException(status_code=400, detail="Mask must include both edited and preserved pixels.")
        if white_pixels / total_pixels >= 0.99 or white_pixels / total_pixels <= 0.0001:
            raise HTTPException(status_code=400, detail="Mask covers an implausible portion of the photo; refine it before replacement.")

        source_data = base64.b64encode(source_path.read_bytes()).decode("ascii")
        mask_data = base64.b64encode(mask_path.read_bytes()).decode("ascii")
        product_description = (
            f"Selected catalog item: {product['name']}. Category: {product['category']}. "
            f"Style tags: {', '.join(product.get('styleTags', [])) or 'unspecified'}. "
            f"Materials and colors: {', '.join(product.get('colorMaterial', [])) or 'unspecified'}."
        )
        dimensions = product.get("dimensions") or {}
        if product.get("dimensionsVerified") and any(dimensions.get(key) for key in ("widthMm", "heightMm", "depthMm")):
            product_description += (
                " Verified dimensions in millimeters: "
                f"width={dimensions.get('widthMm')}, height={dimensions.get('heightMm')}, "
                f"depth={dimensions.get('depthMm')}."
            )
        design_request = DesignRequest(
            prompt=f"{request.prompt}\n{product_description}",
            style=request.style,
            roomType=request.roomType,
            dimensions=request.dimensions,
            items=[],
            sourceImage=f"data:image/png;base64,{source_data}",
            maskImage=f"data:image/png;base64,{mask_data}",
            targetFurniture=request.targetFurniture,
        )
        generated = await _generate_with_swarmui(design_request)
        image_data_url = generated.get("imageDataUrl", "")
        if not isinstance(image_data_url, str) or not image_data_url.startswith("data:image/") or "," not in image_data_url:
            raise HTTPException(status_code=502, detail="SwarmUI returned no usable image data URL.")
        header, encoded = image_data_url.split(",", 1)
        mime = header[5:].split(";", 1)[0].lower()
        if mime not in {"image/png", "image/jpeg", "image/webp"}:
            raise HTTPException(status_code=502, detail="SwarmUI returned an unsupported image format.")
        try:
            generated_bytes = base64.b64decode(encoded, validate=True)
        except (ValueError, base64.binascii.Error) as exc:
            raise HTTPException(status_code=502, detail="SwarmUI returned invalid base64 image data.") from exc
        if not generated_bytes or len(generated_bytes) > 30 * 1024 * 1024:
            raise HTTPException(status_code=502, detail="Generated image is empty or exceeds the 30 MB result limit.")
        try:
            with Image.open(BytesIO(generated_bytes)) as output:
                output.verify()
            with Image.open(BytesIO(generated_bytes)) as output:
                if output.width * output.height > 40_000_000:
                    raise HTTPException(status_code=502, detail="Generated image exceeds the 40-megapixel safety limit.")
                normalized = output.convert("RGB")
                output_width, output_height = normalized.size
                normalized_png = BytesIO()
                normalized.save(normalized_png, format="PNG", optimize=True)
                output_bytes = normalized_png.getvalue()
        except HTTPException:
            raise
        except (UnidentifiedImageError, OSError) as exc:
            raise HTTPException(status_code=502, detail="SwarmUI result could not be decoded as an image.") from exc

        output_asset = store.save_asset(
            room_id, output_bytes, "design-output", "image/png", output_width, output_height
        )
        version = store.create_design_version(
            room_id, room["sourceAsset"]["id"], output_asset["id"], request.productId,
            request.prompt,
            {
                "style": request.style,
                "roomType": request.roomType,
                "model": generated.get("model"),
                "targetFurniture": request.targetFurniture,
                "maskAssetId": request.maskAssetId,
                "productDimensionsVerified": product.get("dimensionsVerified", False),
            },
        )
        generated["imageDataUrl"] = f"data:image/png;base64,{base64.b64encode(output_bytes).decode('ascii')}"
        generated["outputAsset"] = output_asset
        generated["designVersion"] = version
        generated["product"] = {"id": product["id"], "name": product["name"], "source": product["source"]}
        return generated
    except HTTPException:
        raise


@app.post("/api/rooms/{room_id}/replace")
async def replace_room_furniture(
    room_id: str, request: StoredRoomReplacementRequest
) -> dict[str, Any]:
    return await _generate_stored_room_replacement(room_id, request)


@app.post("/api/design/generate")
async def generate_design(request: DesignRequest) -> dict[str, Any]:
    """Generate a room image or use a user-painted mask to inpaint selected furniture through SwarmUI."""
    return await _generate_with_swarmui(request)


@app.post("/api/agent/workflows/{run_id}/execute")
async def execute_agent_workflow(run_id: str) -> dict[str, Any]:
    """Execute an approved, registered replacement plan after the user selected a reviewed mask."""
    store = _room_store()
    run = store.get_agent_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Agent workflow was not found.")
    if run["status"] != "approved" or not run["approved"]:
        raise HTTPException(status_code=409, detail="Approve this design plan before executing it.")
    if "run_inpainting" not in REGISTERED_TOOLS:
        raise HTTPException(status_code=500, detail="The inpainting tool is not registered.")
    request_data = run["request"]
    mask_asset_id = request_data.get("maskAssetId")
    if not mask_asset_id:
        raise HTTPException(
            status_code=409,
            detail="This plan has no reviewed mask. Run vision detection/segmentation and prepare a new plan with its mask asset ID.",
        )
    room = store.get_room(run["roomId"]) if run.get("roomId") else None
    if room is None:
        raise HTTPException(status_code=404, detail="Room was not found.")
    workflow_events = list(run["events"])
    workflow_events.append({
        "tool": "run_inpainting",
        "status": "running",
        "evidence": {"roomId": run["roomId"], "maskAssetId": mask_asset_id,
                     "productId": request_data.get("productId")},
    })
    running = store.claim_agent_run_for_execution(run_id, workflow_events)
    if running is None:
        latest = store.get_agent_run(run_id)
        if latest is None:
            raise HTTPException(status_code=404, detail="Agent workflow was not found.")
        raise HTTPException(
            status_code=409,
            detail=f"Workflow cannot be executed from its current status: {latest['status']}.",
        )
    replacement_request = StoredRoomReplacementRequest(
        maskAssetId=mask_asset_id,
        productId=request_data["productId"],
        prompt=request_data["prompt"],
        targetFurniture=request_data["targetFurniture"],
        style="Scandinavian",
        roomType=room["roomType"],
    )
    try:
        result = await _generate_stored_room_replacement(run["roomId"], replacement_request)
    except HTTPException as exc:
        workflow_events[-1] = {
            "tool": "run_inpainting",
            "status": "failed",
            "evidence": {"statusCode": exc.status_code, "detail": str(exc.detail)[:500]},
        }
        store.update_agent_run(run_id, status="failed", approved=True, events=workflow_events)
        raise
    except Exception as exc:
        workflow_events[-1] = {
            "tool": "run_inpainting",
            "status": "failed",
            "evidence": {"error": f"{type(exc).__name__}: {str(exc)[:500]}"},
        }
        store.update_agent_run(run_id, status="failed", approved=True, events=workflow_events)
        raise HTTPException(status_code=500, detail="The approved replacement workflow failed. Review the recorded workflow status.") from exc

    workflow_events[-1] = {
        "tool": "run_inpainting",
        "status": "completed",
        "evidence": {
            "outputAssetId": result.get("outputAsset", {}).get("id"),
            "designVersionId": result.get("designVersion", {}).get("id"),
            "productId": request_data.get("productId"),
        },
    }
    completed = store.update_agent_run(run_id, status="completed", approved=True, events=workflow_events)
    return {"workflow": completed, "result": result}
