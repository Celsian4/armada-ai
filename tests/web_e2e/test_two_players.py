"""Two friends in two browsers: a lobby by passcode, fleets, deployment and play into round 2.

Each player is a browser context of its own. Neither page ever receives the other side's dials (every game view
on its socket is checked), nor shows a hidden dial's command (each opponent ship's panel is read before every
dial this page sets).

The second game is about squadrons and the shortest clock the page offers. Twice a turn of the Squadron phase runs out:
with a squadron's ghost dragged to a new spot but not confirmed, and with an attack on offer. The server activates the
squadrons, which neither move nor attack, and the game goes on.
"""

from __future__ import annotations

import re
from typing import Any

import pytest

pytest.importorskip("playwright")
from playwright.sync_api import expect

from armada.data.cards import load_ship_card
from armada.data.squadrons import load_squadron_card
from armada.rules.flow.squadron_activation import SQUADRON_ACTION, SQUADRON_ACTIVATED, SQUADRON_MOVE, SQUADRON_MOVED
from armada.rules.flow.squadron_phase import ACTIVATE_SQUADRON
from armada.web.config import load_web_config
from tests.web_e2e import flows
from tests.web_e2e.hand import WIDE, Hand, Spot, in_my_frame, place_by_hand

pytestmark = pytest.mark.e2e

HOST, GUEST = "Host", "Guest"
TARGET_ROUND = 2
COMMAND_PHASE = "command"
SET_DIAL = "set_dial"

# ---- the game with squadrons and a clock ----
TIMER_MINUTES = 0.5  # the shortest a player can type in
RUNS_OUT_MS = 45_000  # how long to wait for such a clock to run out, and the page to tell
SIDE = "Galactic Empire"
SHIP, FIGHTER = "gozanti-class-cruisers", "tie-fighter-squadron"
SQUADRONS = 2  # each side's: one turn of the Squadron phase
# Where each side deploys, in mm from the left corner of its own edge, so that both sides' squadrons stand in one
# column of the table: between the ways of the two ships, one move apart, and nearer to the table's side than an
# obstacle may lie.
HOST_SPOTS: tuple[Spot, ...] = ((55.0, 148.0), (100.0, 290.0), (140.0, 290.0))
GUEST_SPOTS: tuple[Spot, ...] = ((729.0, 148.0), (814.0, 290.0), (774.0, 290.0))
FORWARD_MM = 240.0  # a move toward the enemy that ends engaged with them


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


def squadrons_of(seat: flows.Seat, player: int) -> dict[int, dict[str, Any]]:
    return {one["uid"]: one for one in seat.view["scene"]["squadrons"] if one["owner"] == player}


def look_at_the_placed(hand: Hand, ship: Spot, squadron: Spot) -> None:
    """While the other player places: a click on the middle of a placed squadron names it, in the list too; one on a
    ship names the ship. Nothing is sent."""
    page, sent = hand.page, len(hand.seat.sent)
    rows = page.get_by_role("list", name="Your squadrons")
    expect(rows.get_by_role("button", pressed=False)).to_have_count(SQUADRONS)
    hand.click(squadron)
    expect(page.locator("[data-squadron] [data-selected]")).to_have_count(1)
    expect(rows.get_by_role("button", pressed=True)).to_have_count(1)
    hand.click(ship)
    expect(page.locator("[data-ship] [data-selected]")).to_have_count(1)
    expect(page.locator("[data-squadron] [data-selected]")).to_have_count(0)
    expect(rows.get_by_role("button", pressed=True)).to_have_count(0)
    assert len(hand.seat.sent) == sent


def deploy_by_hand(hands: list[Hand]) -> None:
    """Both fleets, piece by piece, as the turns come; and between them a look at what is placed."""
    left = {}
    for index, spots in enumerate((HOST_SPOTS, GUEST_SPOTS)):
        seat = hands[index].seat
        kinds = [("ship", load_ship_card(SHIP).name)] + [("squadron", load_squadron_card(FIGHTER).name)] * SQUADRONS
        left[index] = [(kind, name, in_my_frame(seat, index, spot)) for (kind, name), spot in zip(kinds, spots)]
    pieces = {index: list(all_of_them) for index, all_of_them in left.items()}
    looked = False
    while any(left.values()):
        turn = hands.index(next(h for h in hands if h.seat is flows.first_to_place([one.seat for one in hands])))
        kind, name, spot = left[turn].pop(0)
        place_by_hand(hands[turn], name, kind, spot)
        if not any(left.values()):
            break  # and the game begins
        for one in hands:
            expect(one.page.locator("[data-ship], [data-squadron]")).to_have_count(
                sum(len(pieces[i]) - len(left[i]) for i in pieces), timeout=flows.STEP_MS)
        if not left[turn] and not looked:
            expect(flows.turn_line(hands[turn].seat)).to_have_text(re.compile("is placing"), timeout=flows.STEP_MS)
            look_at_the_placed(hands[turn], pieces[turn][0][2], pieces[turn][1][2])
            looked = True
    assert looked, "no turn of the other player's to look at the table in"


