"""The move timer: the clock by itself, and the hub that keeps it and answers for a person whose time is up.

Time is the test's own (``Clock``): nothing here waits for a move timer to run out. The hub's scheduled task sleeps in
real time, so the few tests of the task itself leave it a few hundredths of a second to sleep.
"""

from __future__ import annotations

import asyncio
import contextlib
import gzip
import json
import random
import signal
import threading
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor

import pytest

from armada.rules.flow.attack import SPEND_DEFENSE_TOKEN
from armada.rules.flow.squadron_activation import SQUADRON_ACTION
from armada.rules.flow.squadron_phase import ACTIVATE_SQUADRON
from armada.web.clock import MoveClock
from armada.web.config import load_web_config
from armada.web.hub import SERVER_FAULT, TIMEOUT_END_FAULT, TIMEOUT_FAULT, Hub
from armada.web.lobby import GUEST_SEAT, HOST_SEAT, Stage
from armada.web.room import ALREADY_ANSWERED, GameRoom
from armada.web.store import LOBBY_FILE, TIMEOUTS_FILE, Store
from tests.web.sentences import is_sentence
from tests.web.test_hub import every_refusal_is_a_whole_sentence  # noqa: F401  (a fixture: it holds here too)
from tests.web.test_hub import (SEED, Client, Clock, asked_for_a_spot, connected, new_hub, person_and_bot, settings,
                                two_people_playing, two_people_with_squadrons)

PLAYERS = (HOST_SEAT, GUEST_SEAT)
SECONDS = 60
A_DAY = 86400.0
SHORT = 0.02  # a real wait, in seconds
JUST_BEFORE = 0.01
PLACINGS = 10  # more ships than either fleet here has
BLOCKED = 5.0  # real seconds: far more than anything here takes


@pytest.fixture
def cfg():
    return load_web_config()


@pytest.fixture
def pool():
    with ThreadPoolExecutor(1) as executor:
        yield executor


# ---- the clock by itself ----

def test_only_the_person_waited_for_loses_time():
    clock = MoveClock(SECONDS, [True, True])
    assert [clock.left(player, 5.0) for player in PLAYERS] == [SECONDS, SECONDS] and clock.running is None
    clock.update(1, 0, True, 100.0)
    assert clock.running == 0
    assert (clock.left(0, 110.0), clock.left(1, 110.0)) == (50.0, 60.0)
    clock.update(1, 1, True, 110.0)
    assert (clock.left(0, 125.0), clock.left(1, 125.0)) == (50.0, 45.0)
    clock.update(1, 0, True, 130.0)
    assert (clock.left(0, 135.0), clock.left(1, 135.0)) == (45.0, 40.0)


def test_both_clocks_are_full_when_a_turn_starts():
    clock = MoveClock(SECONDS, [True, True])
    clock.update(1, 0, True, 0.0)
    clock.update(1, 1, True, 70.0)
    assert clock.left(0, 80.0) == -10.0 and clock.left(1, 80.0) == 50.0  # past zero: how far, for the grace
    clock.update(2, 1, True, 80.0)
    assert (clock.left(0, 85.0), clock.left(1, 85.0)) == (60.0, 55.0)


def test_a_clock_that_stops_goes_on_from_there():
    clock = MoveClock(SECONDS, [True, True])
    clock.update(1, 0, True, 0.0)
    clock.stop(20.0)
    assert clock.running is None and clock.left(0, A_DAY) == 40.0
    clock.stop(A_DAY)  # again: nothing more
    clock.update(1, 0, False, A_DAY)
    assert clock.running is None and clock.left(0, 2 * A_DAY) == 40.0
    clock.update(1, 0, True, 2 * A_DAY)
    assert clock.running == 0 and clock.left(0, 2 * A_DAY + 5) == 35.0


def test_a_bot_has_no_clock_and_a_game_that_waits_for_nobody_runs_none():
    clock = MoveClock(SECONDS, [True, False])
    clock.update(1, 1, True, 0.0)
    assert clock.running is None and clock.left(1, 30.0) is None and clock.left(0, 30.0) == 60.0
    clock.update(1, None, True, 30.0)
    assert clock.running is None and clock.left(0, 90.0) == 60.0
    assert clock.to_json(90.0) == {"seconds": SECONDS, "left": [60.0, None], "running": None}


def test_the_clock_as_the_page_gets_it_is_rounded_and_never_below_zero():
    clock = MoveClock(SECONDS, [True, True])
    clock.update(1, 1, True, 0.0)
    assert clock.to_json(1 / 3) == {"seconds": SECONDS, "left": [60.0, 59.7], "running": 1}
    past = clock.to_json(61.0)
    assert past == {"seconds": SECONDS, "left": [60.0, 0.0], "running": 1} and "-" not in json.dumps(past)
    assert "-" not in json.dumps(clock.to_json(60.01))


# ---- the hub ----

async def settled() -> None:
    """Let whatever can go on without time passing do so."""
    for _ in range(10):
        await asyncio.sleep(0)


async def tasks() -> int:
    """How many tasks there are beside the test's own, once those just cancelled have ended."""
    await settled()
    return len(asyncio.all_tasks()) - 1


@contextlib.contextmanager
def never_blocking() -> Iterator[None]:
    """Fail when what is inside takes ``BLOCKED`` seconds, also when it keeps the event loop from running (which
    ``asyncio.timeout`` cannot end)."""
    def fail(*_) -> None:
        pytest.fail("the event loop is blocked")

    before = signal.signal(signal.SIGALRM, fail)
    signal.setitimer(signal.ITIMER_REAL, BLOCKED)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, before)


class Held(Client):
    """A client whose browser takes no more messages of one kind until it is let ``go_on``: whoever sends it one has the
    lobby's lock meanwhile."""

    def __init__(self, kind: str) -> None:
        super().__init__()
        self.kind, self.go_on = kind, asyncio.Event()

    async def send(self, message: dict) -> None:
        if message["type"] == self.kind:
            await self.go_on.wait()
        await super().send(message)


