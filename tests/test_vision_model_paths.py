from pathlib import Path

from backend.services.vision import VisionService


def _make_snapshot(root: Path) -> Path:
    snapshot = root / "snapshots" / "test-revision"
    snapshot.mkdir(parents=True)
    (snapshot / "config.json").write_text("{}", encoding="utf-8")
    (snapshot / "model.safetensors").write_bytes(b"test checkpoint placeholder")
    return snapshot


def test_resolves_grounding_dino_snapshot_from_hub_cache(monkeypatch, tmp_path):
    cache = tmp_path / "hub"
    expected = _make_snapshot(
        cache / "models--IDEA-Research--grounding-dino-tiny"
    )
    monkeypatch.setenv("HF_HUB_CACHE", str(cache))
    monkeypatch.delenv("GROUNDING_DINO_MODEL_PATH", raising=False)
    monkeypatch.delenv("HF_HOME", raising=False)
    monkeypatch.delenv("HUGGINGFACE_HUB_CACHE", raising=False)
    monkeypatch.delenv("TRANSFORMERS_CACHE", raising=False)

    assert VisionService._resolve_hf_model_path(
        "GROUNDING_DINO_MODEL_PATH",
        "models--IDEA-Research--grounding-dino-tiny",
    ) == expected


def test_resolves_sam2_snapshot_from_hub_cache(monkeypatch, tmp_path):
    cache = tmp_path / "hub"
    expected = _make_snapshot(cache / "models--facebook--sam2.1-hiera-small")
    monkeypatch.setenv("HF_HUB_CACHE", str(cache))
    monkeypatch.delenv("SAM2_MODEL_PATH", raising=False)
    monkeypatch.delenv("HF_HOME", raising=False)
    monkeypatch.delenv("HUGGINGFACE_HUB_CACHE", raising=False)
    monkeypatch.delenv("TRANSFORMERS_CACHE", raising=False)

    assert VisionService._resolve_hf_model_path(
        "SAM2_MODEL_PATH",
        "models--facebook--sam2.1-hiera-small",
    ) == expected


def test_invalid_explicit_model_path_does_not_silently_choose_another_snapshot(
    monkeypatch, tmp_path
):
    cache = tmp_path / "hub"
    _make_snapshot(cache / "models--IDEA-Research--grounding-dino-tiny")
    monkeypatch.setenv("HF_HUB_CACHE", str(cache))
    monkeypatch.setenv("GROUNDING_DINO_MODEL_PATH", str(tmp_path / "missing"))
    monkeypatch.delenv("HF_HOME", raising=False)
    monkeypatch.delenv("HUGGINGFACE_HUB_CACHE", raising=False)
    monkeypatch.delenv("TRANSFORMERS_CACHE", raising=False)

    assert VisionService._resolve_hf_model_path(
        "GROUNDING_DINO_MODEL_PATH",
        "models--IDEA-Research--grounding-dino-tiny",
    ) is None
