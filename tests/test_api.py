from fastapi.testclient import TestClient
from backend.app import app, swarmui_url

client = TestClient(app)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_status_defaults_to_swarmui(monkeypatch):
    monkeypatch.delenv("SWARMUI_URL", raising=False)
    response = client.get("/api/status")
    assert response.status_code == 200
    assert response.json()["swarmuiUrl"] == "http://127.0.0.1:7801"
    assert response.json()["swarmuiModel"] == "OfficialStableDiffusion/sd_xl_base_1.0"


def test_dataset_status_without_config(monkeypatch):
    monkeypatch.delenv("INTERIOR_DATASET_ROOT", raising=False)
    response = client.get("/api/dataset/status")
    assert response.status_code == 200
    assert response.json()["configured"] is False


def test_dataset_status_counts_categories(monkeypatch, tmp_path):
    root = tmp_path / "dataset"
    (root / "living_room").mkdir(parents=True)
    (root / "bedroom").mkdir()
    (root / "living_room" / "one.jpg").write_bytes(b"fake")
    (root / "bedroom" / "two.png").write_bytes(b"fake")
    monkeypatch.setenv("INTERIOR_DATASET_ROOT", str(root))
    response = client.get("/api/dataset/status")
    assert response.status_code == 200
    assert response.json()["image_count"] == 2
    assert response.json()["categories"] == {"bedroom": 1, "living_room": 1}


def test_masked_edit_requires_source_and_mask(monkeypatch):
    from backend.app import DesignRequest
    import pytest
    with pytest.raises(ValueError):
        DesignRequest(prompt="Replace the sofa", sourceImage="data:image/png;base64,AAAA")


def test_generation_rejects_photo_without_mask(monkeypatch):
    response = client.post("/api/design/generate", json={
        "prompt": "Replace the sofa with a beige linen sofa",
        "style": "Scandinavian",
        "roomType": "Living room",
        "dimensions": {"width": 5, "depth": 4},
        "items": [],
        "sourceImage": "data:image/png;base64,YWJj"
    })
    assert response.status_code == 400
    assert "paint a mask" in response.json()["detail"]
