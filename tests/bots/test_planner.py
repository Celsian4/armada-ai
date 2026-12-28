"""The move planner seat: which decisions it plans, how it rates where they lead, and whole games."""

from __future__ import annotations

import math
import random
from dataclasses import replace

import pytest

import armada.bots.planner as planner_module
from armada.bots.evaluate import material_capped_rating, material_rating, threat
from armada.bots.habits import habit_choice, nearest_enemy_distance
from armada.bots.planner import PlannerSeat, closing_distance, drive_applies, longest_range, position_score
from armada.bots.profiles import DRIVE_WHEN, load_planner_profile, load_profile
from armada.bots.seats import HabitSeat, hard_seat, medium_seat
from armada.bots.table_safety import Grade, grade_ship, options_without_token, safe_options
from armada.engine.game import Game
from armada.engine.observation import determinize, observe
from armada.engine.setup import new_game
from armada.engine.steps import Chance
from armada.geometry.primitives import Pose
from armada.rules.flow.activation import DIAL, NOT_NOW, ActivateShip
from armada.rules.flow.squadron_phase import SquadronPhase
from armada.scenarios.scenario import load_scenario
from armada.seats.registry import make_seat, seat_styles
from armada.seats.runner import play
from tests.bots.conftest import RULESET, SCENARIO, advance_past_move
from tests.bots.placed_ships import (
    NAV,
    ONE_COURSE,
    OTHER,
    SOME_COURSES,
    activate,
    alone,
    face_edge,
    last_rounds,
    leaves_the_table,
    near_the_edge,
    no_way_out,
    ship_of,
    travel,
)
from tests.squadrons import flying, squadron_scenario

HARD = load_planner_profile("hard")
MANEUVER = ("change_speed", "add_yaw", "course")


def with_settings(**changes):
    return replace(HARD, planner=replace(HARD.planner, **changes))


PLAIN = with_settings(drive_when="never", time_cap_s=None)  # no drive, and nothing that depends on the clock


def start(ruleset):
    g = new_game(ruleset, load_scenario(SCENARIO), 0)
    g.current()
    g.state.obstacles = ()
    return g


def choice(seat, g, d):
    seat.begin_game(g.ctx, d.player)
    return seat.choose(observe(g, d.player), d)


def course_of(g, ship):
    """The course decision of ``ship``'s activation, with a dial that is not navigate; the habits attack for it."""
    ship.dials.insert(0, OTHER)
    g.state.stack[:] = [ActivateShip(ship.uid)]
    g._pending = None
    while (d := g.current()).kind != "course":
        if isinstance(d, Chance):
            g.resolve_chance()
        elif d.kind in ("dial_or_token", "use_command"):
            g.apply(DIAL if d.kind == "dial_or_token" else NOT_NOW)
        else:
            g.apply(habit_choice(g, d, HARD.habits, random.Random(0)))
    return d


def after(g, payload):
    g = g.clone()
    g.apply(payload)
    return g


def finish(g):
    """Play ``g`` on to its end by the habits."""
    while (p := g.current()) is not None:
        if isinstance(p, Chance):
            g.resolve_chance()
        else:
            g.apply(habit_choice(g, p, HARD.habits, g.state.rng))
    return g


def finished(g, payload):
    return finish(after(g, payload))


def habits_pick(g, d):
    return habit_choice(g, d, HARD.habits, random.Random(0))


def is_maneuver(d):
    return d.kind in MANEUVER or (d.kind == "use_command" and d.prompt == NAV)


def spy_on_scores(seat, scored, value=None):
    """Collect every position the seat's evaluator is given; with ``value`` rate each of them so."""
    evaluator = seat.evaluator

    def spy(game, player, weights):
        scored.append(game)
        return evaluator(game, player, weights) if value is None else (value, 0.0)

    seat.evaluator = spy


# ---- what it prefers ----

def shot_or_no_shot(ruleset, speed=2, dial=OTHER, kind="course", answers=()):
    """The last round: some courses of the Victory end with the CR90 in range and arc, others with no shot at all. The
    habits, which only look at the distance, take a course with a poorer shot than the best."""
    g = start(ruleset)
    last_rounds(g, 1)
    ship, enemy, other = g.state.ships
    ship.pose, ship.speed = Pose(300.0, 80.0, -0.15), speed
    enemy.pose = Pose(740.0, 300.0, math.pi / 2)
    other.destroyed = True
    return g, activate(g, dial, kind, *answers)


