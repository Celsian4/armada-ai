"""Scenarios to and from text: ``scenario_to_toml`` and ``scenario_from_text`` round trip exactly."""

import math
import random
import tomllib
from dataclasses import replace

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from armada.data.config import PlayArea
from armada.geometry.primitives import Pose
from armada.rulesets.loader import RulesetError
from armada.scenarios.random_scenario import random_scenario
from armada.scenarios.scenario import ShipPlacement, load_scenario, scenario_from_text, scenario_to_toml
from tests.squadrons import SQUADRONS, squadron_scenario

CORE = load_scenario("core_learn")
FLEETS = tuple(tuple(p.card_id for p in f) for f in CORE.fleets)
KINDS = tuple(name for name, _ in CORE.obstacles)
SETTINGS = settings(max_examples=200, deadline=None, derandomize=True)


def with_heading(s, heading):
    """``s`` with its first ship and first obstacle turned to ``heading`` (radians)."""
    ship = s.fleets[0][0]
    fleet0 = (replace(ship, pose=ship.pose._replace(heading=heading)),) + s.fleets[0][1:]
    name, pose = s.obstacles[0]
    obstacles = ((name, pose._replace(heading=heading)),) + s.obstacles[1:]
    return replace(s, fleets=(fleet0, s.fleets[1]), obstacles=obstacles)


def test_round_trip_core_learn():
    assert scenario_from_text(scenario_to_toml(CORE), "x") == CORE


def test_core_learn_text_is_readable():
    """Hand-made values keep the file format's degrees, and a preset play area keeps its name."""
    raw = tomllib.loads(scenario_to_toml(CORE))
    assert raw["play_area"] == CORE.play_area.name
    assert raw["fleet"][0]["ships"][0]["heading_deg"] == math.degrees(CORE.fleets[0][0].pose.heading)
    assert raw["obstacle"][0]["name"] == CORE.obstacles[0][0]


def test_round_trip_custom_play_area():
    core = CORE.play_area
    margin = core.width_mm / 7
    area = PlayArea.custom(core.width_mm * 1.3, core.depth_mm * 1.1, margin, margin / 3)
    s = replace(CORE, play_area=area)
    back = scenario_from_text(scenario_to_toml(s), "x")
    assert back.play_area == area
    assert back == s


def test_changed_preset_refused():
    """A play area that carries a preset's name but not its sizes is not written as that preset."""
    area = replace(CORE.play_area, width_mm=CORE.play_area.width_mm * 2, setup_x1=CORE.play_area.width_mm * 2)
    with pytest.raises(ValueError, match="play area"):
        scenario_to_toml(replace(CORE, play_area=area))


def test_unwritable_play_area_refused():
    """A setup area that is not centred has no scenario file form; the writer says so instead of changing it."""
    area = replace(PlayArea.custom(CORE.play_area.width_mm, CORE.play_area.depth_mm), setup_x0=1.0)
    with pytest.raises(ValueError, match="play area"):
        scenario_to_toml(replace(CORE, play_area=area))


def test_round_trip_random():
    s = random_scenario(CORE.ruleset, FLEETS, CORE.play_area, random.Random(0), KINDS)
    back = scenario_from_text(scenario_to_toml(s), "x")
    assert back == s
    poses = [p.pose for f in s.fleets for p in f] + [pose for _, pose in s.obstacles]
    back_poses = [p.pose for f in back.fleets for p in f] + [pose for _, pose in back.obstacles]
    assert [tuple(map(float.hex, p)) for p in back_poses] == [tuple(map(float.hex, p)) for p in poses]


@SETTINGS
@given(st.integers(min_value=0, max_value=2**32 - 1))
def test_round_trip_random_seeds(seed):
    s = random_scenario(CORE.ruleset, FLEETS, CORE.play_area, random.Random(seed), KINDS)
    assert scenario_from_text(scenario_to_toml(s), "x") == s


@SETTINGS
@given(st.floats(min_value=-4 * math.pi, max_value=4 * math.pi, allow_nan=False))
@example(math.pi / 2)
@example(-math.pi / 2)
@example(0.0)
@example(5.182653841118659)
def test_round_trip_any_heading(heading):
    s = with_heading(CORE, heading)
    back = scenario_from_text(scenario_to_toml(s), "x")
    assert back.fleets[0][0].pose.heading.hex() == float(heading).hex()
    assert back.obstacles[0][1].heading.hex() == float(heading).hex()


