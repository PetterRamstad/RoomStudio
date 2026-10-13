#!/usr/bin/env python3
"""CPU-only diagnostic metrics for comparing furniture inpainting outputs.

The metrics are supporting signals, not a substitute for visual review. Image resizing is
reported explicitly because source and diffusion output sizes can differ.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops, ImageOps, ImageStat


def parse_rgb(value: str) -> tuple[int, int, int]:
    raw = value.strip().removeprefix("#")
    if len(raw) != 6:
        raise argparse.ArgumentTypeError("Color must be six hexadecimal digits, for example #006400.")
    try:
        return tuple(int(raw[index:index + 2], 16) for index in (0, 2, 4))  # type: ignore[return-value]
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Color must be six hexadecimal digits.") from exc


def evaluate_images(
    source: Image.Image,
    mask: Image.Image,
    output: Image.Image,
    *,
    target_color: tuple[int, int, int] | None = None,
    change_threshold: int = 12,
) -> dict[str, Any]:
    """Measure mask coverage, changes outside the mask and requested-color adherence.

    The mask follows RoomStudio's convention: white means edited, black means preserved.
    """
    if not 1 <= change_threshold <= 255:
        raise ValueError("change_threshold must be between 1 and 255.")

    source_rgb = ImageOps.exif_transpose(source).convert("RGB")
    mask_gray = ImageOps.grayscale(mask)
    output_rgb = ImageOps.exif_transpose(output).convert("RGB")

    if mask_gray.size != source_rgb.size:
        raise ValueError(
            f"Mask dimensions {mask_gray.width}x{mask_gray.height} must match source "
            f"dimensions {source_rgb.width}x{source_rgb.height}."
        )

    output_original_size = output_rgb.size
    resized_output = output_rgb.size != source_rgb.size
    if resized_output:
        output_rgb = output_rgb.resize(source_rgb.size, Image.Resampling.LANCZOS)

    binary_mask = mask_gray.point(lambda value: 255 if value >= 128 else 0, mode="L")
    mask_histogram = binary_mask.histogram()
    total_pixels = source_rgb.width * source_rgb.height
    edited_pixels = mask_histogram[255]
    outside_pixels = total_pixels - edited_pixels
    if edited_pixels == 0 or outside_pixels == 0:
        raise ValueError("Mask must contain both edited (white) and preserved (black) pixels.")

    coverage = edited_pixels / total_pixels
    outside_fraction = outside_pixels / total_pixels
    outside_mask = ImageOps.invert(binary_mask)
    outside_mask_rgb = outside_mask.convert("RGB")

    difference = ImageChops.difference(source_rgb, output_rgb)
    weighted_difference = ImageChops.multiply(difference, outside_mask_rgb)
    weighted_mean = ImageStat.Stat(weighted_difference).mean
    outside_mae = [round(channel_mean / outside_fraction, 4) for channel_mean in weighted_mean]

    grayscale_difference = difference.convert("L")
    changed_pixels = grayscale_difference.point(
        lambda value: 255 if value >= change_threshold else 0, mode="L"
    )
    changed_outside = ImageChops.multiply(changed_pixels, outside_mask)
    changed_histogram = changed_outside.histogram()
    outside_changed_ratio = changed_histogram[255] / outside_pixels

    edited_output = ImageChops.multiply(output_rgb, binary_mask.convert("RGB"))
    edited_mean = [channel_mean / coverage for channel_mean in ImageStat.Stat(edited_output).mean]

    result: dict[str, Any] = {
        "source_dimensions": [source_rgb.width, source_rgb.height],
        "mask_dimensions": [mask_gray.width, mask_gray.height],
        "output_dimensions_original": list(output_original_size),
        "output_resized_to_source": resized_output,
        "mask_coverage_ratio": round(coverage, 6),
        "outside_mask_mean_absolute_error_rgb_0_255": outside_mae,
        "outside_mask_changed_pixel_ratio": round(outside_changed_ratio, 6),
        "outside_mask_change_threshold_grayscale": change_threshold,
        "edited_region_mean_rgb": [round(value, 2) for value in edited_mean],
        "interpretation_note": (
            "These are image-level diagnostics, not a semantic judgement. Lighting, interpolation, "
            "shadows, compression and alignment can affect the metrics. Always visually review results."
        ),
    }
    if target_color is not None:
        distance = math.sqrt(sum((edited_mean[i] - target_color[i]) ** 2 for i in range(3)))
        result["requested_target_rgb"] = list(target_color)
        result["edited_region_rgb_euclidean_distance_to_target"] = round(distance, 3)
        result["target_color_note"] = (
            "RGB distance is not perceptually uniform. Use it only to compare repeated runs with "
            "the same source, mask, resize policy and target color."
        )
    return result


def evaluate_paths(
    source_path: str | Path,
    mask_path: str | Path,
    output_path: str | Path,
    *,
    target_color: tuple[int, int, int] | None = None,
    change_threshold: int = 12,
) -> dict[str, Any]:
    with Image.open(source_path) as source, Image.open(mask_path) as mask, Image.open(output_path) as output:
        return evaluate_images(
            source,
            mask,
            output,
            target_color=target_color,
            change_threshold=change_threshold,
        )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="Original room image")
    parser.add_argument("mask", help="Binary white-edit/black-preserve mask")
    parser.add_argument("output", help="Generated furniture replacement image")
    parser.add_argument("--target-color", type=parse_rgb, help="Optional target color such as #006400")
    parser.add_argument("--change-threshold", type=int, default=12, help="Grayscale difference threshold, 1-255")
    parser.add_argument("--model", default=None, help="Model identifier for run metadata")
    parser.add_argument("--seed", default=None, help="Seed or 'unknown' when the backend did not record it")
    parser.add_argument("--prompt", default=None, help="Prompt used for this run")
    parser.add_argument("--json-out", type=Path, help="Optional path to write the JSON metrics")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        result = evaluate_paths(
            args.source,
            args.mask,
            args.output,
            target_color=args.target_color,
            change_threshold=args.change_threshold,
        )
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    result["run_metadata"] = {
        "model": args.model,
        "seed": args.seed,
        "prompt": args.prompt,
    }
    text = json.dumps(result, indent=2)
    print(text)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(text + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
