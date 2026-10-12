from backend.services.vision import VisionService


def candidate(label: str, confidence: float, box: tuple[float, float, float, float]) -> dict:
    x1, y1, x2, y2 = box
    return {
        "candidateId": f"{label}-{confidence}",
        "label": label,
        "confidence": confidence,
        "box": {"x1": x1, "y1": y1, "x2": x2, "y2": y2},
        "imageWidth": 640,
        "imageHeight": 480,
    }


def test_candidate_ranking_is_confidence_ordered():
    candidates = [
        candidate("chair", 0.61, (10, 10, 100, 100)),
        candidate("sofa", 0.91, (110, 10, 300, 180)),
        candidate("table", 0.74, (310, 20, 430, 150)),
    ]

    ranked = VisionService._rank_candidates(candidates)

    assert [item["label"] for item in ranked] == ["sofa", "table", "chair"]


def test_candidate_ranking_drops_near_identical_same_label_boxes():
    candidates = [
        candidate("sofa", 0.91, (10, 10, 200, 150)),
        candidate("sofa", 0.80, (11, 11, 199, 149)),
    ]

    ranked = VisionService._rank_candidates(candidates)

    assert len(ranked) == 1
    assert ranked[0]["confidence"] == 0.91


def test_candidate_ranking_keeps_different_labels_and_separate_instances():
    candidates = [
        candidate("chair", 0.81, (10, 10, 100, 100)),
        candidate("armchair", 0.79, (10, 10, 100, 100)),
        candidate("chair", 0.72, (180, 10, 280, 100)),
    ]

    ranked = VisionService._rank_candidates(candidates)

    assert len(ranked) == 3
    assert {item["label"] for item in ranked} == {"chair", "armchair"}
