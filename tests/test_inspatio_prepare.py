import numpy as np
import pytest

from backend.services.inspatio_prepare import build_target_trajectory


def test_static_trajectory_keeps_camera_at_original_view():
    trajectory = build_target_trajectory("static", frames=7, target_depth=3.0)

    assert trajectory.shape == (7, 4, 4)
    assert np.isfinite(trajectory).all()
    assert np.allclose(trajectory, np.eye(4)[None, :, :])


def test_orbit_trajectory_starts_and_ends_at_original_view_and_moves_laterally():
    trajectory = build_target_trajectory("orbit", frames=9, target_depth=3.0)

    assert trajectory.shape == (9, 4, 4)
    assert np.allclose(trajectory[0], np.eye(4), atol=1e-6)
    assert np.allclose(trajectory[-1], np.eye(4), atol=1e-6)
    assert np.ptp(trajectory[:, 0, 3]) > 0.05


def test_zoom_trajectory_moves_forward_and_returns_to_source_view():
    trajectory = build_target_trajectory("zoom", frames=9, target_depth=3.0)

    assert np.allclose(trajectory[0], np.eye(4), atol=1e-6)
    assert np.allclose(trajectory[-1], np.eye(4), atol=1e-6)
    assert trajectory[9 // 2, 2, 3] < -0.1


@pytest.mark.parametrize("mode", ["spiral", ""])
def test_unsupported_trajectory_is_rejected(mode):
    with pytest.raises(ValueError, match="trajectory"):
        build_target_trajectory(mode, frames=5, target_depth=2.0)


def test_invalid_depth_or_frame_count_is_rejected():
    with pytest.raises(ValueError, match="frames"):
        build_target_trajectory("orbit", frames=0, target_depth=2.0)
    with pytest.raises(ValueError, match="depth"):
        build_target_trajectory("zoom", frames=3, target_depth=float("nan"))


def test_prepare_scene_uses_fresh_depth_and_writes_camera_files(tmp_path, monkeypatch):
    import importlib
    import json
    import sys
    from pathlib import Path
    from PIL import Image

    from scripts.prepare_inspatio_scene import prepare

    inspatio_root = tmp_path / "fake-inspatio"
    (inspatio_root / "pipeline").mkdir(parents=True)
    (inspatio_root / "datasets").mkdir()
    (inspatio_root / "pipeline" / "__init__.py").write_text("", encoding="utf-8")
    (inspatio_root / "datasets" / "__init__.py").write_text("", encoding="utf-8")
    (inspatio_root / "pipeline" / "depth_estimation.py").write_text(
        "from pathlib import Path\n"
        "import numpy as np\n"
        "from PIL import Image\n"
        "class DepthEstimator:\n"
        " def __init__(self, config=None): self.config = config or {}\n"
        " def run(self, input_files, output_dir):\n"
        "  out = Path(output_dir); (out / 'depth').mkdir(parents=True, exist_ok=True)\n"
        "  depth = np.full((480, 832), 3.0, dtype=np.float32)\n"
        "  Image.frombytes('RGBA', (832, 480), depth.tobytes()).save(out / 'depth' / '0000.png')\n"
        "  np.savetxt(out / 'intrinsic.txt', np.array([[500,0,416],[0,500,240],[0,0,1]], dtype=float))\n"
        "  np.savetxt(out / 'extrinsic.txt', np.array([[1,0,0,0],[0,1,0,0],[0,0,1,0]], dtype=float))\n"
        "  return True\n",
        encoding="utf-8",
    )
    (inspatio_root / "datasets" / "scene_depth_io.py").write_text(
        "from pathlib import Path\n"
        "import numpy as np\n"
        "from PIL import Image\n"
        "def convert_image(scene_dir, meta, force=False):\n"
        " p = Path(scene_dir) / 'depth'; p.mkdir(parents=True, exist_ok=True)\n"
        " assert np.load(p / 'source_depths.npy').shape == (1, 480, 832)\n"
        " Image.new('I;16', (832, 480), 1200).save(p / 'depth.png')\n"
        " (p / 'metadata.txt').write_text('0.1 10.0\\n', encoding='utf-8')\n",
        encoding="utf-8",
    )

    scene = tmp_path / "room-job" / "scene"
    (scene / "input").mkdir(parents=True)
    (scene / "depth").mkdir()
    Image.new("RGB", (832, 480), "#c9c3b5").save(scene / "input" / "view_00.png")
    (scene / "input" / "prompt.txt").write_text("test room", encoding="utf-8")
    (scene / "scene.json").write_text(json.dumps({
        "output_id": "room-job", "kind": "image", "views": 1,
        "frames": 9, "valid_frames": 9, "fps": 15.0,
        "resolution": [480, 832],
    }), encoding="utf-8")

    monkeypatch.syspath_prepend(str(inspatio_root))
    for module_name in ("pipeline", "pipeline.depth_estimation", "datasets", "datasets.scene_depth_io"):
        sys.modules.pop(module_name, None)
    importlib.invalidate_caches()

    prepare(inspatio_root, scene, "orbit")

    prepared_depth = np.load(scene / "depth" / "source_depths.npy")
    source_intrinsics = np.loadtxt(scene / "depth" / "source_intrinsics.txt")
    source_tcw = np.loadtxt(scene / "depth" / "source_tcw.txt")
    target_tcw = np.loadtxt(scene / "input" / "target_tcw.txt")
    prepared_meta = json.loads((scene / "scene.json").read_text(encoding="utf-8"))

    assert prepared_depth.shape == (1, 480, 832)
    assert np.isfinite(prepared_depth).all()
    assert source_intrinsics.shape == (9,)
    assert source_tcw.shape == (16,)
    assert target_tcw.shape == (9, 16)
    assert np.ptp(target_tcw[:, 3]) > 0
    assert prepared_meta["depth_encoding"] == "uint16_minmax_v1"
    assert (scene / "depth" / "depth.png").is_file()
    assert (scene / "depth" / "metadata.txt").is_file()
