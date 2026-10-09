from __future__ import annotations
import os
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="AI Room Studio API", version="0.1.0")
allowed_origins = [x.strip() for x in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if x.strip()]
app.add_middleware(CORSMiddleware, allow_origins=allowed_origins, allow_credentials=False, allow_methods=["GET", "POST"], allow_headers=["Content-Type", "Authorization"])

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}

@app.get("/health")
def health():
    return {"status": "ok", "service": "ai-room-studio-api"}

@app.get("/api/dataset/status")
def dataset_status():
    raw = os.getenv("INTERIOR_DATASET_ROOT", "").strip()
    if not raw:
        return {"configured": False, "message": "Set INTERIOR_DATASET_ROOT in your environment."}
    root = Path(raw).expanduser()
    if not root.exists() or not root.is_dir():
        return {"configured": True, "exists": False, "path": str(root), "image_count": 0}
    categories = {}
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