def timed(cfg) -> dict:
    return {**settings(cfg), "move_seconds": SECONDS}


def due(cfg) -> float:
    """How long after a full clock starts the person's move is made for them."""
    return SECONDS + cfg.move_timer_grace_seconds


def told(client: Client) -> list[int]:
    """Whose time ran out, by the log lines of the client's view."""
    return [line["player"] for line in client.last("game")["view"]["log"] if line["kind"] == "time_ran_out"]


async def answer(hub: Hub, passcode: str, tokens: list[str], option: int = 0) -> None:
    """The person asked answers with ``option``."""
    room = hub.room(passcode)
    await hub.handle(passcode, tokens[room.waiting_on], {"type": "answer", "option": option, "answered": room.answered})


def saved_game(tmp_path) -> GameRoom:
    return Store(tmp_path / "data").load_all()[0][0].room


class Slow(Client):
    """A client that lets other tasks run while it is sent something."""

    async def send(self, message: dict) -> None:
        await asyncio.sleep(0)
        await super().send(message)


def test_a_game_without_a_timer_has_no_clock_and_no_task(cfg, tmp_path, pool):
    async def go():
        clock = Clock()
        hub = new_hub(cfg, tmp_path, pool, clock=clock)
        passcode, tokens, clients = await two_people_playing(hub, cfg)
        assert clients[0].last("lobby")["lobby"]["settings"]["move_seconds"] is None
        assert all(message["clock"] is None for client in clients for message in client.of("game"))
        assert await tasks() == 0
        before = hub.room(passcode).answered
        clock.now += A_DAY
        await hub.check_clock(passcode)
        await settled()
        assert hub.room(passcode).answered == before and await tasks() == 0
        await answer(hub, passcode, tokens)
        assert clients[0].last("game")["clock"] is None and await tasks() == 0
        await hub.check_clock("no such game")  # nothing to do

    asyncio.run(go())


def test_a_move_is_made_for_a_person_at_zero_plus_the_grace_and_not_before(cfg, tmp_path, pool):
    async def go():
        clock = Clock()
        hub = new_hub(cfg, tmp_path, pool, clock=clock)
        passcode, tokens, clients = await two_people_playing(hub, cfg, timed(cfg))
        room = hub.room(passcode)
        me, before = room.waiting_on, room.answered
        for client in clients:
            assert client.last("lobby")["lobby"]["settings"]["move_seconds"] == SECONDS
            assert client.last("game")["clock"] == {"seconds": SECONDS, "left": [SECONDS] * 2, "running": me}
            client.clear()

        clock.now += due(cfg) - JUST_BEFORE  # past zero already, but within the grace
        await hub.check_clock(passcode)
        assert room.answered == before and room.timeouts == () and not any(client.messages for client in clients)
        late = await connected(hub, passcode, tokens[me])
        assert late.last("game")["clock"]["left"][me] == 0 and await tasks() == 1

        clock.now += JUST_BEFORE
        await hub.check_clock(passcode)
        assert room.waiting_on == 1 - me and room.timeouts == (before,)
        assert saved_game(tmp_path).record() == room.record() and saved_game(tmp_path).timeouts == (before,)
        for client in clients:
            assert [message["type"] for message in client.messages] == ["game"] and told(client) == [me]
            assert client.last("game")["clock"]["running"] == 1 - me
            assert client.last("game")["clock"]["left"][1 - me] == SECONDS
        assert await tasks() == 1

    asyncio.run(go())


def test_the_clock_runs_for_the_person_asked_and_is_full_again_at_a_new_turn(cfg, tmp_path, pool):
    async def go():
        clock = Clock()
        hub = new_hub(cfg, tmp_path, pool, clock=clock)
        passcode, tokens, clients = await two_people_playing(hub, cfg, timed(cfg))
        room = hub.room(passcode)
        left, turn = [SECONDS] * 2, room.turn
        for _ in range(30):
            me = room.waiting_on
            clock.now += 1.5
            left[me] -= 1.5
            await answer(hub, passcode, tokens)
            if room.turn != turn:
                left, turn = [SECONDS] * 2, room.turn
            shown = {"seconds": SECONDS, "left": left, "running": room.waiting_on}
            assert all(client.last("game")["clock"] == shown for client in clients) and await tasks() == 1
        assert turn > 2

    asyncio.run(go())


def test_a_person_out_of_time_is_answered_for_at_once_for_the_rest_of_the_turn(cfg, tmp_path, pool):
    """A defender whose time ran out in the other's activation: asked again in it, they are answered for at once, by
    the hub's own task and without a second line in the log."""
    async def go():
        clock, pick = Clock(), random.Random(SEED)
        hub = new_hub(cfg, tmp_path, pool, clock=clock)
        passcode, tokens, clients = await two_people_playing(hub, cfg, timed(cfg))
        room = hub.room(passcode)
        while not room.over:
            asked = room.game.current()
            if asked.kind != SPEND_DEFENSE_TOKEN or room.game.state.turn_player == asked.player:
                await answer(hub, passcode, tokens, pick.randrange(len(asked.options)))
                continue
            me, turn = asked.player, room.turn
            clock.now += due(cfg)
            await hub.check_clock(passcode)
            lines = told(clients[me])
            assert lines[-1] == me
            while not room.over and room.turn == turn:
                assert room.waiting_on == 1 - me
                await answer(hub, passcode, tokens, pick.randrange(len(room.game.current().options)))
                if room.waiting_on == me and room.turn == turn:
                    before = room.answered
                    await settled()  # no time passes
                    assert room.answered > before and (room.waiting_on != me or room.turn > turn)
                    assert told(clients[me]) == lines
                    return
        raise AssertionError("no player was asked twice in the other's activation")

    asyncio.run(go())


