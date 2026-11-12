#!/usr/bin/env python3
"""Opt-in Meta DINOv3 + dino.txt smoke test against a running RoomStudio API.

The script creates a local room record, detects the requested object, segments
the highest-confidence candidate, and saves the returned mask for human review.
It does not install packages or download model weights.
"""

from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import os
import sys
from pathlib import Path

import httpx
from PIL import Image, ImageDraw


def data_url(path: Path) -> str:
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    if mime not in {"image/png", "image/jpeg", "image/webp"}:
        raise ValueError("Input image must be PNG, JPEG or WebP.")
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path, help="Room photo to test")
    parser.add_argument("--prompt", default="sofa .", help="DINOv3/dino.txt text prompt, e.g. 'sofa .'")
    parser.add_argument("--room-type", default="Living room")
    parser.add_argument("--api-base", default="http://127.0.0.1:8000")
    parser.add_argument("--output-dir", type=Path, default=Path("outputs/vision-smoke-test"))
    parser.add_argument("--box-threshold", type=float, default=0.30)
    parser.add_argument("--text-threshold", type=float, default=0.25)
    args = parser.parse_args()

    if not args.image.is_file():
        parser.error(f"Image does not exist: {args.image}")
    if not args.prompt.strip():
        parser.error("--prompt must not be empty.")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    base = args.api_base.rstrip("/")

    try:
        token = os.getenv("ROOMSTUDIO_API_TOKEN", "").strip()
        headers = {"Authorization": "Bearer " + token} if token else {}
        with httpx.Client(timeout=httpx.Timeout(180.0, connect=5.0), headers=headers) as client:
            status_response = client.get(base + "/api/vision/status")
            status_response.raise_for_status()
            model_status = status_response.json()

            room_response = client.post(base + "/api/rooms", json={
                "sourceImage": data_url(args.image), "roomType": args.room_type,
            })
            room_response.raise_for_status()
            room = room_response.json()

            detect_response = client.post(base + "/api/vision/detect", json={
                "roomId": room["id"], "prompt": args.prompt,
                "boxThreshold": args.box_threshold, "textThreshold": args.text_threshold,
            })
            detect_response.raise_for_status()
            candidates = detect_response.json().get("candidates", [])
            if not candidates:
                report = {
                    "result": "no_detection",
                    "roomId": room["id"],
                    "modelStatus": model_status,
                    "prompt": args.prompt,
                    "message": "No candidates were returned. Try a more specific prompt or use manual masking.",
                }
                print(json.dumps(report, indent=2))
                return 2

            best = max(candidates, key=lambda item: float(item.get("confidence", 0)))
            segment_response = client.post(base + "/api/vision/segment", json={
                "roomId": room["id"],
                "objectId": best.get("objectId") or best.get("candidateId"),
                "box": [best["box"][key] for key in ("x1", "y1", "x2", "y2")],
            })
            segment_response.raise_for_status()
            segmentation = segment_response.json()
            mask_response = client.get(base + segmentation["maskUrl"])
            mask_response.raise_for_status()
            mask_path = args.output_dir / f"mask-{segmentation['maskAsset']['id']}.png"
            mask_path.write_bytes(mask_response.content)

            cutout_asset = segmentation.get("cutoutAsset")
            cutout_path = None
            if cutout_asset and cutout_asset.get("id"):
                cutout_response = client.get(
                    base + f"/api/rooms/{room['id']}/assets/{cutout_asset['id']}"
                )
                cutout_response.raise_for_status()
                cutout_path = args.output_dir / f"cutout-{cutout_asset['id']}.png"
                cutout_path.write_bytes(cutout_response.content)

            detection_path = args.output_dir / "detections.png"
            overlay_path = args.output_dir / "segmentation-overlay.png"
            with Image.open(args.image) as source:
                detection_image = source.convert("RGB")
                draw = ImageDraw.Draw(detection_image)
                for item in candidates:
                    box = item["box"]
                    draw.rectangle(
                        (box["x1"], box["y1"], box["x2"], box["y2"]),
                        outline="red",
                        width=max(2, detection_image.width // 400),
                    )
                detection_image.save(detection_path)
                mask = Image.open(mask_path).convert("L")
                overlay = Image.new("RGBA", detection_image.size, (255, 80, 0, 0))
                overlay.putalpha(mask.point(lambda value: min(180, value)))
                composite = detection_image.convert("RGBA")
                composite.alpha_composite(overlay)
                composite.convert("RGB").save(overlay_path)

            report = {
                "result": "inference_completed_review_required",
                "roomId": room["id"],
                "sourceAssetId": room["sourceAsset"]["id"],
                "modelStatus": model_status,
                "prompt": args.prompt,
                "candidateCount": len(candidates),
                "candidates": [{
                    "label": item["label"],
                    "confidence": item["confidence"],
                    "box": item["box"],
                } for item in candidates],
                "selectedCandidate": best["candidateId"],
                "objectId": segmentation.get("object", {}).get("id") if segmentation.get("object") else best.get("objectId"),
                "maskAssetId": segmentation["maskAsset"]["id"],
                "cutoutAssetId": (segmentation.get("cutoutAsset") or {}).get("id"),
                "maskConfidence": segmentation["confidence"],
                "maskAreaRatio": segmentation["areaRatio"],
                "maskFile": str(mask_path.resolve()),
                "cutoutFile": str(cutout_path.resolve()) if cutout_path else None,
                "detectionVisualization": str(detection_path.resolve()),
                "segmentationOverlay": str(overlay_path.resolve()),
                "warning": "Inspect the saved mask and transparent cutout visually before using them for inpainting.",
            }
            print(json.dumps(report, indent=2))
            (args.output_dir / "summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
            return 0
    except httpx.HTTPStatusError as exc:
        body = exc.response.text[:2000]
        print(f"RoomStudio API returned HTTP {exc.response.status_code}: {body}", file=sys.stderr)
        return 1
    except (httpx.HTTPError, OSError, ValueError, KeyError) as exc:
        print(f"Vision smoke test failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
