from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import queue
import shutil
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps, UnidentifiedImageError

from backend.services.local_paths import (
    interpreter_available,
    interpreter_command,
    resolve_local_path,
    to_wsl_path,
)

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT_ROOT = ROOT / "outputs" / "inspatio"
MAX_IMAGE_BYTES = 15 * 1024 * 1024
ALLOWED_MIME = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}
TRAJECTORIES = {"orbit", "zoom", "static"}
QUEUE_SIZE = max(1, min(int(os.getenv("INSPATIO_QUEUE_SIZE", "3")), 10))
TIMEOUT_SECONDS = max(60, min(int(os.getenv("INSPATIO_TIMEOUT_SECONDS", "1800")), 7200))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _decode_image_data_url(value: str) -> tuple[bytes, str]:
    if not isinstance(value, str) or "," not in value or not value.startswith("data:image/"):
        raise ValueError("sourceImage must be a PNG, JPEG, or WebP base64 data URL.")
    header, encoded = value.split(",", 1)
    mime = header[5:].split(";", 1)[0].lower()
    if mime not in ALLOWED_MIME or ";base64" not in header:
        raise ValueError("Only base64 PNG, JPEG, and WebP images are supported.")
    if len(encoded) > ((MAX_IMAGE_BYTES * 4 // 3) + 16):
        raise ValueError("Room image exceeds the 15 MB upload limit.")
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError("sourceImage contains invalid base64 data.") from exc
    if not raw or len(raw) > MAX_IMAGE_BYTES:
        raise ValueError("Room image is empty or exceeds the 15 MB upload limit.")
    try:
        with Image.open(BytesIO(raw)) as image:
            image.verify()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ValueError("The uploaded file is not a valid image.") from exc
    return raw, ALLOWED_MIME[mime]


def _canonical_png(raw: bytes) -> bytes:
    try:
        with Image.open(BytesIO(raw)) as image:
            if image.width < 1 or image.height < 1 or image.width * image.height > 40_000_000:
                raise ValueError("Image dimensions are invalid or exceed the 40-megapixel safety limit.")
            normalized = ImageOps.exif_transpose(image).convert("RGB")
            output = BytesIO()
            normalized.save(output, format="PNG", optimize=True)
            return output.getvalue()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ValueError("The uploaded file is not a valid image.") from exc


def _room_store():
    # Imported lazily so the worker can be loaded without initializing web components.
    from backend.routes.roomstudio import room_store
    return room_store()


@dataclass
class Job:
    id: str
    trajectory: str
    room_id: str
    input_asset_id: str
    input_source: str = "original"
    state: str = "queued"
    attempts: int = 1
    created_at: str = field(default_factory=_now)
    started_at: str | None = None
    finished_at: str | None = None
    elapsed_seconds: float | None = None
    error: str | None = None
    log_tail: str = ""
    input_artifact: str = field(default="", repr=False)
    output_artifact: str | None = field(default=None, repr=False)
    output_asset_id: str | None = None
    output_url: str | None = None
    _source_data_url: str = field(default="", repr=False)

    def public(self) -> dict[str, Any]:
        """Expose opaque asset IDs, never local filesystem paths."""
        return {
            "jobId": self.id,
            "roomId": self.room_id,
            "state": self.state,
            "attempts": self.attempts,
            "trajectory": self.trajectory,
            "createdAt": self.created_at,
            "startedAt": self.started_at,
            "finishedAt": self.finished_at,
            "elapsedSeconds": self.elapsed_seconds,
            "error": self.error,
            "logTail": self.log_tail,
            "inputAssetId": self.input_asset_id,
            "inputSource": self.input_source,
            "outputAssetId": self.output_asset_id,
            "resultUrl": self.output_url,
        }


class InSpatioWorker:
    """Single-process, single-GPU worker with SQLite job state and managed artifacts."""

    def __init__(self) -> None:
        self.output_root = Path(os.getenv("INSPATIO_OUTPUT_ROOT", str(DEFAULT_OUTPUT_ROOT))).expanduser().resolve()
        self.output_root.mkdir(parents=True, exist_ok=True)
        self.jobs: dict[str, Job] = {}
        self._lock = threading.Lock()
        self._queue: queue.Queue[str] = queue.Queue(maxsize=QUEUE_SIZE)
        self._thread = threading.Thread(target=self._run, name="inspatio-worker", daemon=True)
        self._thread.start()

    def status(self) -> dict[str, Any]:
        raw_root = os.getenv("INSPATIO_WORLD_ROOT", "").strip()
        raw_python = os.getenv("INSPATIO_WORLD_PYTHON", "").strip()
        raw_template = os.getenv("INSPATIO_SCENE_TEMPLATE", "").strip()
        root = resolve_local_path(raw_root)
        python = resolve_local_path(raw_python)
        template = resolve_local_path(raw_template)
        configured = bool(raw_root and raw_python and raw_template)
        required_sources = [
            root / "run_scene_inference.py" if root else None,
            root / "pipeline" / "depth_estimation.py" if root else None,
            root / "configs" / "inference_1.3b.yaml" if root else None,
        ]
        missing_sources = [str(path) for path in required_sources if path is not None and not path.is_file()]
        required_checkpoints = [
            (root / "checkpoints" / "InSpatio-World-1.3B" / "InSpatio-World-1.5-1.3B.safetensors", True) if root else (None, True),
            (root / "checkpoints" / "Wan2.1-T2V-1.3B", False) if root else (None, False),
            (root / "checkpoints" / "depth", False) if root else (None, False),
        ]
        missing_checkpoints = [
            str(path) for path, is_file in required_checkpoints
            if path is not None and not (path.is_file() if is_file else path.is_dir())
        ]
        template_ready = bool(
            template and template.is_dir()
            and (template / "scene.json").is_file()
            and (template / "input" / "view_00.png").is_file()
        )
        python_ready = interpreter_available(raw_python)
        ready = bool(configured and not missing_sources and not missing_checkpoints
                     and template_ready and python_ready)
        return {
            "configured": configured,
            "ready": ready,
            "state": "ready" if ready else ("not_configured" if not configured else "not_ready"),
            "repositoryRoot": str(root) if root else None,
            "pythonConfigured": bool(raw_python),
            "pythonExists": python_ready,
            "pythonMode": "wsl" if raw_python.startswith("/") else "native",
            "sceneTemplateConfigured": bool(raw_template),
            "sceneTemplateReady": template_ready,
            "missingSourceFiles": missing_sources,
            "missingCheckpointPaths": missing_checkpoints,
            "queueSize": QUEUE_SIZE,
            "queueDepth": self._queue.qsize(),
            "maxConcurrentJobs": 1,
            "message": (
                "Expected sources and checkpoint paths exist. Run a local inference smoke test before relying on output quality."
                if ready else
                "Configure INSPATIO_WORLD_ROOT, INSPATIO_WORLD_PYTHON, and INSPATIO_SCENE_TEMPLATE. Check missingSourceFiles and "
                "missingCheckpointPaths; the template needs scene.json and input/view_00.png. "
                + ("The configured WSL interpreter could not be executed." if raw_python.startswith("/") and not python_ready else "")
            ),
        }

    def submit(
        self, source_data_url: str, trajectory: str,
        room_id: str | None = None, room_type: str = "Living room",
        input_source: str = "original",
    ) -> dict[str, Any]:
        if input_source not in {"original", "generated"}:
            raise ValueError("inputSource must be either 'original' or 'generated'.")
        if trajectory not in TRAJECTORIES:
            raise ValueError("trajectory must be one of: " + ", ".join(sorted(TRAJECTORIES)) + ".")
        status = self.status()
        if not status["ready"]:
            raise RuntimeError(status["message"])
        raw, _extension = _decode_image_data_url(source_data_url)
        canonical = _canonical_png(raw)
        store = _room_store()

        if room_id:
            room = store.get_room(room_id)
            if room is None or room.get("sourceAsset") is None:
                raise ValueError("roomId must identify a room with a saved source image.")
            if input_source == "original":
                if hashlib.sha256(canonical).hexdigest() != room["sourceAsset"]["sha256"]:
                    raise ValueError(
                        "sourceImage must match the saved room source image. Save the current photo as a room project first."
                    )
                input_asset = room["sourceAsset"]
            else:
                with Image.open(BytesIO(canonical)) as image:
                    width, height = image.size
                input_asset = store.save_asset(room_id, canonical, "generated-inspatio-input", "image/png", width, height)
        else:
            if input_source != "original":
                raise ValueError("Save the room project before using a generated image as InSpatio input.")
            room = store.ingest_room(raw, room_type=room_type)
            room_id = room["id"]
            input_asset = room["sourceAsset"]

        source_path = store.get_asset_path(room_id, input_asset["id"])
        job_id = str(uuid.uuid4())
        job_dir = self.output_root / job_id
        job_dir.mkdir(parents=True, exist_ok=False)
        input_path = job_dir / "source.png"
        try:
            shutil.copy2(source_path, input_path)
            store.create_job(
                room_id,
                "inspatio-viewpoint",
                input_asset_id=input_asset["id"],
                metadata={"trajectory": trajectory, "attempt": 1, "inputSource": input_source,
                          "inputAssetId": input_asset["id"], "resultUrl": f"/api/spatial/inspatio/jobs/{job_id}/result"},
                job_id=job_id,
            )
        except Exception:
            shutil.rmtree(job_dir, ignore_errors=True)
            raise

        job = Job(
            id=job_id,
            trajectory=trajectory,
            room_id=room_id,
            input_asset_id=input_asset["id"],
            input_source=input_source,
            input_artifact=str(input_path),
            output_url=f"/api/spatial/inspatio/jobs/{job_id}/result",
        )
        with self._lock:
            self.jobs[job_id] = job
            try:
                self._queue.put_nowait(job_id)
            except queue.Full as exc:
                self.jobs.pop(job_id, None)
                job.state = "failed"
                job.error = "InSpatio queue is full. Wait for a job to finish and try again."
                job.finished_at = _now()
                self._persist(job)
                shutil.rmtree(job_dir, ignore_errors=True)
                raise OverflowError(job.error) from exc
        return job.public()

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            current = self.jobs.get(job_id)
        if current is not None:
            return current
        try:
            stored = _room_store().get_job(job_id)
        except Exception:
            return None
        if not stored or stored.get("jobType") != "inspatio-viewpoint":
            return None
        metadata = stored.get("metadata") or {}
        return Job(
            id=stored["id"],
            trajectory=metadata.get("trajectory", "static"),
            room_id=stored["roomId"],
            input_asset_id=stored.get("inputAssetId") or "",
            input_source=metadata.get("inputSource", "original"),
            state=stored["state"],
            attempts=int(metadata.get("attempt", 1)),
            created_at=stored["createdAt"],
            started_at=stored.get("startedAt"),
            finished_at=stored.get("finishedAt"),
            elapsed_seconds=metadata.get("elapsedSeconds"),
            error=stored.get("error"),
            log_tail=stored.get("logs") or "",
            output_asset_id=stored.get("outputAssetId"),
            output_url=metadata.get("resultUrl") or f"/api/spatial/inspatio/jobs/{job_id}/result",
        )

    def retry(self, job_id: str) -> dict[str, Any]:
        """Retry a failed InSpatio job using the exact same persisted input asset."""
        if not self.status()["ready"]:
            raise RuntimeError(self.status()["message"])
        store = _room_store()
        with self._lock:
            if self._queue.full():
                raise OverflowError("InSpatio queue is full. Wait for a job to finish and try again.")
            stored = store.get_job(job_id)
            if stored is None or stored.get("jobType") != "inspatio-viewpoint":
                raise KeyError("InSpatio job was not found.")
            if stored["state"] != "failed":
                raise ValueError("Only failed InSpatio jobs can be retried.")
            room_id = stored["roomId"]
            input_asset_id = stored.get("inputAssetId")
            if not input_asset_id:
                raise ValueError("The failed job has no persistent source asset to retry.")
            try:
                source_path = store.get_asset_path(room_id, input_asset_id)
            except (KeyError, FileNotFoundError) as exc:
                raise ValueError("The source asset for this InSpatio job is missing.") from exc

            job_dir = (self.output_root / str(uuid.UUID(job_id))).resolve()
            if job_dir.parent != self.output_root:
                raise ValueError("Invalid InSpatio job output path.")
            job_dir.mkdir(parents=True, exist_ok=True)
            shutil.rmtree(job_dir / "scene", ignore_errors=True)
            (job_dir / "result.mp4").unlink(missing_ok=True)
            input_path = job_dir / "source.png"
            if input_path.resolve() != source_path.resolve():
                shutil.copy2(source_path, input_path)

            root = Path(os.getenv("INSPATIO_WORLD_ROOT", "")).expanduser().resolve()
            upstream_output_root = (root / "output").resolve()
            prior_output = (upstream_output_root / str(uuid.UUID(job_id))).resolve()
            if upstream_output_root in prior_output.parents:
                shutil.rmtree(prior_output, ignore_errors=True)

            retried = store.requeue_failed_job(job_id)
            metadata = retried.get("metadata") or {}
            job = Job(
                id=job_id,
                trajectory=metadata.get("trajectory", "static"),
                room_id=room_id,
                input_asset_id=input_asset_id,
                input_source=(stored.get("metadata") or {}).get("inputSource", "original"),
                state="queued",
                attempts=int(metadata.get("attempt", 2)),
                created_at=stored["createdAt"],
                input_artifact=str(input_path),
                output_url=f"/api/spatial/inspatio/jobs/{job_id}/result",
            )
            self.jobs[job_id] = job
            self._queue.put_nowait(job_id)
        return job.public()

    def result_path(self, job_id: str) -> Path | None:
        job = self.get(job_id)
        if not job or job.state != "completed":
            return None
        if job.output_artifact:
            path = Path(job.output_artifact).resolve()
            if self.output_root in path.parents and path.is_file():
                return path
        if job.room_id and job.output_asset_id:
            try:
                store = _room_store()
                room = store.get_room(job.room_id)
                asset = next(
                    (item for item in (room or {}).get("assets", [])
                     if item["id"] == job.output_asset_id and item["mimeType"] == "video/mp4"),
                    None,
                )
                if asset:
                    path = store.get_asset_path(job.room_id, job.output_asset_id)
                    if path.is_file():
                        return path
            except (KeyError, FileNotFoundError):
                return None
        return None

    def _persist(self, job: Job) -> None:
        metadata = {
            "trajectory": job.trajectory,
            "roomId": job.room_id,
            "resultUrl": job.output_url,
            "elapsedSeconds": job.elapsed_seconds,
            "attempt": job.attempts,
            "inputSource": job.input_source,
            "inputAssetId": job.input_asset_id,
        }
        try:
            _room_store().update_job(
                job.id,
                state=job.state,
                error=job.error,
                logs=job.log_tail,
                output_asset_id=job.output_asset_id,
                metadata=metadata,
            )
        except Exception as exc:
            job.log_tail = (job.log_tail + "\nPersistence update failed: " + str(exc))[-12000:]

    def _run(self) -> None:
        while True:
            job_id = self._queue.get()
            try:
                job = self.get(job_id)
                if job:
                    self._execute(job)
            finally:
                self._queue.task_done()

    def _execute(self, job: Job) -> None:
        job_dir = self.output_root / job.id
        scene_dir = job_dir / "scene"
        started = time.monotonic()
        with self._lock:
            job.state = "running"
            job.started_at = _now()
        self._persist(job)
        try:
            raw_root = os.environ["INSPATIO_WORLD_ROOT"]
            raw_python = os.environ["INSPATIO_WORLD_PYTHON"]
            root = resolve_local_path(raw_root)
            python = resolve_local_path(raw_python)
            template = resolve_local_path(os.environ["INSPATIO_SCENE_TEMPLATE"])
            if root is None or python is None or template is None:
                raise RuntimeError("InSpatio paths are not configured.")
            root = root.resolve()
            python = python.resolve()
            template = template.resolve()
            shutil.copytree(template, scene_dir)
            source = Path(job.input_artifact)
            target_image = scene_dir / "input" / "view_00.png"
            with Image.open(source) as image:
                # Preserve furniture geometry by fitting/cropping to the upstream
                # 832x480 frame instead of stretching non-matching aspect ratios.
                fitted = ImageOps.fit(
                    ImageOps.exif_transpose(image).convert("RGB"),
                    (832, 480),
                    method=Image.Resampling.LANCZOS,
                    centering=(0.5, 0.5),
                )
                fitted.save(target_image, format="PNG")
            metadata_path = scene_dir / "scene.json"
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            metadata["output_id"] = job.id
            metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
            prompt_path = scene_dir / "input" / "prompt.txt"
            prompt_path.write_text(
                f"Explore this interior room using a {job.trajectory} camera trajectory. "
                "Preserve room layout and furniture appearance where possible.\n",
                encoding="utf-8",
            )
            env = os.environ.copy()
            env["INSPATIO_INFERENCE_PYTHON"] = raw_python
            env.setdefault("PYTHONUNBUFFERED", "1")
            python_command, use_wsl = interpreter_command(raw_python)
            root_argument = to_wsl_path(root) if use_wsl else str(root)
            scene_argument = to_wsl_path(scene_dir) if use_wsl else str(scene_dir)
            prepare_script = to_wsl_path(ROOT / "scripts" / "prepare_inspatio_scene.py") if use_wsl else str(ROOT / "scripts" / "prepare_inspatio_scene.py")

            prep_command = python_command + [
                prepare_script,
                "--inspatio-root", root_argument,
                "--scene-dir", scene_argument,
                "--trajectory", job.trajectory,
            ]
            remaining = max(1.0, TIMEOUT_SECONDS - (time.monotonic() - started))
            preparation = subprocess.run(
                prep_command, cwd=str(root), env=env, shell=False,
                capture_output=True, text=True, timeout=remaining,
                check=False,
            )
            prep_log = (preparation.stdout or "") + "\n" + (preparation.stderr or "")
            with self._lock:
                job.log_tail = prep_log[-12000:]
            if preparation.returncode != 0:
                raise RuntimeError(
                    f"InSpatio depth/camera preparation exited with code {preparation.returncode}. "
                    "See logTail for details."
                )

            inference_script = to_wsl_path(root / "run_scene_inference.py") if use_wsl else str(root / "run_scene_inference.py")
            command = python_command + [
                inference_script,
                "--scene_dir", scene_argument,
                "--depth_mode", "existing",
            ]
            remaining = max(1.0, TIMEOUT_SECONDS - (time.monotonic() - started))
            process = subprocess.run(
                command, cwd=str(root), env=env, shell=False,
                capture_output=True, text=True, timeout=remaining,
                check=False,
            )
            log = prep_log + "\n" + (process.stdout or "") + "\n" + (process.stderr or "")
            with self._lock:
                job.log_tail = log[-12000:]
            if process.returncode != 0:
                raise RuntimeError(f"InSpatio exited with code {process.returncode}. See logTail for details.")
            candidates = [
                root / "output" / job.id / "pred.mp4",
                root / "output" / job.id / "render.mp4",
            ]
            result_source = next((path for path in candidates if path.is_file()), None)
            if result_source is None:
                raise RuntimeError("InSpatio exited successfully but no pred.mp4 or render.mp4 was found.")
            result_path = job_dir / "result.mp4"
            shutil.copy2(result_source, result_path)
            output_asset = _room_store().save_asset_from_file(
                job.room_id, result_path, "inspatio-viewpoint-video", "video/mp4"
            )
            with self._lock:
                job.state = "completed"
                job.output_artifact = str(result_path)
                job.output_asset_id = output_asset["id"]
                job.output_url = f"/api/spatial/inspatio/jobs/{job.id}/result"
        except subprocess.TimeoutExpired as exc:
            with self._lock:
                job.state = "failed"
                job.error = f"InSpatio timed out after the configured {TIMEOUT_SECONDS}-second limit."
                stdout = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
                stderr = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
                job.log_tail = (stdout + "\n" + stderr)[-12000:]
        except Exception as exc:
            with self._lock:
                job.state = "failed"
                job.error = f"{type(exc).__name__}: {str(exc)}"[:2000]
        finally:
            with self._lock:
                job.finished_at = _now()
                job.elapsed_seconds = round(time.monotonic() - started, 3)
                job._source_data_url = ""
            self._persist(job)


worker = InSpatioWorker()