def test_prefers_course_that_ends_with_a_shot(ruleset):
    g, d = shot_or_no_shot(ruleset)
    shots = {o.payload: threat(finished(g, o.payload))[d.player] for o in d.options}
    assert min(shots.values()) == 0 < max(shots.values())
    seat = PlannerSeat(0, PLAIN)
    chosen = choice(seat, g, d)
    assert shots[chosen] == max(shots.values()) > shots[habits_pick(g, d)]
    assert seat.planned == 1
    assert 0 < seat.plan_max_seconds == seat.plan_seconds


def test_a_speed_is_rated_by_the_best_yaw_and_course_it_leads_to(ruleset, monkeypatch):
    g, d = shot_or_no_shot(ruleset, 1, NAV, "change_speed", (DIAL, DIAL))

    def best(game):
        """The best score the ship's maneuver can still lead to, going through every one of its decisions."""
        p = game.current()
        if p is not None and is_maneuver(p):
            kept = safe_options(game, p, HARD.habits)[0]
            return max(best(after(game, o.payload)) for o in kept)
        return position_score(finish(game), d.player, PLAIN.planner, material_rating, drive=False)

    values = {o.payload: best(after(g, o.payload)) for o in d.options}
    worst = min(values, key=values.get)  # what the habits are made to want: the planner has to find better by itself
    monkeypatch.setattr(planner_module, "habit_choice",
                        lambda game, p, *rest: worst if p.kind == d.kind else habit_choice(game, p, *rest))
    assert values[choice(PlannerSeat(0, PLAIN), g, d)] == max(values.values()) > values[worst]


def test_ties_go_to_the_habits_then_to_option_order(ruleset, monkeypatch):
    g, d = shot_or_no_shot(ruleset)
    kept = safe_options(g, d, HARD.habits)[0]
    seat = PlannerSeat(0, PLAIN)
    spy_on_scores(seat, [], value=1.0)
    assert habits_pick(g, d) == choice(seat, g, d)
    named = kept[-1].payload
    monkeypatch.setattr(planner_module, "habit_choice", lambda *args: named)
    assert choice(seat, g, d) == named
    # Rated below all the others, which tie: the first of those in option order.
    first_scored = []

    def spy(game, player, weights):
        first_scored.append(game)
        return (0.0 if len(first_scored) == 1 else 1.0), 0.0

    seat.evaluator = spy
    assert choice(seat, g, d) == kept[0].payload


# ---- dice ----

def test_every_option_of_a_decision_gets_the_same_dice(ruleset):
    g, d = shot_or_no_shot(ruleset)
    options = len(safe_options(g, d, HARD.habits)[0])
    scored = []
    seat = PlannerSeat(0, replace(PLAIN, planner=replace(PLAIN.planner, samples=2)))
    spy_on_scores(seat, scored)
    choice(seat, g, d)
    streams = [s.state.rng.getstate() for s in scored]
    assert len(streams) == 2 * options
    assert streams[0] != streams[1]
    assert streams == streams[:2] * options


# ---- squadrons in a playout ----

def over_squadrons(seat):
    """A ship about to choose a course at speed 2: some courses end over squadrons of both players, some do not."""
    g = flying([(0, "y-wing-squadron", (400.0, 380.0)), (1, "tie-interceptor-squadron", (400.0, 420.0)),
                (1, "x-wing-squadron", (430.0, 400.0))], speed=2)
    seat.begin_game(g.ctx, 0)
    return g, g.current()


def moves_over(g, payload):
    after_ = g.clone()
    after_.apply(payload)
    return after_.current().kind == "overlapped_squadron"


def test_placing_squadrons_draws_no_dice_so_every_course_sees_the_same(ruleset, monkeypatch):
    """With nothing in range to attack, no course leads to a draw, whether squadrons have to be placed or not."""
    seat, scored, placed = PlannerSeat(0, PLAIN), [], []
    habits = habit_choice

    def spy(game, decision, cfg, rng):
        before = rng.getstate()
        answer = habits(game, decision, cfg, rng)
        assert rng.getstate() == before
        placed.append(decision.kind)
        return answer

    monkeypatch.setattr(planner_module, "habit_choice", spy)
    spy_on_scores(seat, scored)
    g, d = over_squadrons(seat)
    assert len({moves_over(g, o.payload) for o in d.options}) == 2
    plan = planner_module._Plan(0, False, None)
    for option in d.options:
        seat._value(g, option.payload, 0, plan, 5)
    assert {"overlapped_squadron", "place_squadron"} <= set(placed)
    streams = [s.state.rng.getstate() for s in scored]
    assert len(streams) == len(d.options) and streams == [random.Random(5).getstate()] * len(streams)