def test_the_clocks_are_full_again_at_every_turn_of_the_squadron_phase(cfg, tmp_path, pool):
    async def go():
        clock = Clock()
        hub = new_hub(cfg, tmp_path, pool, clock=clock)
        passcode, tokens, clients = await two_people_with_squadrons(hub, cfg, timed(cfg))
        while (room := hub.room(passcode)) is None:
            await hub.handle(passcode, tokens[clients[0].last("setup")["setup"]["to_place"]], {"type": "auto_place"})
        while room.game.current().kind != ACTIVATE_SQUADRON:
            clock.now += due(cfg)
            await hub.check_clock(passcode)
        turns, left, now = [], [SECONDS] * 2, room.game.state.round
        while room.game.state.round == now:
            asked = room.game.current()
            if turns[-1:] != [asked.player]:
                turns.append(asked.player)
                left = [SECONDS] * 2
            assert all(client.last("game")["clock"] == {"seconds": SECONDS, "left": left, "running": asked.player}
                       for client in clients)
            clock.now += 1.5
            left = [value - 1.5 * (player == asked.player) for player, value in enumerate(left)]
            nothing = asked.kind == SQUADRON_ACTION
            await answer(hub, passcode, tokens, len(asked.options) - 1 if nothing else 0)
        # three squadrons against two: two and two, and the third is a new turn although nobody had to choose it
        assert turns == [0, 1, 0]
        assert all(client.last("game")["clock"]["left"] == [SECONDS] * 2 for client in clients)  # the next round

    asyncio.run(go())


def test_a_spot_that_comes_after_the_time_ran_out_is_refused(cfg, tmp_path, pool):
    async def go():
        clock = Clock()
        hub = new_hub(cfg, tmp_path, pool, clock=clock)
        passcode, tokens, clients = await asked_for_a_spot(hub, cfg, timed(cfg))
        room = hub.room(passcode)
        me, n, spot = room.waiting_on, room.answered, room.view(room.waiting_on)["scene"]["pending"]["spot"]
        squadron = next(s for s in room.game.state.squadrons if s.uid == spot["squadron"])
        x, y = squadron.centre
        clock.now += due(cfg)
        await hub.check_clock(passcode)
        assert room.game.state.history[n] == ("spot", x, y) and told(clients[me]) == [me]  # it stayed
        after = room.answered
        for client in clients:
            client.clear()
        await hub.handle(passcode, tokens[me], {"type": "spot", "x": x + 1, "y": y, "answered": n})
        assert clients[me].messages == [{"type": "error", "message": ALREADY_ANSWERED}]
        assert not clients[1 - me].messages and room.answered == after and squadron.centre == (x, y)

    asyncio.run(go())


def goes_on_to_the_other(room: GameRoom) -> bool:
    """Whether the game asks the other person once the pending decision is answered with its first option."""
    copy = GameRoom.from_record(room.record(), room.scenario_text)
    copy.answer(room.waiting_on, 0, room.answered)
    return copy.waiting_on == 1 - room.waiting_on


def ends_with_the_next_answer(room: GameRoom) -> bool:
    """Whether the game is over once the pending decision is answered with its first option."""
    if room.game.state.round < room.game.ctx.ruleset.rules.rounds:
        return False
    copy = GameRoom.from_record(room.record(), room.scenario_text)
    copy.answer(room.waiting_on, 0, room.answered)
    return copy.over


@pytest.mark.parametrize("answer_first", [True, False])
def test_an_answer_in_the_moment_of_the_timeout(cfg, tmp_path, pool, answer_first):
    """Exactly one of the two counts, whichever has the game first, and the game goes on."""
    async def go():
        clock = Clock()
        hub = new_hub(cfg, tmp_path, pool, clock=clock)
        passcode, tokens, _ = await two_people_playing(hub, cfg, timed(cfg))
        slow = Slow()  # so that the second waits for the first
        await hub.connect(passcode, tokens[HOST_SEAT], slow.send)
        room = hub.room(passcode)
        while not goes_on_to_the_other(room):
            await answer(hub, passcode, tokens)
        me, before, chosen = room.waiting_on, room.answered, room.game.current().options[0].payload
        mine = await connected(hub, passcode, tokens[me])
        clock.now += due(cfg)
        message = {"type": "answer", "option": 0, "answered": before}  # sent before anything has happened
        moves = [hub.handle(passcode, tokens[me], message), hub.check_clock(passcode)]
        await asyncio.gather(*(moves if answer_first else reversed(moves)))
        await settled()
        assert room.waiting_on == 1 - me and mine.last("game")["clock"]["running"] == 1 - me
        if answer_first:
            assert room.record().answers[before] == chosen and room.timeouts == () and not mine.of("error")
        else:
            assert room.timeouts == (before,) and told(mine) == [me]
            assert [message["message"] for message in mine.of("error")] == [ALREADY_ANSWERED]
        after = room.answered
        await answer(hub, passcode, tokens)
        assert room.answered > after and await tasks() == 1

    asyncio.run(go())


def test_nothing_is_played_while_nobody_is_connected_and_the_clock_then_goes_on(cfg, tmp_path, pool):
    async def go():
        clock = Clock()
        hub = new_hub(cfg, tmp_path, pool, clock=clock)
        passcode, tokens, clients = await two_people_playing(hub, cfg, timed(cfg))
        room = hub.room(passcode)
        me, before = room.waiting_on, room.answered
        clock.now += 20
        hub.disconnect(passcode, clients[0].connection)
        assert await tasks() == 1  # the other is still there
        clock.now += 20
        hub.disconnect(passcode, clients[1].connection)
        assert await tasks() == 0
        clock.now += A_DAY
        await hub.check_clock(passcode)
        assert room.answered == before and await tasks() == 0

        back = await connected(hub, passcode, tokens[1 - me])
        assert back.last("game")["clock"]["left"][me] == SECONDS - 40 and back.last("game")["clock"]["running"] == me
        assert await tasks() == 1
        clock.now += due(cfg) - 40 - JUST_BEFORE
        await hub.check_clock(passcode)
        assert room.answered == before
        clock.now += JUST_BEFORE
        await hub.check_clock(passcode)
        assert room.answered > before and told(back) == [me]

    asyncio.run(go())


