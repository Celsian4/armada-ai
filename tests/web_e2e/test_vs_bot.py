"""One player against a bot in the browser: to the summary without squadrons, and with them after a reload mid-game.

The player answers every decision with its first option through the page's own controls. The first run turns squadrons
off, so that the game with ships only stays covered; its player also chooses ships by clicking them on the table. The
reload run, whose bot brings squadrons, reloads the page once round 2 has begun: the browser's stored seat takes the
player back to the same game, which goes on to its summary. A third run brings a Clone Wars fleet with a flotilla and a
salvo ship.

The last game is the one about squadrons, on a wide screen with a mouse and on a phone's with a finger: a fleet with
squadrons, setup by hand, a Squadron command and a Squadron phase with squadrons chosen, dragged and sent on the table
itself, the summary and the replay.
"""

from __future__ import annotations

import math
import os
import re
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("playwright")
from playwright.sync_api import expect

from armada.data.cards import load_ship_card
from armada.data.squadrons import load_squadron_card
from armada.rules.flow.attack import ATTACK_TARGET
from armada.rules.flow.command_phase import SET_DIAL
from armada.rules.flow.ship_phase import ACTIVATE_SHIP
from armada.rules.flow.squadron_activation import SQUADRON_ACTION, SQUADRON_MOVE
from armada.rules.flow.squadron_command import COMMAND_SQUADRON
from armada.rules.flow.squadron_phase import ACTIVATE_SQUADRON
from armada.web.config import load_web_config
from tests.web_e2e import flows
from tests.web_e2e.hand import CLICK_PX, MY_TURN, PHONE, WIDE, Hand, Spot, in_my_frame, place_by_hand

pytestmark = pytest.mark.e2e

NAME = "Carter"
BOT = "hard"
RELOAD_ROUND = 2
# The Clone Wars side with both a flotilla and ships with the salvo token (the Republic has no flotilla).
CLONE_WARS_SIDE = "Separatist Alliance"
CLONE_WARS_FLEET = ("munificent-class-star-frigate", "gozanti-class-cruisers-separatist")

# ---- the game about squadrons ----
SQUADRON_BOT = "beginner"
SIDE = "Galactic Empire"
CARRIER = "victory-i-class-star-destroyer"  # commands three squadrons with its dial
ESCORT = "gozanti-class-cruisers"  # so that there is a ship to choose between
FIGHTER = "tie-fighter-squadron"
FIGHTERS = 4  # two to command and two for the Squadron phase
# Where they are deployed, in mm from the left corner of the player's own edge: clear of the obstacles, which stand
# farther up, and the fighters within distance 2 of the carrier. The commanded ones first.
CARRIER_AT, ESCORT_AT = (300.0, 95.0), (640.0, 95.0)
FIGHTERS_AT = ((230.0, 120.0), (230.0, 165.0), (400.0, 165.0), (445.0, 165.0))
DRAG_UP_MM, DRAG_DOWN_MM = 150.0, 45.0
BESIDE_PX = 4  # how far beside a suggested spot the hand comes down: it is taken all the same
SCROLL_SETTLES_MS = 300  # a page let go of may roll on a little
PICTURES_ENV = "ARMADA_E2E_PICTURES"
TOO_WIDE = "() => document.documentElement.scrollWidth - document.documentElement.clientWidth"


def offered(seat: flows.Seat, kind: str) -> list[int]:
    """The ships or squadrons (``kind``) that the pending decision offers, by uid."""
    return [option[kind] for option in seat.pending()["options"] if option["kind"] == kind]


def activate_by_click(hand: Hand, uid: int) -> None:
    """Answer the pending decision with a click on the middle of the piece ``uid`` on the table."""
    hand.seat.wait_to_answer()
    index = next(o["index"] for o in hand.seat.pending()["options"] if uid in (o.get("ship"), o.get("squadron")))
    hand.seat.answers(lambda: hand.click_piece(uid))
    assert hand.seat.sent[-1]["type"] == "answer" and hand.seat.sent[-1]["option"] == index


def click_a_placed_ship(hand: Hand) -> None:
    """In setup: a click on the middle of a ship that is placed names it, and does not move what is being placed."""
    page, seat = hand.page, hand.seat
    flows.place_one_by_hand(seat)
    expect(flows.turn_line(seat)).to_have_text(MY_TURN, timeout=flows.STEP_MS)
    ship = seat.setup["ships"][0]
    hand.click((ship["x"] / 2, ship["y"]))  # sets the next ship's spot; until then its ghost follows the mouse
    pose = page.locator("[data-pose]").inner_text()
    hand.click((ship["x"], ship["y"]))
    expect(page.locator("[data-ship]").first.locator("[data-selected]")).to_have_count(1)
    expect(page.locator("[data-selected]")).to_have_count(1)
    expect(page.locator("[data-pose]")).to_have_text(pose)


