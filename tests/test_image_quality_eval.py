from PIL import Image

from scripts.evaluate_inpainting_quality import evaluate_images


def test_quality_metrics_ignore_changes_inside_mask_and_measure_preservation():
    source = Image.new("RGB", (4, 4), (80, 80, 80))
    mask = Image.new("L", (4, 4), 0)
    for y in range(4):
        for x in range(2):
            mask.putpixel((x, y), 255)
    output = source.copy()
    for y in range(4):
        for x in range(2):
            output.putpixel((x, y), (0, 255, 0))

    result = evaluate_images(source, mask, output, target_color=(0, 255, 0))

    assert result["mask_coverage_ratio"] == 0.5
    assert result["outside_mask_mean_absolute_error_rgb_0_255"] == [0.0, 0.0, 0.0]
    assert result["outside_mask_changed_pixel_ratio"] == 0.0
    assert result["edited_region_mean_rgb"] == [0.0, 255.0, 0.0]
    assert result["edited_region_rgb_euclidean_distance_to_target"] == 0.0


def test_quality_metrics_detect_changes_outside_mask():
    source = Image.new("RGB", (4, 4), (20, 20, 20))
    mask = Image.new("L", (4, 4), 0)
    for y in range(4):
        for x in range(2):
            mask.putpixel((x, y), 255)
    output = source.copy()
    output.putpixel((3, 3), (255, 255, 255))

    result = evaluate_images(source, mask, output, change_threshold=12)

    assert result["outside_mask_changed_pixel_ratio"] == 0.125
    assert result["outside_mask_mean_absolute_error_rgb_0_255"][0] > 0
    assert result["output_resized_to_source"] is False


def test_quality_metrics_resize_output_and_validate_masks():
    source = Image.new("RGB", (8, 4), (80, 80, 80))
    mask = Image.new("L", (8, 4), 0)
    for y in range(4):
        for x in range(4):
            mask.putpixel((x, y), 255)
    output = Image.new("RGB", (4, 2), (80, 80, 80))

    result = evaluate_images(source, mask, output)
    assert result["output_resized_to_source"] is True
    assert result["outside_mask_changed_pixel_ratio"] == 0.0

    empty_mask = Image.new("L", (8, 4), 0)
    import pytest
    with pytest.raises(ValueError, match="both edited"):
        evaluate_images(source, empty_mask, output)
