"""The game room: one live game on the server, as each player may see it.

A room holds the true game and never hands it out to a browser. ``view(player)`` is built from
``game_scene(game, player)``, which reads only ``observe(game, player)``: the opponent's unrevealed dials, the
identity of face-down damage cards and the deck order are not in it. Its ``log`` is the player's own too
(``armada.view.log``): every line is read off two successive observations of that player, so a reloaded room,
which applies the record's answers again, tells the same log. Legality is the engine's: an answer is the
index of an offered option, a course is looked up among the offered courses, a spot for a squadron is judged by the
step that asks for one, and everything else is refused with a ``RoomError`` whose message is a whole sentence for the
player, capital and full stop included (the page shows it as it is). The values of ``answer``, ``answer_course``,
``answer_spot`` and the previews come from a browser, so any value of any type is either accepted or refused with a
``RoomError``. A browser writes 400.0 as 400, so a spot's whole numbers are made floats here: the rules and the record
know only floats.

The names players gave their ships are the lobby's, by uid: the game and its record know nothing of them, so whoever
makes a room gives it the names (``names``), also when it is made again from a record.

The game runs with ``auto_single=False``, so its history is the record's answer list. After every answer the room
takes the steps nobody chooses, as the display's ``Session`` does in live play: chance is sampled with the game's
own rng, and a decision with a single option is answered with it, unless it is open (it takes answers it does not
list). So a room is always either over or waiting on a real choice, a decision with more than one option or an open
one, a person's (``waiting_on``) or a bot's (``bot_to_move``).

Time: a room has no clock. It says when a turn starts (``turn``), and whoever keeps the time calls ``time_out`` for a
person whose time is up: everything the game has for them in that turn is then answered with as little as the rules
allow (``armada.web.inaction``). Those answers are ordinary answers of the record. The log's line that a player's
time ran out is not in it, so the number of answers there were at each line is kept beside it (``timeouts``) and,
like the names, given back when the room is made again from the record.

Play only goes forward: there is no rewind. ``answered`` (the number of answers so far, forced ones and chance
included) names the pending decision; an answer sent for another count is stale and refused, which is how a
double click or a second tab is told from a real answer.

Reloading: ``from_record`` re-applies the recorded answers and chance outcomes, so the position is exact, but the
rng state the original game had there is not kept in a record. As ``Session`` does for a loaded record that
continues live, the room then reseeds the game's rng from the seed and the number of answers in the record
(``random.Random(f"{seed}:{answers}")``). The dice after a reload therefore differ from the ones the original
room would have rolled, but depend only on the seed and where the record ended: loading the same record twice
gives the same game. Bots are rebuilt as at the start, with ``make_seat(name, seed, player)`` and ``begin_game``.

Threads: a room has no locks. Its methods must be called one at a time; the hub guarantees that for each room.
With that, ``bot_move`` (which may take long) is safe to call from a worker thread.
"""

from __future__ import annotations

import math
import random
from collections.abc import Collection, Hashable, Mapping, Sequence
from typing import Any

from armada.engine.game import Game
from armada.engine.records import (INLINE_SCENARIO, GameRecord, check_record_data, make_record,
                                   record_ruleset)
from armada.engine.setup import new_game
from armada.engine.steps import Chance, Decision
from armada.rules.compiler import CompiledRuleset
from armada.rules.flow.maneuver import COURSE
from armada.rules.flow.ship_phase import ACTIVATE_SHIP
from armada.rules.flow.squadron_phase import ACTIVATE_SQUADRON
from armada.rules.spots import (LEAVES_NO_ROOM, NOT_A_SPOT, NOT_TOUCHING, OFF_TABLE, OVERLAPS_SHIP, OVERLAPS_SQUADRON,
                                TOO_FAR, Spot, spot_payload)
from armada.scenarios.scenario import Scenario, scenario_from_text
from armada.seats.base import Seat
from armada.seats.registry import HUMAN, make_seat
from armada.view import moves, spots
from armada.view.log import TIME_RAN_OUT, PublicLog
from armada.view.scene import CourseEntry, game_scene
from armada.web.inaction import inaction

