import pytest

from armada.data.config import ShipGeometry, load_measurements, load_ship_geometry
from armada.geometry.shapes import ShipShape

STARTER_SHIPS = ["victory-ii-class-star-destroyer", "cr90-corvette-a", "nebulon-b-escort-frigate"]

# Hand-made tokens, one for each way the arc lines can meet: the inner points of each.
LAYOUTS = {
    "one-point": {"front": (0.5, 0.5), "rear": (0.5, 0.5)},
    "one-point-sides": {"left": (0.5, 0.5), "right": (0.5, 0.5)},
    "lengthwise": {"front": (0.6, 0.5), "rear": (0.4, 0.5)},
    "crosswise": {"left": (0.5, 0.6), "right": (0.5, 0.4)},
}


def hand_made(layout: str) -> ShipGeometry:
    return ShipGeometry(
        layout, layout, layout, "medium", LAYOUTS[layout],
        {"front_left": (0.8, 1.0), "front_right": (0.8, 0.0), "rear_left": (0.0, 0.9), "rear_right": (0.0, 0.1)},
        {"front": (0.9, 0.5), "left": (0.5, 0.85), "right": (0.5, 0.15), "rear": (0.1, 0.5)})


@pytest.fixture(scope="session")
def m():
    return load_measurements()


@pytest.fixture(scope="session")
def shapes(m):
    return {sid: ShipShape.build(load_ship_geometry(sid), m) for sid in STARTER_SHIPS}


@pytest.fixture(scope="session")
def layouts(m):
    return {name: ShipShape.build(hand_made(name), m) for name in LAYOUTS}