@pytest.mark.parametrize("reload", [False, True], ids=["ships_only", "reload_mid_game"])
def test_vs_bot_to_summary(site, new_seat, reload):
    cfg = load_web_config()
    me = new_seat()
    squadrons = reload
    flows.create_game(me, site, cfg, NAME, squadrons=squadrons)
    flows.add_bot(me, cfg, BOT)
    flows.wait_for_fleet_screen(me)
    me.page.get_by_role("group", name="Your side").get_by_role("button").first.click()
    expect(me.page.get_by_role("list", name=re.compile("^Ships of"))).to_be_visible(timeout=flows.STEP_MS)
    expect(me.page.get_by_role("tab", name="Squadrons", exact=True)).to_have_count(int(squadrons))
    flows.build_fleet(me, 0)
    flows.wait_for_setup(me)
    hand = Hand(me, finger=False)
    clicked: list[int] = []
    if not squadrons:
        click_a_placed_ship(hand)
    flows.place_rest_automatically(me)
    flows.wait_for_table(me)
    humans = {me.me: me}
    theirs = [one for one in me.view["scene"]["squadrons"] if one["owner"] != me.me]
    assert bool(theirs) == squadrons, "a bot brings squadrons, unless the game is without them"
    expect(me.page.get_by_role("region", name="Squadrons")).to_have_count(int(squadrons))

    def click_the_ship(seat: flows.Seat) -> bool:
        """Activate a ship by a click on the middle of it on the table."""
        if squadrons or seat.pending()["kind"] != ACTIVATE_SHIP:
            return False
        uid = offered(seat, "ship")[-1]
        activate_by_click(hand, uid)
        clicked.append(uid)
        return True

    if reload:
        flows.play(me, humans, lambda: me.over() or me.view["scene"]["round"] >= RELOAD_ROUND)
        assert not me.over(), "the game ended before the reload"
        before = me.view
        me.view = None
        me.page.reload()
        flows.wait_for_table(me)
        assert me.view["you"] == before["you"]
        assert me.view["answered"] >= before["answered"]
        assert me.view["scene"]["round"] >= RELOAD_ROUND

    flows.play(me, humans, lambda: me.summary is not None, answer=click_the_ship)
    assert clicked or squadrons, "no ship was chosen on the table"
    expect(flows.summary_heading(me)).to_be_visible(timeout=flows.STEP_MS)
    final = me.summary
    assert final["finished"]
    assert final["scores"] == [p["score"] for p in me.view["scene"]["players"]]
    scores = me.page.get_by_label("Final score")
    expect(scores).to_contain_text(NAME, timeout=flows.STEP_MS)
    for score in final["scores"]:
        expect(scores).to_contain_text(str(score), timeout=flows.STEP_MS)
    assert not me.leaks, me.leaks


def test_flotilla_and_salvo_fleet_vs_bot(site, new_seat):
    cards = [load_ship_card(i) for i in CLONE_WARS_FLEET]
    assert any(c.flotilla for c in cards) and any("salvo" in c.defense_tokens for c in cards)
    cfg = load_web_config()
    me = new_seat()
    flows.create_game(me, site, cfg, NAME)
    flows.add_bot(me, cfg, BOT)
    flows.build_named_fleet(me, CLONE_WARS_SIDE, [c.name for c in cards])
    expect(flows.deploy_heading(me)).to_be_visible(timeout=flows.STEP_MS)
    flows.place_rest_automatically(me)
    flows.wait_for_table(me)
    mine = sorted(s["card_id"] for s in me.view["scene"]["ships"] if s["owner"] == me.me)
    assert mine == sorted(CLONE_WARS_FLEET)
    flows.play(me, {me.me: me}, lambda: me.summary is not None)
    expect(flows.summary_heading(me)).to_be_visible(timeout=flows.STEP_MS)
    assert me.summary["finished"]
    assert not me.leaks, me.leaks


