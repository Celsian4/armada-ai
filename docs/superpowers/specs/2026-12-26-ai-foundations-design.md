# AI foundations: keeping ships on the table, speed fixes, and fairer tests

Date: 2026-12-26. Status: draft for Carter's approval. Size: a project (full design).

This is step 1 of the planner ladder Carter chose on 2026-12-26. The options, the measurements behind them and the
later steps are in the options document "Improving the Armada AI: options and recommendation"
(https://claude.ai/artifact/SzsU4posTC2QvTgvSpT2X9). The throwaway scripts that produced the numbers are in the
project files under `ai-redesign/lab/` (not product code; read them for ideas, do not copy them in).

## 1. Why

Carter asked for a better AI: a beginner that never sends ships off the edge, medium and hard levels, a faster bot
and a way to make it strong. Measured on main after the new ships merged (core learning scenario, 40 games):

- The beginner against itself loses 26 of 120 ships off the table edge.
- With a rule that removes options that doom a ship, it lost 0 of 120, and the same rule lost none in over 1,000
  other ship-games, including 400 point games on the standard table with damage card effects on.
- Two small speed fixes made a beginner decision 1.6 times faster with unchanged play.
- The fast geometry build fails on main since PR 12, and the website's deploy never compiles it.
- The core learning scenario is a poor judge of strength: with equal bots, the side holding the Victory wins about
  84% of games, and the tie rule decides many others.

Steps 2 and 3 (the move planner as hard, medium as the planner held back, then experiments that raise hard) need
all of this in place first: a shared safety rule, a faster engine to test on, and a test set that can tell two
good bots apart.

## 2. Goals, non-goals, anti-goals

Goals:

1. No bot seat (habit, beginner, every play style) picks an option that dooms one of its ships to leave the table
   while another option does not. Measured: 0 ships lost off the table over the test sets in section 7.
2. A searched beginner decision is at least 1.5 times faster than on main today, and the fast geometry build works
   again, on a developer machine and on the website's server.
3. The arena can report ships lost off the table, and can play a mixed set of fleets with every match-up played
   from both sides, with a paired average margin and its standard error.
4. The strength and play style checks are measured again and pinned to the new behaviour, including the style
   step that fails on main today (9.5 where the test wants 10).

Non-goals: the move planner, the medium and hard levels, the difficulty picker on the website, tuning of habits or
weights, squadrons. Human players are not restricted or warned by the safety rule. The `random` seat is left as it
is: it is the baseline that plays anything legal.

Anti-goals:

- A safety rule that is a penalty or a weight. It must remove options before any scoring, so that no score can buy
  a ship's loss. (PR 8 was a penalty that looked one round ahead; Carter rejected it.)
- Bots that turn timid near edges they can use. The rule may only ever remove an option that provably dooms the
  ship, or that needs a navigate the ship is not sure to have.
- Any change to what the rules engine computes. Recorded games must replay exactly as before, and the speed fixes
  must give records identical to main's for the same seats and seeds.
- A slower beginner.

## 3. Constraints

- Carter's rules: no hardcoded numbers (every budget, size and switch in the data files); new behaviour can be
  switched off; build subagent-driven with a review of each task.
- Bots see only their observation. The safety rule works on what the bot's own ship can do, which the observation
  holds in full (its pose, speed, queued dials and command tokens).
- The compiled and pure geometry must keep giving identical records (`pytest -m parity`).
- Python 3.13, standard library only in the engine and bots, as today.

## 4. Approaches considered for the safety rule

1. **Option filter with a look to the end of the game** (chosen; Carter picked the planner ladder, of which this
   is the first part). Before a bot answers a decision that affects where a ship can go, each option is graded by
   whether the ship can still stay on the table until the last round. Only the best-graded options go on to the
   bot's normal choice. A guarantee instead of a preference, and cheap (0.5 to 4 ms per decision in the lab).
2. Penalty in the scoring, one round ahead (PR 8). Rejected by Carter on 2026-12-04; it left 5 ships lost in 20
   games because a score can outweigh a penalty and one round is too short a view.
3. Edge margin that grows with speed. Simplest, but it keeps ships away from edges they can use safely and still
   gives no guarantee.

## 5. Design

### 5.1 The table safety check (`armada/bots/table_safety.py`, new)

One question, asked about one ship: **from this pose, at this speed, with these command dials queued, can the
ship make a legal maneuver in every remaining round and end each one with its whole base on the table?**

Definitions:

- *Rounds left* is the ruleset's round count less the current round, counting only rounds in which this ship has
  not yet moved.
- A round's move is a course the ship's speed chart allows at its speed, on either side of the tool, less the
  courses the engine drops because the ship would end on the tool. Other ships and obstacles are ignored in
  future rounds: an overlap only shortens a move, and an obstacle never removes a ship from the table.
- A speed of 0 is always safe for that round and all later ones.
- The ship may change speed in a round only if it can resolve navigate then: the dial it will reveal that round
  is navigate, or it holds a navigate token. How far navigate changes speed, and the yaw it adds, are read from
  the ruleset's command data (`command.navigate`), not written in the module. A token is spent once.
- Dials already queued are known. Dials not yet set (rounds beyond the queue) are treated two ways, which gives
  the three grades:

| Grade | Meaning |
| --- | --- |
| `SAFE` | A path exists using only the dials already queued and tokens held, with every unset dial counted as not navigate |
| `NEEDS_NAVIGATE` | No such path, but one exists if unset dials may be navigate |
| `DOOMED` | No path either way |

The check is a depth-first search over rounds. For speed it uses a table built once per ship type, speed and yaw
chart: the pose change of each legal course relative to the ship (a course's end pose relative to its start never
depends on where the ship is), with tool-overlapping courses already removed. Courses are tried in the order that
leaves the most room ahead, so open water answers in a handful of steps. Positions already found hopeless are
remembered within one check. A node budget from the data file bounds the work; a check that runs out of budget
answers `DOOMED` for the first pass and is reported as *unknown* to the caller (see 5.2), never as safe.

"On the table" is the engine's own test (`inside_play_area` with the measurements' epsilon), so the rule and the
referee cannot disagree. Yaw limits come through `checks.yaw_limits`, so a damage card that takes turning away is
seen as soon as it is face up.

