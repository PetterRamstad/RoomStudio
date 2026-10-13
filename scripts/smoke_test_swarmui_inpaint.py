#!/usr/bin/env python3
"""Opt-in SwarmUI inpainting smoke test using a source photo and a painted mask.

This sends a generation request to the configured RoomStudio API and may use
local GPU time. No model or checkpoint is installed by this script.
"""

from __future__ import annotations

import argparse
import base64
import binascii
import json
import mimetypes
import os
import sys
from io import BytesIO
from pathlib import Path

import httpx
from PIL import Image, UnidentifiedImageError


def image_data_url(path: Path) -> str:
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    if mime not in {"image/png", "image/jpeg", "image/webp"}:
        raise ValueError(f"Unsupported image extension for {path.name}; use PNG, JPEG or WebP.")
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def write_result(client: httpx.Client, value: str, output: Path, api_base: str) -> dict[str, object]:
    if value.startswith("data:image/") and "," in value:
        header, encoded = value.split(",", 1)
        mime = header[5:].split(";", 1)[0].lower()
        try:
            raw = base64.b64decode(encoded, validate=True)
        except (ValueError, binascii.Error) as exc:
            raise ValueError("Generated image data URL contains invalid base64.") from exc
    else:
        if value.startswith("/"):
            value = api_base.rstrip("/") + value
        response = client.get(value, timeout=httpx.Timeout(180.0, connect=5.0))
        response.raise_for_status()
        raw = response.content
        mime = response.headers.get("content-type", "").split(";", 1)[0].lower()

    if mime not in {"image/png", "image/jpeg", "image/webp"} or not raw:
        raise ValueError(f"Unexpected or empty generated image payload (MIME: {mime or 'unknown'}).")
    try:
        with Image.open(BytesIO(raw)) as image:
            image.verify()
        with Image.open(BytesIO(raw)) as image:
            width, height = image.size
            normalized = image.convert("RGB")
            output_bytes = BytesIO()
            normalized.save(output_bytes, format="PNG", optimize=True)
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("SwarmUI result could not be decoded as an image.") from exc
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(output_bytes.getvalue())
    return {"outputFile": str(output.resolve()), "width": width, "height": height, "bytes": output.stat().st_size}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path, help="Original room photo")
    parser.add_argument("mask", type=Path, help="White=edit, black=preserve mask at source dimensions")
    parser.add_argument("--prompt", default="Replace only the marked furniture with a coherent Scandinavian design. Preserve the rest of the room.")
    parser.add_argument("--target-furniture", default="furniture")
    parser.add_argument("--room-type", default="Living room")
    parser.add_argument("--style", default="Scandinavian")
    parser.add_argument("--api-base", default="http://127.0.0.1:8000")
    parser.add_argument("--output", type=Path, default=Path("outputs/swarmui-inpaint-smoke-test.png"))
    args = parser.parse_args()

    if not args.image.is_file() or not args.mask.is_file():
        parser.error("Both image and mask must exist.")
    try:
        with Image.open(args.image) as image:
            image.verify()
        with Image.open(args.image) as image:
            image_size = image.size
        with Image.open(args.mask) as image:
            image.verify()
        with Image.open(args.mask) as image:
            mask = image.convert("L")
            mask_size = mask.size
            if mask_size != image_size:
                parser.error(f"Mask dimensions {mask_size} do not match source image dimensions {image_size}.")
            histogram = mask.histogram()
            white_ratio = sum(histogram[128:]) / max(1, mask_size[0] * mask_size[1])
            if not 0.0001 < white_ratio < 0.99:
                parser.error("Mask must cover a plausible non-empty subset of the room image.")
    except (UnidentifiedImageError, OSError) as exc:
        parser.error(f"Could not read input image or mask: {exc}")

    base = args.api_base.rstrip("/")
    try:
        token = os.getenv("ROOMSTUDIO_API_TOKEN", "").strip()
        headers = {"Authorization": "Bearer " + token} if token else {}
        with httpx.Client(timeout=httpx.Timeout(900.0, connect=5.0), follow_redirects=False, headers=headers) as client:
            response = client.post(base + "/api/design/generate", json={
                "prompt": args.prompt,
                "style": args.style,
                "roomType": args.room_type,
                "dimensions": {},
                "items": [],
                "sourceImage": image_data_url(args.image),
                "maskImage": image_data_url(args.mask),
                "targetFurniture": args.target_furniture,
            })
            response.raise_for_status()
            result = response.json()
            image_value = result.get("imageDataUrl") or result.get("imageUrl")
            if not isinstance(image_value, str) or not image_value:
                raise ValueError("Generation response had neither imageDataUrl nor imageUrl.")
            output = write_result(client, image_value, args.output, base)
            print(json.dumps({
                "result": "generation_completed_review_required",
                "model": result.get("model"),
                "message": result.get("message"),
                "sourceImage": str(args.image.resolve()),
                "maskImage": str(args.mask.resolve()),
                "maskWhiteAreaRatio": round(white_ratio, 5),
                **output,
                "warning": "Inspect the source and output side by side, especially pixels outside the mask. This does not prove pixel-perfect preservation.",
            }, indent=2))
            return 0
    except httpx.HTTPStatusError as exc:
        print(f"RoomStudio API returned HTTP {exc.response.status_code}: {exc.response.text[:2000]}", file=sys.stderr)
        return 1
    except (httpx.HTTPError, OSError, ValueError, KeyError) as exc:
        print(f"SwarmUI inpainting smoke test failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