class SquadronPlayer:
    """Plays the game about squadrons: what is to be seen of them is done by hand in the first round, once each; the
    rest of the game is answered so that squadrons fight."""

    def __init__(self, hand: Hand, pictures: str | None, screen: str) -> None:
        self.hand = hand
        self.seat = hand.seat
        self.pictures, self.screen = pictures, screen
        scene = self.seat.view["scene"]
        self.carrier = next(s["uid"] for s in scene["ships"] if s["card_id"] == CARRIER and s["owner"] == self.seat.me)
        # By where they were put: two to command, two for the Squadron phase.
        mine = [one for one in scene["squadrons"] if one["owner"] == self.seat.me]
        spots = [in_my_frame(self.seat, self.seat.me, at) for at in FIGHTERS_AT]
        self.fighters = [min(mine, key=lambda one: math.dist(one["centre"], spot))["uid"] for spot in spots]
        assert len(set(self.fighters)) == FIGHTERS
        self.done: dict[str, Any] = {}  # what was done by hand, and at which answer (counted from 1)
        self.acting: int | None = None

    def answer(self, seat: flows.Seat) -> bool:
        pending = seat.pending()
        act = {SET_DIAL: self.set_dial, ACTIVATE_SHIP: self.activate_ship, COMMAND_SQUADRON: self.choose_squadron,
               ACTIVATE_SQUADRON: self.choose_squadron, SQUADRON_ACTION: self.act, SQUADRON_MOVE: self.move,
               ATTACK_TARGET: self.target}.get(pending["kind"])
        return act is not None and act(dict(pending["context"]))

    def set_dial(self, context: dict[str, Any]) -> bool:
        if context["ship"] == self.carrier:
            flows.pick(self.seat.wait_to_answer().get_by_role("radio", name="Squadron", exact=True))
        return False  # the first button sets the dial chosen

    def activate_ship(self, context: dict[str, Any]) -> bool:
        ships = offered(self.seat, "ship")
        activate_by_click(self.hand, self.carrier if self.carrier in ships else ships[0])
        return True

    def choose_squadron(self, context: dict[str, Any]) -> bool:
        """The middle of a squadron, clicked on the table, activates it."""
        kind, squadrons = self.seat.pending()["kind"], offered(self.seat, "squadron")
        uid = next((one for one in self.fighters if one in squadrons), squadrons[0])
        if kind == COMMAND_SQUADRON and "suggested" in self.done and self.seat.view["scene"]["round"] == 1:
            no_more = self.seat.wait_to_answer().get_by_role("button", name="No more", exact=False)
            self.seat.answers(no_more.click)  # the others are for the Squadron phase
            return True
        activate_by_click(self.hand, uid)
        assert any(line["kind"] == "squadron_activated" and line["squadron"] == uid for line in self.seat.view["log"])
        self.acting = uid
        self.done.setdefault(kind, self.seat.view["answered"])
        return True

    def act(self, context: dict[str, Any]) -> bool:
        """Attack when it can, else move: the first time by a click on the squadron itself."""
        region = self.seat.wait_to_answer()
        attack = region.get_by_role("button", name="Attack", exact=True)
        move = region.get_by_role("button", name="Move", exact=True)
        if attack.count():
            self.seat.answers(attack.click)
        elif move.count() and "clicked to move" not in self.done:
            self.seat.answers(lambda: self.hand.click_piece(context["squadron"]))
            self.done["clicked to move"] = self.seat.view["answered"]
        elif move.count():
            self.seat.answers(move.click)
        else:
            return False
        return True

    def target(self, context: dict[str, Any]) -> bool:
        """An enemy squadron is attacked by a click on the middle of it."""
        squadrons = offered(self.seat, "squadron")
        if not squadrons:
            return False
        activate_by_click(self.hand, squadrons[0])
        self.done.setdefault("target", self.seat.view["answered"])
        return True

    def move(self, context: dict[str, Any]) -> bool:
        uid, spot = context["squadron"], self.seat.pending()["spot"]
        self.seat.wait_to_answer()
        self.hand.look_at_table()
        start = self.hand.piece(uid)
        self.hand.ghost_stands_at(start)
        assert float(self.hand.page.locator("[data-reach]").get_attribute("r")) == spot["reach_mm"]
        if "dragged up" not in self.done:
            self.drag("dragged up", start, DRAG_UP_MM)
        elif "suggested" not in self.done:
            self.tap_a_suggestion(start)
        elif "dragged down" not in self.done:
            self.drag("dragged down", start, -DRAG_DOWN_MM)
        else:  # towards the enemy, by the buttons
            self.hand.page.get_by_role("button", name="Next suggested spot").click()
            assert self.hand.verdict()[0] == "legal"
            self.confirm(uid, None)
        return True

    def drag(self, what: str, start: Spot, up_mm: float) -> None:
        """Drag the ghost up or down the screen: it ends where the hand does, the page does not scroll, and Confirm
        sends the squadron exactly there."""
        hand, up = self.hand, up_mm if self.seat.me == 0 else -up_mm
        there = (start[0], start[1] + up)
        if hand.finger:
            self.a_finger_beside_the_ghost_scrolls(start, up_mm)
        above, below = hand.scrolled()
        length = up_mm / hand.mm(1)
        assert not hand.finger or (below if length > 0 else above) > 0, "the page could scroll with the finger"
        hand.drag(start, there)
        assert hand.scrolled()[0] == above, "the page scrolled instead of the ghost"
        hand.ghost_stands_at(there)
        state, words = hand.verdict()
        assert state == "legal" and words.startswith("Engaged there with"), (state, words)
        suggested = min(math.dist(there, one) for one in hand.suggestions())
        assert suggested > hand.mm(1), "this is a free spot, not a suggested one"
        if what == "dragged up":
            self.picture("table-move")
        self.done[what] = self.confirm(self.seat.pending()["spot"]["squadron"], there)

    def a_finger_beside_the_ghost_scrolls(self, start: Spot, up_mm: float) -> None:
        """The same drag on the open table scrolls the page and leaves the ghost: this is what the ghost must not do."""
        hand = self.hand
        side = 250.0 if self.seat.me == 0 else -250.0
        up = up_mm if self.seat.me == 0 else -up_mm
        above, _ = hand.scrolled()
        hand.drag((start[0] + side, start[1]), (start[0] + side, start[1] + up))
        hand.page.wait_for_timeout(SCROLL_SETTLES_MS)
        assert hand.scrolled()[0] != above, "a finger's drag scrolls the page"
        hand.ghost_stands_at(start)
        hand.look_at_table()

    def tap_a_suggestion(self, start: Spot) -> None:
        """A click or tap a little beside a suggested spot takes that very spot."""
        hand = self.hand
        spots = hand.suggestions()
        beside = hand.mm(BESIDE_PX)
        alone = [one for one in spots if all(math.dist(one, other) > 2 * beside for other in spots if other != one)
                 and all(math.dist(one, hand.piece(uid)) > 4 * beside + 40 for uid in self.everything())]
        spot = max(alone, key=lambda one: math.dist(one, start))
        hand.click((spot[0] + beside, spot[1]))
        assert hand.verdict()[0] == "legal"
        hand.ghost_stands_at(spot)
        self.done["suggested"] = self.confirm(self.seat.pending()["spot"]["squadron"], spot, exact=True)

    def everything(self) -> list[int]:
        scene = self.seat.view["scene"]
        return [one["uid"] for one in (*scene["ships"], *scene["squadrons"]) if not one["destroyed"]]

    def confirm(self, uid: int, spot: Spot | None, exact: bool = False) -> int:
        """Press Confirm: one message goes, with the spot, and the squadron stands there. Gives the answer's number."""
        before, answered = len(self.seat.sent), self.seat.view["answered"]
        button = self.seat.decision().get_by_role("button", name="Confirm move", exact=True)
        expect(button).to_have_attribute("aria-disabled", "false")
        self.seat.answers(button.click)
        (message,) = [one for one in self.seat.sent[before:] if one["type"] != "preview_spot"]
        sent = (message["x"], message["y"])
        assert message["type"] == "spot"
        assert spot is None or math.dist(sent, spot) <= (0 if exact else self.hand.mm(1)), (sent, spot)
        assert self.hand.piece(uid) == sent, "the squadron is where it was sent"
        return answered + 1

    def picture(self, name: str, full_page: bool = False) -> None:
        if self.pictures:
            path = Path(self.pictures) / f"{name}-{self.screen}.png"
            self.hand.page.screenshot(path=path, full_page=full_page)


