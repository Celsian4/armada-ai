"""The replay of a finished game, for the "Watch the replay" view: the game position after every answer.

``replay_steps(record, scenario_text, seat)`` plays the record again one answer at a time and takes the scene at
the start and after each answer, so a record of N answers gives N + 1 steps (the answers are the record's own:
decisions with a single option and chance outcomes included). The result is plain JSON::

    {"you": seat, "seats": [...], "steps": [{"scene": {...}, "answer": 3}, ...]}

- ``scene`` is ``game_scene(game, ALL, table=True)``: the true position as the website's game table reads a
  scene, both sides' dials and face-down damage cards included. That is only ever right for a game that is over, when nothing is hidden any more; the hub asks for a
  replay for finished games only, and this function refuses a record that is not of a finished game.
- A step's ``scene.events`` holds only the events logged by that step's answer (the first step's: those of the
  game's start), not the whole log so far as a live scene does: the page shows them as "what happened in this
  step", and the log is not sent again with every step.
- ``answer`` says what was answered to reach the step, in terms of the scene before it: the index of the chosen
  option among that scene's ``pending.options``. It is None for the first step and for a chance outcome (dice, a
  card drawn), whose pending has no options.
- ``you`` is the seat of the player who asked: the page turns the table their way round. Nothing else depends
  on who asks.

It may take a moment for a long game and is pure: the hub calls it off the event loop, on a record and a scenario
text it took while it held the lobby's lock.
"""

from __future__ import annotations

from typing import Any

from armada.engine.records import GameRecord
from armada.engine.setup import new_game
from armada.engine.steps import Chance, Decision
from armada.rules.compiler import load_ruleset
from armada.scenarios.scenario import scenario_from_text
from armada.view.scene import ALL, game_scene

SCENARIO_NAME = "the replay's scenario"  # names the scenario text in errors about it


def replay_steps(record: GameRecord, scenario_text: str, seat: int) -> dict[str, Any]:
    """The steps of ``record``'s game, as ``seat`` asked for them (see the module docstring).

    ValueError when the record is not of a finished game (its position would hold what one player may not know),
    when the ruleset has changed since the record was made, or when the answers do not fit the game.
    """
    if record.result is None:
        raise ValueError("only a finished game has a replay")
    compiled = load_ruleset(record.ruleset_ref or record.ruleset_id)
    if compiled.raw.content_hash != record.ruleset_hash:
        raise ValueError(f"ruleset {record.ruleset_id!r} has changed since the record was made "
                         f"(hash {compiled.raw.content_hash} != {record.ruleset_hash})")
    game = new_game(compiled, scenario_from_text(scenario_text, SCENARIO_NAME), record.seed, auto_single=False)
    steps: list[dict[str, Any]] = []
    logged = 0  # how many events the steps so far have told

    def take(answer: int | None) -> None:
        nonlocal logged
        game.current()  # runs the game on to its next question, so the scene is the one a player would be shown
        scene = game_scene(game, ALL, table=True)
        scene["events"], logged = scene["events"][logged:], len(scene["events"])
        steps.append({"scene": scene, "answer": answer})

    take(None)
    for i, answer in enumerate(record.answers):
        asked = game.current()
        if asked is None:
            raise ValueError(f"the game is over with {len(record.answers) - i} answers left in the record")
        if isinstance(asked, Chance):
            game.resolve_chance(answer)
            take(None)
        else:
            assert isinstance(asked, Decision)
            chosen = next((n for n, option in enumerate(asked.options) if option.payload == answer), None)
            game.apply(answer)  # refuses an answer that was not offered with ValueError
            take(chosen)
    if not game.is_over():
        raise ValueError("the record ends before the game does")
    return {"you": seat, "seats": list(record.seats or ()), "steps": steps}
