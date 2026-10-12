import numpy as np
import pytest

from backend.services.inspatio_prepare import build_target_trajectory


def test_static_trajectory_keeps_camera_at_original_view():
    trajectory = build_target_trajectory("static", frames=7, target_depth=3.0)

    assert trajectory.shape == (7, 4, 4)
    assert np.isfinite(trajectory).all()
    assert np.allclose(trajectory, np.eye(4)[None, :, :])


def test_orbit_trajectory_starts_and_ends_at_original_view_and_moves_laterally():
    trajectory = build_target_trajectory("orbit", frames= nine := 9, target_depth=3.0)

    assert trajectory.shape == (nine, 4, 4)
    assert np.allclose(trajectory[0], np.eye(4), atol=1e-6)
    assert np.allclose(trajectory[-1], np.eye(4), atol=1e-6)
    assert np.ptp(trajectory[:, 0, 3]) > 0.05


def test_zoom_trajectory_moves_forward_and_returns_to_source_view():
    trajectory = build_target_trajectory("zoom", frames= nine := 9, target_depth=3.0)

    assert np.allclose(trajectory[0], np.eye(4), atol=1e-6)
    assert np.allclose(trajectory[-1], np.eye(4), atol=1e-6)
    assert trajectory[nine // 2, 2, 3] < -0.1


@pytest.mark.parametrize("mode", ["spiral", ""])
def test_unsupported_trajectory_is_rejected(mode):
    with pytest.raises(ValueError, match="trajectory"):
        build_target_trajectory(mode, frames=5, target_depth=2.0)


def test_invalid_depth_or_frame_count_is_rejected():
    with pytest.raises(ValueError, match="frames"):
        build_target_trajectory("orbit", frames=0, target_depth=2.0)
    with pytest.raises(ValueError, match="depth"):
        build_target_trajectory("zoom", frames=3, target_depth=float("nan"))
