"""A hand on the table in the browser: real mouse events or, on a phone's screen, a real finger's.

The other flows answer with the page's buttons. This one points at the table, by places in its own millimetres, so that
it finds what no test without a layout can: a ship or squadron that takes no click on its body, a drag that scrolls the
page instead, a spot that lands beside the pointer. Nothing here is forced: an event goes to whatever lies there.
"""

from __future__ import annotations

import math
import re
import time
from typing import Any

from playwright.sync_api import expect

from tests.web_e2e.flows import POLL_MS, SPOT_JUDGED, SPOT_VERDICT, STEP_MS, Seat

WIDE = {"viewport": {"width": 1280, "height": 800}, "device_scale_factor": 2}
PHONE = {"viewport": {"width": 390, "height": 844}, "device_scale_factor": 2, "is_mobile": True, "has_touch": True}

DRAG_STEPS = 12  # the moves a drag is made of
DRAG_STEP_MS = 16  # and the time between two of them: a hand is not infinitely fast
CLICK_PX = 2  # how near a click lands: the browser counts it in whole pixels, and a tap's downwards from a fraction
EXPECT_S = 5  # how long the page may take to draw what a hand did

TO_SCREEN = """(table, [x, y]) => {
  const at = new DOMPoint(x, y).matrixTransform(table.getScreenCTM())
  return [at.x, at.y]
}"""
TO_TABLE = """(table, [x, y]) => {
  const at = new DOMPoint(x, y).matrixTransform(table.getScreenCTM().inverse())
  return [at.x, at.y]
}"""
# Scrolls the page, where it scrolls, until the table's middle is in the middle of the window.
TABLE_INTO_VIEW = """table => {
  const box = table.ownerSVGElement.getBoundingClientRect()
  window.scrollBy(0, box.top + box.height / 2 - window.innerHeight / 2)
}"""
# How far the page has scrolled, and could still.
SCROLL = "() => [window.scrollY, document.documentElement.scrollHeight - window.innerHeight - window.scrollY]"

MY_TURN = re.compile(r"^Your turn")

Spot = tuple[float, float]