### 5.2 The option filter

`safe_options(game, decision) -> tuple[Option, ...]`, where `game` is the bot's determinized game. It returns the
decision's options unchanged for every decision kind except these, and only when the deciding player owns the
ship:

| Decision | How each option is graded |
| --- | --- |
| `course` | Run the move itself on a copy (as the habit course rule does today), then grade the ship from its real end pose. A course that ends off the table is `DOOMED` |
| `add_yaw` | The best grade over the courses that joint choice allows |
| `change_speed` | The best grade over the courses at that speed |
| `use_command` for navigate | "Not now" gets the best grade reachable without it this round; the spending options get the best grade reachable with it |
| `dial_or_token` when the dial is navigate | Keeping the dial and taking the token are each graded with what the ship then has |
| `set_dial` | Each command is graded with that dial added to the queue |

Then: keep only the options with the best grade present. If every option has the same grade, nothing is removed
(this includes the case where all are `DOOMED`: the ship is lost whatever it does, and the bot's normal choice
decides how). An *unknown* grade (budget ran out) counts as worse than `SAFE` and better than `DOOMED`.

`NEEDS_NAVIGATE` is honoured automatically: at the next `set_dial` for that ship, the commands that lead to `SAFE`
are exactly those that put navigate where it is needed.

Where it is applied:

- `HabitSeat.choose` and `SearchSeat.choose` filter the decision first. With one option left they answer at once.
  Otherwise the habit policy or the search runs on the filtered decision. The search's root then expands only
  filtered options (the search core already reads its options from the root game's pending decision; the seat
  wraps the root game so that the first pending decision is the filtered one).
- Inside playouts, the habit policy's `course` and `change_speed` rules use a cheap form for both players: look
  `playout_rounds` rounds ahead instead of to the end of the game (default 1; 0 turns it off). This stops the
  search from counting on an opponent that flies off the table. The existing `edge_margin_mm` and
  `offboard_penalty` stay as they are.

Settings, in a new `[table_safety]` table of `armada/data/bots/habits.toml`, validated like the other keys:
`enabled` (true), `node_budget`, `playout_rounds`. A play style may override them like any habit value. With
`enabled = false` the bots play exactly as before this change.

### 5.3 The first-listed-course flaw in the search

When a decision has more options than the search has iterations, every tried option has one visit and the pick is
the first in the list (the hardest turn to one side). The fix: `pick` breaks ties among the most-visited options by
the higher average reward, and only then by list order. `search` returns what `pick` needs. This is my call, not
something Carter chose; it stands or falls on the strength checks in section 7.

### 5.4 Speed fixes

Each is behind a size or switch in `armada/data/performance.toml`, and each must leave game records identical.

