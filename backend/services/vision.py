from __future__ import annotations

import importlib.util
import inspect
import importlib.metadata
import os
from pathlib import Path
from typing import Any

from PIL import Image

from backend.services.local_paths import resolve_local_path


class VisionNotReady(RuntimeError):
    """Raised when the optional local vision models are not configured or loadable."""


class VisionService:
    """Lazy Grounding DINO + SAM2 adapters.

    Supports both Hugging Face Transformers snapshots (including safetensors
    snapshots from the standard local cache) and the native checkpoint/config
    pairs supported by the original RoomStudio implementation. Model weights
    are only loaded when an inference request is made.
    """

    _MODEL_SPECS = {
        "grounding_dino": {
            "env": "GROUNDING_DINO_MODEL_PATH",
            "cache_dir": "models--IDEA-Research--grounding-dino-tiny",
        },
        "sam2": {
            "env": "SAM2_MODEL_PATH",
            "cache_dir": "models--facebook--sam2.1-hiera-small",
        },
    }

    def __init__(self) -> None:
        self._dino_backend: str | None = None
        self._detector: Any | None = None
        self._detector_processor: Any | None = None
        self._detector_predict: Any | None = None
        self._load_image: Any | None = None
        self._dino_description: str | None = None

        self._sam_backend: str | None = None
        self._sam_model: Any | None = None
        self._sam_processor: Any | None = None
        self._sam_predictor: Any | None = None
        self._sam_description: str | None = None

    @staticmethod
    def _is_transformers_snapshot(path: Path) -> bool:
        if not path.is_dir() or not (path / "config.json").is_file():
            return False
        return any(
            (path / filename).is_file()
            for filename in ("model.safetensors", "pytorch_model.bin", "model.safetensors.index.json")
        )

    @staticmethod
    def _cache_roots() -> list[Path]:
        roots: list[Path] = []

        # These variables generally point directly to the Hub cache directory.
        for name in ("HF_HUB_CACHE", "HUGGINGFACE_HUB_CACHE", "TRANSFORMERS_CACHE"):
            raw = os.getenv(name, "").strip()
            if raw:
                path = resolve_local_path(raw)
                if path is not None:
                    roots.append(path)

        # HF_HOME points to the Hugging Face home directory, usually one level
        # above "hub". Accommodate installations that point it directly at hub.
        raw_hf_home = os.getenv("HF_HOME", "").strip()
        if raw_hf_home:
            home_path = resolve_local_path(raw_hf_home)
            if home_path is None:
                home_path = Path(raw_hf_home).expanduser()
            roots.append(home_path if home_path.name.lower() == "hub" else home_path / "hub")
            roots.append(home_path)

        roots.append(Path.home() / ".cache" / "huggingface" / "hub")

        unique: list[Path] = []
        seen: set[str] = set()
        for path in roots:
            try:
                key = str(path.resolve()).casefold()
            except OSError:
                key = str(path).casefold()
            if key not in seen:
                seen.add(key)
                unique.append(path)
        return unique

    @classmethod
    def _resolve_hf_model_path(cls, env_name: str, cache_directory: str) -> Path | None:
        """Resolve an explicit local snapshot path, or discover it in HF's cache.

        Explicit paths are authoritative: a bad explicit value is reported as
        misconfiguration rather than silently selecting a different snapshot.
        """
        configured = os.getenv(env_name, "").strip()
        if configured:
            path = resolve_local_path(configured)
            return path if cls._is_transformers_snapshot(path) else None

        for root in cls._cache_roots():
            snapshots = root / cache_directory / "snapshots"
            if not snapshots.is_dir():
                continue
            try:
                candidates = [
                    path for path in snapshots.iterdir()
                    if path.is_dir() and cls._is_transformers_snapshot(path)
                ]
            except OSError:
                continue
            if candidates:
                # Normally each model has one active cached snapshot. If several
                # exist, prefer the most recently modified snapshot directory.
                candidates.sort(key=lambda item: item.stat().st_mtime, reverse=True)
                return candidates[0]
        return None

    @staticmethod
    def _legacy_dino_paths() -> tuple[str, str]:
        return (
            os.getenv("GROUNDING_DINO_CONFIG", "").strip(),
            os.getenv("GROUNDING_DINO_CHECKPOINT", "").strip(),
        )

    @staticmethod
    def _legacy_sam_paths() -> tuple[str, str]:
        return (
            os.getenv("SAM2_CONFIG", "").strip(),
            os.getenv("SAM2_CHECKPOINT", "").strip(),
        )

    @classmethod
    def status(cls) -> dict[str, Any]:
        dino_hf = cls._resolve_hf_model_path(
            cls._MODEL_SPECS["grounding_dino"]["env"],
            cls._MODEL_SPECS["grounding_dino"]["cache_dir"],
        )
        sam_hf = cls._resolve_hf_model_path(
            cls._MODEL_SPECS["sam2"]["env"],
            cls._MODEL_SPECS["sam2"]["cache_dir"],
        )

        dino_config, dino_checkpoint = cls._legacy_dino_paths()
        sam_config, sam_checkpoint = cls._legacy_sam_paths()
        dino_native = bool(
            dino_config and Path(dino_config).is_file()
            and dino_checkpoint and Path(dino_checkpoint).is_file()
        )
        sam_native = bool(
            sam_config and Path(sam_config).is_file()
            and sam_checkpoint and Path(sam_checkpoint).is_file()
        )

        packages = {
            "torch": importlib.util.find_spec("torch") is not None,
            "transformers": importlib.util.find_spec("transformers") is not None,
            "groundingdino": importlib.util.find_spec("groundingdino") is not None,
            "sam2": importlib.util.find_spec("sam2") is not None,
        }
        dino_ready = (
            (dino_hf is not None and packages["torch"] and packages["transformers"])
            or (dino_native and packages["torch"] and packages["groundingdino"])
        )
        sam_ready = (
            (sam_hf is not None and packages["torch"] and packages["transformers"])
            or (sam_native and packages["torch"] and packages["sam2"])
        )

        return {
            "configured": {
                "groundingDino": dino_hf is not None or dino_native,
                "sam2": sam_hf is not None or sam_native,
            },
            "modelBackends": {
                "groundingDino": (
                    "transformers" if dino_hf is not None
                    else "native" if dino_native else None
                ),
                "sam2": (
                    "transformers" if sam_hf is not None
                    else "native" if sam_native else None
                ),
            },
            "packagesAvailable": packages,
            "device": os.getenv("ROOMSTUDIO_VISION_DEVICE", "auto"),
            "resolvedModelPaths": {
                "groundingDino": str(dino_hf) if dino_hf else None,
                "sam2": str(sam_hf) if sam_hf else None,
            },
            "modelFilesReadable": {
                "groundingDino": cls._snapshot_readable(dino_hf),
                "sam2": cls._snapshot_readable(sam_hf),
            },
            "versions": cls._package_versions(),
            "state": "ready_for_smoke_test" if dino_ready and sam_ready else "needs_configuration",
            "message": (
                "Local model files and loader packages were found. This is a readiness check only; run inference and review the masks."
                if dino_ready and sam_ready
                else (
                    "Configure a local Transformers snapshot (GROUNDING_DINO_MODEL_PATH / SAM2_MODEL_PATH, or standard Hugging Face cache) "
                    "and install torch plus transformers, or configure matching native checkpoint/config pairs and packages."
                )
            ),
        }

    @staticmethod
    def _snapshot_readable(path: Path | None) -> bool:
        if path is None:
            return False
        required = [path / "config.json"]
        weights = [path / name for name in ("model.safetensors", "pytorch_model.bin", "model.safetensors.index.json")]
        try:
            return all(item.is_file() and os.access(item, os.R_OK) for item in required + [next(item for item in weights if item.is_file())])
        except (OSError, StopIteration):
            return False

    @staticmethod
    def _package_versions() -> dict[str, str | None]:
        versions: dict[str, str | None] = {}
        for package in ("torch", "transformers", "huggingface_hub"):
            try:
                versions[package] = importlib.metadata.version(package)
            except importlib.metadata.PackageNotFoundError:
                versions[package] = None
        try:
            import torch
            versions["cuda"] = torch.version.cuda
            versions["gpu"] = torch.cuda.get_device_name(0) if torch.cuda.is_available() else None
            versions["cudaAvailable"] = str(bool(torch.cuda.is_available())).lower()
        except (ImportError, RuntimeError):
            versions.update({"cuda": None, "gpu": None, "cudaAvailable": "false"})
        return versions

    @staticmethod
    def _device() -> str:
        requested = os.getenv("ROOMSTUDIO_VISION_DEVICE", "auto").lower().strip()
        if requested in {"cpu", "cuda"}:
            return requested
        try:
            import torch
            return "cuda" if torch.cuda.is_available() else "cpu"
        except ImportError:
            return "cpu"

    def _load_dino(self) -> None:
        hf_path = self._resolve_hf_model_path(
            self._MODEL_SPECS["grounding_dino"]["env"],
            self._MODEL_SPECS["grounding_dino"]["cache_dir"],
        )
        if hf_path is not None:
            try:
                import torch
                from transformers import AutoModelForZeroShotObjectDetection, AutoProcessor

                self._detector_processor = AutoProcessor.from_pretrained(
                    str(hf_path), local_files_only=True
                )
                self._detector = AutoModelForZeroShotObjectDetection.from_pretrained(
                    str(hf_path), local_files_only=True
                ).to(self._device())
                self._detector.eval()
                self._dino_backend = "transformers"
                self._dino_description = hf_path.name
                return
            except Exception as exc:
                raise VisionNotReady(
                    f"Could not load the cached Grounding DINO Transformers model at {hf_path}: "
                    f"{type(exc).__name__}: {exc}"
                ) from exc

        config, checkpoint = self._legacy_dino_paths()
        config_path = resolve_local_path(config)
        checkpoint_path = resolve_local_path(checkpoint)
        if config_path and checkpoint_path and config_path.is_file() and checkpoint_path.is_file():
            try:
                from groundingdino.util.inference import load_image, load_model, predict

                self._detector = load_model(str(config_path), str(checkpoint_path), device=self._device())
                self._detector_predict = predict
                self._load_image = load_image
                self._dino_backend = "native"
                self._dino_description = checkpoint_path.name
                return
            except Exception as exc:
                raise VisionNotReady(
                    f"Could not load Grounding DINO from the configured native pair: "
                    f"{type(exc).__name__}: {exc}"
                ) from exc

        raise VisionNotReady(
            "Grounding DINO is not configured. No compatible local Hugging Face snapshot was found. "
            "Set GROUNDING_DINO_MODEL_PATH to the snapshot directory, or set "
            "GROUNDING_DINO_CONFIG and GROUNDING_DINO_CHECKPOINT for a native checkpoint/config pair."
        )

    def _load_sam(self) -> None:
        hf_path = self._resolve_hf_model_path(
            self._MODEL_SPECS["sam2"]["env"],
            self._MODEL_SPECS["sam2"]["cache_dir"],
        )
        if hf_path is not None:
            try:
                from transformers import Sam2Model, Sam2Processor

                self._sam_processor = Sam2Processor.from_pretrained(
                    str(hf_path), local_files_only=True
                )
                self._sam_model = Sam2Model.from_pretrained(
                    str(hf_path), local_files_only=True
                ).to(self._device())
                self._sam_model.eval()
                self._sam_backend = "transformers"
                self._sam_description = hf_path.name
                return
            except Exception as exc:
                raise VisionNotReady(
                    f"Could not load the cached SAM2 Transformers model at {hf_path}: "
                    f"{type(exc).__name__}: {exc}"
                ) from exc

        config, checkpoint = self._legacy_sam_paths()
        config_path = resolve_local_path(config)
        checkpoint_path = resolve_local_path(checkpoint)
        if config_path and checkpoint_path and config_path.is_file() and checkpoint_path.is_file():
            try:
                from sam2.build_sam import build_sam2
                from sam2.sam2_image_predictor import SAM2ImagePredictor

                model = build_sam2(str(config_path), str(checkpoint_path), device=self._device())
                self._sam_predictor = SAM2ImagePredictor(model)
                self._sam_backend = "native"
                self._sam_description = checkpoint_path.name
                return
            except Exception as exc:
                raise VisionNotReady(
                    f"Could not load SAM2 from the configured native pair: "
                    f"{type(exc).__name__}: {exc}"
                ) from exc

        raise VisionNotReady(
            "SAM2 is not configured. No compatible local Hugging Face snapshot was found. "
            "Set SAM2_MODEL_PATH to the snapshot directory, or set SAM2_CONFIG and SAM2_CHECKPOINT "
            "for a native checkpoint/config pair."
        )

    @staticmethod
    def _rank_candidates(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Sort detections consistently and suppress near-identical same-label boxes."""
        ranked = sorted(candidates, key=lambda item: (-float(item.get("confidence", 0.0)), str(item.get("label", "")).casefold(), float(item.get("box", {}).get("y1", 0.0)), float(item.get("box", {}).get("x1", 0.0))))
        kept: list[dict[str, Any]] = []
        for candidate in ranked:
            box = candidate.get("box", {})
            label = str(candidate.get("label", "")).strip().casefold()
            x1, y1, x2, y2 = (float(box.get(key, 0.0)) for key in ("x1", "y1", "x2", "y2"))
            if x2 <= x1 or y2 <= y1:
                continue
            duplicate = False
            for prior in kept:
                if label != str(prior.get("label", "")).strip().casefold():
                    continue
                other = prior["box"]
                ox1, oy1, ox2, oy2 = (float(other[key]) for key in ("x1", "y1", "x2", "y2"))
                intersection = max(0.0, min(x2, ox2) - max(x1, ox1)) * max(0.0, min(y2, oy2) - max(y1, oy1))
                union = (x2 - x1) * (y2 - y1) + (ox2 - ox1) * (oy2 - oy1) - intersection
                if union > 0 and intersection / union >= 0.92:
                    duplicate = True
                    break
            if not duplicate:
                kept.append(candidate)
            if len(kept) >= 100:
                break
        return kept

    def detect(
        self,
        image_path: str | Path,
        prompt: str,
        box_threshold: float = 0.30,
        text_threshold: float = 0.25,
    ) -> list[dict[str, Any]]:
        if not prompt.strip():
            raise ValueError("A non-empty furniture detection prompt is required.")
        if self._detector is None:
            self._load_dino()

        try:
            if self._dino_backend == "transformers":
                import torch

                with Image.open(image_path) as source:
                    image = source.convert("RGB")
                query = prompt.strip().lower()
                if not query.endswith("."):
                    query += "."
                inputs = self._detector_processor(
                    images=image, text=query, return_tensors="pt"
                ).to(self._device())
                with torch.inference_mode():
                    outputs = self._detector(**inputs)
                post_process = self._detector_processor.post_process_grounded_object_detection
                # Transformers versions use either "threshold" or the older
                # "box_threshold" parameter name for Grounding DINO.
                post_parameters = inspect.signature(post_process).parameters
                threshold_parameter = (
                    "threshold" if "threshold" in post_parameters else "box_threshold"
                )
                results = post_process(
                    outputs,
                    inputs.input_ids,
                    **{threshold_parameter: box_threshold},
                    text_threshold=text_threshold,
                    target_sizes=[image.size[::-1]],
                )[0]

                boxes = results.get("boxes", [])
                scores = results.get("scores", [])
                labels = results.get("text_labels")
                if labels is None:
                    labels = results.get("labels", [])

                width, height = image.size
                candidates: list[dict[str, Any]] = []
                for index, (box, score, label) in enumerate(zip(boxes, scores, labels)):
                    values = box.detach().cpu().tolist() if hasattr(box, "detach") else list(box)
                    x1 = max(0.0, min(float(width), float(values[0])))
                    y1 = max(0.0, min(float(height), float(values[1])))
                    x2 = max(0.0, min(float(width), float(values[2])))
                    y2 = max(0.0, min(float(height), float(values[3])))
                    if x2 <= x1 or y2 <= y1:
                        continue
                    confidence = float(score.detach().cpu().item() if hasattr(score, "detach") else score)
                    candidates.append({
                        "candidateId": f"dino-{index}",
                        "label": str(label),
                        "confidence": confidence,
                        "box": {
                            "x1": round(x1, 2), "y1": round(y1, 2),
                            "x2": round(x2, 2), "y2": round(y2, 2),
                        },
                        "imageWidth": width,
                        "imageHeight": height,
                        "model": self._dino_description,
                    })
                return self._rank_candidates(candidates)

            assert self._detector_predict is not None and self._load_image is not None
            image_source, image = self._load_image(str(image_path))
            boxes, logits, phrases = self._detector_predict(
                model=self._detector,
                image=image,
                caption=prompt.strip().lower(),
                box_threshold=box_threshold,
                text_threshold=text_threshold,
                device=self._device(),
            )
            with Image.open(image_path) as source:
                width, height = source.size
            candidates = []
            for index, (box, logit, phrase) in enumerate(zip(boxes, logits, phrases)):
                cx, cy, bw, bh = [float(part) for part in box.tolist()]
                x1 = max(0, min(width, (cx - bw / 2) * width))
                y1 = max(0, min(height, (cy - bh / 2) * height))
                x2 = max(0, min(width, (cx + bw / 2) * width))
                y2 = max(0, min(height, (cy + bh / 2) * height))
                if x2 <= x1 or y2 <= y1:
                    continue
                candidates.append({
                    "candidateId": f"dino-{index}",
                    "label": str(phrase),
                    "confidence": float(logit.item() if hasattr(logit, "item") else logit),
                    "box": {
                        "x1": round(x1, 2), "y1": round(y1, 2),
                        "x2": round(x2, 2), "y2": round(y2, 2),
                    },
                    "imageWidth": width,
                    "imageHeight": height,
                    "model": self._dino_description,
                })
            return self._rank_candidates(candidates)
        except VisionNotReady:
            raise
        except Exception as exc:
            raise VisionNotReady(
                f"Grounding DINO inference failed: {type(exc).__name__}: {exc}"
            ) from exc

    def segment(self, image_path: str | Path, box: list[float]) -> dict[str, Any]:
        if len(box) != 4:
            raise ValueError("A segmentation box must contain [x1, y1, x2, y2].")
        with Image.open(image_path) as source:
            image = source.convert("RGB")
            width, height = image.size
        x1, y1, x2, y2 = (float(value) for value in box)
        if not (0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height):
            raise ValueError("Segmentation box must be inside the source image.")
        if self._sam_model is None and self._sam_predictor is None:
            self._load_sam()

        try:
            if self._sam_backend == "transformers":
                import torch

                inputs = self._sam_processor(
                    images=image,
                    input_boxes=[[[x1, y1, x2, y2]]],
                    return_tensors="pt",
                )
                original_sizes = inputs["original_sizes"]
                if hasattr(original_sizes, "detach"):
                    original_sizes = original_sizes.detach().cpu()
                inputs = inputs.to(self._device())
                with torch.inference_mode():
                    outputs = self._sam_model(**inputs)

                masks = self._sam_processor.post_process_masks(
                    outputs.pred_masks.detach().cpu(), original_sizes
                )[0]
                quality_scores = outputs.iou_scores.detach().cpu().reshape(-1)
                best_index = int(torch.argmax(quality_scores).item())

                # For a single box, Transformers returns one object and several
                # candidate masks. Accommodate both the documented 4D result
                # and wrappers that retain a singleton outer dimension.
                while masks.ndim > 4 and masks.shape[0] == 1:
                    masks = masks[0]
                if masks.ndim == 4:
                    candidate_mask = masks[0, best_index]
                elif masks.ndim == 3:
                    candidate_mask = masks[best_index]
                elif masks.ndim == 2:
                    candidate_mask = masks
                else:
                    raise VisionNotReady(
                        f"SAM2 returned an unexpected mask tensor shape: {tuple(masks.shape)}"
                    )

                mask_array = (candidate_mask > 0).to(torch.uint8).numpy() * 255
                from io import BytesIO

                output = BytesIO()
                Image.fromarray(mask_array, mode="L").save(output, format="PNG")
                binary_area = float((mask_array > 0).mean())
                return {
                    "maskBytes": output.getvalue(),
                    "width": width,
                    "height": height,
                    "confidence": float(quality_scores[best_index].item()),
                    "areaRatio": binary_area,
                    "model": self._sam_description,
                }

            import numpy as np

            self._sam_predictor.set_image(np.asarray(image))
            masks, scores, _ = self._sam_predictor.predict(
                box=np.asarray([x1, y1, x2, y2], dtype=np.float32),
                multimask_output=True,
            )
            if masks is None or len(masks) == 0:
                raise VisionNotReady("SAM2 did not return a mask for the selected object.")
            best_index = int(np.argmax(scores))
            mask = np.asarray(masks[best_index], dtype=bool)
            if mask.shape != (height, width):
                raise VisionNotReady("SAM2 returned a mask whose dimensions do not match the source image.")
            from io import BytesIO

            output = BytesIO()
            Image.fromarray((mask.astype(np.uint8) * 255), mode="L").save(output, format="PNG")
            return {
                "maskBytes": output.getvalue(),
                "width": width,
                "height": height,
                "confidence": float(scores[best_index]),
                "areaRatio": float(mask.mean()),
                "model": self._sam_description,
            }
        except VisionNotReady:
            raise
        except Exception as exc:
            raise VisionNotReady(f"SAM2 segmentation failed: {type(exc).__name__}: {exc}") from exc