def test_one_of_two_people_leaving_does_not_stop_their_clock(cfg, tmp_path, pool):
    async def go():
        clock = Clock()
        hub = new_hub(cfg, tmp_path, pool, clock=clock)
        passcode, _, clients = await two_people_playing(hub, cfg, timed(cfg))
        room = hub.room(passcode)
        me, before = room.waiting_on, room.answered
        hub.disconnect(passcode, clients[me].connection)
        clock.now += due(cfg)
        await hub.check_clock(passcode)
        assert room.timeouts == (before,) and told(clients[1 - me]) == [me]

    asyncio.run(go())


def test_the_clock_stops_when_the_last_connection_is_lost_while_sending(cfg, tmp_path, pool):
    async def go():
        clock = Clock()
        hub = new_hub(cfg, tmp_path, pool, clock=clock)
        passcode, tokens, clients = await two_people_playing(hub, cfg, timed(cfg))

        async def gone(message: dict) -> None:
            raise ConnectionError

        for client in clients:
            hub.disconnect(passcode, client.connection)
        await hub.connect(passcode, tokens[0], gone)
        assert await tasks() == 0
        before = hub.room(passcode).answered
        clock.now += A_DAY
        await hub.check_clock(passcode)
        assert hub.room(passcode).answered == before

    asyncio.run(go())


def test_a_connection_that_cannot_be_sent_the_state_does_not_start_the_clock(cfg, tmp_path, pool, monkeypatch):
    async def go():
        hub = new_hub(cfg, tmp_path, pool, clock=Clock())
        passcode, tokens, clients = await two_people_playing(hub, cfg, timed(cfg))
        for client in clients:
            hub.disconnect(passcode, client.connection)

        def broken(room, player, **kw):
            raise RuntimeError("no view")

        with monkeypatch.context() as patch:
            patch.setattr(GameRoom, "view", broken)
            with pytest.raises(RuntimeError):
                await hub.connect(passcode, tokens[0], Client().send)
        assert await tasks() == 0

    asyncio.run(go())


def test_timing_out_into_a_bots_turn_wakes_the_bot(cfg, tmp_path, pool):
    async def go():
        clock = Clock()
        hub = new_hub(cfg, tmp_path, pool, clock=clock)
        passcode, _, client = await person_and_bot(hub, cfg, settings_=timed(cfg))
        room = hub.room(passcode)
        await hub.idle()
        while not room.over and not any(message["clock"]["running"] is None for message in client.of("game")):
            assert room.waiting_on == HOST_SEAT and client.last("game")["clock"]["running"] == HOST_SEAT
            clock.now += due(cfg)
            await hub.check_clock(passcode)
            await hub.idle()
        assert not room.over and client.of("thinking")  # the bot was asked, and has answered
        assert all(message["clock"]["left"][GUEST_SEAT] is None for message in client.of("game"))
        assert client.last("game")["view"]["answered"] == room.answered and room.waiting_on == HOST_SEAT
        assert client.last("game")["clock"]["running"] == HOST_SEAT and await tasks() == 1  # the person's runs again

    asyncio.run(go())


def test_leaving_while_a_bot_thinks_does_not_touch_the_room(cfg, tmp_path, monkeypatch):
    thinking, go_on = threading.Event(), threading.Event()
    read_while_thinking: list[str] = []
    bot_move = GameRoom.bot_move

    def slow(room: GameRoom) -> None:
        thinking.set()
        assert go_on.wait(timeout=10)
        thinking.clear()
        bot_move(room)

    def watched(name: str) -> property:
        read = getattr(GameRoom, name).fget

        def get(room: GameRoom):
            if thinking.is_set():
                read_while_thinking.append(name)
            return read(room)
        return property(get)

    async def go(executor):
        clock = Clock()
        hub = new_hub(cfg, tmp_path, executor, clock=clock)
        passcode, token, client = await person_and_bot(hub, cfg, settings_=timed(cfg))
        room = hub.room(passcode)
        await hub.idle()
        monkeypatch.setattr(GameRoom, "bot_move", slow)
        for name in ("turn", "waiting_on", "over", "bot_to_move", "answered"):
            monkeypatch.setattr(GameRoom, name, watched(name))
        while not thinking.is_set():
            if not room.bot_to_move:
                await answer(hub, passcode, [token])
            await asyncio.sleep(0.001)
        left = client.last("game")["clock"]["left"]
        read_while_thinking.clear()  # the loop above may have looked
        hub.disconnect(passcode, client.connection)
        assert read_while_thinking == []
        go_on.set()
        await hub.idle()
        assert await tasks() == 0  # the bot has moved, and nobody is there for the person's clock to run
        clock.now += A_DAY
        turn = room.turn
        back = await connected(hub, passcode, token)
        assert room.waiting_on == HOST_SEAT and back.last("game")["clock"]["running"] == HOST_SEAT
        assert room.turn == turn and back.last("game")["clock"]["left"][HOST_SEAT] in (left[HOST_SEAT], SECONDS)

    with ThreadPoolExecutor(1) as executor:
        try:
            asyncio.run(go(executor))
        finally:
            go_on.set()  # never leave the worker thread waiting