# Every refusal is a whole sentence: the page shows it as it is.
GAME_OVER = "The game is over."
ALREADY_ANSWERED = "That decision has already been answered."
NOT_YOUR_DECISION = "It is not your decision."
BOT_SEAT = "That seat is played by a bot."
NO_SUCH_PLAYER = "There is no such player."
NO_SUCH_OPTION = "That is not one of the options."
NO_COURSE_ASKED = "No course is being asked for."
BAD_COURSE = "A course is a list of whole numbers and a side."
NOT_A_BOT_DECISION = "No bot has a decision to make."
# Why a course is refused, by the reason ``moves.preview`` gives for it. ``moves.preview`` keeps its short
# reasons, which the dev display shows; the room's own ``preview`` and a refused answer give these sentences.
COURSE_REFUSALS = {
    moves.WRONG_JOINTS: "A course needs one setting for each joint the ship's speed uses.",
    moves.BEYOND_CHART: "That course turns further than the ship's speed chart allows.",
    moves.TOOL_OVERLAPS: "The maneuver tool would overlap the ship's final position on this side.",
    moves.NOT_OFFERED: "That is not a course this ship can take.",
}
NO_SPOT_ASKED = "You are not being asked where to put a squadron."
# Why a spot is refused, by the reason the rules give for it.
SPOT_REFUSALS = {
    NOT_A_SPOT: "A spot is two numbers, the place on the table of the middle of the squadron's base.",
    OFF_TABLE: "The whole of the squadron's base must be on the table.",
    TOO_FAR: "That is farther than the squadron can move.",
    OVERLAPS_SHIP: "The squadron's base would overlap a ship there.",
    OVERLAPS_SQUADRON: "The squadron's base would overlap another squadron there.",
    NOT_TOUCHING: "The squadron must touch the ship that moved over it or, with no room there, a squadron beside that "
                  "ship; with no room there either, only the nearest free place will do.",
    LEAVES_NO_ROOM: "There the squadron would take the room beside the ship that another one still needs.",
}

SCENARIO_NAME = "the room's scenario"  # names the scenario text in errors about it


class RoomError(Exception):
    """A request the room refuses; the message is a plain sentence for the player."""