def test_the_value_of_a_course_does_not_depend_on_the_ones_tried_before(ruleset):
    seat = PlannerSeat(0, PLAIN)
    g, d = over_squadrons(seat)
    plan, courses = planner_module._Plan(0, False, None), [o.payload for o in d.options]

    def values(order):
        return {c: seat._value(g, c, 0, plan, 5) for c in order}

    assert values(courses) == values(courses[::-1])


@pytest.mark.parametrize("auto_single", (False, True))
def test_a_playout_stops_at_the_next_squadron_to_activate(ruleset, monkeypatch, auto_single):
    """Player 0 has one squadron, which is no choice: the engine activates it by itself if it answers such questions, as
    in a game, and the playout goes on through that activation to player 1's choice of two. Else it stops at once."""
    seat, scored, asked = PlannerSeat(0, PLAIN), [], []
    habits = habit_choice

    def spy(game, decision, cfg, rng):
        asked.append(decision.kind)
        return habits(game, decision, cfg, rng)

    monkeypatch.setattr(planner_module, "habit_choice", spy)
    spy_on_scores(seat, scored)
    g, d = over_squadrons(seat)
    g.state.stack.insert(0, SquadronPhase())
    g = Game.from_state(g.state, g.ctx, auto_single=auto_single)
    seat._value(g, d.options[0].payload, 0, planner_module._Plan(0, False, None), 5)
    end = scored[0]
    assert end.current().kind == "activate_squadron" and "activate_squadron" not in asked
    assert [s.activated for s in end.state.squadrons] == [auto_single, False, False]
    assert ("squadron_action" in asked) == auto_single
    assert len(end.current().options) == (2 if auto_single else 1)


def test_same_seed_same_game_with_squadrons():
    def answers():
        few = replace(PLAIN, planner=replace(PLAIN.planner, course_cap=4))
        few = replace(few, habits=replace(few.habits, table_safety_node_budget=200))
        return play(RULESET, squadron_scenario(), [PlannerSeat(4, few), HabitSeat(5)], 4).answers

    assert answers() == answers()


# ---- the drive ----

def with_scores(ruleset, lost):
    """The learning game with the ships ``lost`` destroyed; player 0 has one ship (uid 0), player 1 two (1 and 2)."""
    g = start(ruleset)
    for ship in g.state.ships:
        ship.destroyed = ship.uid in lost
    return g


def test_drive_applies_unless_ahead_or_when_losing(ruleset):
    ahead = with_scores(ruleset, {1})  # player 0 is ahead, player 1 behind
    level = with_scores(ruleset, set())
    first = level.state.first_player
    assert ahead.result().scores[0] > ahead.result().scores[1] and level.result().scores == (0, 0)

    def applies(game, player):
        return {when for when in DRIVE_WHEN if drive_applies(game, player, when)}

    assert applies(ahead, 0) == {"always"}
    assert applies(ahead, 1) == {"always", "not_ahead", "losing"}
    assert applies(level, first) == {"always", "not_ahead", "losing"}
    assert applies(level, 1 - first) == {"always", "not_ahead"}  # the tie rule gives it the game


def test_drive_rejects_an_unknown_setting(ruleset):
    with pytest.raises(ValueError, match="sometimes"):
        drive_applies(start(ruleset), 0, "sometimes")


def test_longest_range_is_the_farthest_band_any_die_reaches(ruleset):
    g = start(ruleset)
    ruler = g.ctx.measurements.ruler
    card_id = ship_of(g).card_id
    victory = g.ctx.cards[card_id]
    none = {zone: (0, 0, 0) for zone in victory.battery}

    def reach(**zones):
        cards = {card_id: replace(victory, battery={**none, **zones})}
        return longest_range(replace(g.ctx, cards=cards), card_id)

    assert longest_range(g.ctx, card_id) == ruler.long_mm
    assert reach(front=(0, 0, 3), rear=(1, 0, 0)) == ruler.long_mm
    assert reach(front=(0, 0, 3), left=(0, 1, 0)) == ruler.medium_mm
    assert reach(front=(0, 0, 3)) == ruler.close_mm
    assert reach() is None