def test_leaving_and_coming_back_while_a_bot_thinks(cfg, tmp_path, monkeypatch):
    """However long the bot takes, the person's clock is as it was when the bot was asked, and it runs again as soon as
    the bot has moved. Done whenever the bot is asked, until both kinds were seen: a bot that has one answer to give
    before the person is asked again in the same turn, and one that thinks on after the person is back."""
    thinking, go_on = threading.Event(), threading.Event()
    bot_move = GameRoom.bot_move

    def slow(room: GameRoom) -> None:
        thinking.set()
        assert go_on.wait(timeout=10)
        bot_move(room)

    async def go(executor):
        clock, pick = Clock(), random.Random(SEED)
        hub = new_hub(cfg, tmp_path, executor, clock=clock)
        passcode, token, client = await person_and_bot(hub, cfg, settings_=timed(cfg))
        room = hub.room(passcode)
        await hub.idle()
        monkeypatch.setattr(GameRoom, "bot_move", slow)
        one_answer_in_the_turn = thinks_on = False
        while not (one_answer_in_the_turn and thinks_on):
            assert room.waiting_on == HOST_SEAT, "the game is over"
            thinking.clear()
            go_on.clear()
            clock.now += 1
            await answer(hub, passcode, [token], pick.randrange(len(room.game.current().options)))
            if not room.bot_to_move:
                continue
            while not thinking.is_set():
                await asyncio.sleep(0.001)
            left, turn, before = client.last("game")["clock"]["left"][HOST_SEAT], room.turn, room.answered
            hub.disconnect(passcode, client.connection)
            clock.now += A_DAY
            client = Client()
            coming = asyncio.ensure_future(hub.connect(passcode, token, client.send))
            await settled()
            clock.now += A_DAY
            assert not coming.done() and room.answered == before
            go_on.set()
            client.connection = await coming
            await hub.idle()
            assert room.waiting_on == HOST_SEAT and room.timeouts == () and await tasks() == 1
            shown = [left if room.turn == turn else SECONDS, None]
            assert client.last("game")["clock"] == {"seconds": SECONDS, "left": shown, "running": HOST_SEAT}
            once = len(client.of("game")) == 1
            one_answer_in_the_turn |= once and room.turn == turn and left < SECONDS
            thinks_on |= not once
        clock.now += due(cfg)
        await hub.check_clock(passcode)
        assert told(client) == [HOST_SEAT]

    with ThreadPoolExecutor(1) as executor:
        try:
            asyncio.run(go(executor))
        finally:
            go_on.set()  # never leave the worker thread waiting


def test_the_last_connection_lost_while_a_check_waits_for_the_lock(cfg, tmp_path, pool):
    async def go():
        clock = Clock()
        hub = new_hub(cfg, tmp_path, pool, clock=clock)
        passcode, tokens, clients = await two_people_playing(hub, cfg, timed(cfg))
        room, held = hub.room(passcode), Held("error")
        held.connection = await hub.connect(passcode, tokens[0], held.send)
        me, before = room.waiting_on, room.answered
        clock.now += due(cfg)
        refused = asyncio.ensure_future(hub.handle(passcode, tokens[0], {}, connection=held.connection))
        assert await tasks() == 2  # the message has the lock, and the check waits for it
        for client in (*clients, held):
            hub.disconnect(passcode, client.connection)
        assert await tasks() == 2  # a sleeping task would be gone: this one no longer sleeps
        held.go_on.set()
        await refused
        assert await tasks() == 0 and room.answered == before and room.timeouts == ()
        back = await connected(hub, passcode, tokens[0])
        await settled()
        assert room.timeouts == (before,) and told(back) == [me]  # the time that had run out is still out

    asyncio.run(go())


@pytest.mark.parametrize("started", [False, True])
def test_a_rematch_while_a_check_waits_for_the_lock(cfg, tmp_path, pool, started):
    """The check was for the game before: it leaves the lobby alone, and the new game if that has already
    ``started``."""
    async def go():
        clock = Clock()
        hub = new_hub(cfg, tmp_path, pool, clock=clock)
        passcode, tokens, clients = await two_people_playing(hub, cfg, timed(cfg))
        room, held = hub.room(passcode), Held("error")
        held.connection = await hub.connect(passcode, tokens[0], held.send)
        while not ends_with_the_next_answer(room):
            await answer(hub, passcode, tokens)
        clock.now += due(cfg)
        waiting = [(tokens[0], {}),  # refused: has the lock until the browser has taken that
                   (tokens[room.waiting_on], {"type": "answer", "option": 0, "answered": room.answered}),
                   (tokens[0], {"type": "rematch"})]
        if started:
            waiting += [(token, {"type": "ready", "ready": True}) for token in tokens]
            waiting += [(token, {"type": "auto_place"}) for _ in range(PLACINGS) for token in tokens]
        handled = [asyncio.ensure_future(hub.handle(passcode, token, message, connection=held.connection))
                   for token, message in waiting]
        assert await tasks() == len(handled) + 1  # the check waits for the lock behind them all
        assert not room.over
        held.go_on.set()
        await asyncio.gather(*handled)
        await settled()
        assert room.over and room.timeouts == ()
        new = hub.room(passcode)
        if started:
            assert new is not room and new.timeouts == () and await tasks() == 1
            assert clients[0].last("game")["clock"] == {"seconds": SECONDS, "left": [SECONDS] * 2,
                                                        "running": new.waiting_on}
        else:
            assert new is None and await tasks() == 0 and clients[0].messages[-1]["type"] == "lobby"
            assert clients[0].last("lobby")["lobby"]["stage"] == Stage.FLEETS

    asyncio.run(go())


