"""The maneuver tool (Rules Reference p.17-18).

The tool is a chain: a start piece whose guides sit in the notches on one side of the front
of the ship's base, then one segment per further speed step, joined by clicking joints.
The ship ends with the same front notches on the guides at the joint matching its speed,
so its pose relative to those guides is the same at the start and the finish. Every length
and angle comes from ``ManeuverTool`` in measurements.toml.
"""

from __future__ import annotations

import itertools
import math
import threading
from collections import OrderedDict
from typing import Literal, cast

from armada.data.config import ManeuverTool, load_performance

from .primitives import Polygon, Pose, polygons_overlap, transform_polygon
from .shapes import PlacedShip, ShipShape

Side = Literal["left", "right"]


def legal_clicks(speed_chart: dict[int, tuple[int, ...]], speed: int) -> list[tuple[int, ...]]:
    """Every click combination for a speed: each joint from -max to +max (positive = turn left)."""
    if speed == 0:
        return [()]
    joints = speed_chart[speed]
    return list(itertools.product(*(range(-j, j + 1) for j in joints)))


def guide_offset(shape: ShipShape, tool: ManeuverTool, side: Side) -> Pose:
    """The start guides' frame in the ship's own frame (tool runs forward along the ship's side)."""
    lateral = shape.width_mm / 2 + tool.segment_width_mm / 2
    return Pose(shape.length_mm / 2 - tool.notch_from_front_mm, lateral if side == "left" else -lateral, 0.0)


def guide_frames(tool: ManeuverTool, clicks: tuple[int, ...]) -> list[Pose]:
    """Frames at the start guides and at joints 1..speed, relative to the start guides.

    The yaw at joint k turns the frame at that joint and everything after it. With
    ``final_heading = "before_joint"`` the last joint's yaw is left off the final frame.
    """
    step = math.radians(tool.click_deg)
    frames = [Pose(0.0, 0.0, 0.0)]
    x, y, h = tool.start_length_mm, 0.0, 0.0
    speed = len(clicks)
    for k, c in enumerate(clicks, start=1):
        if k < speed or tool.final_heading == "after_joint":
            h += c * step
        frames.append(Pose(x, y, h))
        if k < speed:
            seg = tool.segment_lengths_mm[k - 1]
            x += seg * math.cos(h)
            y += seg * math.sin(h)
    return frames


def _check(speed: int, clicks: tuple[int, ...], tool: ManeuverTool) -> None:
    if len(clicks) != speed:
        raise ValueError(f"speed {speed} needs {speed} joint settings, got {len(clicks)}")
    if speed - 1 > len(tool.segment_lengths_mm):
        raise ValueError(f"the tool has no joint for speed {speed}")


def final_pose(placed: PlacedShip, speed: int, clicks: tuple[int, ...], side: Side | None, tool: ManeuverTool) -> Pose:
    _check(speed, clicks, tool)
    if speed == 0:
        return placed.pose
    g0 = guide_offset(placed.shape, tool, cast(Side, side))
    final_guides = placed.pose.compose(g0).compose(guide_frames(tool, clicks)[-1])
    return final_guides.compose(g0.inverse())


def tool_footprint(
    placed: PlacedShip, speed: int, clicks: tuple[int, ...], side: Side | None, tool: ManeuverTool
) -> tuple[Polygon, ...]:
    """Rectangles covered by the tool up to the final joint, in world coordinates."""
    _check(speed, clicks, tool)
    if speed == 0:
        return ()
    world_g0 = placed.pose.compose(guide_offset(placed.shape, tool, cast(Side, side)))
    frames = guide_frames(tool, clicks)
    half_w = tool.segment_width_mm / 2
    lengths = (tool.start_length_mm, *tool.segment_lengths_mm[: speed - 1])
    starts = frames[:speed]  # segment k starts at joint k with that joint's yaw applied
    rects = []
    for start, length in zip(starts, lengths):
        local = ((0.0, -half_w), (length, -half_w), (length, half_w), (0.0, half_w))
        rects.append(transform_polygon(local, world_g0.compose(start)))
    return tuple(rects)


# Exact-input LRU for tool_overlaps_final. The key is every input as given (floats compared and hashed
# exactly, with the sign of each coordinate kept so -0.0 and 0.0 stay distinct), so a hit returns precisely
# what the uncached check would. ShipShape hashes by identity (one per ship type).
# The website's bots share the cache between threads, so lookups and changes to it hold the lock.
# Capacity comes from performance.toml (cache.tool_overlap_entries) and is read on the first call, not at
# import. 0 disables the cache. Tests patch ``_cache_limit`` (-1 means "not loaded yet"); call
# clear_tool_overlap_cache() after changing it.
_TOOL_OVERLAP_CACHE: OrderedDict[tuple[object, ...], bool] = OrderedDict()
_tool_overlap_lock = threading.Lock()
_cache_limit = -1


def clear_tool_overlap_cache() -> None:
    with _tool_overlap_lock:
        _TOOL_OVERLAP_CACHE.clear()


def tool_overlaps_final(
    placed: PlacedShip, speed: int, clicks: tuple[int, ...], side: Side | None, tool: ManeuverTool, eps: float
) -> bool:
    """True if the ship's final base would overlap the tool, so the other side must be used."""
    global _cache_limit
    if _cache_limit < 0:
        _cache_limit = load_performance().tool_overlap_cache_entries
    if _cache_limit == 0:
        return _tool_overlaps_final_uncached(placed, speed, clicks, side, tool, eps)
    pose = placed.pose
    key = (
        placed.shape, pose.x, pose.y, pose.heading, speed, clicks, side, tool, eps,
        math.copysign(1.0, pose.x), math.copysign(1.0, pose.y), math.copysign(1.0, pose.heading),
    )  # fmt: skip
    cache = _TOOL_OVERLAP_CACHE
    with _tool_overlap_lock:
        hit = cache.get(key)
        if hit is not None:
            cache.move_to_end(key)
            return hit
    result = _tool_overlaps_final_uncached(placed, speed, clicks, side, tool, eps)
    with _tool_overlap_lock:
        cache[key] = result
        if len(cache) > _cache_limit:
            cache.popitem(last=False)
    return result


def _tool_overlaps_final_uncached(
    placed: PlacedShip, speed: int, clicks: tuple[int, ...], side: Side | None, tool: ManeuverTool, eps: float
) -> bool:
    """The real check; tool_overlaps_final wraps it with the cache."""
    end = PlacedShip(placed.shape, final_pose(placed, speed, clicks, side, tool))
    return any(polygons_overlap(end.base, rect, eps) for rect in tool_footprint(placed, speed, clicks, side, tool))
