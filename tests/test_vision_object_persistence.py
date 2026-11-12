from io import BytesIO

import pytest
from fastapi import HTTPException
from PIL import Image

from backend.routes import roomstudio
from backend.services.room_store import RoomStore


def png_bytes(size=(24, 18), color=(120, 140, 160)):
    stream = BytesIO()
    Image.new("RGB", size, color).save(stream, format="PNG")
    return stream.getvalue()


def mask_bytes(size=(24, 18)):
    stream = BytesIO()
    image = Image.new("L", size, 0)
    for x in range(3, 18):
        for y in range(3, 15):
            image.putpixel((x, y), 255)
    image.save(stream, format="PNG")
    return stream.getvalue()


def candidate(label="sofa", confidence=0.93, box=None):
    return {
        "candidateId": "dino-0",
        "label": label,
        "confidence": confidence,
        "box": box or {"x1": 2.0, "y1": 2.0, "x2": 21.0, "y2": 16.0},
        "imageWidth": 24,
        "imageHeight": 18,
        "model": "test-dino",
    }


def test_detection_endpoint_persists_and_reuses_stable_object_ids(monkeypatch, tmp_path):
    store = RoomStore(tmp_path / "rooms.sqlite3", tmp_path / "artifacts")
    room = store.ingest_room(png_bytes(), "Living room")
    monkeypatch.setattr(roomstudio, "room_store", lambda: store)
    monkeypatch.setattr(roomstudio._vision, "detect", lambda *args: [candidate()])

    request = roomstudio.VisionDetectRequest(roomId=room["id"], prompt="sofa .")
    first = roomstudio.detect_room_furniture(request)
    second = roomstudio.detect_room_furniture(request)

    assert len(first["objects"]) == 1
    assert len(second["objects"]) == 1
    assert first["objects"][0]["id"] == second["objects"][0]["id"]
    assert first["candidates"][0]["objectId"] == first["objects"][0]["id"]
    assert len(store.list_room_objects(room["id"])) == 1
    assert store.get_room(room["id"])["objects"][0]["sourceAssetId"] == room["sourceAsset"]["id"]


def test_segmentation_endpoint_persists_mask_and_transparent_cutout(monkeypatch, tmp_path):
    store = RoomStore(tmp_path / "rooms.sqlite3", tmp_path / "artifacts")
    room = store.ingest_room(png_bytes(), "Living room")
    monkeypatch.setattr(roomstudio, "room_store", lambda: store)
    monkeypatch.setattr(roomstudio._vision, "detect", lambda *args: [candidate()])
    detected = roomstudio.detect_room_furniture(
        roomstudio.VisionDetectRequest(roomId=room["id"], prompt="sofa .")
    )
    object_id = detected["objects"][0]["id"]
    monkeypatch.setattr(roomstudio._vision, "segment", lambda *args: {
        "maskBytes": mask_bytes(),
        "width": 24,
        "height": 18,
        "confidence": 0.88,
        "areaRatio": 0.4167,
        "model": "test-dinov3",
    })

    result = roomstudio.segment_room_furniture(
        roomstudio.VisionSegmentRequest(roomId=room["id"], objectId=object_id, box=[2, 2, 21, 16])
    )

    saved = store.get_room_object(object_id, room["id"])
    assert result["reviewRequired"] is True
    assert result["object"]["id"] == object_id
    assert result["maskAsset"]["kind"] == "segmentation-mask"
    assert result["cutoutAsset"]["kind"] == "object-cutout"
    assert saved["maskAssetId"] == result["maskAsset"]["id"]
    assert saved["cutoutAssetId"] == result["cutoutAsset"]["id"]
    assert saved["attributes"]["segmentation"]["status"] == "proposed"
    with Image.open(store.get_asset_path(room["id"], saved["cutoutAssetId"])) as cutout:
        assert cutout.mode == "RGBA"
        assert cutout.getchannel("A").getbbox() is not None


def test_segmentation_rejects_object_from_another_room(monkeypatch, tmp_path):
    store = RoomStore(tmp_path / "rooms.sqlite3", tmp_path / "artifacts")
    first = store.ingest_room(png_bytes(), "Living room")
    second = store.ingest_room(png_bytes(), "Bedroom")
    other = store.create_room_object(
        second["id"],
        label="Bed",
        category="bed",
        source_asset_id=second["sourceAsset"]["id"],
        bbox={"x1": 1, "y1": 1, "x2": 20, "y2": 16},
    )
    monkeypatch.setattr(roomstudio, "room_store", lambda: store)

    with pytest.raises(HTTPException) as exc:
        roomstudio.segment_room_furniture(
            roomstudio.VisionSegmentRequest(roomId=first["id"], objectId=other["id"], box=[1, 1, 20, 16])
        )

    assert exc.value.status_code == 404