@pytest.mark.parametrize("against_a_bot", [False, True])
def test_a_game_that_ends_by_a_timeout_is_finished(cfg, tmp_path, pool, against_a_bot):
    async def go():
        clock = Clock()
        hub = new_hub(cfg, tmp_path, pool, clock=clock)
        if against_a_bot:
            passcode, token, client = await person_and_bot(hub, cfg, settings_=timed(cfg))
        else:
            passcode, tokens, clients = await two_people_playing(hub, cfg, timed(cfg))
            token, client = tokens[0], clients[0]
        room = hub.room(passcode)
        await hub.idle()
        while not room.over:
            assert not room.bot_to_move
            clock.now += due(cfg)
            await hub.check_clock(passcode)
            await hub.idle()
        await settled()
        assert [message["type"] for message in client.messages[-3:]] == ["lobby", "game", "summary"]
        assert client.last("lobby")["lobby"]["stage"] == Stage.FINISHED and client.last("game")["clock"] is None
        assert client.last("summary")["summary"]["finished"] and await tasks() == 0
        saved = Store(tmp_path / "data").load_all()[0][0]
        assert saved.lobby.stage is Stage.FINISHED and saved.summary == client.last("summary")["summary"]
        assert (await connected(hub, passcode, token)).last("game")["clock"] is None and await tasks() == 0
        steps = json.loads(gzip.decompress(await hub.replay(passcode, token)))["steps"]
        assert sum(line["kind"] == "time_ran_out" for step in steps for line in step["log"]) == len(room.timeouts) > 0

    asyncio.run(go())


def test_a_rematch_starts_with_full_clocks(cfg, tmp_path, pool):
    async def go():
        clock = Clock()
        hub = new_hub(cfg, tmp_path, pool, clock=clock)
        passcode, tokens, clients = await two_people_playing(hub, cfg, timed(cfg))
        first = hub.room(passcode)
        while not first.over:
            clock.now += due(cfg)
            await hub.check_clock(passcode)
        await hub.handle(passcode, tokens[0], {"type": "rematch"})
        clock.now += A_DAY
        await hub.check_clock(passcode)
        await settled()
        assert hub.room(passcode) is None and await tasks() == 0 and clients[0].messages[-1]["type"] == "lobby"
        for token in tokens:
            await hub.handle(passcode, token, {"type": "ready", "ready": True})
        while hub.room(passcode) is None:
            clock.now += A_DAY  # placing ships is not timed
            await hub.handle(passcode, tokens[clients[0].last("setup")["setup"]["to_place"]], {"type": "auto_place"})
        room = hub.room(passcode)
        assert room is not first and room.timeouts == ()
        assert clients[0].last("game")["clock"] == {"seconds": SECONDS, "left": [SECONDS] * 2,
                                                    "running": room.waiting_on}

    asyncio.run(go())


def test_a_restarted_server_starts_with_full_clocks(cfg, tmp_path, pool):
    async def go():
        clock = Clock()
        hub = new_hub(cfg, tmp_path, pool, clock=clock)
        passcode, tokens, _ = await two_people_playing(hub, cfg, timed(cfg))
        clock.now += SECONDS / 2
        await answer(hub, passcode, tokens)
        await hub.shutdown()
        again = new_hub(cfg, tmp_path, pool, clock=clock)
        await again.start()
        assert await tasks() == 0  # nobody is there yet
        clock.now += A_DAY
        room, back = again.room(passcode), await connected(again, passcode, tokens[0])
        assert back.last("game")["clock"] == {"seconds": SECONDS, "left": [SECONDS] * 2, "running": room.waiting_on}
        before = room.answered
        clock.now += due(cfg)
        await again.check_clock(passcode)
        assert room.timeouts == (before,)

    asyncio.run(go())


def test_a_game_saved_before_there_were_timers_is_played_on_and_replayed(cfg, tmp_path, pool):
    async def go():
        hub = new_hub(cfg, tmp_path, pool, clock=Clock())
        passcode, tokens, _ = await two_people_playing(hub, cfg)
        await answer(hub, passcode, tokens)
        await hub.shutdown()
        folder = tmp_path / "data" / passcode
        assert not (folder / TIMEOUTS_FILE).exists()
        saved = json.loads((folder / LOBBY_FILE).read_text(encoding="utf-8"))
        del saved["settings"]["move_seconds"]
        for seat in saved["seats"]:
            del seat["names"]
        (folder / LOBBY_FILE).write_text(json.dumps(saved), encoding="utf-8")

        again, pick = new_hub(cfg, tmp_path, pool, clock=Clock()), random.Random(SEED)
        await again.start()
        back = await connected(again, passcode, tokens[0])
        assert back.last("lobby")["lobby"]["settings"]["move_seconds"] is None
        assert back.last("game")["clock"] is None and await tasks() == 0
        room = again.room(passcode)
        while not room.over:
            await answer(again, passcode, tokens, pick.randrange(len(room.game.current().options)))
        assert back.messages[-1]["type"] == "summary" and not back.of("error")
        steps = json.loads(gzip.decompress(await again.replay(passcode, tokens[0])))["steps"]
        assert len(steps) == room.answered + 1

    asyncio.run(go())


@pytest.mark.parametrize("damaged", ["abc", [1], 0, -5])
def test_a_damaged_timer_in_one_saved_lobby_stops_neither_it_nor_the_others(cfg, tmp_path, pool, damaged):
    async def go():
        hub = new_hub(cfg, tmp_path, pool, clock=Clock())
        games = [await two_people_playing(hub, cfg, timed(cfg)) for _ in range(2)]
        await hub.shutdown()
        (broken, tokens, _), (sound, others, _) = games
        path = tmp_path / "data" / broken / LOBBY_FILE
        saved = json.loads(path.read_text(encoding="utf-8"))
        saved["settings"]["move_seconds"] = damaged
        path.write_text(json.dumps(saved), encoding="utf-8")

        again = new_hub(cfg, tmp_path, pool, clock=Clock())
        await again.start()
        back = await connected(again, broken, tokens[0])
        assert back.last("lobby")["lobby"]["settings"]["move_seconds"] is None and back.last("game")["clock"] is None
        await answer(again, broken, tokens)  # the game goes on, without a timer
        assert again.room(broken).answered == 1 and await tasks() == 0
        assert (await connected(again, sound, others[0])).last("game")["clock"]["seconds"] == SECONDS

    asyncio.run(go())