def test_closing_distance_is_what_lies_beyond_the_longest_range(ruleset):
    g = start(ruleset)
    victory, enemy, other = g.state.ships
    other.destroyed = True
    reach, cap = g.ctx.measurements.ruler.long_mm, 700.0
    victory.pose = Pose(100.0, 450.0, 0.0)

    def closing(x, player=0):
        enemy.pose = Pose(x, 450.0, 0.0)
        return closing_distance(g, player, cap), nearest_enemy_distance(g, 0)

    beyond, near = closing(300.0)
    assert beyond == 0 and near < reach
    (nearer, d1), (farther, d2) = closing(600.0), closing(700.0)
    assert reach < d1 < d2 < cap
    assert (nearer, farther) == (pytest.approx(d1 - reach), pytest.approx(d2 - reach))
    far, d = closing(1500.0)
    assert d > cap and far == pytest.approx(cap - reach)
    enemy.destroyed = True
    assert closing(1500.0)[0] == 0  # nobody left to close with
    assert closing(1500.0, player=1)[0] == 0  # nor a ship of its own
    enemy.destroyed = other.destroyed = False
    other.pose = Pose(1400.0, 450.0, 0.0)
    each = [nearest_enemy_distance(g, uid) for uid in (1, 2)]
    assert closing(1500.0, player=1)[0] == pytest.approx(sum(min(d, cap) - reach for d in each))


def test_an_unarmed_ship_has_nothing_to_close_for(ruleset):
    g = start(ruleset)
    card_id = ship_of(g).card_id
    card = g.ctx.cards[card_id]
    unarmed = replace(card, battery={zone: (0, 0, 0) for zone in card.battery})
    assert closing_distance(g, 0, 2000.0) > 0
    g.ctx = replace(g.ctx, cards={**g.ctx.cards, card_id: unarmed})
    assert closing_distance(g, 0, 2000.0) == 0


def test_score_subtracts_the_closing_distance_only_with_the_drive(ruleset):
    g = start(ruleset)
    cfg = replace(HARD.planner, drive_close=0.25)
    difference, _ = material_rating(g, 1, cfg.weights)
    beyond = closing_distance(g, 1, cfg.drive_distance_cap_mm)
    assert beyond > 0
    assert position_score(g, 1, cfg, material_rating, drive=False) == difference
    assert position_score(g, 1, cfg, material_rating, drive=True) == pytest.approx(difference - 0.25 * beyond)


def crippled_and_destroyed(ruleset, uid, near, evaluator, drive):
    """The Victory's score with enemy ``uid`` in front of it at its last hull point, and with it destroyed; the other
    enemy is in range too (``near``) or far away."""
    g = start(ruleset)
    victory, target, other = g.state.ships[0], g.state.ships[uid], g.state.ships[3 - uid]
    victory.pose = Pose(900.0, 300.0, math.pi / 2)
    target.pose = Pose(900.0, 480.0, -math.pi / 2)
    other.pose = Pose(1100.0, 500.0, -math.pi / 2) if near else Pose(100.0, 850.0, -math.pi / 2)
    target.shields = {zone: 0 for zone in target.shields}
    target.facedown = ["structural_damage"] * (g.ctx.cards[target.card_id].hull - 1)
    crippled = position_score(g, 0, HARD.planner, evaluator, drive)
    target.destroyed = True
    return crippled, position_score(g, 0, HARD.planner, evaluator, drive)


@pytest.mark.parametrize("drive", (True, False))
@pytest.mark.parametrize("near", (True, False))
@pytest.mark.parametrize("uid", (1, 2))
def test_a_destroyed_enemy_scores_above_one_at_its_last_hull_point(ruleset, uid, near, drive):
    crippled, destroyed = crippled_and_destroyed(ruleset, uid, near, material_capped_rating, drive)
    assert destroyed > crippled
    # Without the cap that holds only while the other enemy is there to be threatened instead.
    crippled, destroyed = crippled_and_destroyed(ruleset, uid, near, material_rating, drive)
    assert (destroyed > crippled) == near


def test_the_seat_rates_with_the_evaluator_of_its_profile():
    assert PlannerSeat(0, HARD).evaluator is material_capped_rating
    assert PlannerSeat(0, with_settings(evaluator="material")).evaluator is material_rating


def test_the_drive_is_decided_before_any_option_is_tried(ruleset, monkeypatch):
    """The Victory can ram the CR90, one card from destruction, and go ahead; the Nebulon-B is out of its range."""
    g = start(ruleset)
    victory, target, other = g.state.ships
    victory.pose, victory.speed = Pose(300.0, 300.0, 0.0), 2
    target.pose, other.pose = Pose(60.0, 850.0, 0.0), Pose(300.0, 860.0, 0.0)
    d = course_of(g, victory)
    target.pose = Pose(480.0, 370.0, math.pi / 2)  # only now, so that the attack is over
    deck = g.state.decks[g.state.deck_of_player[target.owner]]
    target.facedown = [deck.draw.pop() for _ in range(g.ctx.cards[target.card_id].hull - 1)]
    assert g.result().scores == (0, 0)

    def drives(position):
        """For each position scored: whether the player is ahead in it, and whether the drive counted."""
        seen = []

        def spy(game, player, cfg, evaluator, drive):
            score = position_score(game, player, cfg, evaluator, drive)
            closing = cfg.drive_close * closing_distance(game, player, cfg.drive_distance_cap_mm)
            ahead = not drive_applies(game, player, "not_ahead")
            assert (closing > 0) == ahead  # with the CR90 gone, the nearest enemy is out of range
            assert score == pytest.approx(evaluator(game, player, cfg.weights)[0] - drive * closing)
            seen.append((ahead, drive))
            return score

        monkeypatch.setattr(planner_module, "position_score", spy)
        choice(PlannerSeat(0, HARD), position, d)
        return set(seen)

    assert drives(g) == {(True, True), (False, True)}
    won = g.clone()  # ahead before the move: no option gets it
    won.state.ships[1].destroyed = True
    assert drives(won) == {(True, False)}


