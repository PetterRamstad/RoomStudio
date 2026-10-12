from backend.services.inspatio_worker import worker


def test_status_reports_missing_checkpoint_paths(tmp_path, monkeypatch):
    root = tmp_path / "inspatio"
    (root / "pipeline").mkdir(parents=True)
    (root / "configs").mkdir()
    (root / "run_scene_inference.py").write_text("# test stub", encoding="utf-8")
    (root / "pipeline" / "depth_estimation.py").write_text("# test stub", encoding="utf-8")
    (root / "configs" / "inference_1.3b.yaml").write_text("test: true", encoding="utf-8")
    python = tmp_path / "python.exe"
    python.write_bytes(b"test executable placeholder")
    template = tmp_path / "template"
    (template / "input").mkdir(parents=True)
    (template / "scene.json").write_text(
        '{"kind":"image","frames":3,"valid_frames":3,"fps":15.0,"views":1,"resolution":[480,832]}',
        encoding="utf-8",
    )
    (template / "input" / "view_00.png").write_bytes(b"not used in status check")

    monkeypatch.setenv("INSPATIO_WORLD_ROOT", str(root))
    monkeypatch.setenv("INSPATIO_WORLD_PYTHON", str(python))
    monkeypatch.setenv("INSPATIO_SCENE_TEMPLATE", str(template))

    status = worker.status()

    assert status["configured"] is True
    assert status["ready"] is False
    assert status["state"] == "not_ready"
    assert len(status["missingCheckpointPaths"]) == 3


def test_status_accepts_required_checkpoint_directories_with_versioned_names(tmp_path, monkeypatch):
    root = tmp_path / "inspatio"
    (root / "pipeline").mkdir(parents=True)
    (root / "configs").mkdir()
    (root / "checkpoints" / "InSpatio-World-1.3B").mkdir(parents=True)
    (root / "checkpoints" / "Wan2.1-T2V-1.3B").mkdir(parents=True)
    (root / "checkpoints" / "depth").mkdir(parents=True)
    (root / "run_scene_inference.py").write_text("# test stub", encoding="utf-8")
    (root / "pipeline" / "depth_estimation.py").write_text("# test stub", encoding="utf-8")
    (root / "configs" / "inference_1.3b.yaml").write_text("test: true", encoding="utf-8")
    (root / "checkpoints" / "InSpatio-World-1.3B" / "InSpatio-World-1.5-1.3B.safetensors").write_bytes(b"test")
    python = tmp_path / "python.exe"
    python.write_bytes(b"test executable placeholder")
    template = tmp_path / "template"
    (template / "input").mkdir(parents=True)
    (template / "scene.json").write_text(
        '{"kind":"image","frames":3,"valid_frames":3,"fps":15.0,"views":1,"resolution":[480,832]}',
        encoding="utf-8",
    )
    (template / "input" / "view_00.png").write_bytes(b"not used in status check")

    monkeypatch.setenv("INSPATIO_WORLD_ROOT", str(root))
    monkeypatch.setenv("INSPATIO_WORLD_PYTHON", str(python))
    monkeypatch.setenv("INSPATIO_SCENE_TEMPLATE", str(template))

    status = worker.status()

    assert status["ready"] is True
    assert status["missingSourceFiles"] == []
    assert status["missingCheckpointPaths"] == []
    assert "Run a local inference smoke test" in status["message"]
