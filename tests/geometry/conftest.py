import pytest

from armada.data.config import load_measurements, load_ship_geometry
from armada.geometry.shapes import ShipShape

STARTER_SHIPS = ["victory-ii-class-star-destroyer", "cr90-corvette-a", "nebulon-b-escort-frigate"]


@pytest.fixture(scope="session")
def m():
    return load_measurements()


@pytest.fixture(scope="session")
def shapes(m):
    return {sid: ShipShape.build(load_ship_geometry(sid), m) for sid in STARTER_SHIPS}
