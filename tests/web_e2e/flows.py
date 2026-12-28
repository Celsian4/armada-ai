"""The steps of a game in the browser, by the page's own roles and accessible names: create or join a lobby,
build a fleet, deploy, and answer decisions until a condition holds. Shared by the end-to-end tests."""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from typing import Any

from playwright.sync_api import expect

from armada.rules.flow.activation import DIAL_REVEALED
from armada.rules.flow.end import OVER
from armada.rules.flow.ship_phase import PHASE as SHIP_PHASE
from armada.web.app import SOCKET_PATH
from armada.web.config import WebConfig

CORE = "core"  # the play area the tests use: the core set's table
FLEET_SHIPS = 2  # each side's fleet: its catalog's first ship this many times (within the smallest points preset)
MAX_ANSWERS = 5000  # a game that needs more answers than this is stuck
MAX_SETTINGS = 50  # a course decision that needs more joint clicks than this before Move ship opens is stuck
STEP_MS = 30_000  # the longest one page may take to show what it is waiting for (a bot's turn, a placement)
POLL_MS = 50  # how often a wait for a socket message looks at what has arrived

# What the decision panel offers that steers a control and does not answer: the dial's arrows, the speed dial's
# steps, the maneuver tool's joints and what sets a squadron's spot (accessible names, as the page gives them).
NOT_AN_ANSWER = re.compile(r"^(Turn dial to|Joint \d+:|Slower$|Faster$|Move the ghost |Put the ghost back$|"
                           r"(Previous|Next) suggested spot$)")
JOINT = re.compile(r"^Joint \d+:")
LEFT = "more to the left"
# The maneuver tool's line says whether the server has judged the course shown (``data-course-verdict``): while
# it is "checking" no answer about the setting shown has come.
VERDICT = "data-course-verdict"
JUDGED = re.compile(r"^(legal|illegal)$")
SPOT_VERDICT = "data-spot-verdict"  # the same of the spot shown for a squadron; "unchecked": the server never said
SPOT_JUDGED = re.compile(r"^(legal|illegal|unchecked)$")
SQUADRONS_SWITCH = "Squadrons"  # the rules option's name on the home screen


def pick(radio: Any) -> None:
    """Choose a radio button. The pill styling lays its ring over the real (visually hidden) input, which
    Playwright reads as covered; the click reaches the input through its label all the same."""
    radio.check(force=True)


