import base64
from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image

from backend.app import app

client = TestClient(app)


def image_data_url():
    output = BytesIO()
    Image.new("RGB", (20, 16), "#b8b2a1").save(output, format="PNG")
    return "data:image/png;base64," + base64.b64encode(output.getvalue()).decode("ascii")


def test_agent_execute_requires_approval_and_reviewed_mask(tmp_path, monkeypatch):
    monkeypatch.setenv("ROOMSTUDIO_DB_PATH", str(tmp_path / "roomstudio.sqlite3"))
    monkeypatch.setenv("ROOMSTUDIO_ARTIFACT_ROOT", str(tmp_path / "artifacts"))

    room = client.post("/api/rooms", json={
        "sourceImage": image_data_url(), "roomType": "Living room"
    }).json()
    product = client.post("/api/catalog/products", json={
        "id": "sofa-test", "name": "Beige sofa", "category": "sofa",
        "source": "Test catalog", "styleTags": ["Scandinavian"],
        "colorMaterial": ["beige"], "dimensionsVerified": False,
    })
    assert product.status_code == 201

    planned = client.post("/api/agent/workflows", json={
        "roomId": room["id"], "targetFurniture": "sofa",
        "productId": "sofa-test", "prompt": "Replace the selected sofa."
    })
    assert planned.status_code == 202
    workflow_id = planned.json()["id"]

    not_approved = client.post(f"/api/agent/workflows/{workflow_id}/execute")
    assert not_approved.status_code == 409

    approved = client.post(f"/api/agent/workflows/{workflow_id}/approve")
    assert approved.status_code == 200
    missing_mask = client.post(f"/api/agent/workflows/{workflow_id}/execute")
    assert missing_mask.status_code == 409
    assert "no reviewed mask" in missing_mask.json()["detail"].lower()
