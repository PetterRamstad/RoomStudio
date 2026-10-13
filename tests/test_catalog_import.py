import csv

from backend.services.room_store import RoomStore
from scripts.import_furniture_catalog import import_rows, parse_catalog_row


def sample_row(**overrides):
    row = {
        "id": "oak-sofa",
        "name": "Beige linen sofa",
        "category": "sofa",
        "source": "Supplier catalog",
        "productUrl": "https://example.com/products/oak-sofa",
        "imageUrl": "https://example.com/assets/oak-sofa.png",
        "attribution": "Supplier product image",
        "widthMm": "2100",
        "heightMm": "820",
        "depthMm": "900",
        "dimensionsVerified": "true",
        "styleTags": "Scandinavian;Japandi",
        "colorMaterial": "beige;linen;oak",
        "price": "999",
        "currency": "EUR",
        "enabled": "true",
    }
    return {**row, **overrides}


def test_catalog_row_normalizes_dimensions_and_tag_lists():
    product = parse_catalog_row(sample_row())

    assert product["dimensions"] == {"widthMm": 2100.0, "heightMm": 820.0, "depthMm": 900.0}
    assert product["dimensionsVerified"] is True
    assert product["styleTags"] == ["Scandinavian", "Japandi"]
    assert product["colorMaterial"] == ["beige", "linen", "oak"]


def test_catalog_dry_run_does_not_write_products(tmp_path):
    store = RoomStore(tmp_path / "catalog.sqlite3", tmp_path / "artifacts")

    report = import_rows(store, [sample_row()], apply=False)

    assert report["valid"] == 1
    assert report["created"] == 0
    assert store.list_products() == []


def test_catalog_apply_imports_valid_products_and_skips_existing_ids(tmp_path):
    store = RoomStore(tmp_path / "catalog.sqlite3", tmp_path / "artifacts")

    first = import_rows(store, [sample_row()], apply=True)
    second = import_rows(store, [sample_row()], apply=True)

    assert first["created"] == 1
    assert second["skipped"] == 1
    assert len(store.list_products()) == 1


def test_catalog_import_rejects_invalid_urls_and_unverified_dimensions(tmp_path):
    store = RoomStore(tmp_path / "catalog.sqlite3", tmp_path / "artifacts")

    report = import_rows(store, [
        sample_row(id="bad-url", productUrl="file:///tmp/private.png", dimensionsVerified="true"),
        sample_row(id="missing-depth", depthMm="", dimensionsVerified="true"),
    ], apply=True)

    assert report["created"] == 0
    assert len(report["errors"]) == 2
    assert store.list_products() == []