class Seat:
    """One player's page and what its socket has received."""

    def __init__(self, page: Any) -> None:
        self.page = page
        self.ws: Any = None
        self.view: dict[str, Any] | None = None  # the latest game view
        self.first_view: dict[str, Any] | None = None  # the first one: the game as it started
        self.summary: dict[str, Any] | None = None
        self.setup: dict[str, Any] | None = None  # the latest setup view
        self.sent: list[dict[str, Any]] = []  # what the page's socket sent, in order
        self.refusals: list[str] = []
        self.leaks: list[str] = []  # an opponent's dials, as they reached this page
        self._reveals_before: dict[int, int] = {}  # by opponent ship: its reveals logged when it last showed none
        self.page_errors: list[str] = []
        page.set_default_timeout(STEP_MS)
        page.on("websocket", self._socket)
        page.on("pageerror", lambda error: self.page_errors.append(str(error)))

    def _socket(self, ws: Any) -> None:
        if SOCKET_PATH in ws.url:
            self.ws = ws
            ws.on("framereceived", self._frame)
            ws.on("framesent", lambda payload: self.sent.extend(self.messages(payload)))

    @staticmethod
    def messages(payload: str | bytes) -> list[dict[str, Any]]:
        message = json.loads(payload)
        return message if isinstance(message, list) else [message]

    def _frame(self, payload: str | bytes) -> None:
        for message in self.messages(payload):
            if message.get("type") == "game":
                view = message["view"]
                self._check_dials(view)
                self.view = view
                self.first_view = self.first_view or view
            elif message.get("type") == "setup":
                self.setup = message["setup"]
            elif message.get("type") == "summary":
                self.summary = message["summary"]
            elif message.get("type") == "error":
                self.refusals.append(message["message"])

    def _check_dials(self, view: dict[str, Any]) -> None:
        """Record a leak when the view holds an opponent ship's dials, or names its revealed dial before that
        ship's reveal step: a revealed dial is shown only during the ship phase, for a ship not yet activated (or once
        the game is over, for one whose activation its end cut short), and only once the log holds a reveal of that dial
        newer than any it held while the ship showed none."""
        scene = view["scene"]
        reveals: dict[int, list[str]] = {}
        for event in scene["events"]:
            if event["kind"] == DIAL_REVEALED:
                uid, command = event["data"]
                reveals.setdefault(uid, []).append(command)
        for ship in scene["ships"]:
            if ship["owner"] == view["you"]:
                continue
            uid = ship["uid"]
            if ship["dials"] is not None:
                self.leaks.append(f"ship {uid}: {ship['dials']}")
            logged = reveals.get(uid, [])
            if ship["revealed_dial"] is None:
                self._reveals_before[uid] = len(logged)
                continue
            if not (scene["phase"] in (SHIP_PHASE, OVER) and not ship["activated"]
                    and len(logged) > self._reveals_before.get(uid, 0) and logged[-1] == ship["revealed_dial"]):
                self.leaks.append(f"ship {uid}: revealed dial {ship['revealed_dial']!r} before its reveal "
                                  f"(phase {scene['phase']}, activated {ship['activated']}, reveals {logged})")

    # ---- reading the game ----

    @property
    def me(self) -> int:
        assert self.view is not None
        return int(self.view["you"])

    def pending(self) -> dict[str, Any] | None:
        """What the game waits for, as this page was told."""
        assert self.view is not None
        return self.view["scene"]["pending"]

    def pending_player(self) -> int | None:
        pending = self.pending()
        return None if pending is None else int(pending["player"])

    def over(self) -> bool:
        return self.summary is not None or (self.view is not None and bool(self.view["scene"]["game_over"]))

    def _past(self, answered: int) -> Callable[[str | bytes], bool]:
        def moved(payload: str | bytes) -> bool:
            return any(m.get("type") in ("summary", "error") or
                       (m.get("type") == "game" and m["view"]["answered"] > answered) for m in self.messages(payload))
        return moved

    def wait_past(self, answered: int) -> None:
        """Wait until this page hears of an answer after the first ``answered`` (a bot's or the other player's),
        of the game's summary or of a refusal."""
        assert self.view is not None
        refused = len(self.refusals)
        self._wait_until(lambda: self.over() or self.view["answered"] > answered or len(self.refusals) > refused,
                         f"an answer after the first {answered}")

    def wait_for_view(self) -> None:
        """Wait until this page's socket has brought a game view. The page may draw it a moment before Playwright
        tells of the frame that carried it."""
        self._wait_until(lambda: self.view is not None, "a game view")

    def wait_for_setup(self) -> None:
        self._wait_until(lambda: self.setup is not None, "the setup")

    def _wait_until(self, arrived: Callable[[], bool], what: str) -> None:
        """Wait until ``arrived()`` holds of what the socket has brought. It looks at what ``_frame`` has stored
        and not for the next frame: the frame waited for can come in while such a wait is still being set up,
        and then no other follows."""
        deadline = time.monotonic() + STEP_MS / 1000
        while not arrived():
            assert time.monotonic() < deadline, f"the page's socket did not bring {what} in {STEP_MS} ms"
            self.page.wait_for_timeout(POLL_MS)  # lets Playwright hand over the frames

    # ---- the page ----

    def decision(self) -> Any:
        return self.page.get_by_role("region", name="Your decision")

    def answer_first(self, before: Callable[[Seat], None] | None = None) -> None:
        """Answer the page's decision with its first option, through the page's own controls: the first radio
        when none is chosen yet (a command dial), then the first button that answers. On the maneuver tool the
        buttons are read only once the server has judged the course shown; a course it refuses (Move ship
        closed) is bent a joint click at a time, each new setting judged in turn, until the ship can move. A squadron
        that is asked where it goes stays, or goes to the first spot suggested beside a ship: where its ghost starts.
        Joint clicks change the setting and are not answers: this returns once one answer has gone."""
        region = self.wait_to_answer()
        if before is not None:
            before(self)
        if region.get_by_role("radio").count() and not region.get_by_role("radio", checked=True).count():
            pick(region.get_by_role("radio", disabled=False).first)
        for _ in range(MAX_SETTINGS):
            self._wait_for_verdict()
            live = region.get_by_role("button", disabled=False)
            names = [b.get_attribute("aria-label") or b.inner_text().strip() for b in live.all()]
            answers = [i for i, name in enumerate(names) if not NOT_AN_ANSWER.match(name)]
            if answers:
                self.answers(live.nth(answers[0]).click)
                return
            joints = [i for i, name in enumerate(names) if JOINT.match(name)]
            assert joints, f"nothing on the page answers this decision: {names}"
            lefts = [i for i in joints if names[i].endswith(LEFT)]  # bent one way, so a click never undoes one
            self._turn_joint(live.nth((lefts or joints)[0]))
        raise AssertionError(f"Move ship stayed closed after {MAX_SETTINGS} joint clicks")

    def wait_to_answer(self) -> Any:
        """Wait until the page takes answers (each new decision is shut for a moment); its decision."""
        region = self.decision()
        expect(region).to_have_attribute("aria-busy", "false", timeout=STEP_MS)
        return region

    def answers(self, act: Callable[[], object]) -> None:
        """Do ``act``, which answers this page's decision, and wait until the server has taken the answer."""
        assert self.view is not None
        with self.ws.expect_event("framereceived", predicate=self._past(self.view["answered"]), timeout=STEP_MS):
            act()
        assert not self.refusals, f"the server refused an answer: {self.refusals}"

    def _wait_for_verdict(self) -> None:
        """On the maneuver tool, wait until the server has judged the course shown, and so for a squadron's spot (no-op
        on other decisions)."""
        for verdict, judged in ((VERDICT, JUDGED), (SPOT_VERDICT, SPOT_JUDGED)):
            line = self.decision().locator(f"[{verdict}]")
            if line.count():
                expect(line).to_have_attribute(verdict, judged, timeout=STEP_MS)

    def _turn_joint(self, button: Any) -> None:
        """Click a joint's button and wait until the tool shows the new setting (its clicks and its line are drawn
        together, so the line then speaks of the new setting)."""
        clicks = button.locator("xpath=..").locator("[data-clicks]")
        shown = clicks.inner_text()
        button.click()
        expect(clicks).not_to_have_text(shown, timeout=STEP_MS)