# ---- plan share ----

class Watched(PlannerSeat):
    """Notes each maneuver decision that both table checks leave a choice: its round, its ship and whether it was
    planned."""

    def begin_game(self, ctx, player):
        super().begin_game(ctx, player)
        self.asked = []
        self.left = 0

    def _filtered(self, *args):
        decision = super()._filtered(*args)
        self.left = len(decision.options)
        if is_maneuver(decision):
            game = determinize(args[0], self.ctx, random.Random(0))
            self.left = len(options_without_token(game, decision, HARD.habits))
        return decision

    def choose(self, obs, decision):
        before = self.planned
        payload = super().choose(obs, decision)
        if is_maneuver(decision) and self.left > 1:
            self.asked.append((obs.round, dict(decision.context)["ship"], self.planned > before))
        else:
            assert self.planned == before
        return payload


@pytest.mark.parametrize("seed", range(2))
def test_plan_share_zero_replays_habit_seat(seed):
    seats = [PlannerSeat(seed * 2 + p, with_settings(plan_share=0.0)) for p in (0, 1)]
    planned = play(RULESET, SCENARIO, seats, seed)
    assert planned == play(RULESET, SCENARIO, [HabitSeat(seed * 2 + p) for p in (0, 1)], seed)
    assert [s.planned for s in seats] == [0, 0]


def test_plan_share_one_always_plans():
    seats = [Watched(p, HARD) for p in (0, 1)]
    play(RULESET, SCENARIO, seats, 0)
    for seat in seats:
        assert seat.asked and all(planned for *_, planned in seat.asked)
        assert seat.planned == len(seat.asked)


def test_plan_share_is_drawn_once_an_activation():
    seat = Watched(0, with_settings(plan_share=0.5))
    by_activation = {}
    for seed in range(3):
        play(RULESET, SCENARIO, [HabitSeat(1), seat], seed)
        for round_, uid, planned in seat.asked:
            by_activation.setdefault((seed, round_, uid), set()).add(planned)
    assert all(len(outcomes) == 1 for outcomes in by_activation.values())
    assert {planned for outcomes in by_activation.values() for planned in outcomes} == {True, False}
    assert max(sum(1 for a in by_activation if a[0] == s) for s in range(3)) > 1


# ---- caps ----

def test_time_cap_zero_plays_habit_choice_and_game_completes(ruleset):
    g, d = shot_or_no_shot(ruleset)
    seat = PlannerSeat(0, with_settings(drive_when="never", time_cap_s=0.0))
    scored = []
    spy_on_scores(seat, scored)
    assert choice(seat, g, d) == habits_pick(g, d) != choice(PlannerSeat(0, PLAIN), g, d)
    assert len(scored) == 1
    seats = [PlannerSeat(p, with_settings(time_cap_s=0.0)) for p in (0, 1)]
    assert play(RULESET, SCENARIO, seats, 0).result.winner in (0, 1)
    assert all(s.planned for s in seats)


def many_courses(ruleset):
    """The Nebulon-B at its top speed in the middle of the table, its course pending."""
    g = start(ruleset)
    ship, area = g.state.ships[2], g.ctx.play_area
    ship.pose = Pose(area.width_mm / 2, area.depth_mm / 2, 0.0)
    ship.speed = max(g.ctx.cards[ship.card_id].speed_chart)
    return g, course_of(g, ship)


