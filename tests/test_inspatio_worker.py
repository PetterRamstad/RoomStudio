from backend.services.inspatio_worker import InSpatioWorker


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

    status = InSpatioWorker().status()

    assert status["configured"] is True
    assert status["ready"] is False
    assert status["state"] == "not_ready"
    assert len(status["missingCheckpointPaths"]) == 3
