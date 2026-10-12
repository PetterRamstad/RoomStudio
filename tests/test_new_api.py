from io import BytesIO
import base64

from fastapi.testclient import TestClient
from PIL import Image

from backend.app import app

client = TestClient(app)


def image_data_url():
    buffer = BytesIO()
    Image.new("RGB", (20, 16), "#d0c0a0").save(buffer, format="PNG")
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def test_room_api_ingests_and_lists_room(tmp_path, monkeypatch):
    monkeypatch.setenv("ROOMSTUDIO_DB_PATH", str(tmp_path / "api.sqlite3"))
    monkeypatch.setenv("ROOMSTUDIO_ARTIFACT_ROOT", str(tmp_path / "artifacts"))

    created = client.post("/api/rooms", json={"sourceImage": image_data_url(), "roomType": "Living room"})
    assert created.status_code == 201
    room = created.json()
    assert room["roomType"] == "Living room"
    assert room["sourceAsset"]["mimeType"] == "image/png"

    listed = client.get("/api/rooms")
    assert listed.status_code == 200
    assert any(item["id"] == room["id"] for item in listed.json()["rooms"])


def test_catalog_and_preference_feedback_endpoints(tmp_path, monkeypatch):
    monkeypatch.setenv("ROOMSTUDIO_DB_PATH", str(tmp_path / "api.sqlite3"))
    monkeypatch.setenv("ROOMSTUDIO_ARTIFACT_ROOT", str(tmp_path / "artifacts"))

    first = client.post("/api/catalog/products", json={
        "id": "sofa-a", "name": "Beige linen sofa", "category": "sofa",
        "styleTags": ["Scandinavian"], "colorMaterial": ["beige", "linen"],
        "source": "Manual test catalog", "dimensionsVerified": False,
    })
    second = client.post("/api/catalog/products", json={
        "id": "chair-b", "name": "Black chair", "category": "chair",
        "styleTags": ["Industrial"], "colorMaterial": ["black", "metal"],
        "source": "Manual test catalog", "dimensionsVerified": False,
    })
    assert first.status_code == 201
    assert second.status_code == 201

    choice = client.post("/api/preferences/local/feedback", json={
        "shownProductIds": ["sofa-a", "chair-b"], "chosenProductId": "sofa-a"
    })
    assert choice.status_code == 200
    assert choice.json()["vector"]["styles"]["Scandinavian"] > 0

    ranked = client.get("/api/catalog/recommendations?profileId=local")
    assert ranked.status_code == 200
    assert ranked.json()["products"][0]["id"] == "sofa-a"


def test_agent_workflow_requires_approval(tmp_path, monkeypatch):
    monkeypatch.setenv("ROOMSTUDIO_DB_PATH", str(tmp_path / "api.sqlite3"))
    monkeypatch.setenv("ROOMSTUDIO_ARTIFACT_ROOT", str(tmp_path / "artifacts"))
    room = client.post("/api/rooms", json={"sourceImage": image_data_url(), "roomType": "Living room"}).json()
    client.post("/api/catalog/products", json={
        "id": "sofa-agent", "name": "Replacement sofa", "category": "sofa",
        "styleTags": ["Scandinavian"], "colorMaterial": ["beige"],
        "source": "Manual catalog", "dimensionsVerified": False,
    })

    created = client.post("/api/agent/workflows", json={
        "roomId": room["id"], "targetFurniture": "sofa", "productId": "sofa-agent",
        "prompt": "Replace the sofa, preserve the existing room.",
    })
    assert created.status_code == 202
    assert created.json()["status"] == "awaiting_approval"
    assert created.json()["approvalRequired"] is True

    approved = client.post(f"/api/agent/workflows/{created.json()['id']}/approve")
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"


def test_dependency_status_is_informational_and_does_not_load_models():
    response = client.get("/api/dependencies/status")

    assert response.status_code == 200
    body = response.json()
    assert body["localApi"]["state"] == "reachable"
    assert body["swarmui"]["state"] in {"reachable", "http_error", "unreachable"}
    assert body["vision"]["state"] in {"needs_configuration", "ready_for_smoke_test"}
    assert body["inspatio"]["state"] in {"not_configured", "not_ready", "ready"}
    assert "not model inference smoke tests" in body["note"]
