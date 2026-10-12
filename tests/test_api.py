import base64
from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image

from backend.app import app, swarmui_url, _data_url, _image_dimensions, _inpainting_output_dimensions, _is_loopback_client, validate_deployment_configuration
from backend.routes.roomstudio import decode_image_data_url

client = TestClient(app)


def valid_image_data_url():
    buffer = BytesIO()
    Image.new("RGB", (16, 16), "white").save(buffer, format="PNG")
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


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



def test_inspatio_status_without_configuration(monkeypatch):
    monkeypatch.delenv("INSPATIO_WORLD_ROOT", raising=False)
    monkeypatch.delenv("INSPATIO_WORLD_PYTHON", raising=False)
    response = client.get("/api/spatial/inspatio/status")
    assert response.status_code == 200
    body = response.json()
    assert body["state"] == "not_configured"
    assert body["integrationImplemented"] is True


def test_inspatio_status_reports_missing_repository(monkeypatch, tmp_path):
    missing_root = tmp_path / "not-installed"
    monkeypatch.setenv("INSPATIO_WORLD_ROOT", str(missing_root))
    response = client.get("/api/spatial/inspatio/status")
    assert response.status_code == 200
    body = response.json()
    assert body["state"] in {"not_configured", "not_ready"}
    assert body["integrationImplemented"] is True



def test_inspatio_job_requires_configured_worker(monkeypatch):
    monkeypatch.delenv("INSPATIO_WORLD_ROOT", raising=False)
    monkeypatch.delenv("INSPATIO_WORLD_PYTHON", raising=False)
    monkeypatch.delenv("INSPATIO_SCENE_TEMPLATE", raising=False)
    response = client.post("/api/spatial/inspatio/jobs", json={
        "sourceImage": valid_image_data_url(),
        "trajectory": "orbit",
    })
    assert response.status_code in {400, 503}


def test_inspatio_job_rejects_unknown_trajectory():
    response = client.post("/api/spatial/inspatio/jobs", json={
        "sourceImage": "data:image/png;base64,YWJj",
        "trajectory": "spiral",
    })
    assert response.status_code == 422


def test_inspatio_unknown_job_returns_404():
    response = client.get("/api/spatial/inspatio/jobs/00000000-0000-0000-0000-000000000000")
    assert response.status_code == 404


def test_inspatio_retry_endpoint_reuses_requested_job_id(monkeypatch):
    from backend.services.inspatio_worker import worker

    monkeypatch.setattr(worker, "retry", lambda job_id: {
        "jobId": job_id, "state": "queued", "attempts": 2, "trajectory": "orbit"
    })
    job_id = "12345678-1234-5678-1234-567812345678"

    response = client.post(f"/api/spatial/inspatio/jobs/{job_id}/retry")

    assert response.status_code == 202
    assert response.json()["jobId"] == job_id
    assert response.json()["attempts"] == 2


def test_local_mode_client_policy_accepts_only_loopback_addresses():
    from starlette.requests import Request

    loopback = Request({"type": "http", "client": ("127.0.0.1", 8000), "headers": []})
    ipv6_loopback = Request({"type": "http", "client": ("::1", 8000), "headers": []})
    remote = Request({"type": "http", "client": ("192.0.2.10", 8000), "headers": []})

    assert _is_loopback_client(loopback)
    assert _is_loopback_client(ipv6_loopback)
    assert not _is_loopback_client(remote)


def test_remote_deployment_requires_api_token(monkeypatch):
    import pytest

    monkeypatch.setenv("ROOMSTUDIO_DEPLOYMENT_MODE", "remote")
    monkeypatch.delenv("ROOMSTUDIO_API_TOKEN", raising=False)
    monkeypatch.setenv("CORS_ORIGINS", "https://roomstudio.example")

    with pytest.raises(RuntimeError, match="requires ROOMSTUDIO_API_TOKEN"):
        validate_deployment_configuration()


def test_remote_deployment_rejects_wildcard_cors(monkeypatch):
    import pytest

    monkeypatch.setenv("ROOMSTUDIO_DEPLOYMENT_MODE", "remote")
    monkeypatch.setenv("ROOMSTUDIO_API_TOKEN", "test-token")
    monkeypatch.setenv("CORS_ORIGINS", "*")

    with pytest.raises(RuntimeError, match="does not allow"):
        validate_deployment_configuration()


def test_local_deployment_does_not_require_token(monkeypatch):
    monkeypatch.setenv("ROOMSTUDIO_DEPLOYMENT_MODE", "local")
    monkeypatch.delenv("ROOMSTUDIO_API_TOKEN", raising=False)
    validate_deployment_configuration()


def test_room_store_routes_reject_oversized_data_url_before_decode(monkeypatch):
    from fastapi import HTTPException
    import pytest

    monkeypatch.setenv("ROOMSTUDIO_MAX_UPLOAD_BYTES", "8")
    encoded = "A" * 1000
    with pytest.raises(HTTPException) as exc:
        decode_image_data_url(f"data:image/png;base64,{encoded}", "sourceImage")
    assert exc.value.status_code == 413