# ---- the scheduled task ----

async def nearly_due(hub: Hub, cfg, clock: Clock) -> tuple[str, list[str], list[Client]]:
    """A game whose scheduled check comes in ``SHORT`` real seconds."""
    passcode, tokens, clients = await two_people_playing(hub, cfg, timed(cfg))
    clock.now += due(cfg) - SHORT
    await hub.check_clock(passcode)  # too early: it is set anew for the time that is left
    return passcode, tokens, clients


async def within_a_second(holds) -> None:
    async with asyncio.timeout(1):
        while not holds():
            await asyncio.sleep(SHORT / 10)


def test_the_scheduled_task_makes_the_move(cfg, tmp_path, pool):
    async def go():
        clock = Clock()
        hub = new_hub(cfg, tmp_path, pool, clock=clock)
        passcode, _, clients = await nearly_due(hub, cfg, clock)
        room = hub.room(passcode)
        me, before = room.waiting_on, room.answered
        clock.now += SHORT
        await within_a_second(lambda: room.answered > before)
        await settled()
        assert room.timeouts == (before,) and all(told(client) == [me] for client in clients) and await tasks() == 1

    asyncio.run(go())


def test_a_task_that_wakes_too_early_sleeps_again(cfg, tmp_path, pool):
    async def go():
        clock = Clock()
        hub = new_hub(cfg, tmp_path, pool, clock=clock)
        passcode, _, _ = await nearly_due(hub, cfg, clock)
        room = hub.room(passcode)
        before = room.answered
        await asyncio.sleep(2.5 * SHORT)  # the hub's time stands still meanwhile
        assert room.answered == before and await tasks() == 1
        clock.now += SHORT
        await within_a_second(lambda: room.answered > before)
        assert room.timeouts == (before,)

    asyncio.run(go())


def test_shutdown_ends_the_clocks(cfg, tmp_path, pool):
    async def go():
        clock = Clock()
        hub = new_hub(cfg, tmp_path, pool, clock=clock)
        passcode, tokens, _ = await two_people_playing(hub, cfg, timed(cfg))
        room = hub.room(passcode)
        assert await tasks() == 1
        await hub.shutdown()
        assert await tasks() == 0
        before = room.answered
        clock.now += due(cfg)
        await hub.check_clock(passcode)
        await connected(hub, passcode, tokens[0])
        await settled()
        assert room.answered == before and await tasks() == 0
        await answer(hub, passcode, tokens)  # a person's message is still handled
        assert room.answered > before and await tasks() == 0

    asyncio.run(go())


def test_shutdown_lets_a_move_being_made_for_a_person_end(cfg, tmp_path, pool):
    async def go():
        clock, sending, go_on = Clock(), asyncio.Event(), asyncio.Event()

        class Held(Client):
            async def send(self, message: dict) -> None:
                if clock.now >= out_of_time:
                    sending.set()
                    await go_on.wait()
                await super().send(message)

        hub, out_of_time = new_hub(cfg, tmp_path, pool, clock=clock), float("inf")
        passcode, tokens, _ = await nearly_due(hub, cfg, clock)
        room, held = hub.room(passcode), Held()
        await hub.connect(passcode, tokens[0], held.send)
        before = room.answered
        clock.now = out_of_time = clock.now + SHORT
        await asyncio.wait_for(sending.wait(), timeout=1)
        stopping = asyncio.ensure_future(hub.shutdown())
        await settled()
        assert not stopping.done()
        go_on.set()
        await asyncio.wait_for(stopping, timeout=1)
        assert held.last("game")["view"]["answered"] == room.answered > before and await tasks() == 0

    asyncio.run(go())


def test_shutdown_just_after_the_last_player_has_left(cfg, tmp_path, pool):
    """The clock's task has ended, but the event loop has not yet told the hub so."""
    async def go():
        hub = new_hub(cfg, tmp_path, pool, clock=Clock())
        passcode, _, clients = await two_people_playing(hub, cfg, timed(cfg))
        await settled()
        for client in clients:
            hub.disconnect(passcode, client.connection)
        await asyncio.sleep(0)
        with never_blocking():
            await hub.shutdown()
        assert await tasks() == 0

    asyncio.run(go())


def test_waiting_for_a_bot_that_has_just_moved(cfg, tmp_path, pool):
    """``idle`` too, which ``shutdown`` waits with: the bot's task has ended, but the hub has not yet been told."""
    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, token, client = await person_and_bot(hub, cfg)
        with never_blocking():
            while True:
                while len(asyncio.all_tasks()) > 1:
                    await asyncio.sleep(0)
                await hub.idle()
                if client.of("thinking"):
                    return
                await answer(hub, passcode, [token])

    asyncio.run(go())


def test_a_fault_in_the_forced_move_is_told_and_tried_again_only_after_a_full_clock(cfg, tmp_path, pool, monkeypatch,
                                                                                   caplog):
    asked: list[int] = []

    def broken(room: GameRoom, player: int, timeout_dial: str) -> None:
        asked.append(player)
        raise RuntimeError("no answer was found")

    async def go():
        clock = Clock()
        hub = new_hub(cfg, tmp_path, pool, clock=clock)
        passcode, tokens, clients = await nearly_due(hub, cfg, clock)
        room = hub.room(passcode)
        me, before = room.waiting_on, room.answered
        with monkeypatch.context() as patch:
            patch.setattr(GameRoom, "time_out", broken)
            clock.now += SHORT
            await within_a_second(lambda: asked)
            await asyncio.sleep(SHORT)
            assert asked == [me] and await tasks() == 1 and "no answer was found" in caplog.text  # it does not spin
        for client in clients:
            assert [message["type"] for message in client.messages[-3:]] == ["error", "lobby", "game"]
            assert client.last("error")["message"] == TIMEOUT_FAULT
            assert client.last("game")["clock"] == {"seconds": SECONDS, "left": [SECONDS] * 2, "running": me}
        clock.now += due(cfg)
        await hub.check_clock(passcode)
        assert room.timeouts == (before,) and room.waiting_on == 1 - me
        await answer(hub, passcode, tokens)  # and the game goes on

    asyncio.run(go())
    assert is_sentence(TIMEOUT_FAULT) and TIMEOUT_FAULT != SERVER_FAULT


