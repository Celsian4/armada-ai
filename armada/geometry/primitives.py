"""Scalar 2D geometry on tuples of floats.

Polygons are convex, counter-clockwise tuples of (x, y) points. These functions are kept
free of NumPy on purpose: for shapes with a handful of corners, plain Python is faster
than NumPy's per-call overhead, and the code stays easy to compile with Numba later.
"""

from __future__ import annotations

import math
from typing import NamedTuple

Point = tuple[float, float]
Polygon = tuple[Point, ...]


class Pose(NamedTuple):
    """Position (mm) and heading (radians, anticlockwise from +x)."""

    x: float
    y: float
    heading: float

    def apply(self, p: Point) -> Point:
        c, s = math.cos(self.heading), math.sin(self.heading)
        return (self.x + c * p[0] - s * p[1], self.y + s * p[0] + c * p[1])

    def compose(self, local: Pose) -> Pose:
        """The pose ``local`` (given in this pose's frame) expressed in the world frame."""
        x, y = self.apply((local.x, local.y))
        return Pose(x, y, self.heading + local.heading)

    def inverse(self) -> Pose:
        c, s = math.cos(self.heading), math.sin(self.heading)
        return Pose(-(c * self.x + s * self.y), -(-s * self.x + c * self.y), -self.heading)


def transform_polygon(poly: Polygon, pose: Pose) -> Polygon:
    c, s = math.cos(pose.heading), math.sin(pose.heading)
    x0, y0 = pose.x, pose.y
    return tuple((x0 + c * x - s * y, y0 + s * x + c * y) for x, y in poly)


def _cross(ox: float, oy: float, ax: float, ay: float, bx: float, by: float) -> float:
    return (ax - ox) * (by - oy) - (ay - oy) * (bx - ox)


def polygon_area(poly: Polygon) -> float:
    """Signed area (positive for counter-clockwise)."""
    n = len(poly)
    total = 0.0
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        total += x1 * y2 - x2 * y1
    return total / 2


def ensure_ccw(poly: Polygon) -> Polygon:
    return poly if polygon_area(poly) >= 0 else tuple(reversed(poly))


def polygon_centroid(poly: Polygon) -> Point:
    a = polygon_area(poly)
    n = len(poly)
    cx = cy = 0.0
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        f = x1 * y2 - x2 * y1
        cx += (x1 + x2) * f
        cy += (y1 + y2) * f
    return (cx / (6 * a), cy / (6 * a))


def closest_point_on_segment(p: Point, a: Point, b: Point) -> Point:
    ax, ay = a
    dx, dy = b[0] - ax, b[1] - ay
    len2 = dx * dx + dy * dy
    if len2 == 0:
        return a
    t = ((p[0] - ax) * dx + (p[1] - ay) * dy) / len2
    t = 0.0 if t < 0 else 1.0 if t > 1 else t
    return (ax + t * dx, ay + t * dy)


def point_segment_distance(p: Point, a: Point, b: Point) -> float:
    q = closest_point_on_segment(p, a, b)
    return math.hypot(p[0] - q[0], p[1] - q[1])


def _proper_crossing(a: Point, b: Point, c: Point, d: Point) -> bool:
    d1 = _cross(a[0], a[1], b[0], b[1], c[0], c[1])
    d2 = _cross(a[0], a[1], b[0], b[1], d[0], d[1])
    d3 = _cross(c[0], c[1], d[0], d[1], a[0], a[1])
    d4 = _cross(c[0], c[1], d[0], d[1], b[0], b[1])
    return ((d1 > 0) != (d2 > 0)) and d1 != 0 and d2 != 0 and ((d3 > 0) != (d4 > 0)) and d3 != 0 and d4 != 0


def segment_segment_distance(a: Point, b: Point, c: Point, d: Point) -> float:
    if _proper_crossing(a, b, c, d):
        return 0.0
    return min(
        point_segment_distance(a, c, d),
        point_segment_distance(b, c, d),
        point_segment_distance(c, a, b),
        point_segment_distance(d, a, b),
    )


