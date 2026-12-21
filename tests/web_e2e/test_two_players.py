"""Two friends in two browsers (Task 19): a lobby by passcode, fleets, deployment and play into round 2.

Each player is a browser context of its own. Neither page ever receives the other side's dials (every game view
on its socket is checked), nor shows a hidden dial's command (each opponent ship's panel is read before every
dial this page sets).
"""

from __future__ import annotations

import re

import pytest

pytest.importorskip("playwright")
from playwright.sync_api import expect

from armada.web.config import load_web_config
from tests.web_e2e import flows

pytestmark = pytest.mark.e2e

HOST, GUEST = "Host", "Guest"
TARGET_ROUND = 2
COMMAND_PHASE = "command"
SET_DIAL = "set_dial"


def test_two_players_reach_round_two(site, new_seat):
    cfg = load_web_config()
    host, guest = new_seat(), new_seat()
    passcode = flows.create_game(host, site, cfg, HOST)
    flows.join_game(guest, site, passcode, GUEST)
    flows.build_fleet(host, 0)
    flows.build_fleet(guest, 1)

    for seat in (host, guest):
        expect(flows.deploy_heading(seat)).to_be_visible(timeout=flows.STEP_MS)
    flows.place_one_by_hand(flows.first_to_place([host, guest]))
    for seat in (host, guest):
        flows.place_rest_automatically(seat)
    for seat in (host, guest):
        flows.wait_for_table(seat)

    looks: list[bool] = []

    def dials_hidden(seat: flows.Seat) -> None:
        assert seat.view is not None
        if seat.view["scene"]["pending"]["kind"] == SET_DIAL:
            looks.append(flows.opponent_dials_hidden(seat))

    def round_two() -> bool:
        scene = host.view["scene"]
        return scene["round"] >= TARGET_ROUND and scene["phase"] == COMMAND_PHASE

    flows.play(host, {host.me: host, guest.me: guest}, round_two, before=dials_hidden)
    guest.wait_past(host.view["answered"] - 1)

    assert {host.me, guest.me} == {0, 1}
    for seat in (host, guest):
        expect(seat.page.get_by_text(re.compile(rf"^Round {TARGET_ROUND} of"))).to_be_visible(timeout=flows.STEP_MS)
        assert seat.view["scene"]["round"] == TARGET_ROUND and seat.view["scene"]["phase"] == COMMAND_PHASE
    assert host.view["answered"] == guest.view["answered"]
    assert host.view["scene"]["players"] == guest.view["scene"]["players"]  # the same scores
    assert any(looks), "no dial was set while the opponent's dials lay face down"
    assert not host.leaks and not guest.leaks, (host.leaks, guest.leaks)
