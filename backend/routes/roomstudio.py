from __future__ import annotations

import base64
import binascii
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from backend.services.room_store import RoomStore
from backend.services.recommender import PreferenceRecommender
from backend.services.workflow import DesignWorkflowService, REGISTERED_TOOLS
from backend.services.vision import VisionNotReady, VisionService

ROOT = Path(__file__).resolve().parents[2]
router = APIRouter()
_vision = VisionService()
_store_cache: tuple[tuple[str, str], RoomStore] | None = None


def room_store() -> RoomStore:
    global _store_cache
    db_path = str(Path(os.getenv("ROOMSTUDIO_DB_PATH", str(ROOT / "data" / "roomstudio.sqlite3"))).expanduser().resolve())
    artifact_root = str(Path(os.getenv("ROOMSTUDIO_ARTIFACT_ROOT", str(ROOT / "outputs" / "roomstudio"))).expanduser().resolve())
    key = (db_path, artifact_root)
    if _store_cache is None or _store_cache[0] != key:
        _store_cache = (key, RoomStore(db_path, artifact_root, recover_interrupted_jobs=True))
    return _store_cache[1]


def decode_image_data_url(value: str, field_name: str) -> tuple[bytes, str]:
    if not value.startswith("data:image/") or "," not in value:
        raise HTTPException(status_code=400, detail=f"{field_name} must be an image data URL.")
    header, encoded = value.split(",", 1)
    mime = header[5:].split(";", 1)[0].lower()
    if mime not in {"image/png", "image/jpeg", "image/webp"} or ";base64" not in header:
        raise HTTPException(status_code=400, detail=f"{field_name} must be a base64 PNG, JPEG, or WebP image.")
    try:
        max_upload_bytes = max(1, int(os.getenv("ROOMSTUDIO_MAX_UPLOAD_BYTES", str(15 * 1024 * 1024))))
    except ValueError:
        max_upload_bytes = 15 * 1024 * 1024
    if len(encoded) > ((max_upload_bytes + 2) // 3) * 4:
        raise HTTPException(
            status_code=413,
            detail=f"{field_name} exceeds the configured {max_upload_bytes}-byte upload limit.",
        )
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise HTTPException(status_code=400, detail=f"{field_name} contains invalid base64.") from exc
    if len(raw) > max_upload_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"{field_name} exceeds the configured {max_upload_bytes}-byte upload limit.",
        )
    return raw, mime


def vision_http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, VisionNotReady):
        return HTTPException(status_code=503, detail=str(exc))
    if isinstance(exc, KeyError):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, ValueError):
        return HTTPException(status_code=400, detail=str(exc))
    return HTTPException(status_code=500, detail=f"Vision processing failed: {type(exc).__name__}: {exc}")

def _box_iou(left: dict[str, float], right: dict[str, float]) -> float:
    """Return intersection-over-union for two pixel-coordinate boxes."""
    x1 = max(float(left["x1"]), float(right["x1"]))
    y1 = max(float(left["y1"]), float(right["y1"]))
    x2 = min(float(left["x2"]), float(right["x2"]))
    y2 = min(float(left["y2"]), float(right["y2"]))
    intersection = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    left_area = max(0.0, float(left["x2"]) - float(left["x1"])) * max(0.0, float(left["y2"]) - float(left["y1"]))
    right_area = max(0.0, float(right["x2"]) - float(right["x1"])) * max(0.0, float(right["y2"]) - float(right["y1"]))
    union = left_area + right_area - intersection
    return intersection / union if union > 0 else 0.0