def segments_intersect(a: Point, b: Point, c: Point, d: Point, eps: float) -> bool:
    """True if the segments cross or touch (within ``eps``)."""
    return segment_segment_distance(a, b, c, d) <= eps


def point_in_polygon(p: Point, poly: Polygon, eps: float) -> bool:
    """True if ``p`` is inside or on the boundary (within ``eps``) of a convex CCW polygon."""
    n = len(poly)
    px, py = p
    for i in range(n):
        ax, ay = poly[i]
        bx, by = poly[(i + 1) % n]
        cross = (bx - ax) * (py - ay) - (by - ay) * (px - ax)
        if cross < 0 and cross < -eps * math.hypot(bx - ax, by - ay):
            return False
    return True


def segment_intersects_polygon(a: Point, b: Point, poly: Polygon, eps: float) -> bool:
    """True if the segment touches or enters the polygon (Cyrus-Beck clipping with a tolerance)."""
    ax, ay = a
    bx, by = b
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    if max(ax, bx) < min(xs) - eps or min(ax, bx) > max(xs) + eps:
        return False
    if max(ay, by) < min(ys) - eps or min(ay, by) > max(ys) + eps:
        return False
    dx, dy = bx - ax, by - ay
    t0, t1 = 0.0, 1.0
    n = len(poly)
    for i in range(n):
        px, py = poly[i]
        qx, qy = poly[(i + 1) % n]
        ex, ey = qx - px, qy - py
        num = ex * (ay - py) - ey * (ax - px) + eps * math.hypot(ex, ey)
        den = ex * dy - ey * dx
        if den == 0:
            if num < 0:
                return False
            continue
        t = -num / den
        if den > 0:
            if t > t0:
                t0 = t
        elif t < t1:
            t1 = t
        if t0 > t1:
            return False
    return True


def _sat_min_overlap(p: Polygon, q: Polygon) -> float:
    """Smallest projected overlap over all edge normals (negative = separated by that gap)."""
    best = math.inf
    for poly in (p, q):
        n = len(poly)
        for i in range(n):
            ax, ay = poly[i]
            bx, by = poly[(i + 1) % n]
            nx, ny = ay - by, bx - ax
            length = math.hypot(nx, ny)
            if length == 0:
                continue
            nx /= length
            ny /= length
            pmin = pmax = p[0][0] * nx + p[0][1] * ny
            for x, y in p:
                v = x * nx + y * ny
                pmin = v if v < pmin else pmin
                pmax = v if v > pmax else pmax
            qmin = qmax = q[0][0] * nx + q[0][1] * ny
            for x, y in q:
                v = x * nx + y * ny
                qmin = v if v < qmin else qmin
                qmax = v if v > qmax else qmax
            overlap = min(pmax, qmax) - max(pmin, qmin)
            if overlap < best:
                best = overlap
    return best


def polygons_overlap(p: Polygon, q: Polygon, eps: float) -> bool:
    """True if the interiors overlap. Touching edges or corners is not overlapping."""
    return _sat_min_overlap(p, q) > eps


def polygons_touch_or_overlap(p: Polygon, q: Polygon, eps: float) -> bool:
    return _sat_min_overlap(p, q) >= -eps


