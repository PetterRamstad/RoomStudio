import base64
from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image

from backend.app import app

client = TestClient(app)


def image_data_url():
    output = BytesIO()
    Image.new("RGB", (32, 24), "#c0b8a5").save(output, format="PNG")
    return "data:image/png;base64," + base64.b64encode(output.getvalue()).decode("ascii")


def test_stored_replacement_rejects_mask_not_owned_by_room(tmp_path, monkeypatch):
    monkeypatch.setenv("ROOMSTUDIO_DB_PATH", str(tmp_path / "roomstudio.sqlite3"))
    monkeypatch.setenv("ROOMSTUDIO_ARTIFACT_ROOT", str(tmp_path / "artifacts"))

    room = client.post("/api/rooms", json={
        "sourceImage": image_data_url(), "roomType": "Living room"
    }).json()
    client.post("/api/catalog/products", json={
        "id": "sofa-test", "name": "Beige sofa", "category": "sofa",
        "source": "Test catalog", "dimensionsVerified": False,
    })
    response = client.post(f"/api/rooms/{room['id']}/replace", json={
        "maskAssetId": "not-a-mask", "productId": "sofa-test",
        "prompt": "Replace the selected sofa.", "targetFurniture": "sofa",
    })

    assert response.status_code == 400
    assert "reviewed png segmentation mask" in response.json()["detail"].lower()
