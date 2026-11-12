from pathlib import Path

from backend.services.vision import VisionService


def _make_dinov3_checkout(root: Path) -> Path:
    repo = root / "dinov3"
    (repo / "dinov3" / "hub").mkdir(parents=True)
    (repo / "hubconf.py").write_text("# local DINOv3 hub entry points", encoding="utf-8")
    (repo / "dinov3" / "hub" / "dinotxt.py").write_text("# dino.txt hub module", encoding="utf-8")
    return repo


def test_resolves_explicit_dinov3_model_paths(monkeypatch, tmp_path):
    repo = _make_dinov3_checkout(tmp_path)
    backbone, head, vocabulary = (tmp_path / name for name in ("vitl16.pth", "dinotxt-head.pth", "bpe.gz"))
    for path in (backbone, head, vocabulary):
        path.write_bytes(b"local test fixture")
    monkeypatch.setenv("DINOV3_REPO_PATH", str(repo))
    monkeypatch.setenv("DINOV3_BACKBONE_WEIGHTS", str(backbone))
    monkeypatch.setenv("DINOV3_DINOTXT_WEIGHTS", str(head))
    monkeypatch.setenv("DINOV3_BPE_PATH", str(vocabulary))
    paths = VisionService._configured_paths()
    assert paths == {
        "dinov3Repo": repo, "dinov3Backbone": backbone,
        "dinotxtHead": head, "bpeVocabulary": vocabulary,
    }
    assert all(VisionService.status()["modelFilesReadable"].values())


def test_dinov3_status_reports_missing_assets_without_loading_models(monkeypatch, tmp_path):
    monkeypatch.setenv("DINOV3_REPO_PATH", str(tmp_path / "missing-repo"))
    monkeypatch.delenv("DINOV3_BACKBONE_WEIGHTS", raising=False)
    monkeypatch.delenv("DINOV3_DINOTXT_WEIGHTS", raising=False)
    monkeypatch.delenv("DINOV3_BPE_PATH", raising=False)
    status = VisionService.status()
    assert status["state"] == "needs_configuration"
    assert status["configured"]["dinov3"] is False
    assert status["model"] == VisionService.MODEL_NAME


def test_parse_labels_supports_roomstudio_multi_category_prompt():
    prompt = "sofa . armchair . chair . coffee table . floor lamp ."
    assert VisionService._parse_labels(prompt) == [
        "sofa", "armchair", "chair", "coffee table", "floor lamp"
    ]
