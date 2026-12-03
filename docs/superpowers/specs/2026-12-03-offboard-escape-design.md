# Keeping bots on the table: escape check and search expansion order

Date: 2026-12-03. Status: draft for Carter's approval. Size: a small change (short design).

## Why

Bots often fly their ships off the table, which destroys the ship and gives its points to the opponent (the engine's
`CheckPlayArea`, per the official rule). Carter asked why, and for a heuristic that weighs against moves that leave a
ship unable to stay on the table.

Diagnosis (about 100 logged games on `core_learn`, 2026-12-03):

1. **Horizon trap (most losses).** A ship ends a round fast and near an edge. Next round it must move at that speed
   and no course stays on the table. The search stops at round end and never sees it. The habit course rule only
   keeps the end position 50 mm (`edge_margin_mm`) from the edge, well under one speed-3 move. Habit vs habit: the
   CR90 left the table in round 5 in 12 of 20 games. Nearly every trapped ship could have escaped by slowing down,
   but the habit dial picks `concentrate_fire`, not `navigate`, once an enemy is near.
2. **Expansion-order bug.** A CR90 at speed 4 with added yaw has up to 144 courses, and the beginner runs 60
   iterations. Unvisited options are expanded in list order, so each tried course gets one visit and the most-visited
   tie goes to the first option in the list (the hardest right turn). This happened in 2 of 4 beginner self-play games
   checked, both off the table.

## Goals, non-goals, anti-goals

- Goal: far fewer off-table losses for the habit bot, the beginner and every play style, without making the bots
  timid near edges they can actually use.
- Goal: the search spends its iterations on sensible courses first when it cannot try them all.
- Non-goal: searching past round end (Carter's later AI rethink). Non-goal: obstacles or ships in the escape check.
- Anti-goal: a noticeably slower beginner (target: mean searched-decision time within about 10% of today's ~315 ms).
- Constraint: no hardcoded numbers; every weight and switch in the bot data files (Carter's rule).

## Approaches considered

1. **Escape check** (Carter picked this, 2026-12-03): test whether a ship can stay on the table next round, and penalize
   positions where it cannot. Cheap, targeted, works for both the habit bot and the search.
2. Search past round end: general, but much slower; belongs to the later AI rethink.
3. Edge margin scaled by speed: simplest, but keeps ships off edges they could safely use.

Plus, for the bug: expand unvisited search options in the habit policy's preferred order (Carter approved with 1).

## Design

**Escape check** (a new bot helper, e.g. `armada/bots/escape.py`). For a ship at its current pose and speed it
answers one of three levels:

- `free`: some course at its current speed (chart yaw only) ends with the base fully on the table;
- `needs_navigate`: none does, but one does with a navigate (speed one up or down within the chart and the
  ruleset's `min_speed`, plus one added click on any joint); speed 0 always counts as on the table;
- `trapped`: neither.

It reuses the engine's course geometry (`legal_clicks`, `final_pose`, `inside_play_area`), ignores ships, obstacles and
the tool-overlap rule, and stops at the first safe course. Courses are tried straightest first so the common case
exits early. The navigate rules (by how much speed and yaw change) are read from the ruleset's command data, not
written in the helper.

**Where it is used:**

- Evaluator (`material`): a new weight per level, `trapped` and `needs_navigate`, each taking that fraction of the
  ship's fleet points off its owner's earned score. `needs_navigate` only applies when the ship has no navigate
  token and no navigate dial waiting. Both weights go in `[search.weights]` of `beginner.toml` and can be overridden
  per style.
- Habit course rule: the `offboard_penalty` also applies to a course whose end position is `trapped`, and to
  `needs_navigate` when the ship has no navigate coming (replacing the fixed-margin-only test; `edge_margin_mm` stays
  as an extra margin). This also steers the aggressive styles, whose course is habit-only.
- Habit dial rule: a ship that would be `needs_navigate` or worse after a straight move at its current speed sets
  `navigate`, whatever the enemy distance. Switched by a habit setting (e.g. `escape_dial = true`).

**Search expansion order** (`ismcts`): a node expands its unvisited options in an order given by an optional
callback, worked out once per node and kept in it. The beginner seat supplies the habit policy's ranking for the
decision kinds named in a new `[search]` setting (e.g. `ordered_kinds = ["course"]`); other kinds and other games keep
list order. The root pick breaks visit ties in the same order. With no callback the search behaves exactly as today
(the toy-game tests stay bit-identical).

## Testing and tuning

- Unit tests on hand-placed ships: a ship pointed at a near edge at speed 3 is `trapped`; the same ship at speed 1 is
  `needs_navigate` or `free`; a ship in the middle is `free`. Thresholds are read from config, not literals.
- An ordering test: with more options than iterations, the pick is the habit's preferred option, not the first.
- Arena check before and after (same seeds as the diagnosis): off-table losses per game for habit vs habit, beginner
  vs beginner and the style pairs, win rates against habit and random, and the speed benchmark. Weights tuned with the
  arena and noted in the data files' comments, as with the threat weight.

## Left to the builder

The exact course order for the early exit, caching within one evaluation, the helper's module name, and how the
habit ranking is exposed to the search seat.


> **Deviation (2026-12-03, measured):** the search orders courses by safety penalty only (`course_safety_ranking`), not the habit's full preferred order, because the full order cost strength. The habit course rule also gained `leave_table_penalty`. The escape cost is credited to the opponent's earned (like damage) rather than subtracted from the owner's, so the aggression-weighted total also drops for a side's own trapped ship.
