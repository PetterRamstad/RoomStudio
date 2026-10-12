from __future__ import annotations

import base64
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
from pathlib import Path
from typing import Any
from PIL import Image, UnidentifiedImageError

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT_ROOT = ROOT / "outputs" / "inspatio"
MAX_IMAGE_BYTES = 15 * 1024 * 1024
ALLOWED_MIME = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}
TRAJECTORIES = {"orbit", "zoom", "static"}
QUEUE_SIZE = max(1, min(int(os.getenv("INSPATIO_QUEUE_SIZE", "3")), 10))
TIMEOUT_SECONDS = max(60, min(int(os.getenv("INSPATIO_TIMEOUT_SECONDS", "1800")), 7200))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_job_id(value: str) -> bool:
    return len(value) == 36 and all(ch in "0123456789abcdef-" for ch in value.lower())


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
    except (ValueError, base64.binascii.Error) as exc:
        raise ValueError("sourceImage contains invalid base64 data.") from exc
    if not raw or len(raw) > MAX_IMAGE_BYTES:
        raise ValueError("Room image is empty or exceeds the 15 MB upload limit.")
    try:
        from io import BytesIO
        with Image.open(BytesIO(raw)) as image:
            image.verify()
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("The uploaded file is not a valid image.") from exc
    return raw, ALLOWED_MIME[mime]


@dataclass
class Job:
    id: str
    trajectory: str
    state: str = "queued"
    created_at: str = field(default_factory=_now)
    started_at: str | None = None
    finished_at: str | None = None
    elapsed_seconds: float | None = None
    error: str | None = None
    log_tail: str = ""
    input_artifact: str = ""
    output_artifact: str | None = None
    output_url: str | None = None
    _source_data_url: str = field(default="", repr=False)

    def public(self) -> dict[str, Any]:
        return {
            "jobId": self.id, "state": self.state, "trajectory": self.trajectory,
            "createdAt": self.created_at, "startedAt": self.started_at,
            "finishedAt": self.finished_at, "elapsedSeconds": self.elapsed_seconds,
            "error": self.error, "logTail": self.log_tail,
            "inputArtifact": self.input_artifact, "outputArtifact": self.output_artifact,
            "resultUrl": self.output_url,
        }