def create_game(seat: Seat, site: str, cfg: WebConfig, name: str, timer: str | None = None,
                timer_minutes: float | None = None, squadrons: bool = True) -> str:
    """Create a lobby on the core set's table with the smallest points preset, and with the move timer whose button
    says ``timer`` or one of ``timer_minutes`` typed in (None: none); return its passcode. ``squadrons`` False turns
    their rules option, which is on unless told otherwise, off."""
    page = seat.page
    page.goto(site)
    page.get_by_role("textbox", name="Your name").fill(name)
    pick(page.get_by_role("radio", name=str(min(cfg.points_presets)), exact=True))
    pick(page.get_by_role("radio", name=re.compile("^" + re.escape(cfg.play_area_labels[CORE]))))
    if timer is not None:
        pick(page.get_by_role("group", name="Move timer").get_by_role("radio", name=timer, exact=True))
    if timer_minutes is not None:
        pick(page.get_by_role("group", name="Move timer").get_by_role("radio", name="Custom", exact=True))
        page.get_by_role("spinbutton", name="Minutes for each turn").fill(str(timer_minutes))
    switch = page.get_by_role("checkbox", name=SQUADRONS_SWITCH, exact=True)
    expect(switch).to_be_checked()
    if not squadrons:
        switch.uncheck()
    page.get_by_role("button", name="Create game").click()
    expect(page.get_by_role("heading", name="Game lobby")).to_be_visible(timeout=STEP_MS)
    link = page.get_by_role("textbox", name="Invite link").input_value()
    return link.rsplit("=", 1)[1]


def join_game(seat: Seat, site: str, passcode: str, name: str) -> None:
    page = seat.page
    page.goto(site)
    page.get_by_role("textbox", name="Your name").fill(name)
    page.get_by_role("textbox", name="Passcode").fill(passcode)
    page.get_by_role("button", name="Join game").click()


def add_bot(seat: Seat, cfg: WebConfig, bot: str) -> None:
    page = seat.page
    page.get_by_role("button", name="Fill with a bot").click()
    pick(page.get_by_role("radio", name=cfg.bot_labels[bot], exact=True))
    page.get_by_role("button", name="Add bot").click()


