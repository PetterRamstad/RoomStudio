#!/usr/bin/env python3
"""Prepare one RoomStudio image scene using the configured InSpatio checkout.

This script runs with the isolated InSpatio Python executable. It uses the
upstream DepthEstimator so RGB, depth, intrinsics, source poses and target
trajectory are generated for the same uploaded room photo.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import tempfile
from pathlib import Path


def prepare(inspatio_root: Path, scene_dir: Path, trajectory: str) -> None:
    import numpy as np
    from PIL import Image

    root = inspatio_root.expanduser().resolve(strict=True)
    scene = scene_dir.expanduser().resolve(strict=True)
    if not (root / "pipeline" / "depth_estimation.py").is_file():
        raise FileNotFoundError(f"Could not find InSpatio depth estimator under {root}")
    if not (scene / "input" / "view_00.png").is_file():
        raise FileNotFoundError(f"Missing uploaded scene image: {scene / 'input' / 'view_00.png'}")
    if not (scene / "input" / "prompt.txt").is_file():
        raise FileNotFoundError(f"Missing scene prompt: {scene / 'input' / 'prompt.txt'}")

    meta_path = scene / "scene.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    with Image.open(scene / "input" / "view_00.png") as source_image:
        width, height = source_image.size
        if source_image.mode not in {"RGB", "RGBA"} or (width, height) != (832, 480):
            raise ValueError("InSpatio scene input must be an 832x480 RGB or RGBA PNG.")

    frames = int(meta.get("frames", 0))
    if frames < 2 or frames > 1000:
        raise ValueError("scene.json frames must be between 2 and 1000.")
    valid_frames = int(meta.get("valid_frames", frames))
    if valid_frames < 1 or valid_frames > frames:
        raise ValueError("scene.json valid_frames must be between 1 and frames.")
    fps = float(meta.get("fps", 15.0))
    if not math.isfinite(fps) or fps <= 0:
        raise ValueError("scene.json fps must be a finite positive number.")

    # Ensure imports resolve against the configured InSpatio checkout rather
    # than a similarly named module in the RoomStudio environment.
    sys.path.insert(0, str(root))
    from pipeline.depth_estimation import DepthEstimator
    from datasets.scene_depth_io import convert_image

    with tempfile.TemporaryDirectory(prefix=".roomstudio_depth_", dir=str(scene.parent)) as temporary:
        raw = Path(temporary)
        estimator = DepthEstimator(config={
            "model_path": str(root / "checkpoints" / "depth"),
            "num_frames": 1,
            "process_res": 504,
            "fix_resize": True,
            "fix_resize_height": 480,
            "fix_resize_width": 832,
        })
        success = estimator.run({"videos": [], "images": [str(scene / "input" / "view_00.png")]}, str(raw))
        if success is False:
            raise RuntimeError("InSpatio's Depth Anything 3 preparation returned failure.")

        depth_candidates = sorted((raw / "depth").glob("*.png"))
        intrinsic_path = raw / "intrinsic.txt"
        extrinsic_path = raw / "extrinsic.txt"
        if len(depth_candidates) != 1 or not intrinsic_path.is_file() or not extrinsic_path.is_file():
            raise RuntimeError("Depth Anything 3 did not return one depth frame and source camera matrices.")

        with Image.open(depth_candidates[0]) as encoded_depth:
            if encoded_depth.mode != "RGBA" or encoded_depth.size != (832, 480):
                raise ValueError("Depth Anything 3 depth output must be an 832x480 lossless RGBA float32 PNG.")
            depth = np.frombuffer(np.asarray(encoded_depth, dtype=np.uint8).tobytes(), dtype=np.float32)
            depth = depth.reshape(480, 832).copy()

        valid_depth = depth[np.isfinite(depth) & (depth > 0)]
        if valid_depth.size < 100 or not np.isfinite(depth).any():
            raise ValueError("The estimated depth map has too few finite positive depth pixels.")

        intrinsics = np.loadtxt(intrinsic_path, ndmin=2).astype(np.float64)
        extrinsics = np.loadtxt(extrinsic_path, ndmin=2).astype(np.float64)
        if intrinsics.size != 9 or extrinsics.size != 12:
            raise ValueError("Expected one 3x3 source intrinsic matrix and one 3x4 source pose.")
        intrinsics = intrinsics.reshape(3, 3)
        extrinsics = extrinsics.reshape(3, 4)
        if not np.isfinite(intrinsics).all() or not np.isfinite(extrinsics).all():
            raise ValueError("Estimated source camera matrices contain non-finite values.")

    # Save the fresh depth and camera data atomically. These replace the
    # copied template's depth metadata and are tied to the uploaded image.
    depth_dir = scene / "depth"
    depth_dir.mkdir(parents=True, exist_ok=True)
    depth_source = depth_dir / "source_depths.npy"
    temporary_npy = depth_dir / "source_depths.npy.tmp"
    with temporary_npy.open("wb") as handle:
        np.save(handle, depth.astype(np.float32, copy=False)[None, ...])
    temporary_npy.replace(depth_source)

    source_intrinsics = depth_dir / "source_intrinsics.txt"
    temporary_intrinsics = depth_dir / "source_intrinsics.txt.tmp"
    np.savetxt(temporary_intrinsics, intrinsics.reshape(1, 9), fmt="%.9g")
    temporary_intrinsics.replace(source_intrinsics)

    source_tcw_matrix = np.eye(4, dtype=np.float64)
    source_tcw_matrix[:3, :4] = extrinsics
    source_tcw = depth_dir / "source_tcw.txt"
    temporary_source_tcw = depth_dir / "source_tcw.txt.tmp"
    np.savetxt(temporary_source_tcw, source_tcw_matrix.reshape(1, 16), fmt="%.9g")
    temporary_source_tcw.replace(source_tcw)

    from backend.services.inspatio_prepare import build_target_trajectory
    estimated_target_depth = float(np.quantile(valid_depth, 0.60))
    target_tcw = build_target_trajectory(trajectory, frames, estimated_target_depth)
    target_path = scene / "input" / "target_tcw.txt"
    temporary_target = scene / "input" / "target_tcw.txt.tmp"
    np.savetxt(temporary_target, target_tcw.reshape(frames, 16), fmt="%.9g")
    temporary_target.replace(target_path)

    meta.update({
        "kind": "image",
        "views": 1,
        "frames": frames,
        "valid_frames": valid_frames,
        "fps": fps,
        "resolution": [480, 832],
        "target_intrinsics": "estimated_source_view_00_fixed",
        "depth_encoding": "uint16_minmax_v1",
    })
    temporary_meta = meta_path.with_suffix(".json.tmp")
    temporary_meta.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    temporary_meta.replace(meta_path)

    # convert_image encodes the newly estimated float32 source depth into the
    # uint16 depth PNG and writes the matching min/max metadata required by
    # the official InSpatio scene runner.
    convert_image(scene, meta, force=True)
    depth_png = depth_dir / "depth.png"
    range_file = depth_dir / "metadata.txt"
    if not depth_png.is_file() or not range_file.is_file():
        raise RuntimeError("InSpatio image depth conversion did not produce depth.png and metadata.txt.")

    print(
        f"Prepared {scene.name}: fresh Depth Anything 3 map, source cameras, "
        f"{frames}-frame {trajectory} trajectory.",
        flush=True,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inspatio-root", type=Path, required=True)
    parser.add_argument("--scene-dir", type=Path, required=True)
    parser.add_argument("--trajectory", choices=("orbit", "zoom", "static"), required=True)
    args = parser.parse_args()
    try:
        # Add RoomStudio's repository root to allow import of the lightweight
        # trajectory helper without loading FastAPI.
        roomstudio_root = Path(__file__).resolve().parents[1]
        sys.path.insert(0, str(roomstudio_root))
        prepare(args.inspatio_root, args.scene_dir, args.trajectory)
        return 0
    except Exception as exc:
        print(f"RoomStudio InSpatio preparation failed: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