def test_recommendations_reject_blank_profile_id_before_store_access():
    response = client.get("/api/catalog/recommendations", params={"profileId": " "})
    assert response.status_code == 400


def test_preference_feedback_rejects_unknown_feedback_type():
    response = client.post("/api/preferences/local/feedback", json={
        "shownProductIds": ["oak-sofa"],
        "chosenProductId": "oak-sofa",
        "feedbackType": "maybe",
    })
    assert response.status_code == 422


def test_data_url_rejects_upload_before_base64_decode(monkeypatch):
    from fastapi import HTTPException
    import pytest

    monkeypatch.setenv("ROOMSTUDIO_MAX_UPLOAD_BYTES", "8")
    with pytest.raises(HTTPException) as exc:
        _data_url("data:image/png;base64," + ("A" * 1000), "sourceImage")
    assert exc.value.status_code == 413


def test_optional_api_bearer_token_protects_routes(monkeypatch):
    monkeypatch.setenv("ROOMSTUDIO_API_TOKEN", "test-secret-token")

    missing = client.get("/health")
    invalid = client.get("/health", headers={"Authorization": "Bearer wrong"})
    valid = client.get("/health", headers={"Authorization": "Bearer test-secret-token"})

    assert missing.status_code == 401
    assert invalid.status_code == 401
    assert valid.status_code == 200


def test_cors_preflight_remains_available_when_api_token_is_enabled(monkeypatch):
    monkeypatch.setenv("ROOMSTUDIO_API_TOKEN", "test-secret-token")
    response = client.options("/api/rooms", headers={
        "Origin": "http://localhost:5173",
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "authorization,content-type",
    })

    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"


def _data_url_for_dimensions(width: int, height: int) -> str:
    buffer = BytesIO()
    Image.new("RGB", (width, height), "white").save(buffer, format="PNG")
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def test_inpainting_dimensions_preserve_landscape_and_portrait_aspect_ratios():
    for source_width, source_height in ((1600, 900), (900, 1600), (1200, 900), (1024, 1024)):
        output_width, output_height = _inpainting_output_dimensions(source_width, source_height)
        source_ratio = source_width / source_height
        output_ratio = output_width / output_height

        assert output_width % 64 == 0
        assert output_height % 64 == 0
        assert output_width <= 1152
        assert output_height <= 1152
        assert output_width * output_height <= 1024 * 1024
        assert abs(output_ratio / source_ratio - 1.0) <= 0.025


def test_image_dimensions_reads_valid_image_data_url():
    data_url = _data_url_for_dimensions(1600, 900)
    assert _image_dimensions(data_url, "sourceImage") == (1600, 900)


def test_image_dimensions_rejects_invalid_image_data_url():
    import pytest
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as exc:
        _image_dimensions("data:image/png;base64,YWJj", "sourceImage")
    assert exc.value.status_code == 400
    assert "valid image" in exc.value.detail


def test_generation_rejects_mask_with_different_dimensions():
    import asyncio
    import pytest
    from fastapi import HTTPException
    from backend.app import DesignRequest, _generate_with_swarmui

    request = DesignRequest(
        prompt="Replace the selected sofa with a green sofa.",
        sourceImage=_data_url_for_dimensions(1600, 900),
        maskImage=_data_url_for_dimensions(1600, 800),
    )

    with pytest.raises(HTTPException) as exc:
        asyncio.run(_generate_with_swarmui(request))

    assert exc.value.status_code == 400
    assert "identical dimensions" in exc.value.detail


def test_furniture_inpainting_uses_stronger_creativity_and_color_instructions(monkeypatch):
    import asyncio
    from backend.app import DesignRequest, _generate_with_swarmui

    monkeypatch.setenv("SWARMUI_INPAINT_CREATIVITY", "0.78")
    monkeypatch.setenv("SWARMUI_INPAINT_STEPS", "34")

    generated_png = _data_url_for_dimensions(64, 64)
    captured = {}

    class FakeResponse:
        def __init__(self, body):
            self.body = body

        def raise_for_status(self):
            return None

        def json(self):
            return self.body

    class FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, json=None):
            if url.endswith("/API/GetNewSession"):
                return FakeResponse({"session_id": "test-session"})
            captured.update(json)
            return FakeResponse({"images": [generated_png]})

    monkeypatch.setattr("backend.app.httpx.AsyncClient", FakeAsyncClient)

    request = DesignRequest(
        prompt="Replace the sofa with a distinctly dark green contemporary three-seat sofa.",
        sourceImage=_data_url_for_dimensions(1600, 900),
        maskImage=_data_url_for_dimensions(1600, 900),
        targetFurniture="sofa",
    )
    result = asyncio.run(_generate_with_swarmui(request))

    assert result["mode"] == "furniture-replacement"
    assert captured["initimagecreativity"] == 0.78
    assert captured["steps"] == 34
    assert captured["cfgscale"] == 8.0
    assert "dark green" in captured["prompt"]
    assert "main body upholstery must clearly show the requested color" in captured["prompt"]
    assert "color applied only to throw" in captured["negativeprompt"]
    assert "original upholstery color retained" in captured["negativeprompt"]
    assert captured["width"] > captured["height"]