def wait_for_fleet_screen(seat: Seat) -> None:
    expect(seat.page.get_by_role("heading", name="Build your fleet")).to_be_visible(timeout=STEP_MS)


def _catalog_list(seat: Seat) -> Any:
    return seat.page.get_by_role("list", name=re.compile("^Ships of"))


def _ready(seat: Seat) -> None:
    page = seat.page
    expect(page.get_by_role("list", name="What is wrong with your fleet")).to_have_count(0, timeout=STEP_MS)
    page.get_by_role("button", name="Ready", exact=True).click()


def build_fleet(seat: Seat, side: int, ship_name: str | None = None) -> None:
    """Take the ``side``-th side offered, add its first ship ``FLEET_SHIPS`` times, call the first one ``ship_name``
    when that is given, and say Ready."""
    page = seat.page
    wait_for_fleet_screen(seat)
    page.get_by_role("group", name="Your side").get_by_role("button").nth(side).click()
    catalog = _catalog_list(seat)
    # A card's row: a list item with no list of its own (the others are the hulls its cards are grouped under).
    first = catalog.get_by_role("listitem").filter(has_not=page.get_by_role("list")).first
    for count in range(1, FLEET_SHIPS + 1):
        first.get_by_role("button", name=re.compile("^Add .* to fleet$")).click()
        expect(first).to_contain_text(f"{count} in your fleet", timeout=STEP_MS)
    if ship_name is not None:
        page.get_by_role("textbox", name=re.compile("^Name for .* 1$")).fill(ship_name)
    _ready(seat)


def build_named_fleet(seat: Seat, faction: str, names: list[str]) -> None:
    """Take the side ``faction``, add one of each card in ``names`` (by the name the catalog shows), and say Ready."""
    page = seat.page
    wait_for_fleet_screen(seat)
    page.get_by_role("group", name="Your side").get_by_role("button", name=re.compile(re.escape(faction))).click()
    for name in names:
        add = page.get_by_role("button", name=f"Add {name} to fleet", exact=True)
        add.click()
        # The card's row: the list item with the button and no list of its own.
        row = _catalog_list(seat).get_by_role("listitem").filter(has=add).filter(has_not=page.get_by_role("list"))
        expect(row).to_contain_text("1 in your fleet", timeout=STEP_MS)
    _ready(seat)


def build_fleet_with_squadrons(seat: Seat, faction: str, ships: list[str], squadrons: dict[str, int]) -> None:
    """Take the side ``faction``, add one of each ship in ``ships`` and so many of each squadron (all by the names the
    catalog shows; the squadrons are behind a tab of their own), and say Ready."""
    page = seat.page
    wait_for_fleet_screen(seat)
    page.get_by_role("group", name="Your side").get_by_role("button", name=re.compile(re.escape(faction))).click()
    for tab, wanted in (("Ships", dict.fromkeys(ships, 1)), ("Squadrons", squadrons)):
        page.get_by_role("tab", name=tab, exact=True).click()
        for name, count in wanted.items():
            add = page.get_by_role("button", name=f"Add {name} to fleet", exact=True)
            row = page.get_by_role("listitem").filter(has=add).filter(has_not=page.get_by_role("list"))
            for held in range(1, count + 1):
                add.click()
                expect(row).to_contain_text(f"{held} in your fleet", timeout=STEP_MS)
    _ready(seat)


def deploy_heading(seat: Seat) -> Any:
    return seat.page.get_by_role("heading", name="Deploy your fleet")


def wait_for_setup(seat: Seat) -> None:
    """The deployment screen, once the socket has told of it as well."""
    expect(deploy_heading(seat)).to_be_visible(timeout=STEP_MS)
    seat.wait_for_setup()


def turn_line(seat: Seat) -> Any:
    return seat.page.get_by_role("status", name="Turn")


def place_one_by_hand(seat: Seat) -> None:
    """On this page's turn: steer the next ship with the Move buttons (one step out from where the page starts
    it, the middle of the own zone, and one back) and place it there with Place ship."""
    page = seat.page
    moves = page.get_by_role("group", name="Move")
    moves.get_by_role("button", name="Move up").click()
    moves.get_by_role("button", name="Move down").click()
    page.get_by_role("button", name="Place ship").click()
    placed = page.get_by_role("list", name="Your ships").get_by_role("listitem").filter(has_text="Placed")
    expect(placed).to_have_count(1, timeout=STEP_MS)


