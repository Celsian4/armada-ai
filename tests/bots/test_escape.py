from __future__ import annotations

import pytest

from armada.bots.escape import Escape, escape_level, navigate_change, navigate_ready

COMMAND = "navigate"
CARD = "cr90-corvette-a"
NEAR_EDGE_MM = 10.0  # the nose's gap to the +x edge in the edge tests
MID_GAP_MM = 200.0  # a centre this far from the +x edge: speed 4 exits, speed 3 does not


@pytest.fixture
def cr90(game_at):
    g, _ = game_at("set_dial", 0)
    ship = next(s for s in g.state.ships if s.card_id == CARD)
    return g.ctx, ship


def place(ctx, ship, x, speed, heading=0.0):
    area = ctx.play_area
    ship.pose = ship.pose._replace(x=x, y=area.depth_mm / 2, heading=heading)
    ship.speed = speed


def nose_near_edge(ctx, ship) -> float:
    """The x of a ship heading +x whose nose is NEAR_EDGE_MM short of the +x edge."""
    return ctx.play_area.width_mm - NEAR_EDGE_MM - ctx.shapes[ship.card_id].length_mm / 2


def top_speed(ctx, ship) -> int:
    return max(ctx.cards[ship.card_id].speed_chart)


def test_ship_in_the_middle_is_free(cr90):
    ctx, ship = cr90
    place(ctx, ship, ctx.play_area.width_mm / 2, 2)
    assert escape_level(ctx, ship, COMMAND) is Escape.FREE


def test_fast_ship_facing_near_edge_is_trapped(cr90):
    ctx, ship = cr90
    x = nose_near_edge(ctx, ship)
    place(ctx, ship, x, top_speed(ctx, ship))
    assert escape_level(ctx, ship, COMMAND) is Escape.TRAPPED
    place(ctx, ship, x, 0)  # not moving: the base is on the table, so nothing to escape
    assert escape_level(ctx, ship, COMMAND) is Escape.FREE


def test_slow_down_escape_needs_navigate(cr90):
    ctx, ship = cr90
    place(ctx, ship, ctx.play_area.width_mm - MID_GAP_MM, top_speed(ctx, ship))
    assert escape_level(ctx, ship, COMMAND) is Escape.NEEDS_NAVIGATE
    ship.speed -= navigate_change(ctx, COMMAND)[0]
    assert escape_level(ctx, ship, COMMAND) is Escape.FREE


def test_speed_zero_is_free(cr90):
    ctx, ship = cr90
    place(ctx, ship, ctx.play_area.width_mm / 3, 0)
    assert escape_level(ctx, ship, COMMAND) is Escape.FREE


def test_top_speed_does_not_read_missing_chart_row(cr90):
    ctx, ship = cr90
    place(ctx, ship, nose_near_edge(ctx, ship), top_speed(ctx, ship))
    assert escape_level(ctx, ship, COMMAND) >= Escape.NEEDS_NAVIGATE


def test_navigate_change_reads_ruleset(cr90):
    ctx, ship = cr90
    entry = ctx.ruleset.entries[f"command.{COMMAND}"]
    dial = {c.name: c.args.get("by") for c in entry.dial}
    token = {c.name: c.args.get("by") for c in entry.token}
    assert navigate_change(ctx, COMMAND) == (dial["change_speed"], dial["add_yaw"], token["change_speed"])
    assert navigate_change(ctx, "nope") == (0, 0, 0)
    place(ctx, ship, ctx.play_area.width_mm - MID_GAP_MM, top_speed(ctx, ship))
    assert escape_level(ctx, ship, "nope") is Escape.TRAPPED


def test_navigate_ready(cr90):
    _, ship = cr90
    ship.dials, ship.revealed_dial, ship.command_tokens = [], None, []
    assert not navigate_ready(ship, COMMAND)
    ship.dials = [COMMAND]
    assert navigate_ready(ship, COMMAND)
    ship.dials = ["repair", COMMAND]  # only the next dial counts
    assert not navigate_ready(ship, COMMAND)
    ship.dials, ship.revealed_dial = [], COMMAND
    assert navigate_ready(ship, COMMAND)
    ship.revealed_dial, ship.command_tokens = None, [COMMAND]
    assert navigate_ready(ship, COMMAND)
    ship.command_tokens = ["repair"]
    assert not navigate_ready(ship, COMMAND)


def test_levels_are_remembered_per_position_and_the_memory_is_bounded(cr90, monkeypatch):
    from armada.bots import escape

    ctx, ship = cr90
    x = nose_near_edge(ctx, ship)
    place(ctx, ship, x, top_speed(ctx, ship))
    first = escape_level(ctx, ship, COMMAND)
    assert escape_level(ctx, ship, COMMAND) is first
    place(ctx, ship, ctx.play_area.width_mm / 2, ship.speed)  # the same ship elsewhere is graded afresh
    assert escape_level(ctx, ship, COMMAND) is Escape.FREE
    monkeypatch.setattr(escape, "_LEVELS", {})
    monkeypatch.setattr(escape, "MAX_CACHED_LEVELS", 1)
    place(ctx, ship, x, top_speed(ctx, ship))
    assert escape_level(ctx, ship, COMMAND) is first
    place(ctx, ship, ctx.play_area.width_mm / 2, 1)
    assert escape_level(ctx, ship, COMMAND) is Escape.FREE
    assert len(escape._LEVELS) <= escape.MAX_CACHED_LEVELS
