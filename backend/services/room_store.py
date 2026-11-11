from __future__ import annotations

import hashlib
import io
import json
import math
import os
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import urlparse

from PIL import Image, ImageOps, UnidentifiedImageError

ROOT = Path(__file__).resolve().parents[2]
MAX_UPLOAD_BYTES_DEFAULT = 15 * 1024 * 1024
SUPPORTED_FORMATS = {"PNG": ("image/png", ".png"), "JPEG": ("image/jpeg", ".jpg"), "WEBP": ("image/webp", ".webp")}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _read_json(value: str | None, fallback: Any) -> Any:
    if not value:
        return fallback
    try:
        return json.loads(value)
    except (ValueError, TypeError):
        return fallback


class RoomStore:
    """Small SQLite repository for local room metadata and filesystem artifacts.

    Image bytes live under artifact_root. SQLite stores only relative paths and
    descriptive metadata, so opening a database never needs to load images.
    """

    def __init__(
        self,
        db_path: str | Path | None = None,
        artifact_root: str | Path | None = None,
        recover_interrupted_jobs: bool = False,
    ):
        self.db_path = Path(
            db_path or os.getenv("ROOMSTUDIO_DB_PATH", str(ROOT / "data" / "roomstudio.sqlite3"))
        ).expanduser().resolve()
        self.artifact_root = Path(
            artifact_root or os.getenv("ROOMSTUDIO_ARTIFACT_ROOT", str(ROOT / "outputs" / "roomstudio"))
        ).expanduser().resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.artifact_root.mkdir(parents=True, exist_ok=True)
        self._initialize()
        if recover_interrupted_jobs:
            self.recover_interrupted_jobs()

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(str(self.db_path), timeout=15)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connection() as conn:
            conn.executescript(
                """
                PRAGMA journal_mode = WAL;
                CREATE TABLE IF NOT EXISTS rooms (
                    id TEXT PRIMARY KEY,
                    room_type TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    source_asset_id TEXT
                );
                CREATE TABLE IF NOT EXISTS assets (
                    id TEXT PRIMARY KEY,
                    room_id TEXT NOT NULL REFERENCES rooms(id) ON DELETE CASCADE,
                    kind TEXT NOT NULL,
                    relative_path TEXT NOT NULL UNIQUE,
                    mime_type TEXT NOT NULL,
                    width INTEGER,
                    height INTEGER,
                    sha256 TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_assets_room ON assets(room_id, created_at);
                CREATE TABLE IF NOT EXISTS room_objects (
                    id TEXT PRIMARY KEY,
                    room_id TEXT NOT NULL REFERENCES rooms(id) ON DELETE CASCADE,
                    source_asset_id TEXT REFERENCES assets(id) ON DELETE SET NULL,
                    label TEXT NOT NULL,
                    category TEXT NOT NULL,
                    confidence REAL,
                    bbox_json TEXT NOT NULL DEFAULT '{}',
                    coordinate_space TEXT NOT NULL DEFAULT 'pixels',
                    mask_asset_id TEXT REFERENCES assets(id) ON DELETE SET NULL,
                    cutout_asset_id TEXT REFERENCES assets(id) ON DELETE SET NULL,
                    attributes_json TEXT NOT NULL DEFAULT '{}',
                    embedding_status TEXT NOT NULL DEFAULT 'pending',
                    embedding_model TEXT,
                    embedding_version TEXT,
                    embedding_dimension INTEGER,
                    pipeline_version TEXT NOT NULL DEFAULT '1',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_room_objects_room ON room_objects(room_id, created_at);
                CREATE INDEX IF NOT EXISTS idx_room_objects_category ON room_objects(room_id, category);
                CREATE INDEX IF NOT EXISTS idx_room_objects_embedding ON room_objects(embedding_status);
                CREATE TABLE IF NOT EXISTS processing_jobs (
                    id TEXT PRIMARY KEY,
                    room_id TEXT NOT NULL REFERENCES rooms(id) ON DELETE CASCADE,
                    job_type TEXT NOT NULL,
                    state TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    started_at TEXT,
                    finished_at TEXT,
                    error TEXT,
                    logs TEXT NOT NULL DEFAULT '',
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    input_asset_id TEXT,
                    output_asset_id TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_jobs_room ON processing_jobs(room_id, created_at);
                CREATE TABLE IF NOT EXISTS design_versions (
                    id TEXT PRIMARY KEY,
                    room_id TEXT NOT NULL REFERENCES rooms(id) ON DELETE CASCADE,
                    source_asset_id TEXT,
                    output_asset_id TEXT,
                    product_id TEXT,
                    prompt TEXT NOT NULL,
                    settings_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS catalog_products (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    product_url TEXT,
                    image_url TEXT,
                    source TEXT NOT NULL,
                    attribution TEXT,
                    width_mm REAL,
                    height_mm REAL,
                    depth_mm REAL,
                    dimensions_verified INTEGER NOT NULL DEFAULT 0,
                    style_tags_json TEXT NOT NULL DEFAULT '[]',
                    color_material_json TEXT NOT NULL DEFAULT '[]',
                    price REAL,
                    currency TEXT,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_products_category ON catalog_products(category, enabled);
                CREATE TABLE IF NOT EXISTS preferences (
                    profile_id TEXT PRIMARY KEY,
                    vector_json TEXT NOT NULL DEFAULT '{}',
                    version INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS preference_feedback (
                    id TEXT PRIMARY KEY,
                    profile_id TEXT NOT NULL,
                    shown_product_ids_json TEXT NOT NULL,
                    chosen_product_id TEXT NOT NULL,
                    feedback_type TEXT NOT NULL DEFAULT 'choose',
                    created_at TEXT NOT NULL,
                    active INTEGER NOT NULL DEFAULT 1
                );
                CREATE INDEX IF NOT EXISTS idx_feedback_profile ON preference_feedback(profile_id, created_at);
                CREATE TABLE IF NOT EXISTS agent_runs (
                    id TEXT PRIMARY KEY,
                    room_id TEXT REFERENCES rooms(id) ON DELETE SET NULL,
                    status TEXT NOT NULL,
                    request_json TEXT NOT NULL,
                    events_json TEXT NOT NULL,
                    approval_required INTEGER NOT NULL DEFAULT 1,
                    approved INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )
            feedback_columns = {
                row["name"] for row in conn.execute("PRAGMA table_info(preference_feedback)").fetchall()
            }
            if "active" not in feedback_columns:
                conn.execute("ALTER TABLE preference_feedback ADD COLUMN active INTEGER NOT NULL DEFAULT 1")
            if "feedback_type" not in feedback_columns:
                conn.execute("ALTER TABLE preference_feedback ADD COLUMN feedback_type TEXT NOT NULL DEFAULT 'choose'")
 
    def recover_interrupted_jobs(self) -> int:
        """Mark running jobs as interrupted. Call this once when the API process starts."""
        interrupted_at = utc_now()
        with self._connection() as conn:
            cursor = conn.execute(
                """UPDATE processing_jobs
                   SET state='failed', updated_at=?, finished_at=COALESCE(finished_at, ?),
                       error=COALESCE(error, 'Worker interrupted because API restarted.')
                   WHERE state='running'""",
                (interrupted_at, interrupted_at),
            )
            conn.execute(
                """UPDATE agent_runs
                   SET status='failed', approved=0, updated_at=?
                   WHERE status='executing'""",
                (interrupted_at,),
            )
            return int(cursor.rowcount)

    def create_room_record(self, room_type: str = "Living room") -> dict[str, Any]:
        room_id = str(uuid.uuid4())
        now = utc_now()
        with self._connection() as conn:
            conn.execute(
                "INSERT INTO rooms(id, room_type, created_at, updated_at) VALUES(?,?,?,?)",
                (room_id, room_type.strip() or "Living room", now, now),
            )
        return self.get_room(room_id)  # type: ignore[return-value]

    def ingest_room(self, image_bytes: bytes, room_type: str = "Living room") -> dict[str, Any]:
        max_bytes = max(1024, int(os.getenv("ROOMSTUDIO_MAX_UPLOAD_BYTES", str(MAX_UPLOAD_BYTES_DEFAULT))))
        if not image_bytes or len(image_bytes) > max_bytes:
            raise ValueError(f"Image is empty or exceeds the {max_bytes}-byte upload limit.")
        try:
            with Image.open(io.BytesIO(image_bytes)) as probe:
                image_format = probe.format
                probe.verify()
            if image_format not in SUPPORTED_FORMATS:
                raise ValueError("Only PNG, JPEG and WebP room images are supported.")
            with Image.open(io.BytesIO(image_bytes)) as loaded:
                if loaded.width < 1 or loaded.height < 1 or loaded.width * loaded.height > 40_000_000:
                    raise ValueError("Image dimensions are invalid or exceed the 40-megapixel safety limit.")
                normalized = ImageOps.exif_transpose(loaded).convert("RGB")
                width, height = normalized.size
                output = io.BytesIO()
                normalized.save(output, format="PNG", optimize=True)
                normalized_bytes = output.getvalue()
        except ValueError:
            raise
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
            raise ValueError("Uploaded bytes are not a valid image.") from exc

        room_id = str(uuid.uuid4())
        asset_id = str(uuid.uuid4())
        now = utc_now()
        relative_path = Path("rooms") / room_id / f"{asset_id}.png"
        full_path = self._artifact_path(relative_path)
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_bytes(normalized_bytes)
        digest = hashlib.sha256(normalized_bytes).hexdigest()
        mime_type = "image/png"
        try:
            with self._connection() as conn:
                conn.execute(
                    "INSERT INTO rooms(id, room_type, created_at, updated_at, source_asset_id) VALUES(?,?,?,?,?)",
                    (room_id, room_type.strip() or "Living room", now, now, asset_id),
                )
                conn.execute(
                    """INSERT INTO assets(id, room_id, kind, relative_path, mime_type, width, height, sha256, created_at)
                       VALUES(?,?,?,?,?,?,?,?,?)""",
                    (asset_id, room_id, "source", str(relative_path.as_posix()), mime_type, width, height, digest, now),
                )
        except Exception:
            full_path.unlink(missing_ok=True)
            raise
        return self.get_room(room_id)  # type: ignore[return-value]

    def _artifact_path(self, relative_path: str | Path) -> Path:
        candidate = (self.artifact_root / relative_path).resolve()
        try:
            candidate.relative_to(self.artifact_root)
        except ValueError as exc:
            raise ValueError("Artifact path must stay inside the configured artifact root.") from exc
        return candidate

    def get_room(self, room_id: str) -> dict[str, Any] | None:
        with self._connection() as conn:
            room = conn.execute("SELECT * FROM rooms WHERE id = ?", (room_id,)).fetchone()
            if room is None:
                return None
            assets = conn.execute(
                "SELECT * FROM assets WHERE room_id = ? ORDER BY created_at", (room_id,)
            ).fetchall()
            objects = conn.execute(
                "SELECT * FROM room_objects WHERE room_id = ? ORDER BY created_at, id", (room_id,)
            ).fetchall()
        asset_dicts = [self._asset_dict(row) for row in assets]
        object_dicts = [self._object_dict(row) for row in objects]
        source_id = room["source_asset_id"]
        source = next((asset for asset in asset_dicts if asset["id"] == source_id), None)
        return {
            "id": room["id"],
            "roomType": room["room_type"],
            "createdAt": room["created_at"],
            "updatedAt": room["updated_at"],
            "sourceAsset": source,
            "assets": asset_dicts,
            "objects": object_dicts,
        }

    def list_rooms(self, limit: int = 100) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 500))
        with self._connection() as conn:
            ids = conn.execute(
                "SELECT id FROM rooms ORDER BY updated_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [room for row in ids if (room := self.get_room(row["id"])) is not None]

    @staticmethod
    def _asset_dict(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"], "roomId": row["room_id"], "kind": row["kind"],
            "mimeType": row["mime_type"], "width": row["width"], "height": row["height"],
            "sha256": row["sha256"], "createdAt": row["created_at"],
        }

    @staticmethod
    def _object_dict(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "roomId": row["room_id"],
            "sourceAssetId": row["source_asset_id"],
            "label": row["label"],
            "category": row["category"],
            "confidence": row["confidence"],
            "bbox": _read_json(row["bbox_json"], {}),
            "coordinateSpace": row["coordinate_space"],
            "maskAssetId": row["mask_asset_id"],
            "cutoutAssetId": row["cutout_asset_id"],
            "attributes": _read_json(row["attributes_json"], {}),
            "embeddingStatus": row["embedding_status"],
            "embeddingModel": row["embedding_model"],
            "embeddingVersion": row["embedding_version"],
            "embeddingDimension": row["embedding_dimension"],
            "pipelineVersion": row["pipeline_version"],
            "createdAt": row["created_at"],
            "updatedAt": row["updated_at"],
        }

    @staticmethod
    def _validate_object_fields(
        *,
        label: str,
        category: str,
        confidence: float | None,
        bbox: dict[str, Any] | None,
        coordinate_space: str,
        embedding_status: str,
        embedding_model: str | None,
        embedding_version: str | None,
        embedding_dimension: int | None,
        pipeline_version: str,
    ) -> tuple[str, str, float | None, dict[str, float], str]:
        if label is None or category is None:
            raise ValueError("Object label and category cannot be null.")
        label = str(label).strip()
        category = str(category).strip().lower()
        if not label or len(label) > 120:
            raise ValueError("Object label must contain 1 to 120 characters.")
        if not category or len(category) > 80:
            raise ValueError("Object category must contain 1 to 80 characters.")
        if confidence is not None:
            confidence = float(confidence)
            if not 0.0 <= confidence <= 1.0:
                raise ValueError("Object confidence must be between 0 and 1.")
        if coordinate_space not in {"pixels", "normalized"}:
            raise ValueError("coordinateSpace must be pixels or normalized.")
        if bbox is not None and not isinstance(bbox, dict):
            raise ValueError("bbox must be an object.")
        box = bbox or {}
        if box:
            if set(box) != {"x1", "y1", "x2", "y2"}:
                raise ValueError("bbox must contain x1, y1, x2, and y2.")
            try:
                box = {key: float(box[key]) for key in ("x1", "y1", "x2", "y2")}
            except (TypeError, ValueError) as exc:
                raise ValueError("Bounding-box coordinates must be numeric.") from exc
            if not all(math.isfinite(value) for value in box.values()):
                raise ValueError("Bounding-box coordinates must be finite.")
            if box["x2"] <= box["x1"] or box["y2"] <= box["y1"]:
                raise ValueError("Bounding-box maximum coordinates must exceed minimum coordinates.")
            if coordinate_space == "normalized" and any(
                value < 0.0 or value > 1.0 for value in box.values()
            ):
                raise ValueError("Normalized bounding-box coordinates must be between 0 and 1.")
        if embedding_status not in {"pending", "ready", "failed", "skipped"}:
            raise ValueError("Unsupported embedding status.")
        if embedding_status == "ready" and (
            not embedding_model or not embedding_version or not embedding_dimension or int(embedding_dimension) < 1
        ):
            raise ValueError("Ready embeddings require model, version, and positive dimension metadata.")
        if embedding_dimension is not None and int(embedding_dimension) < 1:
            raise ValueError("Embedding dimension must be positive.")
        pipeline_version = str(pipeline_version).strip()
        if not pipeline_version or len(pipeline_version) > 80:
            raise ValueError("Pipeline version must contain 1 to 80 characters.")
        return label, category, confidence, box, pipeline_version

    def create_room_object(
        self,
        room_id: str,
        *,
        label: str,
        category: str,
        source_asset_id: str | None = None,
        confidence: float | None = None,
        bbox: dict[str, Any] | None = None,
        coordinate_space: str = "pixels",
        mask_asset_id: str | None = None,
        cutout_asset_id: str | None = None,
        attributes: dict[str, Any] | None = None,
        embedding_status: str = "pending",
        embedding_model: str | None = None,
        embedding_version: str | None = None,
        embedding_dimension: int | None = None,
        pipeline_version: str = "1",
        object_id: str | None = None,
    ) -> dict[str, Any]:
        label, category, confidence, box, pipeline_version = self._validate_object_fields(
            label=label, category=category, confidence=confidence, bbox=bbox,
            coordinate_space=coordinate_space, embedding_status=embedding_status,
            embedding_model=embedding_model, embedding_version=embedding_version,
            embedding_dimension=embedding_dimension, pipeline_version=pipeline_version,
        )
        if not isinstance(attributes or {}, dict):
            raise ValueError("Object attributes must be a JSON object.")
        object_id = str(uuid.UUID(object_id)) if object_id else str(uuid.uuid4())
        now = utc_now()
        with self._connection() as conn:
            if conn.execute("SELECT 1 FROM rooms WHERE id=?", (room_id,)).fetchone() is None:
                raise KeyError("Room was not found.")
            for asset_id in (source_asset_id, mask_asset_id, cutout_asset_id):
                if asset_id is not None and conn.execute(
                    "SELECT 1 FROM assets WHERE id=? AND room_id=?", (asset_id, room_id)
                ).fetchone() is None:
                    raise ValueError("Object assets must belong to the selected room.")
            try:
                conn.execute(
                    """INSERT INTO room_objects(
                        id, room_id, source_asset_id, label, category, confidence, bbox_json,
                        coordinate_space, mask_asset_id, cutout_asset_id, attributes_json,
                        embedding_status, embedding_model, embedding_version, embedding_dimension,
                        pipeline_version, created_at, updated_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        object_id, room_id, source_asset_id, label, category, confidence, _json(box),
                        coordinate_space, mask_asset_id, cutout_asset_id, _json(attributes or {}),
                        embedding_status, embedding_model, embedding_version, embedding_dimension,
                        pipeline_version, now, now,
                    ),
                )
                conn.execute("UPDATE rooms SET updated_at=? WHERE id=?", (now, room_id))
            except sqlite3.IntegrityError as exc:
                raise ValueError("Object ID already exists or object data violates storage constraints.") from exc
        return self.get_room_object(object_id, room_id)

    def get_room_object(self, object_id: str, room_id: str | None = None) -> dict[str, Any] | None:
        query = "SELECT * FROM room_objects WHERE id=?"
        params: list[Any] = [object_id]
        if room_id is not None:
            query += " AND room_id=?"
            params.append(room_id)
        with self._connection() as conn:
            row = conn.execute(query, params).fetchone()
        return self._object_dict(row) if row else None

    def list_room_objects(
        self,
        room_id: str,
        *,
        category: str | None = None,
        embedding_status: str | None = None,
        limit: int = 500,
    ) -> list[dict[str, Any]]:
        query = "SELECT * FROM room_objects WHERE room_id=?"
        params: list[Any] = [room_id]
        if category:
            query += " AND category=?"
            params.append(category.strip().lower())
        if embedding_status:
            query += " AND embedding_status=?"
            params.append(embedding_status)
        query += " ORDER BY created_at, id LIMIT ?"
        params.append(max(1, min(int(limit), 2000)))
        with self._connection() as conn:
            rows = conn.execute(query, params).fetchall()
        return [self._object_dict(row) for row in rows]

    def update_room_object(self, object_id: str, room_id: str, **updates: Any) -> dict[str, Any]:
        allowed = {
            "label", "category", "confidence", "bbox", "coordinate_space", "mask_asset_id",
            "cutout_asset_id", "attributes", "embedding_status", "embedding_model",
            "embedding_version", "embedding_dimension", "pipeline_version", "source_asset_id",
        }
        unknown = set(updates) - allowed
        if unknown:
            raise ValueError(f"Unsupported object fields: {', '.join(sorted(unknown))}.")
        current = self.get_room_object(object_id, room_id)
        if current is None:
            raise KeyError("Room object was not found.")
        merged = {
            "label": current["label"], "category": current["category"],
            "confidence": current["confidence"], "bbox": current["bbox"],
            "coordinate_space": current["coordinateSpace"], "embedding_status": current["embeddingStatus"],
            "embedding_model": current["embeddingModel"], "embedding_version": current["embeddingVersion"],
            "embedding_dimension": current["embeddingDimension"], "pipeline_version": current["pipelineVersion"],
        }
        merged.update(updates)
        label, category, confidence, box, pipeline_version = self._validate_object_fields(
            label=merged["label"], category=merged["category"], confidence=merged["confidence"],
            bbox=merged["bbox"], coordinate_space=merged["coordinate_space"],
            embedding_status=merged["embedding_status"], embedding_model=merged["embedding_model"],
            embedding_version=merged["embedding_version"], embedding_dimension=merged["embedding_dimension"],
            pipeline_version=merged["pipeline_version"],
        )
        attributes = updates.get("attributes", current["attributes"])
        if not isinstance(attributes, dict):
            raise ValueError("Object attributes must be a JSON object.")
        asset_values = {
            "source_asset_id": updates.get("source_asset_id", current["sourceAssetId"]),
            "mask_asset_id": updates.get("mask_asset_id", current["maskAssetId"]),
            "cutout_asset_id": updates.get("cutout_asset_id", current["cutoutAssetId"]),
        }
        now = utc_now()
        with self._connection() as conn:
            for asset_id in asset_values.values():
                if asset_id is not None and conn.execute(
                    "SELECT 1 FROM assets WHERE id=? AND room_id=?", (asset_id, room_id)
                ).fetchone() is None:
                    raise ValueError("Object assets must belong to the selected room.")
            conn.execute(
                """UPDATE room_objects SET source_asset_id=?, label=?, category=?, confidence=?,
                   bbox_json=?, coordinate_space=?, mask_asset_id=?, cutout_asset_id=?, attributes_json=?,
                   embedding_status=?, embedding_model=?, embedding_version=?, embedding_dimension=?,
                   pipeline_version=?, updated_at=? WHERE id=? AND room_id=?""",
                (
                    asset_values["source_asset_id"], label, category, confidence, _json(box),
                    merged["coordinate_space"], asset_values["mask_asset_id"], asset_values["cutout_asset_id"],
                    _json(attributes), merged["embedding_status"], merged["embedding_model"],
                    merged["embedding_version"], merged["embedding_dimension"], pipeline_version,
                    now, object_id, room_id,
                ),
            )
            conn.execute("UPDATE rooms SET updated_at=? WHERE id=?", (now, room_id))
        return self.get_room_object(object_id, room_id)  # type: ignore[return-value]

    def get_asset_path(self, room_id: str, asset_id: str) -> Path:
        with self._connection() as conn:
            row = conn.execute(
                "SELECT relative_path FROM assets WHERE id = ? AND room_id = ?", (asset_id, room_id)
            ).fetchone()
        if row is None:
            raise KeyError("Asset was not found for this room.")
        path = self._artifact_path(row["relative_path"])
        if not path.is_file():
            raise FileNotFoundError("The asset metadata exists, but its file is missing.")
        return path

    def save_asset(
        self, room_id: str, data: bytes, kind: str, mime_type: str,
        width: int | None = None, height: int | None = None,
    ) -> dict[str, Any]:
        if self.get_room(room_id) is None:
            raise KeyError("Room was not found.")
        allowed_extensions = {"image/png": ".png", "image/jpeg": ".jpg", "video/mp4": ".mp4"}
        if mime_type not in allowed_extensions or not data:
            raise ValueError("Unsupported or empty artifact.")
        asset_id = str(uuid.uuid4())
        relative_path = Path("rooms") / room_id / f"{asset_id}{allowed_extensions[mime_type]}"
        path = self._artifact_path(relative_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        now = utc_now()
        try:
            with self._connection() as conn:
                conn.execute(
                    """INSERT INTO assets(id, room_id, kind, relative_path, mime_type, width, height, sha256, created_at)
                       VALUES(?,?,?,?,?,?,?,?,?)""",
                    (asset_id, room_id, kind, relative_path.as_posix(), mime_type, width, height,
                     hashlib.sha256(data).hexdigest(), now),
                )
                conn.execute("UPDATE rooms SET updated_at = ? WHERE id = ?", (now, room_id))
        except Exception:
            path.unlink(missing_ok=True)
            raise
        with self._connection() as conn:
            row = conn.execute("SELECT * FROM assets WHERE id = ?", (asset_id,)).fetchone()
        return self._asset_dict(row)

    def save_asset_from_file(
        self, room_id: str, source_path: str | Path, kind: str, mime_type: str,
        width: int | None = None, height: int | None = None,
    ) -> dict[str, Any]:
        """Copy a generated artifact into managed storage without loading it all into memory."""
        if self.get_room(room_id) is None:
            raise KeyError("Room was not found.")
        allowed_extensions = {"image/png": ".png", "image/jpeg": ".jpg", "video/mp4": ".mp4"}
        if mime_type not in allowed_extensions:
            raise ValueError("Unsupported artifact MIME type.")
        source = Path(source_path).expanduser().resolve()
        if not source.is_file():
            raise FileNotFoundError("The source artifact file does not exist.")
        asset_id = str(uuid.uuid4())
        relative_path = Path("rooms") / room_id / f"{asset_id}{allowed_extensions[mime_type]}"
        destination = self._artifact_path(relative_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256()
        try:
            with source.open("rb") as input_handle, destination.open("xb") as output_handle:
                while True:
                    chunk = input_handle.read(1024 * 1024)
                    if not chunk:
                        break
                    digest.update(chunk)
                    output_handle.write(chunk)
            now = utc_now()
            with self._connection() as conn:
                conn.execute(
                    """INSERT INTO assets(id, room_id, kind, relative_path, mime_type, width, height, sha256, created_at)
                       VALUES(?,?,?,?,?,?,?,?,?)""",
                    (asset_id, room_id, kind, relative_path.as_posix(), mime_type, width, height,
                     digest.hexdigest(), now),
                )
                conn.execute("UPDATE rooms SET updated_at = ? WHERE id = ?", (now, room_id))
        except Exception:
            destination.unlink(missing_ok=True)
            raise
        with self._connection() as conn:
            row = conn.execute("SELECT * FROM assets WHERE id = ?", (asset_id,)).fetchone()
        return self._asset_dict(row)

    def create_job(self, room_id: str, job_type: str, input_asset_id: str | None = None,
                   metadata: dict[str, Any] | None = None, job_id: str | None = None) -> dict[str, Any]:
        if self.get_room(room_id) is None:
            raise KeyError("Room was not found.")
        if input_asset_id is not None:
            try:
                self.get_asset_path(room_id, input_asset_id)
            except KeyError as exc:
                raise ValueError("Input asset must belong to the selected room.") from exc
        job_id, now = (job_id or str(uuid.uuid4())), utc_now()
        try:
            job_id = str(uuid.UUID(job_id))
        except (ValueError, AttributeError) as exc:
            raise ValueError("Processing job ID must be a UUID.") from exc
        with self._connection() as conn:
            conn.execute(
                """INSERT INTO processing_jobs(id, room_id, job_type, state, created_at, updated_at,
                   metadata_json, input_asset_id) VALUES(?,?,?,?,?,?,?,?)""",
                (job_id, room_id, job_type, "queued", now, now, _json(metadata or {}), input_asset_id),
            )
        return self.get_job(job_id)  # type: ignore[return-value]

    @staticmethod
    def _job_dict(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"], "roomId": row["room_id"], "jobType": row["job_type"],
            "state": row["state"], "createdAt": row["created_at"], "updatedAt": row["updated_at"],
            "startedAt": row["started_at"], "finishedAt": row["finished_at"],
            "error": row["error"], "logs": row["logs"], "metadata": _read_json(row["metadata_json"], {}),
            "inputAssetId": row["input_asset_id"], "outputAssetId": row["output_asset_id"],
        }

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._connection() as conn:
            row = conn.execute("SELECT * FROM processing_jobs WHERE id = ?", (job_id,)).fetchone()
        return self._job_dict(row) if row else None

    def update_job(self, job_id: str, state: str, error: str | None = None, logs: str = "",
                   output_asset_id: str | None = None, metadata: dict[str, Any] | None = None) -> dict[str, Any]:
        allowed = {"queued", "running", "completed", "failed", "cancelled"}
        if state not in allowed:
            raise ValueError("Unsupported processing job state.")
        now = utc_now()
        with self._connection() as conn:
            row = conn.execute("SELECT state FROM processing_jobs WHERE id = ?", (job_id,)).fetchone()
            if row is None:
                raise KeyError("Processing job was not found.")
            if row["state"] in {"completed", "failed", "cancelled"} and state != row["state"]:
                raise ValueError("A terminal processing job cannot transition to another state.")
            started = now if state == "running" else None
            finished = now if state in {"completed", "failed", "cancelled"} else None
            conn.execute(
                """UPDATE processing_jobs SET state=?, updated_at=?, started_at=COALESCE(started_at, ?),
                   finished_at=COALESCE(?, finished_at), error=?, logs=?, output_asset_id=COALESCE(?, output_asset_id),
                   metadata_json=COALESCE(?, metadata_json) WHERE id=?""",
                (state, now, started, finished, error, logs[-12000:], output_asset_id,
                 _json(metadata) if metadata is not None else None, job_id),
            )
        return self.get_job(job_id)  # type: ignore[return-value]

    def requeue_failed_job(self, job_id: str) -> dict[str, Any]:
        """Explicitly requeue one failed job without creating a duplicate job record."""
        now = utc_now()
        with self._connection() as conn:
            row = conn.execute(
                "SELECT state, metadata_json FROM processing_jobs WHERE id=?", (job_id,)
            ).fetchone()
            if row is None:
                raise KeyError("Processing job was not found.")
            if row["state"] != "failed":
                raise ValueError("Only failed processing jobs can be retried.")
            metadata = _read_json(row["metadata_json"], {})
            metadata["attempt"] = max(1, int(metadata.get("attempt", 1))) + 1
            conn.execute(
                """UPDATE processing_jobs
                   SET state='queued', updated_at=?, started_at=NULL, finished_at=NULL,
                       error=NULL, logs='', output_asset_id=NULL, metadata_json=?
                   WHERE id=? AND state='failed'""",
                (now, _json(metadata), job_id),
            )
        return self.get_job(job_id)  # type: ignore[return-value]

    def add_product(self, product: dict[str, Any]) -> dict[str, Any]:
        required = ("id", "name", "category", "source")
        if any(not str(product.get(key, "")).strip() for key in required):
            raise ValueError("Product id, name, category, and source are required.")
        for field_name in ("productUrl", "imageUrl"):
            raw_url = product.get(field_name)
            if raw_url:
                parsed_url = urlparse(str(raw_url).strip())
                if parsed_url.scheme.lower() not in {"http", "https"} or not parsed_url.netloc:
                    raise ValueError("Product URLs must use HTTP or HTTPS.")
        dimensions = product.get("dimensions") or {}
        price = product.get("price")
        if price is not None and float(price) < 0:
            raise ValueError("Product price must be non-negative.")
        dims = {
            "width": dimensions.get("widthMm"), "height": dimensions.get("heightMm"),
            "depth": dimensions.get("depthMm"),
        }
        for name, value in dims.items():
            if value is not None and float(value) <= 0:
                raise ValueError(f"Product {name} must be positive when supplied.")
        if product.get("dimensionsVerified") and any(dims[key] is None for key in ("width", "height", "depth")):
            raise ValueError("all three dimensions are required before marking product dimensions as verified.")
        now = utc_now()
        try:
            with self._connection() as conn:
                conn.execute(
                    """INSERT INTO catalog_products(id,name,category,product_url,image_url,source,attribution,
                       width_mm,height_mm,depth_mm,dimensions_verified,style_tags_json,color_material_json,
                       price,currency,enabled,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        str(product["id"]).strip(), str(product["name"]).strip(), str(product["category"]).strip().lower(),
                        product.get("productUrl"), product.get("imageUrl"), str(product["source"]).strip(),
                        product.get("attribution"), dims["width"], dims["height"], dims["depth"],
                        int(bool(product.get("dimensionsVerified", False))), _json(product.get("styleTags") or []),
                        _json(product.get("colorMaterial") or []), price, product.get("currency"),
                        int(bool(product.get("enabled", True))), now,
                    ),
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError("Product id already exists or product data violates catalog constraints.") from exc
        return self.get_product(str(product["id"]).strip())  # type: ignore[return-value]

    @staticmethod
    def _product_dict(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"], "name": row["name"], "category": row["category"],
            "productUrl": row["product_url"], "imageUrl": row["image_url"],
            "source": row["source"], "attribution": row["attribution"],
            "dimensions": {"widthMm": row["width_mm"], "heightMm": row["height_mm"], "depthMm": row["depth_mm"]},
            "dimensionsVerified": bool(row["dimensions_verified"]),
            "styleTags": _read_json(row["style_tags_json"], []),
            "colorMaterial": _read_json(row["color_material_json"], []),
            "price": row["price"], "currency": row["currency"], "enabled": bool(row["enabled"]),
            "createdAt": row["created_at"],
        }

    def get_product(self, product_id: str) -> dict[str, Any] | None:
        with self._connection() as conn:
            row = conn.execute("SELECT * FROM catalog_products WHERE id = ?", (product_id,)).fetchone()
        return self._product_dict(row) if row else None

    def list_products(self, category: str | None = None, enabled_only: bool = True,
                      limit: int = 500) -> list[dict[str, Any]]:
        query, params = "SELECT * FROM catalog_products WHERE 1=1", []
        if category:
            query += " AND category = ?"
            params.append(category.strip().lower())
        if enabled_only:
            query += " AND enabled = 1"
        query += " ORDER BY name LIMIT ?"
        params.append(max(1, min(int(limit), 1000)))
        with self._connection() as conn:
            rows = conn.execute(query, params).fetchall()
        return [self._product_dict(row) for row in rows]

    def record_feedback(
        self, profile_id: str, shown_product_ids: list[str], chosen_product_id: str,
        feedback_type: str = "choose",
    ) -> dict[str, Any]:
        if not profile_id.strip():
            raise ValueError("profileId is required.")
        if len(profile_id) > 120:
            raise ValueError("profileId must contain 1 to 120 characters.")
        if feedback_type not in {"choose", "like", "dislike", "not_interested"}:
            raise ValueError("feedbackType must be choose, like, dislike, or not_interested.")
        if not shown_product_ids or len(shown_product_ids) > 50 or chosen_product_id not in shown_product_ids:
            raise ValueError("The chosen product must have been shown in this feedback round.")
        if len(set(shown_product_ids)) != len(shown_product_ids):
            raise ValueError("Shown product IDs must be unique.")
        for product_id in shown_product_ids:
            if self.get_product(product_id) is None:
                raise ValueError(f"Unknown product id: {product_id}")
        feedback_id, now = str(uuid.uuid4()), utc_now()
        with self._connection() as conn:
            conn.execute(
                """INSERT INTO preference_feedback(
                       id,profile_id,shown_product_ids_json,chosen_product_id,feedback_type,created_at,active
                   ) VALUES(?,?,?,?,?,?,1)""",
                (feedback_id, profile_id, _json(shown_product_ids), chosen_product_id, feedback_type, now),
            )
        return {"id": feedback_id, "profileId": profile_id, "shownProductIds": shown_product_ids,
                "chosenProductId": chosen_product_id, "feedbackType": feedback_type, "createdAt": now}

    def get_feedback(self, profile_id: str, active_only: bool = True) -> list[dict[str, Any]]:
        query = "SELECT * FROM preference_feedback WHERE profile_id=?"
        if active_only:
            query += " AND active=1"
        query += " ORDER BY created_at"
        with self._connection() as conn:
            rows = conn.execute(query, (profile_id,)).fetchall()
        return [{
            "id": row["id"], "profileId": row["profile_id"],
            "shownProductIds": _read_json(row["shown_product_ids_json"], []),
            "chosenProductId": row["chosen_product_id"],
            "feedbackType": row["feedback_type"] if "feedback_type" in row.keys() else "choose",
            "createdAt": row["created_at"],
        } for row in rows]

    def deactivate_feedback(self, profile_id: str) -> int:
        """Retain historical preference events while excluding them from active learning."""
        with self._connection() as conn:
            cursor = conn.execute(
                "UPDATE preference_feedback SET active=0 WHERE profile_id=? AND active=1", (profile_id,)
            )
            return int(cursor.rowcount)

    def save_preferences(self, profile_id: str, vector: dict[str, Any], version: int) -> dict[str, Any]:
        now = utc_now()
        with self._connection() as conn:
            conn.execute(
                """INSERT INTO preferences(profile_id,vector_json,version,updated_at) VALUES(?,?,?,?)
                   ON CONFLICT(profile_id) DO UPDATE SET vector_json=excluded.vector_json,
                   version=excluded.version, updated_at=excluded.updated_at""",
                (profile_id, _json(vector), version, now),
            )
        return self.get_preferences(profile_id)  # type: ignore[return-value]

    def get_preferences(self, profile_id: str) -> dict[str, Any] | None:
        with self._connection() as conn:
            row = conn.execute("SELECT * FROM preferences WHERE profile_id=?", (profile_id,)).fetchone()
        if row is None:
            return None
        return {"profileId": row["profile_id"], "vector": _read_json(row["vector_json"], {}),
                "version": row["version"], "updatedAt": row["updated_at"]}

    def create_agent_run(self, room_id: str | None, request: dict[str, Any], events: list[dict[str, Any]],
                         status: str = "awaiting_approval", approval_required: bool = True,
                         approved: bool = False) -> dict[str, Any]:
        if room_id and self.get_room(room_id) is None:
            raise KeyError("Room was not found.")
        run_id, now = str(uuid.uuid4()), utc_now()
        with self._connection() as conn:
            conn.execute(
                """INSERT INTO agent_runs(id,room_id,status,request_json,events_json,approval_required,
                   approved,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)""",
                (run_id, room_id, status, _json(request), _json(events), int(approval_required), int(approved), now, now),
            )
        return self.get_agent_run(run_id)  # type: ignore[return-value]

    def get_agent_run(self, run_id: str) -> dict[str, Any] | None:
        with self._connection() as conn:
            row = conn.execute("SELECT * FROM agent_runs WHERE id=?", (run_id,)).fetchone()
        if not row:
            return None
        return {"id": row["id"], "roomId": row["room_id"], "status": row["status"],
                "request": _read_json(row["request_json"], {}), "events": _read_json(row["events_json"], []),
                "approvalRequired": bool(row["approval_required"]), "approved": bool(row["approved"]),
                "createdAt": row["created_at"], "updatedAt": row["updated_at"]}

    def claim_agent_run_for_execution(self, run_id: str, events: list[dict[str, Any]]) -> dict[str, Any] | None:
        """Atomically claim an approved run so concurrent requests cannot launch duplicate GPU jobs."""
        now = utc_now()
        with self._connection() as conn:
            cursor = conn.execute(
                """UPDATE agent_runs
                   SET status='executing', approved=1, events_json=?, updated_at=?
                   WHERE id=? AND status='approved' AND approved=1""",
                (_json(events), now, run_id),
            )
            if cursor.rowcount != 1:
                return None
        return self.get_agent_run(run_id)

    def update_agent_run(self, run_id: str, status: str, approved: bool,
                         events: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        with self._connection() as conn:
            row = conn.execute("SELECT id FROM agent_runs WHERE id=?", (run_id,)).fetchone()
            if row is None:
                raise KeyError("Agent workflow was not found.")
            conn.execute(
                "UPDATE agent_runs SET status=?,approved=?,events_json=COALESCE(?,events_json),updated_at=? WHERE id=?",
                (status, int(approved), _json(events) if events is not None else None, utc_now(), run_id),
            )
        return self.get_agent_run(run_id)  # type: ignore[return-value]

    def list_design_versions(self, room_id: str, limit: int = 100) -> list[dict[str, Any]]:
        if self.get_room(room_id) is None:
            raise KeyError("Room was not found.")
        limit = max(1, min(int(limit), 500))
        with self._connection() as conn:
            rows = conn.execute(
                "SELECT * FROM design_versions WHERE room_id=? ORDER BY created_at DESC LIMIT ?",
                (room_id, limit),
            ).fetchall()
        return [{
            "id": row["id"], "roomId": row["room_id"], "sourceAssetId": row["source_asset_id"],
            "outputAssetId": row["output_asset_id"], "productId": row["product_id"],
            "prompt": row["prompt"], "settings": _read_json(row["settings_json"], {}),
            "createdAt": row["created_at"],
        } for row in rows]

    def create_design_version(self, room_id: str, source_asset_id: str | None, output_asset_id: str | None,
                              product_id: str | None, prompt: str, settings: dict[str, Any] | None = None) -> dict[str, Any]:
        if self.get_room(room_id) is None:
            raise KeyError("Room was not found.")
        if source_asset_id is not None:
            try:
                self.get_asset_path(room_id, source_asset_id)
            except KeyError as exc:
                raise ValueError("Source asset must belong to this room.") from exc
        if output_asset_id is not None:
            try:
                self.get_asset_path(room_id, output_asset_id)
            except KeyError as exc:
                raise ValueError("Output asset must belong to this room.") from exc
        if product_id is not None and self.get_product(product_id) is None:
            raise ValueError("Product ID must refer to an existing catalog product.")
        if not prompt.strip():
            raise ValueError("Design prompt must not be empty.")
        version_id, now = str(uuid.uuid4()), utc_now()
        with self._connection() as conn:
            conn.execute(
                """INSERT INTO design_versions(id,room_id,source_asset_id,output_asset_id,product_id,prompt,settings_json,created_at)
                   VALUES(?,?,?,?,?,?,?,?)""",
                (version_id, room_id, source_asset_id, output_asset_id, product_id, prompt, _json(settings or {}), now),
            )
        return {"id": version_id, "roomId": room_id, "sourceAssetId": source_asset_id,
                "outputAssetId": output_asset_id, "productId": product_id, "prompt": prompt,
                "settings": settings or {}, "createdAt": now}
