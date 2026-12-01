import pytest

from armada.data.config import load_measurements, load_ship_geometry
from armada.geometry.shapes import ShipShape

CARD_ID = "cr90-corvette-a"


@pytest.fixture(scope="session")
def shapes():
    return {CARD_ID: ShipShape.build(load_ship_geometry(CARD_ID), load_measurements())}
