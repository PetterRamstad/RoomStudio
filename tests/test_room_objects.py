from io import BytesIO

import pytest
from PIL import Image

from backend.services.room_store import RoomStore


def png_bytes(size=(24, 18)):
    stream = BytesIO()
    Image.new("RGB", size, (120, 140, 160)).save(stream, format="PNG")
    return stream.getvalue()


def test_room_objects_persist_and_are_returned_with_room(tmp_path):
    database = tmp_path / "rooms.sqlite3"
    artifacts = tmp_path / "artifacts"
    store = RoomStore(database, artifacts)
    room = store.ingest_room(png_bytes(), "Living room")
    mask = store.save_asset(room["id"], png_bytes(), "segmentation-mask", "image/png", 24, 18)
    cutout = store.save_asset(room["id"], png_bytes(), "object-cutout", "image/png", 24, 18)

    obj = store.create_room_object(
        room["id"],
        label="Sofa",
        category=" Seating ",
        source_asset_id=room["sourceAsset"]["id"],
        confidence=0.94,
        bbox={"x1": 1, "y1": 2, "x2": 20, "y2": 16},
        mask_asset_id=mask["id"],
        cutout_asset_id=cutout["id"],
        attributes={"styleTags": ["modern"]},
    )

    reopened = RoomStore(database, artifacts)
    loaded = reopened.get_room_object(obj["id"], room["id"])
    room_after_restart = reopened.get_room(room["id"])

    assert loaded is not None
    assert loaded["category"] == "seating"
    assert loaded["confidence"] == pytest.approx(0.94)
    assert loaded["bbox"]["x2"] == 20
    assert loaded["maskAssetId"] == mask["id"]
    assert loaded["cutoutAssetId"] == cutout["id"]
    assert room_after_restart["objects"] == [loaded]
    assert reopened.list_room_objects(room["id"], category="SEATING") == [loaded]


def test_room_object_update_preserves_fields_and_updates_embedding_metadata(tmp_path):
    store = RoomStore(tmp_path / "rooms.sqlite3", tmp_path / "artifacts")
    room = store.create_room_record()
    obj = store.create_room_object(room["id"], label="Chair", category="chair")

    updated = store.update_room_object(
        obj["id"],
        room["id"],
        embedding_status="ready",
        embedding_model="google/siglip2-base-patch16-224",
        embedding_version="revision-abc",
        embedding_dimension=768,
        attributes={"material": "oak"},
    )

    assert updated["label"] == "Chair"
    assert updated["embeddingStatus"] == "ready"
    assert updated["embeddingDimension"] == 768
    assert updated["attributes"] == {"material": "oak"}


@pytest.mark.parametrize(
    "kwargs",
    [
        {"label": "", "category": "sofa"},
        {"label": "Sofa", "category": ""},
        {"label": "Sofa", "category": "sofa", "confidence": 1.1},
        {"label": "Sofa", "category": "sofa", "bbox": {"x1": 4, "y1": 2, "x2": 1, "y2": 8}},
        {"label": "Sofa", "category": "sofa", "coordinate_space": "normalized",
         "bbox": {"x1": -0.1, "y1": 0, "x2": 0.9, "y2": 1}},
        {"label": "Sofa", "category": "sofa", "embedding_status": "ready"},
    ],
)
def test_room_object_rejects_invalid_metadata(tmp_path, kwargs):
    store = RoomStore(tmp_path / "rooms.sqlite3", tmp_path / "artifacts")
    room = store.create_room_record()

    with pytest.raises(ValueError):
        store.create_room_object(room["id"], **kwargs)


def test_room_object_rejects_assets_from_another_room(tmp_path):
    store = RoomStore(tmp_path / "rooms.sqlite3", tmp_path / "artifacts")
    one = store.ingest_room(png_bytes(), "Living room")
    two = store.ingest_room(png_bytes(), "Bedroom")

    with pytest.raises(ValueError, match="belong"):
        store.create_room_object(
            one["id"],
            label="Bed",
            category="bed",
            source_asset_id=two["sourceAsset"]["id"],
        )


def test_room_object_migration_is_safe_for_existing_database(tmp_path):
    database = tmp_path / "rooms.sqlite3"
    artifacts = tmp_path / "artifacts"
    first = RoomStore(database, artifacts)
    room = first.create_room_record("Bedroom")

    # Reopening an existing database must keep existing room records and add
    # the new object table without requiring a destructive migration.
    upgraded = RoomStore(database, artifacts)
    assert upgraded.get_room(room["id"])["objects"] == []
    assert upgraded.list_room_objects(room["id"]) == []


def test_room_object_update_rejects_null_required_fields(tmp_path):
    store = RoomStore(tmp_path / "rooms.sqlite3", tmp_path / "artifacts")
    room = store.create_room_record()
    obj = store.create_room_object(room["id"], label="Table", category="table")

    with pytest.raises(ValueError, match="cannot be null"):
        store.update_room_object(obj["id"], room["id"], label=None)
