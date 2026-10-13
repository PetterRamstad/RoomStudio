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


def test_reset_excludes_old_feedback_from_future_learning(tmp_path):
    store = make_store(tmp_path)
    recommender = PreferenceRecommender(store)
    recommender.record_choice("local", ["oak-sofa", "black-metal-chair"], "oak-sofa")

    recommender.reset("local")
    profile = recommender.record_choice(
        "local", ["oak-sofa", "black-metal-chair"], "black-metal-chair"
    )

    assert profile["vector"]["styles"] == {"Industrial": 1, "Modern": 1}
    # Prior feedback remains available as history but is excluded from the active model.
    assert len(store.get_feedback("local")) == 1
    assert len(store.get_feedback("local", active_only=False)) == 2
    assert profile["version"] == 3