class InSpatioWorker:
    """Single-process, single-GPU worker. Jobs are intentionally in-memory for v1."""

    def __init__(self) -> None:
        self.output_root = Path(os.getenv("INSPATIO_OUTPUT_ROOT", str(DEFAULT_OUTPUT_ROOT))).expanduser().resolve()
        self.output_root.mkdir(parents=True, exist_ok=True)
        self.jobs: dict[str, Job] = {}
        self._lock = threading.Lock()
        self._queue: queue.Queue[str] = queue.Queue(maxsize=QUEUE_SIZE)
        self._thread = threading.Thread(target=self._run, name="inspatio-worker", daemon=True)
        self._thread.start()

    def status(self) -> dict[str, Any]:
        root = os.getenv("INSPATIO_WORLD_ROOT", "").strip()
        python = os.getenv("INSPATIO_WORLD_PYTHON", "").strip()
        template = os.getenv("INSPATIO_SCENE_TEMPLATE", "").strip()
        root_path = Path(root).expanduser() if root else None
        python_path = Path(python).expanduser() if python else None
        template_path = Path(template).expanduser() if template else None
        runner = root_path / "run_scene_inference.py" if root_path else None
        configured = bool(root and python and template)
        ready = bool(
            root_path and root_path.is_dir() and runner and runner.is_file()
            and python_path and python_path.is_file()
            and template_path and template_path.is_dir()
            and (template_path / "scene.json").is_file()
            and (template_path / "input" / "view_00.png").is_file()
        )
        return {
            "configured": configured, "ready": ready,
            "state": "ready" if ready else ("not_configured" if not configured else "not_ready"),
            "repositoryRoot": str(root_path) if root_path else None,
            "pythonConfigured": bool(python), "sceneTemplateConfigured": bool(template),
            "queueSize": QUEUE_SIZE, "queueDepth": self._queue.qsize(),
            "maxConcurrentJobs": 1,
            "message": (
                "Ready to submit jobs. The scene template must be a valid InSpatio prepared image scene."
                if ready else
                "Configure INSPATIO_WORLD_ROOT, INSPATIO_WORLD_PYTHON, and INSPATIO_SCENE_TEMPLATE. "
                "The template must contain scene.json and input/view_00.png; depth and camera data are generated for each uploaded image."
            ),
        }

    def submit(self, source_data_url: str, trajectory: str) -> dict[str, Any]:
        if trajectory not in TRAJECTORIES:
            raise ValueError(f"trajectory must be one of: {', '.join(sorted(TRAJECTORIES))}.")
        status = self.status()
        if not status["ready"]:
            raise RuntimeError(status["message"])
        raw, extension = _decode_image_data_url(source_data_url)
        job_id = str(uuid.uuid4())
        job_dir = self.output_root / job_id
        job_dir.mkdir(parents=True, exist_ok=False)
        input_path = job_dir / f"source{extension}"
        input_path.write_bytes(raw)
        job = Job(id=job_id, trajectory=trajectory, input_artifact=str(input_path), _source_data_url=source_data_url)
        with self._lock:
            self.jobs[job_id] = job
            try:
                self._queue.put_nowait(job_id)
            except queue.Full as exc:
                self.jobs.pop(job_id, None)
                shutil.rmtree(job_dir, ignore_errors=True)
                raise OverflowError("InSpatio queue is full. Wait for a job to finish and try again.") from exc
        return job.public()

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self.jobs.get(job_id)

    def result_path(self, job_id: str) -> Path | None:
        job = self.get(job_id)
        if not job or job.state != "completed" or not job.output_artifact:
            return None
        path = Path(job.output_artifact).resolve()
        if self.output_root not in path.parents or not path.is_file():
            return None
        return path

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
        root = Path(os.environ["INSPATIO_WORLD_ROOT"]).expanduser().resolve()
        python = Path(os.environ["INSPATIO_WORLD_PYTHON"]).expanduser().resolve()
        template = Path(os.environ["INSPATIO_SCENE_TEMPLATE"]).expanduser().resolve()
        job_dir = self.output_root / job.id
        scene_dir = job_dir / "scene"
        started = time.monotonic()
        with self._lock:
            job.state = "running"
            job.started_at = _now()
        try:
            shutil.copytree(template, scene_dir)
            source = Path(job.input_artifact)
            target_image = scene_dir / "input" / "view_00.png"
            with Image.open(source) as image:
                image.convert("RGB").resize((832, 480)).save(target_image, format="PNG")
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
            # Official runner writes into its own checkout/output folder; copy the result
            # back to the per-job RoomStudio artifact directory once it completes.
            env = os.environ.copy()
            env["INSPATIO_INFERENCE_PYTHON"] = str(python)
            env.setdefault("PYTHONUNBUFFERED", "1")

            # Prepare image-matched depth and camera data using InSpatio's own
            # Depth Anything 3 dependencies before running the scene inference.
            prep_command = [
                str(python), str(ROOT / "scripts" / "prepare_inspatio_scene.py"),
                "--inspatio-root", str(root),
                "--scene-dir", str(scene_dir),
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

            command = [
                str(python), str(root / "run_scene_inference.py"),
                "--scene_dir", str(scene_dir),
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
            with self._lock:
                job.state = "completed"
                job.output_artifact = str(result_path)
                job.output_url = f"/api/spatial/inspatio/jobs/{job.id}/result"
        except subprocess.TimeoutExpired as exc:
            with self._lock:
                job.state = "failed"
                job.error = f"InSpatio timed out after {TIMEOUT_SECONDS} seconds."
                job.log_tail = ((exc.stdout or "") if isinstance(exc.stdout, str) else "")[-12000:]
        except Exception as exc:
            with self._lock:
                job.state = "failed"
                job.error = str(exc)[:2000]
        finally:
            with self._lock:
                job.finished_at = _now()
                job.elapsed_seconds = round(time.monotonic() - started, 3)
                job._source_data_url = ""


worker = InSpatioWorker()
