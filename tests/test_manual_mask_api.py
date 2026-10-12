import base64
from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from backend.app import app

client = TestClient(app)


def image_data_url(image):
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")


def test_manual_mask_is_stored_as_valid_room_asset(tmp_path, monkeypatch):
    monkeypatch.setenv("ROOMSTUDIO_DB_PATH", str(tmp_path / "roomstudio.sqlite3"))
    monkeypatch.setenv("ROOMSTUDIO_ARTIFACT_ROOT", str(tmp_path / "artifacts"))
    room = client.post("/api/rooms", json={
        "sourceImage": image_data_url(Image.new("RGB", (32, 24), "#a9a090")),
        "roomType": "Living room",
    }).json()
    mask = Image.new("L", (32, 24), 0)
    ImageDraw.Draw(mask).rectangle((5, 5, 20, 18), fill=255)

    response = client.post(f"/api/rooms/{room['id']}/masks", json={
        "maskImage": image_data_url(mask),
    })

    assert response.status_code == 201
    body = response.json()
    assert body["maskAsset"]["kind"] == "segmentation-mask"
    assert body["maskAsset"]["width"] == 32
    assert body["maskAsset"]["height"] == 24
    assert body["reviewRequired"] is True


def test_manual_mask_requires_same_dimensions_as_source(tmp_path, monkeypatch):
    monkeypatch.setenv("ROOMSTUDIO_DB_PATH", str(tmp_path / "roomstudio.sqlite3"))
    monkeypatch.setenv("ROOMSTUDIO_ARTIFACT_ROOT", str(tmp_path / "artifacts"))
    room = client.post("/api/rooms", json={
        "sourceImage": image_data_url(Image.new("RGB", (32, 24), "#a9a090")),
        "roomType": "Living room",
    }).json()
    mask = Image.new("L", (16, 24), 0)
    ImageDraw.Draw(mask).rectangle((3, 3, 8, 12), fill=255)

    response = client.post(f"/api/rooms/{room['id']}/masks", json={
        "maskImage": image_data_url(mask),
    })

    assert response.status_code == 400
    assert "dimensions must match" in response.json()["detail"].lower()