def test_course_cap_tries_an_even_spread_and_the_habits_choice(ruleset, monkeypatch):
    g, d = many_courses(ruleset)
    kept = [o.payload for o in safe_options(g, d, HARD.habits)[0]]
    cap = 3
    assert len(kept) > 3 * cap
    applied = []
    clone_type = type(g)
    real = clone_type.apply

    def spy(self, payload):
        if self.current().kind == "course":
            applied.append(payload)
        real(self, payload)

    monkeypatch.setattr(clone_type, "apply", spy)
    seat = PlannerSeat(0, replace(PLAIN, planner=replace(PLAIN.planner, course_cap=cap)))
    for named in (kept[0], kept[1]):  # in the spread, and not
        applied.clear()
        monkeypatch.setattr(planner_module, "habit_choice",
                            lambda game, p, *rest, n=named: n if p == replace(d, options=p.options)
                            else habit_choice(game, p, *rest))
        choice(seat, g, d)
        assert applied[0] == named and len(set(applied)) == len(applied)
        spread = [kept.index(c) for c in applied if c != kept[1]]
        assert len(spread) == cap
        gaps = [b - a for a, b in zip(sorted(spread), sorted(spread)[1:])]
        assert max(gaps) - min(gaps) <= 1 and len(kept) - max(spread) <= max(gaps)


# ---- the table check ----

@pytest.mark.parametrize("room", (ONE_COURSE, SOME_COURSES))
def test_planner_never_picks_a_filtered_option(ruleset, room):
    g, d = near_the_edge(ruleset, room)
    doomed = {o.payload for o in d.options if leaves_the_table(g, o.payload)}
    assert doomed
    seat = PlannerSeat(0, HARD)
    scored = []
    spy_on_scores(seat, scored)
    assert choice(seat, g, d) not in doomed
    kept = len(d.options) - len(doomed)
    assert len(scored) == (kept if kept > 1 else 0)
    assert seat.forced_losses == 0


def test_the_table_check_also_covers_decisions_inside_a_playout(ruleset, monkeypatch):
    g = start(ruleset)
    alone(g)
    ship_of(g).speed = 1
    ship_of(g).pose = Pose(g.ctx.play_area.width_mm / 2, g.ctx.play_area.depth_mm / 2, 0.0)
    d = activate(g, NAV, "change_speed", DIAL, DIAL)
    assert 0 in {o.payload for o in d.options}
    checked, scored = [], []

    def one_course(game, decision, cfg):
        assert cfg == HARD.habits
        checked.append(decision.kind)
        return (decision.options[-1:] if decision.kind == "course" else decision.options), False

    monkeypatch.setattr(planner_module, "safe_options", one_course)
    seat = PlannerSeat(0, PLAIN)
    spy_on_scores(seat, scored)
    choice(seat, g, d)
    assert checked.count("course") > 1
    assert len(scored) == checked.count("course") + 1  # speed 0 has one course, which the engine takes by itself


@pytest.mark.parametrize(("uid", "lost", "others"), [(1, (), {0, 2}), (0, (1,), {2})])
def test_the_habits_move_every_other_ship_in_a_playout(ruleset, monkeypatch, uid, lost, others):
    """Player 1's CR90 moves first in the round: with one ship left to activate a side, the playout goes on through the
    opponent's Victory and its own Nebulon-B. Then the same for the Victory, with only the Nebulon-B to follow."""
    g = start(ruleset)
    for ship in g.state.ships:
        ship.destroyed = ship.uid in lost
    g.state.first_player = g.state.turn_player = g.state.ships[uid].owner
    while (d := g.current()).kind != "course":
        if isinstance(d, Chance):
            g.resolve_chance()
        elif d.kind == "activate_ship":
            g.apply(("ship", uid))
        else:
            g.apply(habits_pick(g, d))
    assert dict(d.context)["ship"] == uid
    searched, asked = [], []
    seat = PlannerSeat(0, PLAIN)
    best = seat._best

    def spy_best(game, decision, *args):
        searched.append((decision.player, dict(decision.context)["ship"]))
        return best(game, decision, *args)

    def spy_habits(game, decision, *args):
        if is_maneuver(decision):
            asked.append(dict(decision.context)["ship"])
        return habit_choice(game, decision, *args)

    seat._best = spy_best
    monkeypatch.setattr(planner_module, "habit_choice", spy_habits)
    choice(seat, g, d)
    assert set(searched) == {(d.player, uid)}
    assert set(asked) == {uid} | others


# ---- not counting on a navigate token ----

def token_or_no_token(ruleset):
    """``near_the_edge`` with a navigate token in hand: after some courses only that token, spent next round to stop,
    keeps the ship on the table; after others it needs none. Returns the game, its course decision and the first."""
    g, d = near_the_edge(ruleset, SOME_COURSES)
    needy = {o.payload for o in d.options if leaves_the_table(g, o.payload)}  # asked before it holds the token
    assert 0 < len(needy) < len(d.options) - 1
    ship_of(g).command_tokens = [NAV]
    assert safe_options(g, d, HARD.habits) == (d.options, False)  # the table check counts on the token
    return g, d, needy