@pytest.mark.parametrize("screen", ["wide", "phone"])
def test_a_game_with_squadrons_from_fleet_to_replay(site, new_seat, screen):
    cfg = load_web_config()
    me = new_seat(**(PHONE if screen == "phone" else WIDE))
    page = me.page
    hand = Hand(me, finger=screen == "phone")
    fighter = load_squadron_card(FIGHTER).name

    flows.create_game(me, site, cfg, NAME)
    flows.add_bot(me, cfg, SQUADRON_BOT)
    flows.build_fleet_with_squadrons(
        me, SIDE, [load_ship_card(i).name for i in (CARRIER, ESCORT)], {fighter: FIGHTERS})

    deploy(hand, fighter)
    flows.wait_for_table(me)
    player = SquadronPlayer(hand, os.environ.get(PICTURES_ENV), screen)
    expect(page.locator("[data-squadron-row]")).to_have_count(len(me.view["scene"]["squadrons"]))
    flows.play(me, {me.me: me}, lambda: me.summary is not None, answer=player.answer)

    assert not {"dragged up", "suggested", "dragged down", "clicked to move", COMMAND_SQUADRON,
                ACTIVATE_SQUADRON} - player.done.keys(), player.done
    assert not me.leaks, me.leaks
    expect(flows.summary_heading(me)).to_be_visible(timeout=flows.STEP_MS)
    final = me.summary
    assert final["finished"]
    for label, figures in (("Squadrons lost", final["squadrons_lost"]),
                           ("Points from squadrons", final["points_from_squadrons"])):
        shown = page.locator(f"[data-tile='{label}'] dd")
        assert shown.all_inner_texts() == [str(one) for one in figures], label
    assert page.evaluate(TOO_WIDE) == 0, "the summary is wider than the window"
    player.picture("summary", full_page=True)
    see_the_replay(me, player)