def place_rest_automatically(seat: Seat) -> None:
    """Let the server place what is left of this page's fleet, which its button calls ships when there is no more."""
    seat.page.get_by_role("button", name=re.compile("^Place (all my ships|my whole fleet) automatically$")).click()


def wait_for_table(seat: Seat) -> None:
    expect(seat.page.get_by_role("heading", name="Game table")).to_be_visible(timeout=STEP_MS)
    seat.wait_for_view()


def ship_tab(seat: Seat, text: str) -> Any:
    """The tabs of the ships whose name on this page has ``text`` in it."""
    return seat.page.get_by_role("tablist", name="Ships").get_by_role("tab", name=re.compile(re.escape(text)))


def log_line(seat: Seat, sentence: str) -> Any:
    """The battle log's lines that say ``sentence``."""
    return seat.page.get_by_role("log", name="Battle log").get_by_role("listitem").filter(has_text=sentence)


def play(observer: Seat, humans: dict[int, Seat], until: Callable[[], bool],
         before: Callable[[Seat], None] | None = None, answer: Callable[[Seat], bool] | None = None) -> int:
    """Answer every decision of the players in ``humans`` (by player number) with its first option, through
    their pages, until ``until()`` holds; a bot's (or anyone's not in ``humans``) is waited for on
    ``observer``'s page. ``before`` looks at a page before each of its answers, and ``answer`` may give the answer
    itself: False leaves it to the first option. Returns the answers given."""
    given = 0
    for _ in range(MAX_ANSWERS):
        if until():
            return given
        assert observer.view is not None
        if observer.over():
            expect(summary_heading(observer)).to_be_visible(timeout=STEP_MS)
            assert until(), "the game ended first"
            return given
        player = observer.pending_player()
        seat = None if player is None else humans.get(player)
        if seat is None:
            observer.wait_past(observer.view["answered"])
            continue
        answered = observer.view["answered"]
        if seat is not observer:
            seat.wait_past(answered - 1)  # its page has heard of the same decision
        if answer is None or not answer(seat):
            seat.answer_first(before)
        given += 1
        observer.wait_past(answered)  # and the observer's of the answer, before whose turn is next is read there
    raise AssertionError(f"no end after {MAX_ANSWERS} answers")


def summary_heading(seat: Seat) -> Any:
    return seat.page.get_by_role("heading", name="After the battle")


def first_to_place(seats: list[Seat]) -> Seat:
    """The page whose turn it is to place the first ship (the server decides who starts)."""
    for seat in seats:
        expect(turn_line(seat)).to_have_text(re.compile(r"^(Your turn|.+ is placing)"), timeout=STEP_MS)
    starts = [seat for seat in seats if turn_line(seat).inner_text().startswith("Your turn")]
    assert len(starts) == 1, "exactly one player places first"
    return starts[0]


def opponent_dials_hidden(seat: Seat) -> bool:
    """Before this page sets a command dial: look at every opponent ship's panel, and check that its stack of
    dials names no command (only a dial its ship has revealed may be named). True when some opponent ship had
    set dials then, so the look was at a real hidden dial."""
    page = seat.page
    commands = re.findall(r'radio "([^"]+)"', seat.decision().get_by_role("group", name="Commands").aria_snapshot())
    assert commands, "the command dial names its commands"
    theirs = page.get_by_role("tablist", name="Ships").get_by_role("tab", name=re.compile("^(?!You: )"))
    set_dials = False
    for tab in theirs.all():
        tab.click()
        panel = page.get_by_role("tabpanel", name=tab.get_attribute("aria-label") or tab.inner_text())
        expect(panel).to_be_visible(timeout=STEP_MS)
        text = panel.inner_text()
        if "Command dials" not in text:
            continue  # a destroyed ship has no dials
        dials = text.split("Command dials", 1)[1]
        for command in commands:
            dials = dials.replace(f"Revealed: {command}", "")
        assert not [c for c in commands if c in dials], f"an opponent's hidden dial shows on the page: {dials!r}"
        stack = panel.get_by_role("list", name="Command dial stack").get_by_role("listitem")
        for item in stack.all():
            expect(item).to_have_text("Face-down dial", timeout=STEP_MS)
        set_dials = set_dials or stack.count() > 0
    return set_dials
