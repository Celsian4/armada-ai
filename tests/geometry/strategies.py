import math
"""Hypothesis strategies for random geometry, with Shapely helpers for oracles."""

from hypothesis import assume
from hypothesis import strategies as st
from shapely.geometry import MultiPoint, Polygon as SPolygon

coord = st.floats(min_value=-200.0, max_value=200.0, allow_nan=False, allow_infinity=False).map(lambda v: round(v, 3))
points = st.tuples(coord, coord)
segments = st.tuples(points, points).filter(lambda s: math.dist(s[0], s[1]) > 1e-3)


@st.composite
def convex_polygons(draw, min_points=3, max_points=8):
    pts = draw(st.lists(points, min_size=min_points, max_size=max_points, unique=True))
    hull = MultiPoint(pts).convex_hull
    assume(hull.geom_type == "Polygon" and hull.area > 1.0)
    from shapely.geometry.polygon import orient

    coords = list(orient(hull, 1.0).exterior.coords)[:-1]
    return tuple((float(x), float(y)) for x, y in coords)


def to_shapely(poly):
    return SPolygon(poly)
