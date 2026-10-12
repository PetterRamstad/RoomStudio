import pytest

from backend.services.recommender import PreferenceRecommender
from backend.services.room_store import RoomStore


def make_store(tmp_path):
    store = RoomStore(tmp_path / "rooms.sqlite3", tmp_path / "artifacts")
    store.add_product({
        "id": "oak-sofa",
        "name": "Oak-frame beige sofa",
        "category": "sofa",
        "styleTags": ["Scandinavian", "Japandi"],
        "colorMaterial": ["beige", "linen", "oak"],
        "source": "Curated test catalog",
        "dimensionsVerified": False,
    })
    store.add_product({
        "id": "black-metal-chair",
        "name": "Black metal accent chair",
        "category": "chair",
        "styleTags": ["Industrial", "Modern"],
        "colorMaterial": ["black", "metal"],
        "source": "Curated test catalog",
        "dimensionsVerified": False,
    })
    return store


def test_preference_feedback_updates_transparent_profile(tmp_path):
    store = make_store(tmp_path)
    recommender = PreferenceRecommender(store)

    profile = recommender.record_choice(
        profile_id="local",
        shown_product_ids=["oak-sofa", "black-metal-chair"],
        chosen_product_id="oak-sofa",
    )

    assert profile["profileId"] == "local"
    assert profile["vector"]["styles"]["Scandinavian"] > 0
    assert profile["vector"]["materials"]["linen"] > 0
    assert profile["version"] == 1


def test_recommender_ranks_matching_style_first(tmp_path):
    store = make_store(tmp_path)
    recommender = PreferenceRecommender(store)
    recommender.record_choice("local", ["oak-sofa", "black-metal-chair"], "oak-sofa")

    ranked = recommender.rank(profile_id="local", products=store.list_products())

    assert ranked[0]["id"] == "oak-sofa"
    assert ranked[0]["score"] > ranked[1]["score"]


def test_feedback_choice_must_be_one_of_shown_products(tmp_path):
    store = make_store(tmp_path)
    recommender = PreferenceRecommender(store)

    with pytest.raises(ValueError, match="must have been shown"):
        recommender.record_choice("local", ["oak-sofa"], "black-metal-chair")


def test_hard_constraints_filter_incompatible_candidates(tmp_path):
    store = make_store(tmp_path)
    recommender = PreferenceRecommender(store)

    ranked = recommender.rank(profile_id="local", products=store.list_products(), category="sofa")

    assert [product["id"] for product in ranked] == ["oak-sofa"]



def test_negative_feedback_reduces_matching_features_and_changes_ranking(tmp_path):
    store = make_store(tmp_path)
    recommender = PreferenceRecommender(store)

    profile = recommender.record_choice(
        "local",
        ["oak-sofa", "black-metal-chair"],
        "oak-sofa",
        feedback_type="dislike",
    )

    assert profile["vector"]["styles"]["Scandinavian"] == -1
    assert profile["vector"]["materials"]["linen"] == -1
    assert store.get_feedback("local")[0]["feedbackType"] == "dislike"
    ranked = recommender.rank("local", products=store.list_products())
    assert ranked[0]["id"] == "black-metal-chair"


def test_diversified_round_avoids_near_duplicate_products_but_keeps_all_candidates(tmp_path):
    store = make_store(tmp_path)
    recommender = PreferenceRecommender(store)
    ranked = [
        {
            "id": "sofa-one", "name": "Scandinavian sofa one", "category": "sofa",
            "styleTags": ["Scandinavian", "Japandi"], "colorMaterial": ["beige", "linen"],
            "score": 10,
        },
        {
            "id": "sofa-similar", "name": "Scandinavian sofa similar", "category": "sofa",
            "styleTags": ["Scandinavian", "Japandi"], "colorMaterial": ["beige", "linen"],
            "score": 9,
        },
        {
            "id": "metal-chair", "name": "Industrial metal chair", "category": "chair",
            "styleTags": ["Industrial"], "colorMaterial": ["black", "metal"], "score": 8,
        },
        {
            "id": "leather-sofa", "name": "Industrial leather sofa", "category": "sofa",
            "styleTags": ["Industrial"], "colorMaterial": ["black", "leather"], "score": 7,
        },
    ]

    result = recommender.diversify_round(ranked, round_size=3)

    assert [item["id"] for item in result[:3]] == ["sofa-one", "metal-chair", "leather-sofa"]
    assert len(result) == len(ranked)
    assert result[0]["score"] == 10


def test_diversity_round_is_deterministic_and_handles_small_catalogs():
    products = [
        {"id": "a", "name": "A", "category": "chair", "styleTags": [], "colorMaterial": [], "score": 2},
        {"id": "b", "name": "B", "category": "sofa", "styleTags": [], "colorMaterial": [], "score": 1},
    ]

    assert PreferenceRecommender.diversify_round(products, round_size=5) == products
