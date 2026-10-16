import json

from PIL import Image

from scripts.evaluate_inpainting_dataset import evaluate_manifest


def _write_case(root, case_id="sofa-green"):
    source = Image.new("RGB", (8, 4), (80, 80, 80))
    mask = Image.new("L", (8, 4), 0)
    for y in range(4):
        for x in range(4):
            mask.putpixel((x, y), 255)
    output = source.copy()
    for y in range(4):
        for x in range(4):
            output.putpixel((x, y), (0, 100, 0))
    source.save(root / "source.png")
    mask.save(root / "mask.png")
    output.save(root / "output.png")
    return {
        "id": case_id,
        "source": "source.png",
        "mask": "mask.png",
        "output": "output.png",
        "target_color": "#006400",
        "model": "test-model",
        "seed": "42",
        "prompt": "Replace the sofa with dark green upholstery",
    }


def test_evaluate_manifest_summarizes_successful_cases(tmp_path):
    case = _write_case(tmp_path)
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps({"cases": [case]}), encoding="utf-8")

    report = evaluate_manifest(manifest_path)

    assert report["summary"]["case_count"] == 1
    assert report["summary"]["successful_cases"] == 1
    assert report["summary"]["failed_cases"] == 0
    assert report["summary"]["mean_outside_mask_changed_pixel_ratio"] == 0.0
    assert report["summary"]["mean_edited_region_rgb_euclidean_distance_to_target"] == 0.0
    assert report["cases"][0]["run_metadata"]["seed"] == "42"


def test_evaluate_manifest_keeps_case_errors_and_continues(tmp_path):
    valid = _write_case(tmp_path)
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps({
        "cases": [
            valid,
            {"id": "missing-output", "source": "source.png", "mask": "mask.png"},
        ]
    }), encoding="utf-8")

    report = evaluate_manifest(manifest_path)

    assert report["summary"]["successful_cases"] == 1
    assert report["summary"]["failed_cases"] == 1
    assert report["cases"][1]["status"] == "error"
    assert "output" in report["cases"][1]["error"]


def test_evaluate_manifest_rejects_empty_case_list(tmp_path):
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps({"cases": []}), encoding="utf-8")

    import pytest

    with pytest.raises(ValueError, match="at least one"):
        evaluate_manifest(manifest_path)


def test_evaluate_manifest_reports_duplicate_ids(tmp_path):
    first = _write_case(tmp_path)
    second = dict(first)
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps({"cases": [first, second]}), encoding="utf-8")

    report = evaluate_manifest(manifest_path)

    assert report["summary"]["successful_cases"] == 1
    assert report["summary"]["failed_cases"] == 1
    assert "unique" in report["cases"][1]["error"]
