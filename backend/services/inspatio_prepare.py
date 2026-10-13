from __future__ import annotations

import math
from typing import Literal

import numpy as np


Trajectory = Literal["orbit", "zoom", "static"]


def build_target_trajectory(mode: str, frames: int, target_depth: float) -> np.ndarray:
    """Build source-view-aligned OpenCV world-to-camera poses for a short preview.

    These are exploratory trajectories, not calibrated room measurements. Camera
    translations use the monocular depth estimate only as a relative scale.
    """
    if mode not in {"orbit", "zoom", "static"}:
        raise ValueError("Unsupported trajectory; choose orbit, zoom, or static.")
    if isinstance(frames, bool) or not isinstance(frames, int) or frames < 2 or frames > 1000:
        raise ValueError("frames must be an integer between 2 and 1000.")
    if not math.isfinite(float(target_depth)) or float(target_depth) <= 0:
        raise ValueError("target_depth must be a finite positive value.")

    depth = min(8.0, max(0.5, float(target_depth)))
    times = np.linspace(0.0, 1.0, frames, dtype=np.float64)
    c2w = np.repeat(np.eye(4, dtype=np.float64)[None, :, :], frames, axis=0)

    if mode == "orbit":
        # Move gently around a point on the source camera's forward axis.
        # sin(2*pi*t) means both the first and last views match the input view.
        center = np.array([0.0, 0.0, depth], dtype=np.float64)
        for index, time_value in enumerate(times):
            angle = 0.20 * math.sin(2.0 * math.pi * float(time_value))
            cosine, sine = math.cos(angle), math.sin(angle)
            rotation = np.array([
                [cosine, 0.0, sine],
                [0.0, 1.0, 0.0],
                [-sine, 0.0, cosine],
            ], dtype=np.float64)
            c2w[index, :3, :3] = rotation
            c2w[index, :3, 3] = center + rotation @ np.array([0.0, 0.0, -depth])
    elif mode == "zoom":
        # Move towards the room by at most 10% of estimated depth, then return.
        for index, time_value in enumerate(times):
            amount = 0.10 * depth * (1.0 - math.cos(2.0 * math.pi * float(time_value))) / 2.0
            c2w[index, 2, 3] = amount

    tcw = np.linalg.inv(c2w)
    if not np.isfinite(tcw).all():
        raise ValueError("Generated target trajectory contains non-finite camera values.")
    return tcw.astype(np.float32)
