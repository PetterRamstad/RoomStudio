import pytest

from backend.services.preference_learning import (
    build_preference_profile,
    cosine_similarity,
    exploration_bonus,
    rank_recommendations,
    select_diverse,
    stable_exploration_value,
)


def test_build_preference_profile_combines_ratings_and_feedback():
    profile = build_preference_profile([
        {"rating": 5, "feedbackType": "like", "attributes": ["Scandinavian", "oak"]},
        {"rating": 1, "feedbackType": "dislike", "attributes": ["Scandinavian", "chrome"]},
    ])
    assert profile["scandinavian"] == pytest.approx(0.0)
    assert profile["oak"] > 0
    assert profile["chrome"] < 0


def test_cosine_similarity_handles_zero_and_rejects_dimension_mismatch():
    assert cosine_similarity([0.0, 0.0], [1.0, 2.0]) == 0.0
    assert cosine_similarity([1.0, 0.0], [1.0, 0.0]) == pytest.approx(1.0)
    with pytest.raises(ValueError):
        cosine_similarity([1.0], [1.0, 2.0])


def test_ranker_and_diversity_selector_are_deterministic():
    candidates = [
        {"id": "a", "category": "sofa", "styleTags": ["modern"]},
        {"id": "b", "category": "chair", "styleTags": ["modern"]},
        {"id": "c", "category": "sofa", "styleTags": ["coastal"]},
    ]
    profile = {"modern": 1.0, "coastal": 0.2}
    ranked = rank_recommendations(candidates, profile)
    selected = select_diverse(ranked, 2)
    assert len(selected) == 2
    assert selected[0].item["id"] == ranked[0].item["id"]


def test_exploration_is_stable_and_decreases_with_observations():
    assert stable_exploration_value("u1", 2, "x") == stable_exploration_value("u1", 2, "x")
    assert exploration_bonus(0) > exploration_bonus(5)


def test_invalid_feedback_rating_is_rejected():
    with pytest.raises(ValueError):
        build_preference_profile([{"rating": 6, "attributes": ["modern"]}])