class Hand:
    def __init__(self, seat: Seat, finger: bool) -> None:
        self.seat = seat
        self.page = seat.page
        self.finger = finger
        self.touch = self.page.context.new_cdp_session(self.page) if finger else None

    # ---- where things are ----

    @property
    def table(self) -> Any:
        return self.page.locator("[data-table]")

    def on_screen(self, spot: Spot) -> Spot:
        """Where a spot of the table (mm) is in the window, to the whole pixel, as a mouse points; it must be in
        sight."""
        x, y = (round(at) for at in self.table.evaluate(TO_SCREEN, list(spot)))
        size = self.page.viewport_size
        assert 0 <= x < size["width"] and 0 <= y < size["height"], f"{spot} is out of sight, at {x}, {y}"
        return x, y

    def look_at_table(self) -> None:
        self.table.evaluate(TABLE_INTO_VIEW)

    def scrolled(self) -> tuple[float, float]:
        """How far the page has scrolled down, and how far it still could."""
        above, below = self.page.evaluate(SCROLL)
        return above, below

    def ghost(self) -> Spot:
        """The middle of a squadron's ghost, as its base is drawn (mm)."""
        box = self.page.locator("[data-ghost] circle.base").bounding_box()
        middle = [box["x"] + box["width"] / 2, box["y"] + box["height"] / 2]
        x, y = self.table.evaluate(TO_TABLE, middle)
        return x, y

    def ghost_stands_at(self, spot: Spot, within_px: int = 1) -> None:
        """The ghost is drawn at ``spot``, or as soon as the page has taken the hand's last act."""
        deadline = time.monotonic() + EXPECT_S
        while math.dist(self.ghost(), spot) > self.mm(within_px):
            assert time.monotonic() < deadline, f"the ghost is at {self.ghost()} and not at {spot}"
            self.page.wait_for_timeout(POLL_MS)

    def mm(self, pixels: float) -> float:
        """How much of the table so many pixels of the window are."""
        (x0, y0), (x1, y1) = (self.table.evaluate(TO_TABLE, [at, 0]) for at in (0, pixels))
        return math.hypot(x1 - x0, y1 - y0)

    # ---- what a hand does ----

    def click(self, spot: Spot) -> None:
        """A click, or a tap, on a spot of the table."""
        self.look_at_table()
        x, y = self.on_screen(spot)
        if self.finger:
            self.page.touchscreen.tap(x, y)
        else:
            self.page.mouse.click(x, y)

    def drag(self, start: Spot, end: Spot) -> None:
        """Press at ``start``, move to ``end`` and let go there."""
        (x0, y0), (x1, y1) = self.on_screen(start), self.on_screen(end)
        way = [(x0 + (x1 - x0) * i / DRAG_STEPS, y0 + (y1 - y0) * i / DRAG_STEPS) for i in range(1, DRAG_STEPS + 1)]
        self._press(x0, y0)
        for x, y in way:
            self.page.wait_for_timeout(DRAG_STEP_MS)
            self._move(x, y)
        self.page.wait_for_timeout(DRAG_STEP_MS)
        self._let_go()

    def _press(self, x: float, y: float) -> None:
        if self.touch is not None:
            self.touch.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
        else:
            self.page.mouse.move(x, y)
            self.page.mouse.down()

    def _move(self, x: float, y: float) -> None:
        if self.touch is not None:
            self.touch.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x, "y": y}]})
        else:
            self.page.mouse.move(x, y)

    def _let_go(self) -> None:
        if self.touch is not None:
            self.touch.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
        else:
            self.page.mouse.up()

    # ---- the pieces ----

    def piece(self, uid: int) -> Spot:
        """The middle of a ship's or a squadron's base in the game."""
        scene = self.seat.view["scene"]
        for ship in scene["ships"]:
            if ship["uid"] == uid:
                return tuple(sum(corner[i] for corner in ship["base"]) / len(ship["base"]) for i in (0, 1))
        return tuple(next(one["centre"] for one in scene["squadrons"] if one["uid"] == uid))

    def click_piece(self, uid: int) -> None:
        self.click(self.piece(uid))

    # ---- a squadron's spot ----

    def verdict(self) -> tuple[str, str]:
        """What the page says of the spot the ghost is at, once the server has judged it: the verdict and the words."""
        line = self.seat.decision().locator(f"[{SPOT_VERDICT}]")
        expect(line).to_have_attribute(SPOT_VERDICT, SPOT_JUDGED, timeout=STEP_MS)
        return line.get_attribute(SPOT_VERDICT), line.inner_text()

    def suggestions(self) -> list[Spot]:
        """The suggested spots drawn on the table."""
        dots = self.page.locator("[data-suggestion]").evaluate_all("all => all.map(dot => dot.getAttribute('d'))")
        return [tuple(float(v) for v in d[1:].split("h")[0].split()) for d in dots]


def in_my_frame(seat: Seat, me: int, spot: Spot) -> Spot:
    """The place on the table of a spot counted from the left corner of player ``me``'s own edge, as they see it."""
    area = seat.setup["play_area"]
    return spot if me == 0 else (area["width_mm"] - spot[0], area["depth_mm"] - spot[1])


def place_by_hand(hand: Hand, name: str, kind: str, spot: Spot) -> None:
    """In setup, on this page's turn: choose the piece called ``name`` in the tray, point at ``spot`` and place it with
    the button for a ``kind`` ("ship" or "squadron")."""
    page = hand.page
    turn = page.get_by_role("status", name="Turn")
    expect(turn).to_have_text(MY_TURN, timeout=STEP_MS)
    page.get_by_role("group", name="What to place").get_by_role("button", name=name).click()
    hand.click(spot)
    expect(page.locator("[data-ghost]")).to_have_attribute("data-ghost", "inside", timeout=STEP_MS)
    expect(page.locator("[data-fault]")).to_have_text("")
    if kind == "squadron":
        hand.ghost_stands_at(spot, CLICK_PX)
    page.get_by_role("button", name=f"Place {kind}", exact=True).click()