class GameRoom:
    def __init__(self, compiled: CompiledRuleset, scenario: Scenario, scenario_text: str, seed: int,
                 seats: Sequence[str], *, names: Mapping[int, str] | None = None, timeouts: Collection[int] = (),
                 _recorded: Sequence[Hashable] = ()) -> None:
        """A new game. ``scenario_text`` is ``scenario`` as scenario file text, kept beside the record; ``names``
        are the named ships' names by uid. ``timeouts`` are those of the game ``_recorded`` is the answers of; one
        at an answer the room did not wait for a person to give is ignored."""
        if len(seats) != len(scenario.fleets):
            raise ValueError(f"the scenario needs {len(scenario.fleets)} seats, got {len(seats)}")
        self._compiled = compiled
        self._scenario_text = scenario_text
        self._seed = seed
        self._seats: tuple[str, ...] = tuple(seats)
        self._names = dict(names or {})
        self._game = new_game(compiled, scenario, seed, auto_single=False)
        self._game.current()  # run setup up to the first ask
        self._last_course: CourseEntry | None = None
        self._turn = 0
        self._turn_round: int | None = None  # the round of the last turn that started
        self._out_of_time: set[int] = set()  # the players whose time ran out in this turn
        self._timeouts: list[int] = []
        self._log = PublicLog(self._game)
        self._bots = self._build_bots()
        self._note_turn()
        for answer in _recorded:
            asked = self._game.current()
            if asked is None:
                raise ValueError("the game is over before the record ends")
            if self.answered in timeouts and self._is_persons_choice(asked):
                self._note_timeout(asked.player)
            self._apply(answer)
        if _recorded:
            self._game.state.rng.setstate(random.Random(f"{seed}:{len(_recorded)}").getstate())
        self._settle()

    @classmethod
    def from_record(cls, record: GameRecord, scenario_text: str,
                    names: Mapping[int, str] | None = None, timeouts: Collection[int] = ()) -> GameRoom:
        """The room of ``record``, ready to go on (see the module docstring for the dice after a reload).

        ``scenario_text`` is the scenario kept beside the record, ``names`` the named ships' names by uid and
        ``timeouts`` the saved room's; one at an answer that was not a person's choice is ignored. ValueError
        when the ruleset or the ship data has changed since the record was made, when the record has no seats or when
        its answers do not fit the game.
        """
        compiled = record_ruleset(record)
        if record.seats is None:
            raise ValueError("the record does not say who played")
        scenario = scenario_from_text(scenario_text, SCENARIO_NAME)
        check_record_data(record, scenario.card_ids(), scenario.squadron_ids())
        return cls(compiled, scenario, scenario_text, record.seed, record.seats, names=names,
                   timeouts=timeouts, _recorded=record.answers)

    def _build_bots(self) -> tuple[Seat | None, ...]:
        bots = []
        for player, name in enumerate(self._seats):
            seat = make_seat(name, self._seed, player)
            if seat is not None and hasattr(seat, "begin_game"):
                seat.begin_game(self._game.ctx, player)
            bots.append(seat)
        return tuple(bots)

    # ---- what the hub reads ----

    @property
    def game(self) -> Game:
        """The true game, hidden information included: for the server only, never sent to a browser."""
        return self._game

    @property
    def seats(self) -> tuple[str, ...]:
        return self._seats

    @property
    def names(self) -> Mapping[int, str]:
        """The names players gave their ships, by uid; an unnamed ship is not in it."""
        return self._names

    @property
    def scenario_text(self) -> str:
        return self._scenario_text

    @property
    def over(self) -> bool:
        return self._game.is_over()

    @property
    def waiting_on(self) -> int | None:
        """The player who must answer (a person or a bot), or None when the game is over."""
        p = self._game.current()
        return p.player if isinstance(p, Decision) else None

    @property
    def bot_to_move(self) -> bool:
        player = self.waiting_on
        return player is not None and self._bots[player] is not None

    @property
    def answered(self) -> int:
        """The number of answers so far; it names the pending decision."""
        return len(self._game.state.history)

    @property
    def turn(self) -> int:
        """How many turns have started. One starts with every round, at its command phase, and one whenever a player
        is asked which ship to activate, or in the Squadron phase which squadron is the first of their turn, also when
        the room answers that itself because there is only one."""
        return self._turn

    @property
    def timeouts(self) -> tuple[int, ...]:
        """How many answers there were each time a player's time ran out: the index in the record of the first answer
        given for them."""
        return tuple(self._timeouts)

    def view(self, player: int, log_from: int = 0) -> dict[str, Any]:
        """What ``player`` may see, as plain JSON: nothing in it is hidden from them.

        ``scene`` is ``game_scene`` for the player with everything the game table reads (``table``), the last
        course answered as its trace; ``log`` is what has happened, as the player may know it, oldest first, from
        line ``log_from`` of the whole log on, and ``log_from`` says which line that is: the lines a reader has
        not had yet, so that a view costs the same late in a game as early. A ``log_from`` that is not a line of
        this game's log (it is past its end) gives the whole log, from 0. ``course`` (the limits of the maneuver
        tool) is there only while the pending course decision is this player's.
        """
        self._check_player(player)
        if not _is_int(log_from) or not 0 <= log_from <= self._log.length(player):
            log_from = 0
        out: dict[str, Any] = {
            "scene": game_scene(self._game, player, self._last_course, table=True, names=self._names),
            "log": self._log.entries(player, log_from), "log_from": log_from,
            "answered": self.answered, "seats": list(self._seats), "you": player,
        }
        if self._course_pending_for(player):
            out["course"] = moves.course_limits(self._game)
        return out

    def record(self) -> GameRecord:
        """The game so far, with the seats; its scenario is inline (the text travels beside the record)."""
        return make_record(self._game, self._compiled, INLINE_SCENARIO, self._seed, self._seats)

    # ---- answers from a browser ----

    def answer(self, player: int, option_index: int, expected_answers: int) -> None:
        """``player`` picks option ``option_index`` of the decision they saw at ``expected_answers`` answers."""
        decision = self._decision_of(player, expected_answers)
        if not _is_int(option_index) or not 0 <= option_index < len(decision.options):
            raise RoomError(NO_SUCH_OPTION)
        self._answer(decision.options[option_index].payload)

    def answer_course(self, player: int, clicks: Sequence[int], side: str | None, expected_answers: int) -> None:
        """``player`` sets the maneuver tool; refused with the preview's reason when the course is not offered."""
        decision = self._decision_of(player, expected_answers)
        if decision.kind != COURSE:
            raise RoomError(NO_COURSE_ASKED)
        payload = moves.course_payload(_course(clicks, side), side)
        if not any(o.payload == payload for o in decision.options):
            reason = moves.preview(self._game, clicks, side)["reason"]
            raise RoomError(COURSE_REFUSALS.get(reason, COURSE_REFUSALS[moves.NOT_OFFERED]))
        self._answer(payload)

    def preview(self, player: int, clicks: Sequence[int], side: str | None) -> dict[str, Any]:
        """``moves.preview`` of a course, for the player whose course decision is pending; changes nothing.

        Its ``actual`` is where the engine would leave the ship, which the player is about to see anyway. Its
        ``reason``, when the course is not legal, is the whole sentence a refused answer of that course gets.
        """
        self._check_player(player)
        if not self._course_pending_for(player):
            raise RoomError(NO_COURSE_ASKED)
        result = moves.preview(self._game, _course(clicks, side), side)
        if result["reason"] is not None:
            result["reason"] = COURSE_REFUSALS.get(result["reason"], COURSE_REFUSALS[moves.NOT_OFFERED])
        return result

    def answer_spot(self, player: int, x: float, y: float, expected_answers: int) -> None:
        """``player`` puts the squadron they are asked about at (x, y), a suggested spot or any other legal one;
        refused with the reason when it is not legal."""
        decision = self._decision_of(player, expected_answers)
        if not decision.open:
            raise RoomError(NO_SPOT_ASKED)
        spot = _spot(x, y)
        reason = spots.preview_spot(self._game, *spot)["reason"]
        if reason is not None:
            raise RoomError(SPOT_REFUSALS[reason])
        self._answer(spot_payload(spot))

    def preview_spot(self, player: int, x: float, y: float) -> dict[str, Any]:
        """``spots.preview_spot`` of a spot, for the player who is being asked for one; changes nothing. Its
        ``reason``, when the spot is not legal, is the whole sentence a refused answer of that spot gets."""
        self._check_player(player)
        asked = self._game.current()
        if not isinstance(asked, Decision) or not asked.open or asked.player != player:
            raise RoomError(NO_SPOT_ASKED)
        result = spots.preview_spot(self._game, *_spot(x, y))
        if result["reason"] is not None:
            result["reason"] = SPOT_REFUSALS[result["reason"]]
        return result

    def bot_move(self) -> None:
        """Ask the bot whose decision is pending and apply its answer.

        The bot may think for a long time: the hub calls this off the event loop, and calls nothing else on the
        room until it returns.
        """
        p = self._game.current()
        if not isinstance(p, Decision) or self._bots[p.player] is None:
            raise RoomError(NOT_A_BOT_DECISION)
        seat = self._bots[p.player]
        assert seat is not None
        self._answer(seat.choose(self._game.observe(p.player), p))

    # ---- time ----

    def time_out(self, player: int, timeout_dial: str) -> None:
        """``player``'s time is up: answer everything the game asks them now, one decision after another, until it
        asks someone else or a new turn starts (``inaction`` says with what; ``timeout_dial`` is the command dial
        they set). When the game comes back to them in the same turn, call this again: it answers, and the log,
        which tells once a turn that their time ran out, gets no new line. RoomError when the game does not wait for
        that person."""
        self._decision_of(player, self.answered)
        turn = self._turn
        self._note_timeout(player)
        while self._turn == turn and self.waiting_on == player:
            self._answer(inaction(self._game, self._decision_of(player, self.answered), timeout_dial))

    def _note_timeout(self, player: int) -> None:
        """Tell that ``player``'s time ran out, once a turn."""
        if player not in self._out_of_time:
            self._out_of_time.add(player)
            self._timeouts.append(self.answered)
            self._log.note({"kind": TIME_RAN_OUT, "player": player})

    def _note_turn(self) -> None:
        """Count the turns that the step just taken, or the start of the game, has started."""
        asked, now = self._game.current(), self._game.state.round
        started = (now != self._turn_round) + (isinstance(asked, Decision) and _starts_a_turn(asked))
        if started:
            self._turn += started
            self._turn_round = now
            self._out_of_time.clear()

    # ---- parts ----

    def _check_player(self, player: Any) -> None:
        if not _is_int(player) or not 0 <= player < len(self._seats):
            raise RoomError(NO_SUCH_PLAYER)

    def _is_persons_choice(self, asked: Decision | Chance) -> bool:
        """Whether it is a decision the room waits for a person to make: not a bot's, nor a forced one."""
        return isinstance(asked, Decision) and self._seats[asked.player] == HUMAN and not asked.forced

    def _course_pending_for(self, player: int) -> bool:
        p = self._game.current()
        return isinstance(p, Decision) and p.kind == COURSE and p.player == player

    def _decision_of(self, player: Any, expected_answers: Any) -> Decision:
        """The pending decision, when it is a person's, ``player``'s, and the one they answered; else RoomError."""
        self._check_player(player)
        p = self._game.current()
        if not isinstance(p, Decision):  # the room never rests on a chance, so the game is over
            raise RoomError(GAME_OVER)
        if not _is_int(expected_answers) or expected_answers != self.answered:
            raise RoomError(ALREADY_ANSWERED)
        if self._seats[player] != HUMAN:
            raise RoomError(BOT_SEAT)
        if p.player != player:
            raise RoomError(NOT_YOUR_DECISION)
        return p

    def _answer(self, payload: Hashable) -> None:
        self._apply(payload)
        self._settle()

    def _apply(self, payload: Hashable | None) -> None:
        """One step: an answer to the pending decision, or a chance outcome (None samples it with the game's rng)."""
        g = self._game
        p = g.current()
        if isinstance(p, Chance):
            g.resolve_chance(payload)
            self._stepped()
            return
        moved = None  # the ship a course moves and where it stood, read before the answer changes it
        if isinstance(p, Decision) and p.kind == COURSE:
            uid = dict(p.context)["ship"]
            moved = uid, next(s for s in g.state.ships if s.uid == uid).pose
        step = len(g.state.history)
        g.apply(payload)  # refuses an illegal payload with ValueError, before anything changes
        if moved is not None:
            _, clicks, side = g.state.history[step]  # the offered course the engine took: its shape is known
            self._last_course = CourseEntry(step, *moved, clicks, side)
        self._stepped()

    def _stepped(self) -> None:
        """A step was taken: tell the log and count the turn it may have started."""
        self._log.advance(self._game)
        self._note_turn()

    def _settle(self) -> None:
        """Take every step nobody chooses: chance, and forced decisions (never an open one)."""
        while (p := self._game.current()) is not None:
            if isinstance(p, Chance):
                self._apply(None)
            elif p.forced:
                self._apply(p.options[0].payload)
            else:
                return


def _starts_a_turn(asked: Decision) -> bool:
    """Whether it asks for the ship of a turn, or for the first squadron of a turn of the Squadron phase (its context
    counts them from 1)."""
    return asked.kind == ACTIVATE_SHIP or (asked.kind == ACTIVATE_SQUADRON and dict(asked.context)["activation"] == 1)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _spot(x: Any, y: Any) -> Spot:
    """The spot (x, y) as the rules take it, when both are finite numbers (JSON's: true and false are none); else
    RoomError."""
    if all(type(value) in (int, float) for value in (x, y)):
        try:
            spot = float(x), float(y)
        except OverflowError:  # a whole number no float can hold
            pass
        else:
            if all(map(math.isfinite, spot)):
                return spot
    raise RoomError(SPOT_REFUSALS[NOT_A_SPOT])


def _course(clicks: Any, side: Any) -> list[int]:
    """``clicks`` when it is a list of ints and ``side`` a string or None; else RoomError."""
    if not isinstance(clicks, list) or not all(_is_int(c) for c in clicks):
        raise RoomError(BAD_COURSE)
    if side is not None and not isinstance(side, str):
        raise RoomError(BAD_COURSE)
    return clicks
