#!/usr/bin/env python3
"""Batch-evaluate a local set of furniture inpainting runs.

The manifest and all image files stay local. Metrics are diagnostic signals and do not
replace visual review or prove exact product identity.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import mean
from typing import Any

from scripts.evaluate_inpainting_quality import evaluate_paths, parse_rgb


_REQUIRED_CASE_FIELDS = ("id", "source", "mask", "output")


def _resolve_case_path(manifest_dir: Path, value: Any, field: str) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Each case requires a non-empty '{field}' path.")
    path = Path(value).expanduser()
    return path if path.is_absolute() else manifest_dir / path


def _mean_rgb(values: list[list[float]]) -> list[float] | None:
    if not values:
        return None
    return [round(mean(channel), 4) for channel in zip(*values)]


def evaluate_manifest(manifest_path: str | Path) -> dict[str, Any]:
    """Evaluate every case in a JSON manifest, retaining failures alongside results.

    Relative image paths are resolved against the manifest's parent directory.
    """
    manifest_file = Path(manifest_path).expanduser()
    try:
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Manifest is not valid JSON: {exc.msg}.") from exc

    if not isinstance(manifest, dict) or not isinstance(manifest.get("cases"), list):
        raise ValueError("Manifest must be a JSON object containing a 'cases' array.")
    if not manifest["cases"]:
        raise ValueError("Manifest 'cases' must contain at least one evaluation case.")

    manifest_dir = manifest_file.resolve().parent
    seen_ids: set[str] = set()
    results: list[dict[str, Any]] = []

    for index, case in enumerate(manifest["cases"], start=1):
        if not isinstance(case, dict):
            results.append({
                "id": f"case-{index}",
                "status": "error",
                "error": "Each case must be a JSON object.",
            })
            continue

        case_id = case.get("id")
        if not isinstance(case_id, str) or not case_id.strip():
            case_id = f"case-{index}"
        case_id = case_id.strip()

        if case_id in seen_ids:
            results.append({
                "id": case_id,
                "status": "error",
                "error": "Case IDs must be unique.",
            })
            continue
        seen_ids.add(case_id)

        missing = [field for field in _REQUIRED_CASE_FIELDS if field not in case]
        if missing:
            results.append({
                "id": case_id,
                "status": "error",
                "error": f"Missing required fields: {', '.join(missing)}.",
            })
            continue

        try:
            target_color_value = case.get("target_color")
            if target_color_value is not None and not isinstance(target_color_value, str):
                raise ValueError("target_color must be a six-digit hexadecimal string.")
            target_color = parse_rgb(target_color_value) if target_color_value is not None else None
            metrics = evaluate_paths(
                _resolve_case_path(manifest_dir, case["source"], "source"),
                _resolve_case_path(manifest_dir, case["mask"], "mask"),
                _resolve_case_path(manifest_dir, case["output"], "output"),
                target_color=target_color,
                change_threshold=int(case.get("change_threshold", 12)),
            )
            results.append({
                "id": case_id,
                "status": "ok",
                "source": case["source"],
                "mask": case["mask"],
                "output": case["output"],
                "run_metadata": {
                    "model": case.get("model"),
                    "seed": case.get("seed"),
                    "prompt": case.get("prompt"),
                },
                "metrics": metrics,
            })
        except (OSError, ValueError, TypeError, argparse.ArgumentTypeError) as exc:
            results.append({
                "id": case_id,
                "status": "error",
                "source": case.get("source"),
                "mask": case.get("mask"),
                "output": case.get("output"),
                "error": str(exc),
            })

    successful = [item["metrics"] for item in results if item["status"] == "ok"]
    target_distances = [
        item["edited_region_rgb_euclidean_distance_to_target"]
        for item in successful
        if "edited_region_rgb_euclidean_distance_to_target" in item
    ]

    summary: dict[str, Any] = {
        "case_count": len(results),
        "successful_cases": len(successful),
        "failed_cases": len(results) - len(successful),
        "mean_outside_mask_changed_pixel_ratio": (
            round(mean(item["outside_mask_changed_pixel_ratio"] for item in successful), 6)
            if successful else None
        ),
        "mean_outside_mask_mean_absolute_error_rgb_0_255": _mean_rgb([
            item["outside_mask_mean_absolute_error_rgb_0_255"] for item in successful
        ]),
        "mean_edited_region_rgb_euclidean_distance_to_target": (
            round(mean(target_distances), 3) if target_distances else None
        ),
        "outputs_resized_to_source_count": sum(
            bool(item["output_resized_to_source"]) for item in successful
        ),
    }

    return {
        "manifest": manifest_file.name,
        "summary": summary,
        "cases": results,
        "interpretation_note": (
            "Aggregate metrics are useful for comparing repeated runs with the same evaluation set. "
            "They do not assess semantic furniture correctness, exact SKU fidelity, or visual quality. "
            "Inspect every output and review failures before drawing conclusions."
        ),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", help="JSON manifest with source, mask and output paths")
    parser.add_argument("--json-out", type=Path, help="Optional path for the full report JSON")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        result = evaluate_manifest(args.manifest)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    text = json.dumps(result, indent=2)
    print(text)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(text + "\n", encoding="utf-8")
    return 1 if result["summary"]["failed_cases"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