def test_some_heading_has_no_exact_degrees():
    """Why the writer needs ``heading_rad``: not every heading in radians is some number of degrees exactly."""
    rng = random.Random(0)
    headings = [rng.uniform(-math.pi, math.pi) for _ in range(1000)]
    inexact = [h for h in headings if math.radians(math.degrees(h)) != h]
    assert inexact
    raw = tomllib.loads(scenario_to_toml(with_heading(CORE, inexact[0])))
    ship = raw["fleet"][0]["ships"][0]
    assert "heading_deg" not in ship and ship["heading_rad"] == inexact[0]


def test_title_round_trips_as_toml():
    title = 'Carter "vs" Bot \\ line\nbreak \u00e9 \x7f'
    text = scenario_to_toml(CORE, title)
    assert tomllib.loads(text)["title"] == title
    assert scenario_from_text(text, "x") == CORE
    assert "title" not in tomllib.loads(scenario_to_toml(CORE))


def test_integer_coordinates_are_written_as_numbers():
    ship = CORE.fleets[0][0]
    s = replace(CORE, fleets=((ShipPlacement(ship.card_id, Pose(457, 90, ship.pose.heading), ship.speed),),
                              CORE.fleets[1]))
    assert scenario_from_text(scenario_to_toml(s), "x") == s


def test_from_text_reports_name():
    with pytest.raises(RulesetError) as e:
        scenario_from_text("ruleset = ", "lobby ABCD")
    assert e.value.file == "lobby ABCD" and "invalid TOML" in e.value.message
    with pytest.raises(RulesetError) as e:
        scenario_from_text(scenario_to_toml(CORE).replace("first_player = 0", "first_player = 7"), "lobby ABCD")
    assert e.value.file == "lobby ABCD" and e.value.field == "first_player"
    assert "lobby ABCD" in str(e.value)


def test_from_text_same_checks_as_load(tmp_path):
    """The text reader and the file reader refuse the same things with the same message and field."""
    text = scenario_to_toml(CORE).replace(CORE.fleets[0][0].card_id, "no-such-ship")
    path = tmp_path / "bad.toml"
    path.write_text(text)
    with pytest.raises(RulesetError) as from_file:
        load_scenario(path)
    with pytest.raises(RulesetError) as from_text:
        scenario_from_text(text, "x")
    assert (from_text.value.message, from_text.value.field) == (from_file.value.message, from_file.value.field)


@pytest.mark.parametrize("old, new, field", [
    ("heading_deg = 90.0", "heading_deg = 90.0, heading_rad = 1.0", "fleet[0].ships[0]"),
    ("heading_deg = 90.0, ", "", "fleet[0].ships[0]"),
    ("heading_deg = 90.0", 'heading_rad = "east"', "fleet[0].ships[0].heading_rad"),
])
def test_heading_needs_exactly_one_form(old, new, field):
    text = scenario_to_toml(CORE)
    assert old in text
    with pytest.raises(RulesetError) as e:
        scenario_from_text(text.replace(old, new, 1), "x")
    assert e.value.field == field


def test_round_trip_feature_pins():
    """A scenario that pins feature switches keeps them when written and read back."""
    s = replace(CORE, features={"damage_effects": False})
    back = scenario_from_text(scenario_to_toml(s), "x")
    assert back.features == {"damage_effects": False}
    assert back == s
    assert "features" not in tomllib.loads(scenario_to_toml(CORE))  # nothing pinned, nothing written


def test_round_trip_squadrons():
    s = squadron_scenario()
    back = scenario_from_text(scenario_to_toml(s), "x")
    assert back == s
    places = [[(p.x.hex(), p.y.hex()) for fleet in t.squadrons for p in fleet] for t in (back, s)]
    assert places[0] == places[1]


def test_squadrons_are_written_only_for_a_fleet_that_has_some():
    assert [set(fleet) for fleet in tomllib.loads(scenario_to_toml(CORE))["fleet"]] == [{"ships"}, {"ships"}]
    one_side = squadron_scenario(((), SQUADRONS[1]))
    text = scenario_to_toml(one_side)
    assert [set(fleet) for fleet in tomllib.loads(text)["fleet"]] == [{"ships"}, {"ships", "squadrons"}]
    assert scenario_from_text(text, "x") == one_side
    assert scenario_from_text(scenario_to_toml(CORE), "x").squadrons == ((), ())


@SETTINGS
@given(*[st.floats(allow_nan=False, allow_infinity=False)] * 2)
def test_round_trip_any_squadron_place(x, y):
    s = squadron_scenario(((replace(SQUADRONS[0][0], x=x, y=y),), ()))
    (back,), _ = scenario_from_text(scenario_to_toml(s), "x").squadrons
    assert (back.x.hex(), back.y.hex()) == (x.hex(), y.hex())