def several_at_once(room: GameRoom) -> bool:
    """Whether running out of time now would answer more than one decision of the person asked."""
    copy = GameRoom.from_record(room.record(), room.scenario_text)
    player, turn = copy.waiting_on, copy.turn
    copy.answer(player, 0, copy.answered)
    return copy.waiting_on == player and copy.turn == turn


@pytest.mark.parametrize("disk_full", [False, True])
def test_what_was_answered_before_a_fault_in_the_forced_move_is_saved(cfg, tmp_path, pool, monkeypatch, caplog,
                                                                      disk_full):
    """Time runs out with several decisions to answer, and only the first can be: what is shown is saved too."""
    async def go():
        clock = Clock()
        hub = new_hub(cfg, tmp_path, pool, clock=clock)
        passcode, tokens, clients = await two_people_playing(hub, cfg, timed(cfg))
        room, apply = hub.room(passcode), GameRoom._answer
        while not several_at_once(room):
            await answer(hub, passcode, tokens)
        me, before, stored = room.waiting_on, room.answered, saved_game(tmp_path).record()

        def only_the_first(room: GameRoom, payload) -> None:
            if room.answered > before:
                raise RuntimeError("no answer was found")
            apply(room, payload)

        def full(*args) -> None:
            raise OSError("no space left on device")

        with monkeypatch.context() as patch:
            patch.setattr(GameRoom, "_answer", only_the_first)
            if disk_full:
                patch.setattr(Store, "save_game", full)
            clock.now += due(cfg)
            await hub.check_clock(passcode)
        assert room.answered > before and room.waiting_on == me and "no answer was found" in caplog.text
        assert ("no space left on device" in caplog.text) == disk_full
        assert saved_game(tmp_path).record() == (stored if disk_full else room.record())
        assert saved_game(tmp_path).timeouts == (() if disk_full else (before,))
        for client in clients:
            assert [message["message"] for message in client.of("error")] == [TIMEOUT_FAULT]
            assert client.last("game")["view"]["answered"] == room.answered
            assert client.last("game")["clock"] == {"seconds": SECONDS, "left": [SECONDS] * 2, "running": me}

    asyncio.run(go())


@pytest.mark.parametrize("unsaved", ["save_game", "save_summary"])
def test_a_game_whose_end_by_a_timeout_could_not_be_saved_is_finished_on_a_reload(cfg, tmp_path, pool, monkeypatch,
                                                                                  unsaved):
    async def go():
        clock = Clock()
        hub = new_hub(cfg, tmp_path, pool, clock=clock)
        passcode, tokens, clients = await two_people_playing(hub, cfg, timed(cfg))
        room, save = hub.room(passcode), getattr(Store, unsaved)
        faults = [OSError("no space left on device")]

        def disk_full_once(store, *args):
            if room.over and faults:
                raise faults.pop()
            save(store, *args)

        monkeypatch.setattr(Store, unsaved, disk_full_once)
        while not room.over:
            clock.now += due(cfg)
            await hub.check_clock(passcode)
        assert not faults
        for client in clients:  # they are not promised clocks that start again
            assert [message["message"] for message in client.of("error")] == [TIMEOUT_END_FAULT]
            assert client.last("game")["view"]["answered"] == room.answered and client.last("game")["clock"] is None
            assert not client.of("summary")
        assert await tasks() == 0

        back = await connected(hub, passcode, tokens[0])
        for client in (*clients, back):
            assert [message["type"] for message in client.messages[-3:]] == ["lobby", "game", "summary"]
            assert client.last("lobby")["lobby"]["stage"] == Stage.FINISHED
        saved = Store(tmp_path / "data").load_all()[0][0]
        assert saved.lobby.stage is Stage.FINISHED and saved.summary == back.last("summary")["summary"]
        assert saved.room.record() == room.record() and saved.room.timeouts == room.timeouts

    asyncio.run(go())
    assert is_sentence(TIMEOUT_END_FAULT)


def test_a_forced_move_that_could_not_be_saved_is_still_shown(cfg, tmp_path, pool, monkeypatch, caplog):
    async def go():
        clock = Clock()
        hub = new_hub(cfg, tmp_path, pool, clock=clock)
        passcode, _, client = await person_and_bot(hub, cfg, settings_=timed(cfg))
        await hub.idle()
        room, save_game = hub.room(passcode), Store.save_game
        faults = [OSError("no space left on device")]

        def disk_full_once(store, *args):
            if faults:
                raise faults.pop()
            save_game(store, *args)

        monkeypatch.setattr(Store, "save_game", disk_full_once)
        before = room.answered
        clock.now += due(cfg)
        await hub.check_clock(passcode)
        await hub.idle()
        assert not faults and "no space left on device" in caplog.text
        assert client.last("error")["message"] == TIMEOUT_FAULT
        assert client.last("game")["view"]["answered"] == room.answered > before and not room.bot_to_move
        clock.now += due(cfg)
        await hub.check_clock(passcode)  # the next save holds it all
        await hub.idle()
        assert saved_game(tmp_path).record() == room.record()

    asyncio.run(go())