def closest_points(p: Polygon, q: Polygon) -> tuple[Point, Point, float]:
    """Closest pair of points between two convex polygons and their distance (0 if they meet)."""
    if _sat_min_overlap(p, q) >= 0:
        # They meet; return a shared point: a vertex of one inside the other, else an edge crossing.
        for v in p:
            if point_in_polygon(v, q, 0.0):
                return v, v, 0.0
        for v in q:
            if point_in_polygon(v, p, 0.0):
                return v, v, 0.0
    best = (p[0], q[0], math.inf)
    np_, nq = len(p), len(q)
    for i in range(np_):
        a, b = p[i], p[(i + 1) % np_]
        for j in range(nq):
            c, d = q[j], q[(j + 1) % nq]
            if _proper_crossing(a, b, c, d):
                x = _line_intersection(a, b, c, d)
                return x, x, 0.0
            for src, s0, s1, flip in ((a, c, d, False), (b, c, d, False), (c, a, b, True), (d, a, b, True)):
                cp = closest_point_on_segment(src, s0, s1)
                dist = math.hypot(src[0] - cp[0], src[1] - cp[1])
                if dist < best[2]:
                    best = (cp, src, dist) if flip else (src, cp, dist)
    return best


def _line_intersection(a: Point, b: Point, c: Point, d: Point) -> Point:
    rx, ry = b[0] - a[0], b[1] - a[1]
    sx, sy = d[0] - c[0], d[1] - c[1]
    denom = rx * sy - ry * sx
    t = ((c[0] - a[0]) * sy - (c[1] - a[1]) * sx) / denom
    return (a[0] + t * rx, a[1] + t * ry)


def _separated(p: Polygon, q: Polygon) -> bool:
    """True if some edge normal strictly separates the polygons (they neither touch nor overlap)."""
    for poly in (p, q):
        n = len(poly)
        for i in range(n):
            ax, ay = poly[i]
            bx, by = poly[(i + 1) % n]
            nx, ny = ay - by, bx - ax
            pmin = pmax = p[0][0] * nx + p[0][1] * ny
            for x, y in p:
                v = x * nx + y * ny
                if v < pmin:
                    pmin = v
                elif v > pmax:
                    pmax = v
            qmin = qmax = q[0][0] * nx + q[0][1] * ny
            for x, y in q:
                v = x * nx + y * ny
                if v < qmin:
                    qmin = v
                elif v > qmax:
                    qmax = v
            if pmax < qmin or qmax < pmin:
                return True
    return False


def _min_vertex_edge_d2(p: Polygon, q: Polygon) -> float:
    """Smallest squared distance from a vertex of ``p`` to an edge of ``q``."""
    best = math.inf
    n = len(q)
    for px, py in p:
        for i in range(n):
            ax, ay = q[i]
            bx, by = q[(i + 1) % n]
            dx, dy = bx - ax, by - ay
            len2 = dx * dx + dy * dy
            t = ((px - ax) * dx + (py - ay) * dy) / len2 if len2 else 0.0
            if t < 0:
                t = 0.0
            elif t > 1:
                t = 1.0
            ex, ey = ax + t * dx - px, ay + t * dy - py
            d2 = ex * ex + ey * ey
            if d2 < best:
                best = d2
    return best


def polygon_distance(p: Polygon, q: Polygon) -> float:
    """Distance between two convex polygons (0 if they touch or overlap)."""
    if not _separated(p, q):
        return 0.0
    return math.sqrt(min(_min_vertex_edge_d2(p, q), _min_vertex_edge_d2(q, p)))


def point_polygon_distance(pt: Point, poly: Polygon) -> float:
    if point_in_polygon(pt, poly, 0.0):
        return 0.0
    n = len(poly)
    return min(point_segment_distance(pt, poly[i], poly[(i + 1) % n]) for i in range(n))


def clip_polygon_halfplane(poly: Polygon, origin: Point, direction: Point) -> Polygon:
    """Keep the part of ``poly`` on the left of the directed line through ``origin``.

    Returns an empty tuple when nothing (or only a line or point) is left.
    """
    ox, oy = origin
    dx, dy = direction
    sides = [dx * (y - oy) - dy * (x - ox) for x, y in poly]
    if min(sides) >= 0:
        return poly  # wholly inside: nothing to cut
    if max(sides) <= 0:
        return ()
    out: list[Point] = []
    n = len(poly)
    for i in range(n):
        cur = poly[i]
        sc = sides[i]
        j = i + 1 if i + 1 < n else 0
        sn = sides[j]
        if sc >= 0:
            out.append(cur)
        if (sc >= 0) != (sn >= 0):
            nxt = poly[j]
            t = sc / (sc - sn)
            p = (cur[0] + t * (nxt[0] - cur[0]), cur[1] + t * (nxt[1] - cur[1]))
            if not out or p != out[-1]:
                out.append(p)
    if len(out) > 1 and out[0] == out[-1]:
        out.pop()
    if len(out) < 3:
        return ()
    result = tuple(out)
    return result if polygon_area(result) > 0 else ()


