"""Optional semantic image retrieval for RoomStudio.

The module is deliberately lazy: importing RoomStudio does not import Torch,
Transformers or qdrant-client and never downloads model weights. Indexing and
search are explicit operations. The deterministic embedder is intended for
local tests only; production semantic matching should use SigLIP2.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Protocol


OBJECT_COLLECTION = "roomstudio_objects_siglip2_v1"
EMBEDDING_MODEL = "google/siglip2-base-patch16-224"
EMBEDDING_DIMENSION = 768


def stable_point_id(object_key: str) -> int:
    """Return a stable positive 63-bit Qdrant point ID."""
    digest = hashlib.sha256(object_key.encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") & ((1 << 63) - 1)


def canonical_object_payload(payload: dict) -> dict:
    """Normalize object metadata before it is written to or filtered in Qdrant.

    Both source experiments used different category keys (label/category).
    RoomStudio stores the canonical category field and keeps the display label.
    """
    normalized = dict(payload)
    raw_label = normalized.get("label")
    raw_category = normalized.get("category") or raw_label
    if not raw_category or not str(raw_category).strip():
        raise ValueError("Qdrant object payload requires a category or label.")

    category = str(raw_category).strip().lower()
    label = str(raw_label).strip() if raw_label is not None and str(raw_label).strip() else str(raw_category).strip()

    normalized["category"] = category
    normalized["label"] = label
    return normalized


class ImageEmbedder(Protocol):
    model_name: str
    model_version: str
    dimension: int

    def encode(self, image_path: Path) -> list[float]: ...


class SigLIP2Embedder:
    """Lazy Hugging Face SigLIP2 encoder with automatic CUDA/CPU selection."""

    model_name = EMBEDDING_MODEL
    model_version = "main"
    dimension = EMBEDDING_DIMENSION

    def __init__(self, device: str = "auto") -> None:
        try:
            import torch
            from transformers import AutoModel, AutoProcessor
        except ImportError as exc:
            raise RuntimeError(
                "SigLIP2 requires the optional dependencies in "
                "backend/requirements-ai.txt."
            ) from exc

        self._torch = torch
        self.device = (
            "cuda" if device == "auto" and torch.cuda.is_available()
            else "cpu" if device == "auto" else device
        )
        self._processor = AutoProcessor.from_pretrained(self.model_name)
        self._model = AutoModel.from_pretrained(self.model_name).eval().to(self.device)

    def encode(self, image_path: Path) -> list[float]:
        from PIL import Image

        with Image.open(image_path) as source:
            image = source.convert("RGB")
        inputs = self._processor(images=[image], return_tensors="pt")
        inputs = {key: value.to(self.device) for key, value in inputs.items()}
        with self._torch.no_grad():
            features = self._model.get_image_features(**inputs)
            features = self._torch.nn.functional.normalize(features, p=2, dim=-1)
        if int(features.shape[-1]) != self.dimension:
            raise RuntimeError(
                f"Unexpected SigLIP2 dimension: {features.shape[-1]} "
                f"(expected {self.dimension})."
            )
        return features[0].detach().cpu().tolist()


class QdrantObjectIndex:
    """Small Qdrant adapter for extracted RoomStudio object image artifacts."""

    def __init__(
        self,
        url: str | None = None,
        collection: str = OBJECT_COLLECTION,
        dimension: int = EMBEDDING_DIMENSION,
    ) -> None:
        try:
            from qdrant_client import QdrantClient, models
        except ImportError as exc:
            raise RuntimeError(
                "Qdrant retrieval requires qdrant-client from backend/requirements-ai.txt."
            ) from exc
        self._models = models
        self.client = QdrantClient(url=url or os.getenv("ROOMSTUDIO_QDRANT_URL", "http://127.0.0.1:6333"))
        self.collection = collection
        self.dimension = dimension

    def ensure_collection(self) -> None:
        if not self.client.collection_exists(self.collection):
            self.client.create_collection(
                collection_name=self.collection,
                vectors_config=self._models.VectorParams(
                    size=self.dimension,
                    distance=self._models.Distance.COSINE,
                ),
            )

    def upsert(
        self,
        *,
        room_id: str,
        object_id: str,
        vector: list[float],
        payload: dict,
    ) -> None:
        if len(vector) != self.dimension:
            raise ValueError(
                f"Embedding has dimension {len(vector)}; expected {self.dimension}."
            )
        self.ensure_collection()
        normalized_payload = canonical_object_payload(payload)
        self.client.upsert(
            collection_name=self.collection,
            points=[
                self._models.PointStruct(
                    id=stable_point_id(f"{room_id}:{object_id}"),
                    vector=vector,
                    payload={
                        **normalized_payload,
                        "room_id": room_id,
                        "object_id": object_id,
                        "embedding_model": EMBEDDING_MODEL,
                        "embedding_dimension": self.dimension,
                    },
                )
            ],
        )

    def search(
        self,
        vector: list[float],
        *,
        limit: int = 10,
        category: str | None = None,
        exclude: set[str] | None = None,
    ) -> list[dict]:
        if limit < 1:
            raise ValueError("limit must be positive")
        if len(vector) != self.dimension:
            raise ValueError(
                f"Query vector has dimension {len(vector)}; expected {self.dimension}."
            )
        if not self.client.collection_exists(self.collection):
            return []
        query_filter = None
        if category:
            query_filter = self._models.Filter(
                must=[
                    self._models.FieldCondition(
                        key="category",
                        match=self._models.MatchValue(value=category),
                    )
                ]
            )
        response = self.client.query_points(
            collection_name=self.collection,
            query=vector,
            query_filter=query_filter,
            limit=max(limit * 3, limit),
            with_payload=True,
        )
        excluded = exclude or set()
        matches = []
        for point in response.points:
            payload = point.payload or {}
            object_key = f"{payload.get('room_id')}:{payload.get('object_id')}"
            if object_key in excluded or str(payload.get("object_id")) in excluded:
                continue
            matches.append(
                {"id": str(point.id), "score": float(point.score), "payload": payload}
            )
            if len(matches) == limit:
                break
        return matches
