"""A named ship and the move timer in two browsers.

The host names a ship and chooses a short timer (a server with settings of its own); after setup both players see
the ship by its name, and a clock left to run out moves the game on, which both logs tell. The other tests measure
the page: that the clocks fit into the table's top row, and that the longest name without a blank fits on a phone,
where the line for a time that ran out takes no room while it is empty.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest

pytest.importorskip("playwright")
from playwright.sync_api import expect

from armada.web.config import load_web_config
from tests.web_e2e import flows
from tests.web_e2e.conftest import changed_config, serve

pytestmark = pytest.mark.e2e

HOST, GUEST = "Ada", "Grace"
SHIP_NAME = "Old Reliable"
SHORT_TIMER_S = 8  # time enough to see the clocks run, and soon over
# A short and a long name beside the clocks: each player sees "You" and the other's.
SHORT_NAME, LONG_NAME = "Bo", "Wilhelmina Featherstone"
LONG_TIMER = "5 min"  # the button of a timer that does not run out during a test
BAR_WIDTHS = (961, 1000, 1100, 1280)  # from the narrowest window with everything in one row (config.ts)
BAR_HEIGHT = 800
PHONE = {"width": 360, "height": 740}
WIDEST_LETTER = "W"
# How far the page is wider than the window it is laid out for.
TOO_WIDE = "() => document.documentElement.scrollWidth - document.documentElement.clientWidth"
# The first thing to see in the decision column, and how far below the column's top it is.
FIRST_IN_COLUMN = """decision => {
  const column = decision.parentElement
  const first = [...column.children].find(one => one.textContent.trim())
  return [first === decision, first.getBoundingClientRect().top - column.getBoundingClientRect().top]
}"""
# What of the row's parts can be seen: the text of each (cut off where an element around it cuts it off), its
# buttons and its marks; and which of two different parts lie over each other, or past the row's end.
COLLISIONS = """bar => {
  const seen = (box, from) => {
    let {left, right, top, bottom} = box
    for (let el = from; el && el !== bar; el = el.parentElement)
      if (getComputedStyle(el).overflowX !== 'visible') {
        const cut = el.getBoundingClientRect()
        left = Math.max(left, cut.left); right = Math.min(right, cut.right)
      }
    return {left, right, top, bottom}
  }
  const parts = [...bar.children].flatMap((part, index) => {
    const boxes = [...part.querySelectorAll('button, svg')].map(el => [el.getBoundingClientRect(), el, el.tagName])
    const texts = document.createTreeWalker(part, NodeFilter.SHOW_TEXT)
    for (let node; (node = texts.nextNode());) {
      if (!node.data.trim() || node.parentElement.closest('.visually-hidden')) continue
      const range = document.createRange()
      range.selectNodeContents(node)
      for (const box of range.getClientRects()) boxes.push([box, node.parentElement, node.data.trim()])
    }
    return boxes.map(([box, el, what]) => ({index, what, ...seen(box, el)})).filter(one => one.right > one.left)
  })
  const end = bar.getBoundingClientRect().right
  const over = parts.filter(one => one.right > end + 0.5).map(one => `${one.what} is past the end`)
  for (const a of parts) for (const b of parts)
    if (a.index < b.index && Math.min(a.right, b.right) - Math.max(a.left, b.left) > 0.5
        && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 0.5)
      over.push(`${a.what} lies ${Math.round(Math.min(a.right, b.right) - Math.max(a.left, b.left))} px over ${b.what}`)
  return over
}"""


def to_the_table(host: flows.Seat, guest: flows.Seat) -> None:
    """From the deployment screen: place every ship automatically, and wait for the table."""
    for seat in (host, guest):
        expect(flows.deploy_heading(seat)).to_be_visible(timeout=flows.STEP_MS)
    first = flows.first_to_place([host, guest])
    for seat in (first, guest if first is host else host):
        flows.place_rest_automatically(seat)
    for seat in (host, guest):
        flows.wait_for_table(seat)


@pytest.fixture
def quick_site(built_page, tmp_path) -> Iterator[str]:
    """A server that offers a timer of ``SHORT_TIMER_S``, shorter than the real settings allow."""
    config = changed_config(tmp_path / "web.toml", move_timer_presets_s=[SHORT_TIMER_S], move_timer_min_s=SHORT_TIMER_S)
    with serve(tmp_path / "data", "--config", str(config)) as address:
        yield address


def test_a_named_ship_and_a_clock_that_runs_out(quick_site, new_seat):
    cfg = load_web_config()
    host, guest = new_seat(), new_seat()
    passcode = flows.create_game(host, quick_site, cfg, HOST, timer=f"{SHORT_TIMER_S} s")
    flows.join_game(guest, quick_site, passcode, GUEST)
    flows.build_fleet(host, 0, ship_name=SHIP_NAME)
    expect(guest.page.get_by_text("Ready: 2 ships")).to_be_visible(timeout=flows.STEP_MS)
    expect(guest.page.get_by_text(SHIP_NAME)).to_have_count(0)  # hidden like the rest of the fleet until setup
    flows.build_fleet(guest, 1)
    to_the_table(host, guest)
    for seat in (host, guest):
        expect(flows.ship_tab(seat, SHIP_NAME)).to_have_count(1, timeout=flows.STEP_MS)

    # Who is asked first, from the first view each got: by now that player's time may already have run out.
    seats = {host.me: (host, HOST), guest.me: (guest, GUEST)}
    first = host.first_view["scene"]["pending"]["player"]
    (slow, slow_name), (other, _) = seats[first], seats[1 - first]
    asked = slow.first_view["scene"]["pending"]
    # Nobody answers: the clock of the player who is asked runs out, and the server answers for them.
    expect(flows.log_line(slow, "Your time ran out.")).to_have_count(1, timeout=flows.STEP_MS)
    expect(flows.log_line(other, f"{slow_name}'s time ran out.")).to_have_count(1, timeout=flows.STEP_MS)
    expect(other.decision()).to_be_visible(timeout=flows.STEP_MS)  # the game has gone on to the other player
    expect(slow.decision()).to_have_count(0, timeout=flows.STEP_MS)
    mine = [ship for ship in slow.view["scene"]["ships"] if ship["owner"] == slow.me]
    assert asked["kind"] == "set_dial" and all(ship["dials"] for ship in mine), "dials were set for all their ships"
    assert not slow.refusals and not other.refusals
    # The other player's own clock was full when they were asked: they can answer, and the log says nothing of them.
    other.answer_first()
    expect(flows.log_line(other, "Your time ran out.")).to_have_count(0)


def test_nothing_in_the_top_row_lies_over_the_clocks(site, new_seat):
    cfg = load_web_config()
    host, guest = new_seat(), new_seat()
    passcode = flows.create_game(host, site, cfg, SHORT_NAME, timer=LONG_TIMER)
    flows.join_game(guest, site, passcode, LONG_NAME)
    flows.build_fleet(host, 0)
    flows.build_fleet(guest, 1)
    to_the_table(host, guest)

    found = []
    for seat in (host, guest):
        page = seat.page
        bar = page.locator("header", has=page.get_by_role("heading", name="Game table"))
        clocks = page.get_by_role("list", name="Move timer")
        expect(clocks.get_by_role("timer")).to_have_count(2, timeout=flows.STEP_MS)
        for asking in (False, True):
            if asking:
                page.get_by_role("button", name="Leave game").click()
                expect(page.get_by_text("Leave the game?")).to_be_visible(timeout=flows.STEP_MS)
            for width in BAR_WIDTHS:
                page.set_viewport_size({"width": width, "height": BAR_HEIGHT})
                over = bar.evaluate(COLLISIONS)
                found += [f"{width} px, {'asking' if asking else 'not asking'}: {one}" for one in over]
    assert not found, "\n".join(found)


def test_the_longest_name_fits_on_a_phone(site, new_seat):
    cfg = load_web_config()
    name = WIDEST_LETTER * cfg.ship_name_max_chars  # nowhere to break it
    host, guest = seats = new_seat(), new_seat()
    for seat in seats:
        seat.page.set_viewport_size(PHONE)
    passcode = flows.create_game(host, site, cfg, HOST, timer=LONG_TIMER)
    flows.join_game(guest, site, passcode, GUEST)
    for side, seat in enumerate(seats):
        flows.build_fleet(seat, side, ship_name=name)
    for seat in seats:  # one of them is asked to place the ship, the other told who places it
        expect(flows.turn_line(seat)).to_contain_text(name, timeout=flows.STEP_MS)
        assert seat.page.evaluate(TOO_WIDE) == 0, "the page is too wide while the ships are placed"
    to_the_table(host, guest)

    for seat in seats:
        named = flows.ship_tab(seat, name)
        expect(named).to_have_count(2, timeout=flows.STEP_MS)
        for tab in named.all():
            tab.click()
            expect(seat.page.get_by_role("tabpanel").get_by_role("heading", name=name)).to_be_visible()
            assert seat.page.evaluate(TOO_WIDE) == 0, "the page is too wide at the table"
    asked = seats[0] if seats[0].decision().count() else seats[1]
    assert asked.decision().evaluate(FIRST_IN_COLUMN) == [True, 0], "an empty line takes room above the decision"

    # The largest a name gets in a decision: on the button of the ship chosen in the tabs.
    by_player = {seat.me: seat for seat in seats}
    flows.play(host, by_player, until=lambda: host.view["scene"]["pending"]["kind"] == "activate_ship")
    asked = by_player[host.pending_player()]
    flows.ship_tab(asked, name).first.click()
    expect(asked.decision().get_by_role("button", name=f"Activate {name}")).to_be_visible(timeout=flows.STEP_MS)
    assert asked.page.evaluate(TOO_WIDE) == 0, "the page is too wide while a ship is chosen"
