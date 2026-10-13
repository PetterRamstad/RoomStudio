from io import BytesIO

import pytest
from PIL import Image

from backend.services.room_store import RoomStore


def png_bytes():
    stream = BytesIO()
    Image.new("RGB", (24, 18), "#c9c3b5").save(stream, format="PNG")
    return stream.getvalue()


def base_product(**overrides):
    return {
        "id": "test-chair",
        "name": "Test chair",
        "category": "chair",
        "source": "Test catalog",
        "dimensions": {},
        "dimensionsVerified": False,
        **overrides,
    }


def test_catalog_rejects_non_http_product_and_image_urls(tmp_path):
    store = RoomStore(tmp_path / "rooms.sqlite3", tmp_path / "artifacts")

    with pytest.raises(ValueError, match="HTTP or HTTPS"):
        store.add_product(base_product(productUrl="javascript:alert(1)"))

    with pytest.raises(ValueError, match="HTTP or HTTPS"):
        store.add_product(base_product(id="chair-image", imageUrl="file:///private/photo.png"))


def test_catalog_requires_all_dimensions_before_marking_them_verified(tmp_path):
    store = RoomStore(tmp_path / "rooms.sqlite3", tmp_path / "artifacts")

    with pytest.raises(ValueError, match="all three dimensions"):
        store.add_product(base_product(
            dimensions={"widthMm": 800, "heightMm": 900},
            dimensionsVerified=True,
        ))


def test_design_versions_are_listed_newest_first(tmp_path):
    store = RoomStore(tmp_path / "rooms.sqlite3", tmp_path / "artifacts")
    room = store.ingest_room(png_bytes(), "Living room")
    product = store.add_product(base_product())
    output_asset = store.save_asset(
        room["id"], png_bytes(), "design-output", "image/png", width=24, height=18
    )
    store.create_design_version(
        room["id"], room["sourceAsset"]["id"], output_asset["id"],
        product["id"], "Replace a chair", {"style": "Scandinavian"},
    )

    versions = store.list_design_versions(room["id"])

    assert len(versions) == 1
    assert versions[0]["outputAssetId"] == output_asset["id"]
    assert versions[0]["productId"] == product["id"]
    assert versions[0]["settings"]["style"] == "Scandinavian"