def test_planner_takes_a_course_that_needs_no_token_later(ruleset):
    g, d, needy = token_or_no_token(ruleset)
    wanted = {ship_of(finished(g, p)).pose for p in needy}

    def likes_the_needy(game, player, weights):
        return float(ship_of(game).pose in wanted), 0.0

    def chosen(rely):
        seat = PlannerSeat(0, with_settings(drive_when="never", time_cap_s=None, rely_on_navigate_token=rely))
        seat.evaluator = likes_the_needy
        return choice(seat, g, d)

    assert chosen(True) in needy
    assert chosen(False) not in needy


def test_the_time_cap_falls_back_on_a_course_that_needs_no_token(ruleset, monkeypatch):
    g, d, needy = token_or_no_token(ruleset)
    kept = [o.payload for o in d.options if o.payload not in needy]
    asked = []

    def first(game, decision, *rest):
        asked.append([o.payload for o in decision.options])
        return decision.options[0].payload

    monkeypatch.setattr(planner_module, "habit_choice", first)
    assert choice(PlannerSeat(0, with_settings(time_cap_s=0.0)), g, d) == kept[0]
    assert asked[0] == kept


def test_every_option_stays_when_all_need_the_token(ruleset):
    g = start(ruleset)
    alone(g)
    last_rounds(g, 2)
    face_edge(g, 1.2 * travel(g, 1), 1)
    ship_of(g).dials = [OTHER]
    d = activate(g, OTHER, "course")
    ship_of(g).command_tokens = [NAV]
    kept = replace(d, options=safe_options(g, d, HARD.habits)[0])
    without = g.clone()
    ship_of(without).command_tokens = []
    assert len(kept.options) > 1 and all(leaves_the_table(without, o.payload) for o in kept.options)
    assert options_without_token(g, kept, HARD.habits) == kept.options


@pytest.mark.parametrize("rely", (True, False))
def test_the_token_setting_covers_the_decision_and_those_in_its_playouts(ruleset, monkeypatch, rely):
    g, d = shot_or_no_shot(ruleset, 1, NAV, "change_speed", (DIAL, DIAL))
    checked = set()

    def spy(game, decision, cfg):
        checked.add(decision.kind)
        return options_without_token(game, decision, cfg)

    monkeypatch.setattr(planner_module, "options_without_token", spy)
    choice(PlannerSeat(0, with_settings(rely_on_navigate_token=rely)), g, d)
    assert checked == (set() if rely else set(MANEUVER))


def test_one_course_left_by_the_token_check_is_answered_at_once(ruleset):
    g, d = near_the_edge(ruleset, ONE_COURSE)
    only, = (o.payload for o in d.options if not leaves_the_table(g, o.payload))
    ship_of(g).command_tokens = [NAV]
    assert len(safe_options(g, d, HARD.habits)[0]) > 1
    seat, scored = PlannerSeat(0, HARD), []
    spy_on_scores(seat, scored)
    assert choice(seat, g, d) == only
    assert (seat.planned, scored) == (0, [])


def test_the_position_that_cost_hard_a_ship_off_the_table(ruleset):
    """Round 3 of two core games (seeds 6 and 14) in which hard, counting on its token, took this course; Life Support
    Failure then took the token, and the Victory left the table."""
    g = start(ruleset)
    g.state.round = 3
    ship = ship_of(g)
    ship.pose, ship.speed, ship.dials = Pose(392.3, 367.0, 2.7), 2, ["concentrate_fire", "repair"]
    d = course_of(g, ship)
    ship.command_tokens = [NAV]
    taken = ("course", (0, 0), "left")
    after_token = after(g, taken)
    advance_past_move(after_token, ship.uid)
    budget = HARD.habits.table_safety_node_budget
    grades = [grade_ship(after_token, ship.uid, moved_this_round=True, navigate_token=held, budget=budget)
              for held in (True, False)]
    assert grades == [Grade.SAFE, Grade.DOOMED]
    assert taken in {o.payload for o in safe_options(g, d, HARD.habits)[0]}
    kept = {o.payload for o in options_without_token(g, d, HARD.habits)}
    assert taken not in kept
    assert choice(PlannerSeat(0, HARD), g, d) in kept


# ---- Review Focus 1: one option, and ships lost in their own playout ----