1. **Attack options cache.** `targets()` (arc, range and line of sight for one hull zone) is called again and again
   for positions that have not changed; 91% of calls in a search repeat an earlier one. Cache it like the tool
   overlap cache: keyed on every input exactly (attacker, zone, every ship's pose and destroyed flag, the
   attacker's face-up cards, the obstacles, the measurements), bounded size, 0 disables. Lab gain: 1.23x.
2. **Course scoring without copying the game.** The habit course rule copies the whole game once per course to see
   where it ends. Replace the copy with a direct call of the same geometry the `Move` step uses (shared helper, one
   source of truth for "where does this course end and what does it overlap"), so the rule's choices are
   unchanged. Lab gain: 1.34x; both together 1.63x.
3. **Fast build repair.** `python -m armada.build_fast` fails on main: `armada/data/cards.py` builds
   `tuple[int, ...]` where `ShipCard` declares `tuple[int, int, int]`. Fix the types properly (no ignore comments).
   Add a test that runs mypyc's type check over the build's module list whenever the `fast` extra is installed, so
   a later change cannot break the build unnoticed.
4. **Compiled geometry on the website.** The deploy installs `web,test` and never compiles. Add an optional
   setting to the site file (`compile_geometry`, default false so nothing changes for an existing server until it
   is switched on). When true, the deploy installs the `fast` extra, runs `armada.build_fast` in the release, and
   runs the parity check; if any of the three fails it prints why and carries on with the pure Python geometry.
   `deploy/README.md` gains the two lines an operator needs (install a C compiler, set the switch).

The per-ship-type course table of 5.1 is used by the safety check only. The rules engine keeps computing poses as
it does today, so no recorded game can replay differently.

### 5.5 Arena and the mixed test set

- `ArenaResult` gains `off_table`: per seat, the mean number of its ships destroyed by leaving the table, read from
  the final state (a destroyed ship whose base is not inside the play area). The command line prints it.
- A **test set** is a named list of match-ups in `armada/data/bots/benchmarks.toml`: each entry is a scenario file,
  or a recipe for a generated one (ruleset, play area, point limit, the two fleets' card lists, obstacle kinds,
  placement seed). The first set, `mixed`, holds the core learning scenario plus generated 400 point match-ups on
  the standard table that between them use ships of every size and faction and both flotillas and large ships.
  Generated scenarios come from `random_scenario` with the recipe's seed, so a set is the same every run.
- `arena(..., benchmark="mixed", paired=True)` and `--benchmark NAME`: every match-up is played twice with the
  seats swapped, on the same seed. The result adds the paired mean margin (the average over match-ups of seat A's
  mean margin from both sides), its standard error, and how many match-ups seat A came out ahead in.
- Feature switches follow each scenario's own pins and the arena's `--with`/`--without`, as today.

### 5.6 Tests re-measured

`tests/bots/data/strength.toml` and the style thresholds are measured again once 5.1 to 5.4 are in, with the
measurements in the file's comments as today. The beginner-against-habit check changes meaning: with neither side
flying off, the lab found them level (16 wins to 24, margin -2.3 over 40 games), so that check becomes "not worse
than the habit bot by more than a stated margin" on the paired mixed set. Carter's standing rule was that the
beginner need only match the habit bot.

## 6. Order of the build

1. Fast build repair and its test (unblocks compiled runs for everything after).
2. Attack options cache; course scoring without copying. After each, records on fixed seeds are compared with
   main's and must be identical.
3. Arena: `off_table`, test sets, paired play. Measure main's behaviour on the mixed set as the "before" numbers.
4. Table safety check and option filter, the playout form, the search tie-break.
5. Re-measure and re-pin strength, style and benchmark targets; README section; deploy switch.

## 7. How we know it worked

- Unit tests of the safety check on hand-placed ships (thresholds read from config): a ship pointed at a near edge
  at top speed with no navigate is `DOOMED`; the same ship with a navigate dial queued for this round is `SAFE`; the
  same ship whose next unset dial could be navigate is `NEEDS_NAVIGATE`; a ship in open water is `SAFE` within a
  small node count; speed 0 is `SAFE`. A property test: whenever the check says `SAFE`, replaying the path it found
  through the engine's own move keeps the ship on the table.
- Filter tests per decision kind, including "all options doomed returns all options" and `enabled = false`
  returning every decision unchanged.
- Whole-game checks (marked slow): habit mirror, beginner mirror and each play style against neutral on the core
  scenario, and habit and beginner on the mixed set, all with damage card effects on: **0 ships lost off the
  table**. The game counts live in the test data file.
- Speed: the beginner benchmark target is lowered to the new measurement; the goal is at least 1.5x.
- Records identical to main for the speed fixes; `pytest -m parity` passes with the compiled build.

## 8. Known limits

- A ship can still be forced off when nothing it controls prevents it, for example a damage card that removes its
  turning after it has committed to a course, or a speed change forced on it. The filter then finds every option
  `DOOMED` and the ship is lost. This did not occur in the lab runs.
- The check ignores ships and obstacles in future rounds. A ship boxed in by other ships could in theory be
  graded `SAFE` and then have its move shortened; a shortened move never carries it further toward the edge than
  the planned one along the same course, but it can leave it facing differently than planned.
- The bot does not know the opponent's hidden dials; this rule does not need them.

## 9. Left to the builder

Module and function names beyond those given; the exact search order and memory within one check; cache key
layout; how the seat wraps the root game for the search; the match-ups in `mixed` (within the coverage stated in
5.5) and the game counts of the slow checks, chosen so the suite's running time stays near today's; wording of
the README and deploy notes.

## 10. Calls I made that Carter has not been asked about

- The search tie-break (5.3) rides along in this step.
- The website compiles geometry only when its site file says so (5.4.4), default off.
- The beginner-against-habit check becomes "not clearly worse" on the mixed set (5.6).
- The safety rule has an off switch in the habits file (5.2), on by default.
- The `random` seat and human players are not filtered.