def clip_polygon_halfplanes(poly: Polygon, halfplanes: tuple[tuple[Point, Point], ...]) -> Polygon:
    for origin, direction in halfplanes:
        poly = clip_polygon_halfplane(poly, origin, direction)
        if not poly:
            return ()
    return poly


def circle_polygon_distance(centre: Point, radius: float, poly: Polygon) -> float:
    return max(0.0, point_polygon_distance(centre, poly) - radius)


def circle_overlaps_polygon(centre: Point, radius: float, poly: Polygon, eps: float) -> bool:
    """True if the disc's interior overlaps the polygon (touching is not overlapping)."""
    return point_polygon_distance(centre, poly) < radius - eps


def circle_touches_polygon(centre: Point, radius: float, poly: Polygon, eps: float) -> bool:
    return point_polygon_distance(centre, poly) <= radius + eps


def regular_polygon(centre: Point, radius: float, sides: int) -> Polygon:
    cx, cy = centre
    step = 2 * math.pi / sides
    return tuple((cx + radius * math.cos(i * step), cy + radius * math.sin(i * step)) for i in range(sides))


def closest_point_on_polygon(pt: Point, poly: Polygon) -> Point:
    """``pt`` itself if inside the polygon, else the nearest point on its boundary."""
    if point_in_polygon(pt, poly, 0.0):
        return pt
    n = len(poly)
    best, best_d = poly[0], math.inf
    for i in range(n):
        q = closest_point_on_segment(pt, poly[i], poly[(i + 1) % n])
        d = math.hypot(pt[0] - q[0], pt[1] - q[1])
        if d < best_d:
            best, best_d = q, d
    return best


def segment_length_inside(a: Point, b: Point, poly: Polygon) -> float:
    """Length of the part of segment a-b inside a convex CCW polygon (Cyrus-Beck clipping)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    t0, t1 = 0.0, 1.0
    n = len(poly)
    for i in range(n):
        px, py = poly[i]
        qx, qy = poly[(i + 1) % n]
        ex, ey = qx - px, qy - py
        # inside means cross(edge, point - p) >= 0
        num = ex * (a[1] - py) - ey * (a[0] - px)
        den = ex * dy - ey * dx
        if den == 0:
            if num < 0:
                return 0.0
            continue
        t = -num / den
        if den > 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return 0.0
    return (t1 - t0) * math.hypot(dx, dy)


def segment_in_circle(a: Point, b: Point, centre: Point, radius: float) -> tuple[Point, Point] | None:
    """The two ends of the part of segment a-b inside a circle (one point twice where it only touches), or None."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy)
    if not length:
        return (a, a) if math.dist(a, centre) <= radius else None
    dx, dy = dx / length, dy / length
    along = (centre[0] - a[0]) * dx + (centre[1] - a[1]) * dy
    off = (centre[0] - a[0]) * dy - (centre[1] - a[1]) * dx
    if abs(off) > radius:
        return None
    half = math.sqrt(radius * radius - off * off)
    start, end = max(0.0, along - half), min(length, along + half)
    if start > end:
        return None
    return (a[0] + start * dx, a[1] + start * dy), (a[0] + end * dx, a[1] + end * dy)


def segment_circle_distance(a: Point, b: Point, centre: Point) -> float:
    return point_segment_distance(centre, a, b)