def test_single_option_and_ship_destroyed_in_playout(ruleset):
    g, d = near_the_edge(ruleset, ONE_COURSE)
    seat = PlannerSeat(0, HARD)
    assert not leaves_the_table(g, choice(seat, g, d))
    assert seat.planned == 0  # one course left: nothing to plan

    g, d = no_way_out(ruleset)  # every course ends off the table, and the fleet with it
    assert all(finished(g, o.payload).state.ships[0].destroyed for o in d.options)
    assert choice(seat, g, d) in {o.payload for o in d.options}
    assert (seat.planned, seat.forced_losses) == (1, 1)


def test_a_course_that_destroys_the_ship_by_overlap_is_rated_not_an_error(ruleset):
    """The Nebulon-B, one card from destruction, with the Victory across its way: some courses end on it."""
    g = start(ruleset)
    victory, _, ship = g.state.ships
    area = g.ctx.play_area
    ship.pose, ship.speed = Pose(area.width_mm / 2, area.depth_mm / 2, 0.0), 2
    deck = g.state.decks[g.state.deck_of_player[ship.owner]]
    ship.facedown = [deck.draw.pop() for _ in range(g.ctx.cards[ship.card_id].hull - 1)]
    victory.pose = Pose(ship.pose.x + 190.0, ship.pose.y + 60.0, math.pi / 2)
    victory.speed = 0
    d = course_of(g, ship)
    assert not ship.destroyed
    lost = {o.payload: finished(g, o.payload).state.ships[2].destroyed for o in d.options}
    assert set(lost.values()) == {True, False}
    # Rated without the threat, which can make a ship close to a stronger enemy worth less than none.
    weights = {**PLAIN.planner.weights, "threat": 0.0}
    seat = PlannerSeat(0, replace(PLAIN, planner=replace(PLAIN.planner, weights=weights)))
    assert lost[choice(seat, g, d)] is False
    assert seat.planned == 1


# ---- seats and games ----

def test_same_seed_same_game():
    def record():
        """Hard against medium, seeded as the registry seeds them, without the time cap: nothing hangs on the clock."""
        profiles = [load_planner_profile(name) for name in ("hard", "medium")]
        seats = [PlannerSeat(3 * 2 + player, replace(p, planner=replace(p.planner, time_cap_s=None)))
                 for player, p in enumerate(profiles)]
        return play(RULESET, SCENARIO, seats, 3)

    assert record() == record()


def test_counters_start_again_with_each_game():
    seat = PlannerSeat(0, HARD)
    play(RULESET, SCENARIO, [seat, HabitSeat(1)], 0)
    assert seat.planned > 1 and 0 < seat.plan_max_seconds < seat.plan_seconds
    seat.begin_game(seat.ctx, 0)
    assert (seat.planned, seat.plan_seconds, seat.plan_max_seconds) == (0, 0.0, 0.0)


@pytest.mark.parametrize(("name", "factory"), [("hard", hard_seat), ("medium", medium_seat)])
def test_levels_are_registered(name, factory):
    for player in (0, 1):
        seat, made = make_seat(name, 5, player), factory(seed=5, player=player)
        assert isinstance(seat, PlannerSeat) and isinstance(made, PlannerSeat)
        assert seat.profile == made.profile == load_planner_profile(name)
        assert seat.rng.getstate() == made.rng.getstate() == HabitSeat(5 * 2 + player).rng.getstate()
    assert seat_styles(name) == []


def test_seat_takes_a_profile_by_name_path_or_value(tmp_path):
    assert PlannerSeat(0).profile == PlannerSeat(0, "hard").profile == PlannerSeat(0, HARD).profile == HARD
    with pytest.raises(ValueError, match="beginner.toml.*'search'"):
        PlannerSeat(0, "beginner")
    with pytest.raises(TypeError, match="BotProfile"):
        PlannerSeat(0, load_profile("beginner"))


def test_wrong_evaluator_or_weights_fail_when_the_seat_is_made():
    with pytest.raises(ValueError, match="oracle"):
        PlannerSeat(0, with_settings(evaluator="oracle"))
    with pytest.raises(ValueError, match="threat"):
        PlannerSeat(0, with_settings(weights={"damage": 1.0, "shields": 1.0}))


def test_choose_before_begin_game_raises():
    with pytest.raises(RuntimeError, match="begin_game was not called"):
        PlannerSeat(0).choose(None, None)


def test_playouts_start_from_what_the_seat_can_see(ruleset, monkeypatch):
    g, d = shot_or_no_shot(ruleset)
    seat = PlannerSeat(0, PLAIN)
    made = []

    def spy(obs, ctx, rng, *rest):
        made.append((obs, rng))
        return determinize(obs, ctx, rng, *rest)

    monkeypatch.setattr(planner_module, "determinize", spy)
    choice(seat, g, d)
    assert made == [(observe(g, d.player), seat.rng)]