def let_the_clock_run_out(slow: flows.Seat, other: flows.Seat, slow_name: str) -> None:
    """Nobody answers. The server ends the turn: each of its squadrons is activated, is where it was with the hull it
    had, and has attacked nobody; both logs say whose time ran out, and the other player is asked."""
    before, enemies = squadrons_of(slow, slow.me), squadrons_of(slow, other.me)
    events, sent = len(slow.view["scene"]["events"]), len(slow.sent)
    told = [flows.log_line(slow, "Your time ran out."), flows.log_line(other, f"{slow_name}'s time ran out.")]
    lines = [log.count() for log in told]
    for log, count in zip(told, lines):
        expect(log).to_have_count(count + 1, timeout=RUNS_OUT_MS)
    expect(other.decision()).to_be_visible(timeout=flows.STEP_MS)
    expect(slow.decision()).to_have_count(0, timeout=flows.STEP_MS)

    after = squadrons_of(slow, slow.me)
    assert all(one["activated"] for one in after.values()), "every squadron of the turn is activated"
    assert {uid: (one["centre"], one["hull"]) for uid, one in after.items()} == \
        {uid: (one["centre"], one["hull"]) for uid, one in before.items()}, "none has moved"
    assert {uid: one["hull"] for uid, one in squadrons_of(slow, other.me).items()} == \
        {uid: one["hull"] for uid, one in enemies.items()}, "none has attacked"
    new = [(event["kind"], event["data"]) for event in slow.view["scene"]["events"][events:]]
    stayed = [data for kind, data in new if kind == SQUADRON_MOVED]  # its number, from where and to where
    assert all(start == end for _, start, end in stayed), stayed
    assert {kind for kind, _ in new} <= {SQUADRON_ACTIVATED, SQUADRON_MOVED}, new
    assert not [one for one in slow.sent[sent:] if one["type"] in ("answer", "spot")], "the page answered for them"
    assert not slow.refusals and not other.refusals


def test_a_squadron_turn_that_runs_out(site, new_seat):
    cfg = load_web_config()
    host, guest = new_seat(**WIDE), new_seat(**WIDE)
    passcode = flows.create_game(host, site, cfg, HOST, timer_minutes=TIMER_MINUTES)
    flows.join_game(guest, site, passcode, GUEST)
    for seat in (host, guest):
        flows.build_fleet_with_squadrons(
            seat, SIDE, [load_ship_card(SHIP).name], {load_squadron_card(FIGHTER).name: SQUADRONS})
    for seat in (host, guest):
        flows.wait_for_setup(seat)
    hands = [Hand(host, finger=False), Hand(guest, finger=False)]
    deploy_by_hand(hands)
    for seat in (host, guest):
        flows.wait_for_table(seat)
    players = {host.me: host, guest.me: guest}
    names = {host.me: HOST, guest.me: GUEST}
    by_hand = {hand.seat.me: hand for hand in hands}

    def asked(kind: str, round_: int) -> bool:
        return host.pending() is not None and host.pending()["kind"] == kind and host.view["scene"]["round"] == round_

    # Round 1: the first player drags a squadron's ghost and does not confirm.
    flows.play(host, players, lambda: asked(ACTIVATE_SQUADRON, 1))
    slow = players[host.pending_player()]
    other, hand = players[1 - slow.me], by_hand[slow.me]
    first, second = squadrons_of(slow, slow.me)
    slow.wait_to_answer()
    slow.answers(lambda: hand.click_piece(second))
    assert slow.pending()["kind"] == SQUADRON_ACTION and dict(slow.pending()["context"])["squadron"] == second
    slow.answers(slow.wait_to_answer().get_by_role("button", name="Move", exact=True).click)
    assert slow.pending()["kind"] == SQUADRON_MOVE
    slow.wait_to_answer()
    hand.look_at_table()
    start = hand.piece(second)
    there = (start[0], start[1] + (FORWARD_MM if slow.me == 0 else -FORWARD_MM))
    hand.drag(start, there)
    hand.ghost_stands_at(there)
    assert hand.verdict()[0] == "legal"
    let_the_clock_run_out(slow, other, names[slow.me])

    # The other player's own clock was full: both their squadrons fly up to those that stayed.
    hand = by_hand[other.me]
    other.wait_past(slow.view["answered"] - 1)
    for uid in squadrons_of(other, other.me):
        if other.pending()["kind"] == ACTIVATE_SQUADRON:  # the last one left is activated without a question
            other.wait_to_answer()
            other.answers(lambda: hand.click_piece(uid))
        other.answers(other.wait_to_answer().get_by_role("button", name="Move", exact=True).click)
        other.wait_to_answer()
        hand.look_at_table()
        start = hand.piece(uid)
        there = (start[0], start[1] + (FORWARD_MM if other.me == 0 else -FORWARD_MM))
        hand.drag(start, there)
        state, words = hand.verdict()
        assert state == "legal" and "Engaged there with" in words and "no squadron" not in words, (state, words)
        other.answers(other.decision().get_by_role("button", name="Confirm move", exact=True).click)

    # Round 2: they are engaged, so an attack is on offer to the first of them; the clock runs out all the same.
    flows.play(host, players, lambda: asked(ACTIVATE_SQUADRON, TARGET_ROUND))
    slow = players[host.pending_player()]
    other, hand = players[1 - slow.me], by_hand[slow.me]
    slow.wait_to_answer()
    slow.answers(lambda: hand.click_piece(next(iter(squadrons_of(slow, slow.me)))))
    expect(slow.wait_to_answer().get_by_role("button", name="Attack", exact=True)).to_be_visible()
    let_the_clock_run_out(slow, other, names[slow.me])
    # And on it goes: the other player answers, into the round after.
    flows.play(host, players, lambda: host.view["scene"]["round"] > TARGET_ROUND)
    assert not host.leaks and not guest.leaks, (host.leaks, guest.leaks)
