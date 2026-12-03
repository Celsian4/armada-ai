from __future__ import annotations

from armada.bots.arena import off_table_losses


def _first(game, owner):
    return next(s for s in game.state.ships if s.owner == owner)


def _off(game, ship):
    pa = game.ctx.play_area
    ship.pose = ship.pose._replace(x=pa.width_mm * 3, y=pa.depth_mm * 3)


def test_destroyed_off_the_table_counts_for_its_owner(game_at):
    game, _ = game_at("set_dial", 0)
    ship = _first(game, 0)
    _off(game, ship)
    ship.destroyed = True
    assert off_table_losses(game, 0) == 1
    assert off_table_losses(game, 1) == 0


def test_destroyed_on_the_table_counts_zero(game_at):
    game, _ = game_at("set_dial", 0)
    _first(game, 0).destroyed = True
    assert off_table_losses(game, 0) == 0


def test_surviving_off_the_table_counts_zero(game_at):
    game, _ = game_at("set_dial", 0)
    _off(game, _first(game, 0))
    assert off_table_losses(game, 0) == 0
