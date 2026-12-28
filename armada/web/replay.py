"""The replay of a finished game, for the "Watch the replay" view: the game position after every answer.

``replays(record, scenario_text)`` (one seat's: ``replay_steps(record, scenario_text, seat)``) plays the record
again one answer at a time and takes the scene at the start and after each answer, so a record of N answers
gives N + 1 steps (the answers are the record's own: decisions with a single option and chance outcomes
included). The names players gave their ships and the times a player's time ran out are not in the record; they are
given beside it. The result is plain JSON::

    {"you": seat, "seats": [...], "steps": [{"scene": {...}, "open": {...}, "answer": 3, "spot": null, "log": [...]},
     ...]}

- ``scene`` is ``game_scene(game, seat, table=True)``: the position as the player who asked saw it at the time,
  the other side's dials and face-down damage cards hidden, as their live table showed it. The page shows this
  first (the spec's "viewed from that player's side").
- ``open`` is ``game_scene(game, ALL, table=True)``: the true position, both sides' dials and face-down damage
  cards included, which the page shows behind a toggle. That is only ever right for a game that is over, when
  nothing is hidden any more; the hub asks for a replay for finished games only, and this function refuses a
  record that is not of a finished game.
- A step's ``scene.events`` and ``open.events`` hold only the events logged by that step's answer (the first
  step's: those of the game's start), not the whole log so far as a live scene does: the page shows them as
  "what happened in this step", and the log is not sent again with every step.
- ``answer`` says what was answered to reach the step, in terms of the step before it: the index of the chosen
  option among its ``open.pending.options`` (and its ``scene.pending.options``, when the decision was the
  reader's own or one they could see). It is None for the first step, for a chance outcome (dice, a card
  drawn), whose pending has no options, and for a spot that was not among the options.
- ``spot`` is that spot, ``[x, y]`` in mm: where the squadron the step before asks about was put, when that is not a
  suggested place. It is None for every other step.
- ``log`` holds the lines of the battle log (``armada.view.log``) that step added, for the seat who asked: the
  very lines the live table gave that player for the same step (the first step's are the game's opening lines),
  so the replay tells the battle in the table's words. That a player's time ran out is told in the step of the
  first answer given for them, before what that answer did.
- ``you`` is the seat of the player who asked: the page turns the table their way round. ``you``, ``scene`` and
  the ``log`` lines depend on who asks; ``replays`` makes every seat's at once, from one run through the record.

It may take a moment for a long game and is pure: the hub calls it off the event loop, on a record and a scenario
text it took while it held the lobby's lock.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from typing import Any

from armada.engine.records import GameRecord, apply_answers, check_record_data, record_ruleset
from armada.engine.setup import new_game
from armada.engine.steps import Decision
from armada.rules.spots import spot_of
from armada.scenarios.scenario import scenario_from_text
from armada.view.log import TIME_RAN_OUT, PublicLog
from armada.view.scene import ALL, View, game_scene

SCENARIO_NAME = "the replay's scenario"  # names the scenario text in errors about it


def replays(record: GameRecord, scenario_text: str, names: Mapping[int, str] | None = None,
            timeouts: Collection[int] = ()) -> list[dict[str, Any]]:
    """The replay of ``record``'s game for each of its seats, in seat order (see the module docstring); the
    ``open`` scenes are the same objects in all of them. ``names`` are the named ships' names by uid and
    ``timeouts`` the room's (``GameRoom.timeouts``); one that is not the index of a decision's answer is ignored.

    ValueError when the record is not of a finished game (its position would hold what one player may not know),
    when the ruleset or the ship data has changed since the record was made, or when the answers do not fit the
    game.
    """
    if record.result is None:
        raise ValueError("only a finished game has a replay")
    compiled = record_ruleset(record)
    scenario = scenario_from_text(scenario_text, SCENARIO_NAME)
    check_record_data(record, scenario.card_ids(), scenario.squadron_ids())
    game = new_game(compiled, scenario, record.seed, auto_single=False)
    game.current()  # runs the game on to its first question, where the live room makes its log
    log = PublicLog(game)
    seats = range(len(game.state.players))
    steps: list[list[dict[str, Any]]] = [[] for _ in seats]
    views: list[View] = [*seats, ALL]
    logged = dict.fromkeys(views, 0)  # how many engine events each view's steps so far have told

    def scene_of(view: View) -> dict[str, Any]:
        scene = game_scene(game, view, table=True, names=names)
        scene["events"], logged[view] = scene["events"][logged[view]:], len(scene["events"])
        return scene

    def take(answer: int | None, spot: list[float] | None, lines: list[list[dict[str, Any]]]) -> None:
        game.current()  # runs the game on to its next question, so the scene is the one a player would be shown
        everything = scene_of(ALL)
        for seat in seats:
            steps[seat].append({"scene": scene_of(seat), "open": everything, "answer": answer, "spot": spot,
                                "log": lines[seat]})

    take(None, None, [log.entries(seat) for seat in seats])
    for index, (asked, answer) in enumerate(apply_answers(game, record.answers)):
        chosen = spot = None
        noted: list[list[dict[str, Any]]] = [[] for _ in seats]
        if isinstance(asked, Decision):
            chosen = next((n for n, option in enumerate(asked.options) if option.payload == answer), None)
            if chosen is None:  # the engine took it, so the decision was open and this is a spot
                spot = list(spot_of(answer))
            if index in timeouts:  # told before the answer, whose own lines the log has not been asked for yet
                noted = log.note({"kind": TIME_RAN_OUT, "player": asked.player})
        take(chosen, spot, [first + rest for first, rest in zip(noted, log.advance(game))])
    return [{"you": seat, "seats": list(record.seats or ()), "steps": steps[seat]} for seat in seats]


def replay_steps(record: GameRecord, scenario_text: str, seat: int,
                 names: Mapping[int, str] | None = None, timeouts: Collection[int] = ()) -> dict[str, Any]:
    """The replay of ``record``'s game as ``seat`` asked for it (see ``replays``)."""
    return replays(record, scenario_text, names=names, timeouts=timeouts)[seat]
