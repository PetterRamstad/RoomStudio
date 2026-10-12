from __future__ import annotations

import importlib.util
import os
from pathlib import Path
from typing import Any

from PIL import Image


class VisionNotReady(RuntimeError):
    """Raised when the optional local vision models are not configured or loadable."""


class VisionService:
    """Lazy Grounding DINO + SAM2 adapters using existing, explicitly configured assets.

    Heavy libraries and checkpoints are loaded on first use, never on API import.
    """

    def __init__(self) -> None:
        self._detector: Any | None = None
        self._detector_predict: Any | None = None
        self._load_image: Any | None = None
        self._sam_predictor: Any | None = None
        self._dino_description: str | None = None
        self._sam_description: str | None = None

    @staticmethod
    def status() -> dict[str, Any]:
        dino_config = os.getenv("GROUNDING_DINO_CONFIG", "").strip()
        dino_checkpoint = os.getenv("GROUNDING_DINO_CHECKPOINT", "").strip()
        sam_config = os.getenv("SAM2_CONFIG", "").strip()
        sam_checkpoint = os.getenv("SAM2_CHECKPOINT", "").strip()
        dino_paths = bool(dino_config and Path(dino_config).is_file() and dino_checkpoint and Path(dino_checkpoint).is_file())
        sam_paths = bool(sam_config and Path(sam_config).is_file() and sam_checkpoint and Path(sam_checkpoint).is_file())
        packages = {
            "torch": importlib.util.find_spec("torch") is not None,
            "groundingdino": importlib.util.find_spec("groundingdino") is not None,
            "sam2": importlib.util.find_spec("sam2") is not None,
        }
        return {
            "configured": {"groundingDino": dino_paths, "sam2": sam_paths},
            "packagesAvailable": packages,
            "device": os.getenv("ROOMSTUDIO_VISION_DEVICE", "auto"),
            "state": "ready_for_smoke_test" if dino_paths and sam_paths and all(packages.values()) else "needs_configuration",
            "message": (
                "Paths and Python package presence are checks only. Run a real inference smoke test before relying on the models."
                if dino_paths and sam_paths and all(packages.values())
                else "Configure matching DINO config/checkpoint and SAM2 config/checkpoint, and ensure their packages are available in the RoomStudio Python environment."
            ),
        }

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
        config = os.getenv("GROUNDING_DINO_CONFIG", "").strip()
        checkpoint = os.getenv("GROUNDING_DINO_CHECKPOINT", "").strip()
        if not config or not checkpoint or not Path(config).is_file() or not Path(checkpoint).is_file():
            raise VisionNotReady("Grounding DINO is not configured. Set GROUNDING_DINO_CONFIG and GROUNDING_DINO_CHECKPOINT to a matching local pair.")
        try:
            from groundingdino.util.inference import load_image, load_model, predict
            self._detector = load_model(config, checkpoint, device=self._device())
            self._detector_predict = predict
            self._load_image = load_image
            self._dino_description = Path(checkpoint).name
        except Exception as exc:
            raise VisionNotReady(f"Could not load Grounding DINO from the configured pair: {type(exc).__name__}: {exc}") from exc

    def _load_sam(self) -> None:
        config = os.getenv("SAM2_CONFIG", "").strip()
        checkpoint = os.getenv("SAM2_CHECKPOINT", "").strip()
        if not config or not checkpoint or not Path(config).is_file() or not Path(checkpoint).is_file():
            raise VisionNotReady("SAM2 is not configured. Set SAM2_CONFIG and SAM2_CHECKPOINT to a matching local pair.")
        try:
            from sam2.build_sam import build_sam2
            try:
                from sam2.sam2_image_predictor import SAM2ImagePredictor
            except ImportError:
                from sam2.automatic_mask_generator import SAM2AutomaticMaskGenerator  # type: ignore[import-not-found]
                raise VisionNotReady("This SAM2 package exposes the automatic mask generator but not SAM2ImagePredictor. Install/use a compatible SAM2 checkout before box-prompt segmentation.")
            model = build_sam2(config, checkpoint, device=self._device())
            self._sam_predictor = SAM2ImagePredictor(model)
            self._sam_description = Path(checkpoint).name
        except VisionNotReady:
            raise
        except Exception as exc:
            raise VisionNotReady(f"Could not load SAM2 from the configured pair: {type(exc).__name__}: {exc}") from exc

    def detect(self, image_path: str | Path, prompt: str, box_threshold: float = 0.30,
               text_threshold: float = 0.25) -> list[dict[str, Any]]:
        if not prompt.strip():
            raise ValueError("A non-empty furniture detection prompt is required.")
        if self._detector is None:
            self._load_dino()
        assert self._detector_predict is not None and self._load_image is not None
        try:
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
                    "box": {"x1": round(x1, 2), "y1": round(y1, 2), "x2": round(x2, 2), "y2": round(y2, 2)},
                    "imageWidth": width,
                    "imageHeight": height,
                    "model": self._dino_description,
                })
            return candidates
        except VisionNotReady:
            raise
        except Exception as exc:
            raise VisionNotReady(f"Grounding DINO inference failed: {type(exc).__name__}: {exc}") from exc

    def segment(self, image_path: str | Path, box: list[float]) -> dict[str, Any]:
        try:
            import numpy as np
        except ImportError as exc:
            raise VisionNotReady("NumPy is required by the configured SAM2 environment.") from exc
        if len(box) != 4:
            raise ValueError("A segmentation box must contain [x1, y1, x2, y2].")
        with Image.open(image_path) as source:
            image = np.asarray(source.convert("RGB"))
            width, height = source.size
        x1, y1, x2, y2 = (float(value) for value in box)
        if not (0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height):
            raise ValueError("Segmentation box must be inside the source image.")
        if self._sam_predictor is None:
            self._load_sam()
        try:
            self._sam_predictor.set_image(image)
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
