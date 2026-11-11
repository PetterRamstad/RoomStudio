from pathlib import Path

import pytest

from backend.services.semantic_retrieval import stable_point_id


def test_stable_point_id_is_deterministic_and_positive():
    first = stable_point_id("room-1:sofa-1")
    assert first == stable_point_id("room-1:sofa-1")
    assert 0 <= first < 2**63


def test_stable_point_id_separates_object_keys():
    assert stable_point_id("room-1:sofa-1") != stable_point_id("room-2:sofa-1")


def test_optional_dependencies_are_not_loaded_at_module_import():
    # The module can be imported in the base RoomStudio environment.
    from backend.services import semantic_retrieval

    assert semantic_retrieval.EMBEDDING_DIMENSION == 768



def test_qdrant_payload_normalizes_category_and_preserves_display_label():
    from backend.services.semantic_retrieval import canonical_object_payload

    normalized = canonical_object_payload({"label": " Sofa ", "room_type": "living room"})
    assert normalized["category"] == "sofa"
    assert normalized["label"] == "Sofa"
    assert normalized["room_type"] == "living room"


def test_qdrant_payload_accepts_canonical_category():
    from backend.services.semantic_retrieval import canonical_object_payload

    normalized = canonical_object_payload({"category": " Seating "})
    assert normalized["category"] == "seating"
    assert normalized["label"] == "Seating"


def test_qdrant_payload_rejects_missing_category():
    from backend.services.semantic_retrieval import canonical_object_payload

    with pytest.raises(ValueError, match="category or label"):
        canonical_object_payload({"room_id": "room-1"})
