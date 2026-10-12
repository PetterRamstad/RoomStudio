from io import BytesIO

import pytest
from PIL import Image

from backend.services.room_store import RoomStore


def png_bytes(color=(220, 220, 220), size=(24, 18)):
    stream = BytesIO()
    Image.new("RGB", size, color).save(stream, format="PNG")
    return stream.getvalue()


def test_ingest_room_persists_room_and_image_after_reopening(tmp_path):
    store = RoomStore(tmp_path / "rooms.sqlite3", tmp_path / "artifacts")
    room = store.ingest_room(png_bytes(), room_type="Living room")

    reopened = RoomStore(tmp_path / "rooms.sqlite3", tmp_path / "artifacts")
    loaded = reopened.get_room(room["id"])

    assert loaded is not None
    assert loaded["roomType"] == "Living room"
    assert loaded["sourceAsset"]["id"] == room["sourceAsset"]["id"]
    assert reopened.get_asset_path(room["id"], room["sourceAsset"]["id"]).is_file()


def test_ingest_room_rejects_invalid_image_bytes(tmp_path):
    store = RoomStore(tmp_path / "rooms.sqlite3", tmp_path / "artifacts")

    with pytest.raises(ValueError, match="valid image"):
        store.ingest_room(b"not an image", room_type="Living room")


def test_ingest_room_rejects_oversized_image_payload(tmp_path, monkeypatch):
    monkeypatch.setenv("ROOMSTUDIO_MAX_UPLOAD_BYTES", "1024")
    store = RoomStore(tmp_path / "rooms.sqlite3", tmp_path / "artifacts")
    noisy = BytesIO()
    Image.effect_noise((128, 128), 100).convert("RGB").save(noisy, format="PNG")
    assert len(noisy.getvalue()) > 1024

    with pytest.raises(ValueError, match="upload limit"):
        store.ingest_room(noisy.getvalue(), room_type="Living room")


def test_asset_lookup_does_not_allow_other_room_asset(tmp_path):
    store = RoomStore(tmp_path / "rooms.sqlite3", tmp_path / "artifacts")
    one = store.ingest_room(png_bytes((255, 0, 0)), room_type="Living room")
    two = store.ingest_room(png_bytes((0, 0, 255)), room_type="Bedroom")

    with pytest.raises(KeyError):
        store.get_asset_path(one["id"], two["sourceAsset"]["id"])


def test_create_and_update_processing_job(tmp_path):
    store = RoomStore(tmp_path / "rooms.sqlite3", tmp_path / "artifacts")
    room = store.ingest_room(png_bytes(), room_type="Living room")
    job = store.create_job(room["id"], "vision-detection", input_asset_id=room["sourceAsset"]["id"])

    assert job["state"] == "queued"
    updated = store.update_job(job["id"], state="failed", error="No model configured")

    assert updated["state"] == "failed"
    assert updated["error"] == "No model configured"
    assert store.get_job(job["id"])["state"] == "failed"


def test_save_asset_from_file_copies_large_artifact_inside_room_storage(tmp_path):
    store = RoomStore(tmp_path / "rooms.sqlite3", tmp_path / "artifacts")
    room = store.create_room_record(room_type="Living room")
    source = tmp_path / "inference-result.mp4"
    source.write_bytes(b"small test video payload")

    asset = store.save_asset_from_file(
        room["id"], source, "inspatio-viewpoint-video", "video/mp4"
    )

    assert asset["mimeType"] == "video/mp4"
    assert asset["kind"] == "inspatio-viewpoint-video"
    assert store.get_asset_path(room["id"], asset["id"]).read_bytes() == source.read_bytes()


def test_failed_job_can_be_requeued_without_creating_a_second_record(tmp_path):
    store = RoomStore(tmp_path / "rooms.sqlite3", tmp_path / "artifacts")
    room = store.ingest_room(png_bytes(), room_type="Living room")
    job = store.create_job(
        room["id"], "inspatio-viewpoint", input_asset_id=room["sourceAsset"]["id"],
        metadata={"trajectory": "orbit", "attempt": 1},
    )
    store.update_job(job["id"], state="running")
    store.update_job(job["id"], state="failed", error="CUDA out of memory", logs="trace")

    retried = store.requeue_failed_job(job["id"])

    assert retried["id"] == job["id"]
    assert retried["state"] == "queued"
    assert retried["error"] is None
    assert retried["logs"] == ""
    assert retried["metadata"]["attempt"] == 2
    assert len(store.list_rooms()) == 1

    with pytest.raises(ValueError, match="Only failed"):
        store.requeue_failed_job(job["id"])
