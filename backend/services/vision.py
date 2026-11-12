from __future__ import annotations

import importlib.metadata
import importlib.util
import os
import re
from collections import deque
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image

from backend.services.local_paths import resolve_local_path


class VisionNotReady(RuntimeError):
    """Raised when DINOv3/dino.txt is not configured or cannot run."""


class VisionService:
    """Lazy Meta DINOv3 + dino.txt open-vocabulary patch segmentation."""

    MODEL_NAME = "dinov3_vitl16_dinotxt_tet1280d20h24l"
    INPUT_SHORT_SIDE = 512
    PATCH_SIZE = 16

    def __init__(self) -> None:
        self._model: Any | None = None
        self._tokenizer: Any | None = None
        self._description = "Meta DINOv3 ViT-L/16 + dino.txt"

    @staticmethod
    def _path(name: str) -> Path | None:
        raw = os.getenv(name, "").strip()
        return resolve_local_path(raw) if raw else None

    @classmethod
    def _configured_paths(cls) -> dict[str, Path | None]:
        return {
            "dinov3Repo": cls._path("DINOV3_REPO_PATH"),
            "dinov3Backbone": cls._path("DINOV3_BACKBONE_WEIGHTS"),
            "dinotxtHead": cls._path("DINOV3_DINOTXT_WEIGHTS"),
            "bpeVocabulary": cls._path("DINOV3_BPE_PATH"),
        }

    @classmethod
    def status(cls) -> dict[str, Any]:
        paths = cls._configured_paths()
        repo = paths["dinov3Repo"]
        readable = {
            "dinov3Repo": bool(repo and (repo / "hubconf.py").is_file()
                               and (repo / "dinov3" / "hub" / "dinotxt.py").is_file()),
            "dinov3Backbone": bool(paths["dinov3Backbone"] and paths["dinov3Backbone"].is_file()
                                   and os.access(paths["dinov3Backbone"], os.R_OK)),
            "dinotxtHead": bool(paths["dinotxtHead"] and paths["dinotxtHead"].is_file()
                                and os.access(paths["dinotxtHead"], os.R_OK)),
            "bpeVocabulary": bool(paths["bpeVocabulary"] and paths["bpeVocabulary"].is_file()
                                  and os.access(paths["bpeVocabulary"], os.R_OK)),
        }
        packages = {
            package: importlib.util.find_spec(package) is not None
            for package in ("torch", "numpy", "ftfy", "regex")
        }
        ready = all(readable.values()) and all(packages.values())
        versions: dict[str, str | None] = {}
        for package in ("torch", "numpy", "ftfy", "regex"):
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
        return {
            "configured": {"dinov3": all(readable.values())},
            "model": cls.MODEL_NAME,
            "modelBackends": {"vision": "dinov3-dinotxt"},
            "packagesAvailable": packages,
            "device": os.getenv("ROOMSTUDIO_VISION_DEVICE", "auto"),
            "resolvedModelPaths": {key: str(value) if value else None for key, value in paths.items()},
            "modelFilesReadable": readable,
            "versions": versions,
            "state": "ready_for_smoke_test" if ready else "needs_configuration",
            "message": (
                "DINOv3 code, backbone, dino.txt head, vocabulary and runtime packages were found. "
                "This is a readiness check only; run inference and inspect the proposed masks."
                if ready else
                "Configure DINOV3_REPO_PATH, DINOV3_BACKBONE_WEIGHTS, DINOV3_DINOTXT_WEIGHTS "
                "and DINOV3_BPE_PATH, then install the optional vision requirements. "
                "Meta model weights require acceptance of Meta's DINOv3 license."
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

    def _load_model(self) -> None:
        paths = self._configured_paths()
        missing = [name for name, path in paths.items() if path is None or not path.exists()]
        if missing:
            raise VisionNotReady(
                "DINOv3 is not configured. Missing paths: " + ", ".join(missing)
                + ". See docs/DINOV3_SETUP.md."
            )
        repo = paths["dinov3Repo"]
        if not (repo / "hubconf.py").is_file():
            raise VisionNotReady(f"DINOV3_REPO_PATH is not a DINOv3 checkout: {repo}")
        for name in ("dinov3Backbone", "dinotxtHead", "bpeVocabulary"):
            if not paths[name].is_file():
                raise VisionNotReady(f"Configured DINOv3 file does not exist: {paths[name]}")
        try:
            import torch
            self._model, self._tokenizer = torch.hub.load(
                str(repo), self.MODEL_NAME, source="local",
                weights=str(paths["dinotxtHead"]),
                backbone_weights=str(paths["dinov3Backbone"]),
                bpe_path_or_url=str(paths["bpeVocabulary"]),
            )
            self._model = self._model.to(self._device()).eval()
        except Exception as exc:
            self._model = None
            self._tokenizer = None
            raise VisionNotReady(
                f"Could not load Meta DINOv3/dino.txt: {type(exc).__name__}: {exc}"
            ) from exc

    @staticmethod
    def _parse_labels(prompt: str) -> list[str]:
        labels: list[str] = []
        for part in re.split(r"[\n,;.!?]+", prompt):
            for phrase in re.split(r"\s+(?:and|or)\s+", part, flags=re.IGNORECASE):
                label = re.sub(r"^(?:a|an|the)\s+", "", phrase.strip(), flags=re.IGNORECASE)
                if label and label.casefold() not in {item.casefold() for item in labels}:
                    labels.append(label)
        return labels[:32]

    def _prepare_image(self, image: Image.Image):
        import numpy as np
        import torch
        width, height = image.size
        scale = self.INPUT_SHORT_SIDE / min(width, height)
        rw = max(self.PATCH_SIZE, round(width * scale / self.PATCH_SIZE) * self.PATCH_SIZE)
        rh = max(self.PATCH_SIZE, round(height * scale / self.PATCH_SIZE) * self.PATCH_SIZE)
        resized = image.resize((rw, rh), Image.Resampling.BICUBIC)
        array = np.asarray(resized, dtype=np.float32) / 255.0
        tensor = torch.from_numpy(array).permute(2, 0, 1).unsqueeze(0)
        mean = torch.tensor((0.485, 0.456, 0.406), dtype=tensor.dtype).view(1, 3, 1, 1)
        std = torch.tensor((0.229, 0.224, 0.225), dtype=tensor.dtype).view(1, 3, 1, 1)
        return ((tensor - mean) / std).to(self._device()), rw // 16, rh // 16

    def _patch_scores(self, image: Image.Image, labels: list[str]):
        import numpy as np
        import torch
        if self._model is None or self._tokenizer is None:
            self._load_model()
        tensor, grid_w, grid_h = self._prepare_image(image)
        tokens = self._tokenizer.tokenize(labels).to(self._device())
        try:
            with torch.inference_mode():
                if self._device() == "cuda":
                    with torch.autocast(device_type="cuda", dtype=torch.float16):
                        _, patch_tokens, _ = self._model.encode_image_with_patch_tokens(tensor, normalize=True)
                        text_features = self._model.encode_text(tokens, normalize=True)
                else:
                    _, patch_tokens, _ = self._model.encode_image_with_patch_tokens(tensor, normalize=True)
                    text_features = self._model.encode_text(tokens, normalize=True)
                patch_tokens = torch.nn.functional.normalize(patch_tokens.float(), dim=-1)
                text_features = torch.nn.functional.normalize(text_features.float(), dim=-1)
                scores = torch.matmul(patch_tokens[0], text_features.T)
                scores = scores.transpose(0, 1).reshape(len(labels), grid_h, grid_w)
                return scores.detach().cpu().numpy().astype(np.float32)
        except Exception as exc:
            raise VisionNotReady(
                f"DINOv3/dino.txt inference failed: {type(exc).__name__}: {exc}"
            ) from exc

    @staticmethod
    def _components(binary) -> list[list[tuple[int, int]]]:
        import numpy as np
        height, width = binary.shape
        visited = np.zeros((height, width), dtype=bool)
        components: list[list[tuple[int, int]]] = []
        for y in range(height):
            for x in range(width):
                if not binary[y, x] or visited[y, x]:
                    continue
                queue = deque([(y, x)])
                visited[y, x] = True
                component: list[tuple[int, int]] = []
                while queue:
                    cy, cx = queue.popleft()
                    component.append((cy, cx))
                    for dy in (-1, 0, 1):
                        for dx in (-1, 0, 1):
                            ny, nx = cy + dy, cx + dx
                            if dy == dx == 0:
                                continue
                            if 0 <= ny < height and 0 <= nx < width and binary[ny, nx] and not visited[ny, nx]:
                                visited[ny, nx] = True
                                queue.append((ny, nx))
                components.append(component)
        return components

    @staticmethod
    def _component_box(component: list[tuple[int, int]], grid_w: int, grid_h: int,
                       image_w: int, image_h: int) -> dict[str, float]:
        ys = [point[0] for point in component]
        xs = [point[1] for point in component]
        return {
            "x1": round(min(xs) / grid_w * image_w, 2),
            "y1": round(min(ys) / grid_h * image_h, 2),
            "x2": round((max(xs) + 1) / grid_w * image_w, 2),
            "y2": round((max(ys) + 1) / grid_h * image_h, 2),
        }

    @staticmethod
    def _box_iou(a: dict[str, float], b: dict[str, float]) -> float:
        x1, y1 = max(a["x1"], b["x1"]), max(a["y1"], b["y1"])
        x2, y2 = min(a["x2"], b["x2"]), min(a["y2"], b["y2"])
        inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
        aa = max(0.0, a["x2"] - a["x1"]) * max(0.0, a["y2"] - a["y1"])
        ba = max(0.0, b["x2"] - b["x1"]) * max(0.0, b["y2"] - b["y1"])
        union = aa + ba - inter
        return inter / union if union else 0.0

    @staticmethod
    def _rank_candidates(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
        ranked = sorted(candidates, key=lambda item: (
            -float(item["confidence"]), str(item["label"]).casefold(),
            float(item["box"]["y1"]), float(item["box"]["x1"])
        ))
        kept: list[dict[str, Any]] = []
        for candidate in ranked:
            if any(candidate["label"].casefold() == prior["label"].casefold()
                   and VisionService._box_iou(candidate["box"], prior["box"]) >= 0.92
                   for prior in kept):
                continue
            kept.append(candidate)
            if len(kept) >= 100:
                break
        return kept

    def detect(self, image_path: str | Path, prompt: str, box_threshold: float = 0.30,
               text_threshold: float = 0.25) -> list[dict[str, Any]]:
        import numpy as np
        labels = self._parse_labels(prompt)
        if not labels:
            raise ValueError("A non-empty furniture detection prompt is required.")
        if not 0 <= box_threshold <= 1 or not 0 <= text_threshold <= 1:
            raise ValueError("Detection thresholds must be between 0 and 1.")
        try:
            with Image.open(image_path) as source:
                image = source.convert("RGB")
            width, height = image.size
            score_maps = self._patch_scores(image, labels)
            candidates: list[dict[str, Any]] = []
            winning_labels = np.argmax(score_maps, axis=0)
            for label_index, label in enumerate(labels):
                scores = score_maps[label_index]
                peak = float(scores.max())
                if peak < text_threshold:
                    continue
                label_region = (winning_labels == label_index) & (scores >= max(text_threshold, peak * 0.60))
                components = self._components(label_region)
                grid_h, grid_w = scores.shape
                for component_index, component in enumerate(components):
                    if not component or len(component) > grid_w * grid_h * 0.95:
                        continue
                    confidence = float(np.mean([scores[y, x] for y, x in component]))
                    if confidence < box_threshold:
                        continue
                    box = self._component_box(component, grid_w, grid_h, width, height)
                    candidates.append({
                        "candidateId": f"dinov3-{label_index}-{component_index}",
                        "label": label, "confidence": confidence, "box": box,
                        "imageWidth": width, "imageHeight": height, "model": self._description,
                    })
            return self._rank_candidates(candidates)
        except VisionNotReady:
            raise
        except Exception as exc:
            raise VisionNotReady(
                f"DINOv3 furniture detection failed: {type(exc).__name__}: {exc}"
            ) from exc

    def segment(self, image_path: str | Path, box: list[float],
                text_prompt: str = "furniture") -> dict[str, Any]:
        import numpy as np
        if len(box) != 4:
            raise ValueError("A segmentation box must contain [x1, y1, x2, y2].")
        with Image.open(image_path) as source:
            image = source.convert("RGB")
        width, height = image.size
        x1, y1, x2, y2 = (float(value) for value in box)
        if not (0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height):
            raise ValueError("Segmentation box must be inside the source image.")
        labels = self._parse_labels(text_prompt) or ["furniture"]
        scores = self._patch_scores(image, [labels[0]])[0]
        grid_h, grid_w = scores.shape
        peak = float(scores.max())
        if peak <= 0:
            raise VisionNotReady("DINOv3/dino.txt did not produce a usable text-alignment map.")
        threshold = max(float(os.getenv("DINOV3_MASK_THRESHOLD", "0.25")), peak * 0.60)
        components = self._components(scores >= threshold)
        selected_box = {"x1": x1, "y1": y1, "x2": x2, "y2": y2}
        ranked = [
            (self._box_iou(self._component_box(c, grid_w, grid_h, width, height), selected_box), c)
            for c in components
        ]
        if not ranked or max(ranked, key=lambda item: item[0])[0] <= 0:
            raise VisionNotReady(
                "DINOv3/dino.txt could not recover a mask for the selected object. "
                "Choose another candidate or refine the object label."
            )
        _, component = max(ranked, key=lambda item: item[0])
        mask_grid = np.zeros((grid_h, grid_w), dtype=np.uint8)
        for y, x in component:
            mask_grid[y, x] = 255
        mask = Image.fromarray(mask_grid, mode="L").resize((width, height), Image.Resampling.BILINEAR)
        mask = mask.point(lambda value: 255 if value >= 127 else 0, mode="L")
        binary = np.asarray(mask, dtype=np.uint8)
        area_ratio = float((binary > 0).mean())
        if area_ratio <= 0.0001 or area_ratio >= 0.99:
            raise VisionNotReady("DINOv3/dino.txt produced an implausibly empty or full-image mask.")
        confidence = float(np.mean([scores[y, x] for y, x in component]))
        output = BytesIO()
        mask.save(output, format="PNG")
        return {
            "maskBytes": output.getvalue(), "width": width, "height": height,
            "confidence": confidence, "areaRatio": area_ratio, "model": self._description,
        }