def deploy(hand: Hand, fighter: str) -> None:
    """Setup by hand: the ships, then the fighters two at a time; and a click on what is already placed."""
    page, seat = hand.page, hand.seat
    flows.wait_for_setup(seat)
    expect(flows.turn_line(seat)).to_have_text(MY_TURN, timeout=flows.STEP_MS)
    me = seat.setup["to_place"]
    at = lambda spot: in_my_frame(seat, me, spot)  # noqa: E731
    fault = page.locator("[data-fault]")
    for number, (card, spot) in enumerate(((CARRIER, CARRIER_AT), (ESCORT, ESCORT_AT)), 1):
        place_by_hand(hand, load_ship_card(card).name, "ship", at(spot))
        mine = page.get_by_role("list", name="Your ships").get_by_role("listitem").filter(has_text="Placed")
        expect(mine).to_have_count(number, timeout=flows.STEP_MS)
    expect(flows.turn_line(seat)).to_have_text(MY_TURN, timeout=flows.STEP_MS)

    # Too far from any ship is refused in words, before anything is sent.
    far = at((CARRIER_AT[0], 400.0))
    hand.click(far)
    expect(page.locator("[data-ghost]")).to_have_attribute("data-ghost", "outside")
    expect(fault).to_contain_text("ship")
    # The middle of a placed ship names it and leaves the ghost where it was set.
    hand.click(at(CARRIER_AT))
    expect(page.locator(f"[data-ship='{CARRIER}'] [data-selected]")).to_have_count(1)
    hand.ghost_stands_at(far, CLICK_PX)

    for number, spot in enumerate(FIGHTERS_AT, 1):
        place_by_hand(hand, fighter, "squadron", at(spot))
        if number == len(FIGHTERS_AT):
            break  # the bot may have been waiting only for this, and then the game begins
        rows = page.get_by_role("list", name="Your squadrons").get_by_role("button")
        expect(rows).to_have_count(number, timeout=flows.STEP_MS)
        if number == 1:
            # While the player places, the middle of a placed squadron is a spot like any other: taken, so refused.
            hand.click(at(spot))
            expect(page.locator("[data-ghost]")).to_have_attribute("data-ghost", "outside")
            hand.ghost_stands_at(at(spot), CLICK_PX)
            expect(fault).to_contain_text(fighter)


def see_the_replay(seat: flows.Seat, player: SquadronPlayer) -> None:
    """The replay shows the free spots and the suggested one as what they were, with the way drawn."""
    page = seat.page
    page.get_by_role("button", name="Watch the replay").click()
    slider = page.get_by_role("slider", name="Step of the replay")
    expect(slider).to_be_visible(timeout=flows.STEP_MS)
    for what, sent_to in (("dragged up", "free"), ("suggested", "suggested"), ("dragged down", "free")):
        slider.fill(str(player.done[what]))
        expect(page.locator("[data-step]")).to_contain_text(f"Step {player.done[what] + 1} of")
        told = page.locator("[data-told]")
        expect(told).to_contain_text("moved")
        way = page.locator("[data-sent-to]")
        expect(way).to_have_attribute("data-sent-to", sent_to)
        if sent_to == "free":
            expect(told).to_contain_text("A free spot.")
