# Furniture replacement evaluation dataset

This workflow adds a repeatable, local-only batch evaluation around RoomStudio's existing CPU-only inpainting metrics. It does not invoke SwarmUI, download models, or upload images.

## What it measures

For each source photo, white-edit/black-preserve mask, and generated output, it reports:

- Mask coverage.
- Mean absolute RGB error and changed-pixel ratio outside the mask.
- Mean RGB in the edited region and optional Euclidean distance to a requested RGB target.
- Whether the generated output needed resizing to source dimensions.
- Per-run metadata supplied in the manifest, such as model, seed and prompt.

These are diagnostic signals, not a semantic judgement. They cannot prove that the requested sofa/table/chair was correctly replaced, that the product SKU matches, or that the result looks realistic. Human visual review remains required.

## Create a local manifest

Save a JSON file, for example `outputs/evaluation/manifest.json`. Relative paths are resolved from the manifest's directory. Keep photos and generated results out of Git unless you have explicitly cleared them for sharing.

```json
{
  "cases": [
    {
      "id": "living-room-sofa-green-seed42",
      "source": "source.jpg",
      "mask": "mask.png",
      "output": "generated.png",
      "target_color": "#006400",
      "change_threshold": 12,
      "model": "OfficialStableDiffusion/sd_xl_base_1.0",
      "seed": "42",
      "prompt": "Replace the masked sofa with a dark green contemporary three-seat sofa"
    }
  ]
}
```

Required fields are `id`, `source`, `mask`, and `output`. The mask must follow RoomStudio's convention: white is the edit region, black is the preserved region, and its dimensions must match the source image. `target_color`, `change_threshold`, `model`, `seed`, and `prompt` are optional.

## Run the batch report

From the repository root, after installing the backend/Python dependencies:

```bash
python scripts/evaluate_inpainting_dataset.py outputs/evaluation/manifest.json \
  --json-out outputs/evaluation/report.json
```

The command prints the report and optionally writes it to a JSON file. It continues after individual case failures and records each error. Its exit code is non-zero if any case fails, which makes it suitable for a future gated evaluation job. The report's aggregate metrics summarize successful cases only; inspect both failed cases and each generated image.

## Recommended controlled comparison

1. Use a small permission-cleared set covering multiple furniture categories, room lighting conditions, target colors/materials, and mask edge difficulty.
2. Preserve the exact same source, mask, requested design, model, seed where supported, output-size policy, and metric threshold when comparing prompt/configuration changes.
3. Record model and seed accurately. Use `unknown` or omit the seed if SwarmUI does not expose it; do not invent reproducibility.
4. Compare aggregate diagnostics, then visually inspect the same before/after cases. Track target identity, upholstery color/material, silhouette, boundaries, shadows, and changes to walls/floor/unmasked furniture in a separate human-review sheet.
5. Do not use an arbitrary numeric metric threshold as an automatic quality pass until it has been calibrated against human-reviewed examples.

## Current limits

- The script evaluates already-generated local files. It does not change RoomStudio's generation prompts or SwarmUI settings.
- There is no curated sample photo set committed by this change.
- Real SwarmUI/GPU generation and the manual browser workflow must be validated on the developer's machine.
- Browser end-to-end tests and a real 3D Jutsu round-trip remain separate gates.
