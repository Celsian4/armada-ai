"""NumPy versions of hot geometry, for evaluating many options at once."""

from __future__ import annotations

import math

import numpy as np

from armada.data.config import ManeuverTool

from .maneuver import Side, guide_offset, legal_clicks
from .shapes import PlacedShip


def all_final_poses(
    placed: PlacedShip, speed: int, speed_chart: dict[int, tuple[int, ...]], side: Side, tool: ManeuverTool
) -> tuple[np.ndarray, np.ndarray]:
    """Every legal course at ``speed``: clicks (N, speed) and final poses (N, 3) as x, y, heading."""
    courses = legal_clicks(speed_chart, speed)
    clicks = np.array(courses, dtype=np.int64).reshape(len(courses), speed)
    if speed == 0:
        p = placed.pose
        return clicks, np.array([[p.x, p.y, p.heading]])
    step = math.radians(tool.click_deg)
    cum = np.cumsum(clicks, axis=1) * step  # heading after each joint's yaw
    x = np.full(len(courses), tool.start_length_mm)
    y = np.zeros(len(courses))
    for k in range(speed - 1):
        seg = tool.segment_lengths_mm[k]
        x += seg * np.cos(cum[:, k])
        y += seg * np.sin(cum[:, k])
    h = cum[:, -1] if tool.final_heading == "after_joint" else (cum[:, -2] if speed > 1 else np.zeros(len(courses)))

    g0 = guide_offset(placed.shape, tool, side)
    gi = g0.inverse()
    # final guides (relative to start guides) composed with the inverse offset
    gx = x + np.cos(h) * gi.x - np.sin(h) * gi.y
    gy = y + np.sin(h) * gi.x + np.cos(h) * gi.y
    gh = h + gi.heading
    # into the world through the start guides
    w = placed.pose.compose(g0)
    c, s = math.cos(w.heading), math.sin(w.heading)
    poses = np.stack([w.x + c * gx - s * gy, w.y + s * gx + c * gy, w.heading + gh], axis=1)
    return clicks, poses
