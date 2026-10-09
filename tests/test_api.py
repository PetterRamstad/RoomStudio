from fastapi.testclient import TestClient
from backend.app import app

client = TestClient(app)

def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"

def test_dataset_status_without_config(monkeypatch):
    monkeypatch.delenv("INTERIOR_DATASET_ROOT", raising=False)
    response = client.get("/api/dataset/status")
    assert response.status_code == 200
    assert response.json()["configured"] is False

def test_generation_explains_missing_workflow(monkeypatch, tmp_path):
    monkeypatch.setenv("COMFYUI_WORKFLOW_PATH", str(tmp_path / "missing.json"))
    response = client.post("/api/design/generate", json={
        "prompt": "A calm room", "style": "Scandinavian", "roomType": "Living room",
        "dimensions": {"width": 5, "depth": 4}, "items": []
    })
    assert response.status_code == 503
    assert "workflow is not configured" in response.json()["detail"]
