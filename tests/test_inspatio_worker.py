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


def test_worker_retry_requeues_same_failed_job_and_preserves_source_asset(tmp_path, monkeypatch):
    import queue
    import threading
    import uuid
    from io import BytesIO
    from PIL import Image

    import backend.services.inspatio_worker as worker_module
    from backend.services.inspatio_worker import InSpatioWorker
    from backend.services.room_store import RoomStore

    database = tmp_path / "rooms.sqlite3"
    artifacts = tmp_path / "artifacts"
    store = RoomStore(database, artifacts)
    image = BytesIO()
    Image.new("RGB", (24, 18), "#b7b2a4").save(image, format="PNG")
    room = store.ingest_room(image.getvalue(), "Living room")
    job_id = str(uuid.uuid4())
    store.create_job(
        room["id"], "inspatio-viewpoint", input_asset_id=room["sourceAsset"]["id"],
        metadata={"trajectory": "zoom", "attempt": 1},
        job_id=job_id,
    )
    store.update_job(job_id, state="running")
    store.update_job(job_id, state="failed", error="Synthetic failure", logs="old attempt")

    root = tmp_path / "inspatio"
    old_output = root / "output" / job_id
    old_output.mkdir(parents=True)
    (old_output / "pred.mp4").write_bytes(b"stale result")
    monkeypatch.setenv("INSPATIO_WORLD_ROOT", str(root))
    monkeypatch.setattr(worker_module, "_room_store", lambda: store)

    worker = object.__new__(InSpatioWorker)
    worker.output_root = (tmp_path / "managed-output").resolve()
    worker.output_root.mkdir(parents=True)
    worker.jobs = {}
    worker._lock = threading.Lock()
    worker._queue = queue.Queue(maxsize=2)
    worker.status = lambda: {"ready": True, "message": "ready"}
    retried = worker.retry(job_id)

    stored_after_retry = store.get_job(job_id)
    assert retried["jobId"] == job_id
    assert retried["attempts"] == 2
    assert retried["state"] == "queued"
    assert stored_after_retry["state"] == "queued"
    assert stored_after_retry["metadata"]["attempt"] == 2
    assert worker._queue.get_nowait() == job_id
    assert not old_output.exists()
    managed_input = worker.output_root / job_id / "source.png"
    assert managed_input.read_bytes() == store.get_asset_path(room["id"], room["sourceAsset"]["id"]).read_bytes()


def test_worker_persists_mocked_video_result_as_room_asset(tmp_path, monkeypatch):
    import json
    import uuid
    import threading
    from io import BytesIO
    from types import SimpleNamespace
    from PIL import Image

    import backend.services.inspatio_worker as worker_module
    from backend.services.inspatio_worker import InSpatioWorker, Job
    from backend.services.room_store import RoomStore

    root = tmp_path / "inspatio"
    template = tmp_path / "template"
    (root / "pipeline").mkdir(parents=True)
    (root / "output").mkdir()
    (root / "run_scene_inference.py").write_text("# runner stub", encoding="utf-8")
    python = tmp_path / "inspatio-python"
    python.write_text("# interpreter placeholder", encoding="utf-8")
    (template / "input").mkdir(parents=True)
    (template / "scene.json").write_text(json.dumps({
        "output_id": "template", "kind": "image", "views": 1,
        "frames": 5, "valid_frames": 5, "fps": 15.0,
        "resolution": [480, 832], "target_intrinsics": "estimated_source_view_00_fixed",
        "depth_encoding": "uint16_minmax_v1",
    }), encoding="utf-8")
    (template / "input" / "prompt.txt").write_text("template prompt", encoding="utf-8")
    Image.new("RGB", (832, 480), "#a99f90").save(template / "input" / "view_00.png")

    database = tmp_path / "rooms.sqlite3"
    artifacts = tmp_path / "artifacts"
    store = RoomStore(database, artifacts)
    source = BytesIO()
    Image.new("RGB", (24, 18), "#c6bdac").save(source, format="PNG")
    room = store.ingest_room(source.getvalue(), "Living room")
    job_id = str(uuid.uuid4())
    store.create_job(
        room["id"], "inspatio-viewpoint", input_asset_id=room["sourceAsset"]["id"],
        metadata={"trajectory": "orbit", "attempt": 1},
        job_id=job_id,
    )
    source_path = store.get_asset_path(room["id"], room["sourceAsset"]["id"])
    job = Job(
        id=job_id, trajectory="orbit", room_id=room["id"],
        input_asset_id=room["sourceAsset"]["id"], input_artifact=str(source_path),
        output_url=f"/api/spatial/inspatio/jobs/{job_id}/result",
    )

    worker = object.__new__(InSpatioWorker)
    worker.output_root = (tmp_path / "managed-output").resolve()
    worker.output_root.mkdir(parents=True)
    worker.jobs = {job_id: job}
    worker._lock = threading.Lock()
    monkeypatch.setattr(worker_module, "_room_store", lambda: store)
    monkeypatch.setenv("INSPATIO_WORLD_ROOT", str(root))
    monkeypatch.setenv("INSPATIO_WORLD_PYTHON", str(python))
    monkeypatch.setenv("INSPATIO_SCENE_TEMPLATE", str(template))

    calls = {"count": 0}
    def fake_run(command, **kwargs):
        calls["count"] += 1
        if calls["count"] == 2:
            output_dir = root / "output" / job_id
            output_dir.mkdir(parents=True, exist_ok=True)
            (output_dir / "pred.mp4").write_bytes(b"mock mp4 result")
        return SimpleNamespace(returncode=0, stdout=f"call {calls['count']} ok", stderr="")

    monkeypatch.setattr(worker_module.subprocess, "run", fake_run)
    worker._execute(job)

    persisted = store.get_job(job_id)
    assert calls["count"] == 2
    assert job.state == "completed"
    assert persisted["state"] == "completed"
    assert persisted["outputAssetId"] == job.output_asset_id
    assert store.get_asset_path(room["id"], job.output_asset_id).read_bytes() == b"mock mp4 result"