def _persist_detection_candidates(
    store: RoomStore,
    room_id: str,
    source_asset_id: str,
    prompt: str,
    candidates: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Persist detections and reconcile repeat scans to stable room-object IDs."""
    existing = store.list_room_objects(room_id, limit=2000)
    detected_objects = [
        item for item in existing
        if item.get("attributes", {}).get("visionDetection", {}).get("sourceAssetId") == source_asset_id
    ]
    claimed_ids: set[str] = set()
    persisted: list[dict[str, Any]] = []

    for candidate in candidates:
        label = str(candidate.get("label", "")).strip().rstrip(".").strip()
        box = candidate.get("box") or {}
        if not label or set(box) != {"x1", "y1", "x2", "y2"}:
            raise ValueError("Vision detection returned an invalid label or bounding box.")
        category = label.casefold()
        best_match = None
        best_iou = 0.0
        for item in detected_objects:
            if item["id"] in claimed_ids or item["label"].casefold() != label.casefold() or not item.get("bbox"):
                continue
            overlap = _box_iou(box, item["bbox"])
            if overlap > best_iou:
                best_iou, best_match = overlap, item
        # A modest IoU threshold preserves identity across small model-version
        # coordinate shifts without merging separate instances of the same type.
        if best_match is not None and best_iou < 0.65:
            best_match = None

        attributes = dict(best_match.get("attributes", {})) if best_match else {}
        attributes["visionDetection"] = {
            "sourceAssetId": source_asset_id,
            "prompt": prompt,
            "candidateId": candidate.get("candidateId"),
            "model": candidate.get("model"),
            "lastSeenAt": datetime.now(timezone.utc).isoformat(),
        }
        values = {
            "label": label,
            "category": category,
            "source_asset_id": source_asset_id,
            "confidence": float(candidate.get("confidence", 0.0)),
            "bbox": {key: float(box[key]) for key in ("x1", "y1", "x2", "y2")},
            "coordinate_space": "pixels",
            "attributes": attributes,
            "pipeline_version": "vision-dinov3-dinotxt-v1",
        }
        if best_match is not None:
            obj = store.update_room_object(best_match["id"], room_id, **values)
            claimed_ids.add(obj["id"])
        else:
            obj = store.create_room_object(room_id, **values)
            claimed_ids.add(obj["id"])

        item = dict(candidate)
        # Keep candidateId stable for the UI and expose the canonical object ID.
        item["candidateId"] = obj["id"]
        item["objectId"] = obj["id"]
        item["object"] = obj
        persisted.append(item)

    return persisted


class RoomCreateRequest(BaseModel):
    sourceImage: str = Field(min_length=32, max_length=21_000_000)
    roomType: str = Field(default="Living room", min_length=1, max_length=100)


class ProductCreateRequest(BaseModel):
    id: str = Field(min_length=1, max_length=120)
    name: str = Field(min_length=1, max_length=240)
    category: str = Field(min_length=1, max_length=80)
    source: str = Field(min_length=1, max_length=500)
    productUrl: str | None = Field(default=None, max_length=2000)
    imageUrl: str | None = Field(default=None, max_length=2000)
    attribution: str | None = Field(default=None, max_length=1000)
    dimensions: dict[str, float] = Field(default_factory=dict)
    dimensionsVerified: bool = False
    styleTags: list[str] = Field(default_factory=list, max_length=30)
    colorMaterial: list[str] = Field(default_factory=list, max_length=50)
    price: float | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, max_length=8)
    enabled: bool = True


class PreferenceFeedbackRequest(BaseModel):
    shownProductIds: list[str] = Field(min_length=1, max_length=50)
    chosenProductId: str = Field(min_length=1, max_length=120)
    feedbackType: str = Field(default="choose", pattern=r"^(choose|like|dislike|not_interested)$")


class AgentWorkflowRequest(BaseModel):
    roomId: str = Field(min_length=1, max_length=64)
    targetFurniture: str = Field(min_length=1, max_length=120)
    productId: str = Field(min_length=1, max_length=120)
    maskAssetId: str | None = Field(default=None, max_length=64)
    prompt: str = Field(min_length=1, max_length=4000)


class RoomObjectCreateRequest(BaseModel):
    label: str = Field(min_length=1, max_length=120)
    category: str = Field(min_length=1, max_length=80)
    source_asset_id: str | None = Field(default=None, alias="sourceAssetId", max_length=64)
    confidence: float | None = Field(default=None, ge=0, le=1)
    bbox: dict[str, float] = Field(default_factory=dict)
    coordinate_space: Literal["pixels", "normalized"] = Field(default="pixels", alias="coordinateSpace")
    mask_asset_id: str | None = Field(default=None, alias="maskAssetId", max_length=64)
    cutout_asset_id: str | None = Field(default=None, alias="cutoutAssetId", max_length=64)
    attributes: dict[str, Any] = Field(default_factory=dict)
    embedding_status: Literal["pending", "ready", "failed", "skipped"] = Field(default="pending", alias="embeddingStatus")
    embedding_model: str | None = Field(default=None, alias="embeddingModel", max_length=240)
    embedding_version: str | None = Field(default=None, alias="embeddingVersion", max_length=120)
    embedding_dimension: int | None = Field(default=None, alias="embeddingDimension", ge=1)
    pipeline_version: str = Field(default="1", alias="pipelineVersion", min_length=1, max_length=80)


class RoomObjectUpdateRequest(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=120)
    category: str | None = Field(default=None, min_length=1, max_length=80)
    source_asset_id: str | None = Field(default=None, alias="sourceAssetId", max_length=64)
    confidence: float | None = Field(default=None, ge=0, le=1)
    bbox: dict[str, float] | None = None
    coordinate_space: Literal["pixels", "normalized"] | None = Field(default=None, alias="coordinateSpace")
    mask_asset_id: str | None = Field(default=None, alias="maskAssetId", max_length=64)
    cutout_asset_id: str | None = Field(default=None, alias="cutoutAssetId", max_length=64)
    attributes: dict[str, Any] | None = None
    embedding_status: Literal["pending", "ready", "failed", "skipped"] | None = Field(default=None, alias="embeddingStatus")
    embedding_model: str | None = Field(default=None, alias="embeddingModel", max_length=240)
    embedding_version: str | None = Field(default=None, alias="embeddingVersion", max_length=120)
    embedding_dimension: int | None = Field(default=None, alias="embeddingDimension", ge=1)
    pipeline_version: str | None = Field(default=None, alias="pipelineVersion", min_length=1, max_length=80)


class RoomMaskCreateRequest(BaseModel):
    maskImage: str = Field(min_length=32, max_length=21_000_000)


class VisionDetectRequest(BaseModel):
    roomId: str = Field(min_length=1, max_length=64)
    prompt: str = Field(default="sofa . armchair . chair . dining chair . coffee table . side table . dining table . desk . bed . nightstand . dresser . wardrobe . cabinet . bookshelf . shelf . tv stand . ottoman . bench . floor lamp . table lamp . rug . plant .", min_length=1, max_length=500)
    boxThreshold: float = Field(default=0.30, ge=0.01, le=0.99)
    textThreshold: float = Field(default=0.25, ge=0.01, le=0.99)


class VisionSegmentRequest(BaseModel):
    roomId: str = Field(min_length=1, max_length=64)
    box: list[float] = Field(min_length=4, max_length=4)
    objectId: str | None = Field(default=None, max_length=64)
    label: str | None = Field(default=None, max_length=120)


class DesignVersionCreateRequest(BaseModel):
    outputImage: str = Field(min_length=32, max_length=21_000_000)
    prompt: str = Field(min_length=1, max_length=4000)
    sourceAssetId: str | None = Field(default=None, max_length=64)
    productId: str | None = Field(default=None, max_length=120)
    settings: dict[str, Any] = Field(default_factory=dict)


@router.post("/api/rooms", status_code=201)
def create_room(request: RoomCreateRequest) -> dict[str, Any]:
    raw, _mime = decode_image_data_url(request.sourceImage, "sourceImage")
    try:
        return room_store().ingest_room(raw, room_type=request.roomType)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/rooms")
def list_rooms(limit: int = Query(default=100, ge=1, le=500)) -> dict[str, Any]:
    return {"rooms": room_store().list_rooms(limit=limit)}


@router.get("/api/rooms/{room_id}")
def get_room(room_id: str) -> dict[str, Any]:
    room = room_store().get_room(room_id)
    if room is None:
        raise HTTPException(status_code=404, detail="Room was not found.")
    return room


@router.post("/api/rooms/{room_id}/objects", status_code=201)
def create_room_object(room_id: str, request: RoomObjectCreateRequest) -> dict[str, Any]:
    try:
        return room_store().create_room_object(room_id, **request.model_dump())
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/rooms/{room_id}/objects")
def list_room_objects(
    room_id: str,
    category: str | None = None,
    embedding_status: Literal["pending", "ready", "failed", "skipped"] | None = Query(default=None, alias="embeddingStatus"),
    limit: int = Query(default=500, ge=1, le=2000),
) -> dict[str, Any]:
    store = room_store()
    if store.get_room(room_id) is None:
        raise HTTPException(status_code=404, detail="Room was not found.")
    return {"objects": store.list_room_objects(
        room_id, category=category, embedding_status=embedding_status, limit=limit
    )}


@router.get("/api/rooms/{room_id}/objects/{object_id}")
def get_room_object(room_id: str, object_id: str) -> dict[str, Any]:
    result = room_store().get_room_object(object_id, room_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Room object was not found.")
    return result


@router.patch("/api/rooms/{room_id}/objects/{object_id}")
def update_room_object(
    room_id: str, object_id: str, request: RoomObjectUpdateRequest
) -> dict[str, Any]:
    updates = request.model_dump(exclude_unset=True)
    try:
        return room_store().update_room_object(object_id, room_id, **updates)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/rooms/{room_id}/assets/{asset_id}")
def get_room_asset(room_id: str, asset_id: str) -> Response:
    store = room_store()
    try:
        path = store.get_asset_path(room_id, asset_id)
    except (KeyError, FileNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    room = store.get_room(room_id)
    asset = next((item for item in (room or {}).get("assets", []) if item["id"] == asset_id), None)
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset metadata was not found.")
    return FileResponse(path, media_type=asset["mimeType"])


@router.post("/api/rooms/{room_id}/jobs", status_code=202)
def create_room_job(room_id: str, job_type: str = "manual") -> dict[str, Any]:
    try:
        return room_store().create_job(room_id, job_type)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/api/jobs/{job_id}")
def get_persistent_job(job_id: str) -> dict[str, Any]:
    job = room_store().get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Processing job was not found.")
    return job


@router.get("/api/vision/status")
def vision_status() -> dict[str, Any]:
    return VisionService.status()


@router.post("/api/rooms/{room_id}/masks", status_code=201)
def save_reviewed_room_mask(room_id: str, request: RoomMaskCreateRequest) -> dict[str, Any]:
    store = room_store()
    room = store.get_room(room_id)
    if room is None or room.get("sourceAsset") is None:
        raise HTTPException(status_code=404, detail="Room or source image was not found.")
    raw, mime = decode_image_data_url(request.maskImage, "maskImage")
    if mime != "image/png":
        raise HTTPException(status_code=400, detail="Masks must be PNG images.")
    from io import BytesIO
    from PIL import Image, UnidentifiedImageError
    try:
        with Image.open(BytesIO(raw)) as mask:
            mask.verify()
        with Image.open(BytesIO(raw)) as mask:
            mask_gray = mask.convert("L")
            mask_size = mask_gray.size
            source_path = store.get_asset_path(room_id, room["sourceAsset"]["id"])
            with Image.open(source_path) as source:
                source_size = source.size
            if mask_size != source_size:
                raise HTTPException(status_code=400, detail="Mask dimensions must match the stored source image.")
            binary = mask_gray.point(lambda value: 255 if value >= 128 else 0, mode="L")
            low, high = binary.getextrema()
            if low == high:
                raise HTTPException(status_code=400, detail="Mask must include both edited and preserved pixels.")
            total = mask_size[0] * mask_size[1]
            foreground = sum(binary.histogram()[1:])
            if foreground / total >= 0.99 or foreground / total <= 0.0001:
                raise HTTPException(status_code=400, detail="Mask covers an implausible portion of the image; refine it before replacement.")
            output = BytesIO()
            binary.save(output, format="PNG")
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError) as exc:
        raise HTTPException(status_code=400, detail="maskImage is not a valid PNG image.") from exc
    asset = store.save_asset(room_id, output.getvalue(), "segmentation-mask", "image/png",
                             mask_size[0], mask_size[1])
    return {"maskAsset": asset, "maskUrl": f"/api/rooms/{room_id}/assets/{asset['id']}",
            "reviewRequired": True, "message": "Mask saved. Review the target area before replacement."}


@router.post("/api/vision/detect")
def detect_room_furniture(request: VisionDetectRequest) -> dict[str, Any]:
    store = room_store()
    room = store.get_room(request.roomId)
    if room is None or room.get("sourceAsset") is None:
        raise HTTPException(status_code=404, detail="Room or source image was not found.")
    source_asset_id = room["sourceAsset"]["id"]
    job = store.create_job(request.roomId, "vision-detection", source_asset_id,
                           {"prompt": request.prompt, "boxThreshold": request.boxThreshold,
                            "textThreshold": request.textThreshold})
    store.update_job(job["id"], state="running")
    try:
        image_path = store.get_asset_path(request.roomId, source_asset_id)
        raw_candidates = _vision.detect(image_path, request.prompt, request.boxThreshold, request.textThreshold)
        candidates = _persist_detection_candidates(
            store, request.roomId, source_asset_id, request.prompt, raw_candidates
        )
        finished = store.update_job(job["id"], state="completed", metadata={
            "candidates": candidates,
            "objectIds": [item["objectId"] for item in candidates],
        })
        return {
            "job": finished,
            "candidates": candidates,
            "objects": [item["object"] for item in candidates],
            "message": "Detections are saved as room objects. Review a candidate before segmenting it.",
        }
    except Exception as exc:
        try:
            store.update_job(job["id"], state="failed", error=str(exc), logs=str(exc))
        except Exception:
            pass
        raise vision_http_error(exc) from exc


@router.post("/api/vision/segment", status_code=201)
def segment_room_furniture(request: VisionSegmentRequest) -> dict[str, Any]:
    store = room_store()
    room = store.get_room(request.roomId)
    if room is None or room.get("sourceAsset") is None:
        raise HTTPException(status_code=404, detail="Room or source image was not found.")
    source_asset_id = room["sourceAsset"]["id"]
    room_object = None
    box = request.box
    if request.objectId:
        room_object = store.get_room_object(request.objectId, request.roomId)
        if room_object is None:
            raise HTTPException(status_code=404, detail="Room object was not found.")
        if room_object.get("sourceAssetId") != source_asset_id:
            raise HTTPException(status_code=409, detail="Room object belongs to a different source image.")
        if room_object.get("bbox"):
            stored_box = room_object["bbox"]
            box = [stored_box[key] for key in ("x1", "y1", "x2", "y2")]

    job = store.create_job(request.roomId, "vision-segmentation", source_asset_id, {
        "box": box, "objectId": request.objectId,
    })
    store.update_job(job["id"], state="running")
    try:
        image_path = store.get_asset_path(request.roomId, source_asset_id)
        segmentation_label = room_object.get("label") if room_object else request.label
        result = _vision.segment(image_path, box, segmentation_label or "furniture")
        from io import BytesIO
        from PIL import Image, UnidentifiedImageError

        try:
            with Image.open(BytesIO(result["maskBytes"])) as mask_source:
                mask = mask_source.convert("L")
            with Image.open(image_path) as source_image:
                source_size = source_image.size
                source_rgba = source_image.convert("RGBA")
            if mask.size != source_size or tuple(source_size) != (int(result["width"]), int(result["height"])):
                raise ValueError("DINOv3 mask dimensions must match the stored source image.")
            binary_mask = mask.point(lambda value: 255 if value >= 128 else 0, mode="L")
            foreground = sum(binary_mask.histogram()[1:])
            total_pixels = source_size[0] * source_size[1]
            area_ratio = foreground / total_pixels if total_pixels else 0.0
            if area_ratio <= 0.0001 or area_ratio >= 0.99:
                raise ValueError("DINOv3 returned an implausibly empty or full-image mask; choose another candidate.")
            mask_output = BytesIO()
            binary_mask.save(mask_output, format="PNG")
        except (UnidentifiedImageError, OSError, KeyError) as exc:
            raise ValueError("DINOv3 returned an invalid PNG mask.") from exc

        asset = store.save_asset(
            request.roomId, mask_output.getvalue(), "segmentation-mask", "image/png",
            source_size[0], source_size[1],
        )
        cutout_asset = None
        updated_object = None
        if room_object is not None:
            source_rgba.putalpha(binary_mask)
            cutout_output = BytesIO()
            source_rgba.save(cutout_output, format="PNG", optimize=True)
            cutout_asset = store.save_asset(
                request.roomId, cutout_output.getvalue(), "object-cutout", "image/png",
                source_size[0], source_size[1],
            )
            attributes = dict(room_object.get("attributes") or {})
            attributes["segmentation"] = {
                "status": "proposed",
                "confidence": float(result["confidence"]),
                "areaRatio": area_ratio,
                "model": result.get("model"),
                "jobId": job["id"],
            }
            updated_object = store.update_room_object(
                room_object["id"], request.roomId,
                mask_asset_id=asset["id"],
                cutout_asset_id=cutout_asset["id"],
                attributes=attributes,
            )

        finished = store.update_job(
            job["id"], state="completed", output_asset_id=asset["id"],
            metadata={
                "confidence": float(result["confidence"]),
                "areaRatio": area_ratio,
                "model": result.get("model"),
                "objectId": room_object["id"] if room_object else None,
                "cutoutAssetId": cutout_asset["id"] if cutout_asset else None,
            },
        )
        return {
            "job": finished,
            "maskAsset": asset,
            "maskUrl": f"/api/rooms/{request.roomId}/assets/{asset['id']}",
            "cutoutAsset": cutout_asset,
            "object": updated_object,
            "confidence": float(result["confidence"]),
            "areaRatio": area_ratio,
            "reviewRequired": True,
        }
    except Exception as exc:
        try:
            store.update_job(job["id"], state="failed", error=str(exc), logs=str(exc))
        except Exception:
            pass
        raise vision_http_error(exc) from exc


@router.post("/api/catalog/products", status_code=201)
def add_catalog_product(request: ProductCreateRequest) -> dict[str, Any]:
    try:
        return room_store().add_product(request.model_dump())
    except ValueError as exc:
        status = 409 if "already exists" in str(exc) else 400
        raise HTTPException(status_code=status, detail=str(exc)) from exc


@router.get("/api/catalog/products")
def list_catalog_products(category: str | None = None,
                          limit: int = Query(default=100, ge=1, le=500)) -> dict[str, Any]:
    return {"products": room_store().list_products(category=category, limit=limit)}


@router.get("/api/catalog/recommendations")
def get_catalog_recommendations(
    profileId: str = "local",
    category: str | None = None,
    maxPrice: float | None = Query(default=None, ge=0),
    maxWidthMM: float | None = Query(default=None, gt=0),
    maxDepthMM: float | None = Query(default=None, gt=0),
) -> dict[str, Any]:
    if not profileId.strip() or len(profileId) > 120:
        raise HTTPException(status_code=400, detail="Profile ID must contain 1 to 120 characters.")
    recommender = PreferenceRecommender(room_store())
    ranked = recommender.rank(profileId, category=category, max_price=maxPrice,
                               max_width_mm=maxWidthMM, max_depth_mm=maxDepthMM)
    # The UI displays the first five products. Vary this round without discarding any candidates.
    products = recommender.diversify_round(ranked, round_size=5)
    return {"profile": recommender.get_profile(profileId), "products": products}


@router.get("/api/preferences/{profile_id}")
def get_preference_profile(profile_id: str) -> dict[str, Any]:
    if not profile_id.strip() or len(profile_id) > 120:
        raise HTTPException(status_code=400, detail="Profile ID must contain 1 to 120 characters.")
    return PreferenceRecommender(room_store()).get_profile(profile_id)


@router.post("/api/preferences/{profile_id}/feedback")
def record_preference_feedback(profile_id: str, request: PreferenceFeedbackRequest) -> dict[str, Any]:
    try:
        return PreferenceRecommender(room_store()).record_choice(
            profile_id, request.shownProductIds, request.chosenProductId, request.feedbackType
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/preferences/{profile_id}/reset")
def reset_preference_profile(profile_id: str) -> dict[str, Any]:
    if not profile_id.strip() or len(profile_id) > 120:
        raise HTTPException(status_code=400, detail="Profile ID must contain 1 to 120 characters.")
    return PreferenceRecommender(room_store()).reset(profile_id)


@router.post("/api/agent/workflows", status_code=202)
def create_agent_workflow(request: AgentWorkflowRequest) -> dict[str, Any]:
    try:
        return DesignWorkflowService(room_store()).create_replacement_plan(
            request.roomId, request.targetFurniture, request.productId, request.prompt, request.maskAssetId
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/api/agent/tools")
def list_agent_tools() -> dict[str, Any]:
    return {"tools": sorted(REGISTERED_TOOLS), "executionPolicy": "registered-tools-only",
            "approvalRequiredForGeneration": True}


@router.get("/api/agent/workflows/{run_id}")
def get_agent_workflow(run_id: str) -> dict[str, Any]:
    run = room_store().get_agent_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Agent workflow was not found.")
    return run


@router.post("/api/agent/workflows/{run_id}/approve")
def approve_agent_workflow(run_id: str) -> dict[str, Any]:
    try:
        return DesignWorkflowService(room_store()).approve(run_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/api/rooms/{room_id}/design-versions")
def list_design_versions(room_id: str, limit: int = Query(default=100, ge=1, le=500)) -> dict[str, Any]:
    try:
        return {"versions": room_store().list_design_versions(room_id, limit=limit)}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/api/rooms/{room_id}/design-versions", status_code=201)
def create_design_version(room_id: str, request: DesignVersionCreateRequest) -> dict[str, Any]:
    store = room_store()
    room = store.get_room(room_id)
    if room is None:
        raise HTTPException(status_code=404, detail="Room was not found.")
    try:
        raw, mime = decode_image_data_url(request.outputImage, "outputImage")
        if request.sourceAssetId:
            store.get_asset_path(room_id, request.sourceAssetId)
        if request.productId and store.get_product(request.productId) is None:
            raise HTTPException(status_code=404, detail="Catalog product was not found.")
        from io import BytesIO
        from PIL import Image, UnidentifiedImageError
        try:
            with Image.open(BytesIO(raw)) as image:
                image.verify()
            with Image.open(BytesIO(raw)) as image:
                width, height = image.size
        except (UnidentifiedImageError, OSError) as exc:
            raise HTTPException(status_code=400, detail="outputImage is not a valid image.") from exc
        asset = store.save_asset(room_id, raw, "design-output", mime, width, height)
        version = store.create_design_version(
            room_id, request.sourceAssetId or (room.get("sourceAsset") or {}).get("id"),
            asset["id"], request.productId, request.prompt, request.settings
        )
        return {"version": version, "outputAsset": asset}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
