# AI foundations: keeping ships on the table, speed fixes, and fairer tests

Date: 2026-12-26. Status: approved by Carter 2026-12-26; built (see
docs/superpowers/notes/2026-12-26-ai-foundations-measurements.md). Size: a project (full design).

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
2. A searched beginner decision is at least 1.5 times faster than on main today, measured with the safety rule on
   at its defaults, and the fast geometry build works again, on a developer machine and on the website's server.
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
- Bots that turn timid near edges they can use. The rule never calls a position safe that is not, and it removes
  an option only when the model of 5.1 finds no way to stay on the table after it (or only a way that needs a
  navigate the ship is not sure to have). The few legal moves the model leaves out are listed in 5.1.
- Any change to what the rules engine computes. Recorded games must replay exactly as before, and the speed fixes
  must give records identical to main's for the same seats and seeds.
- A slower beginner.

## 3. Constraints

- Carter's rules: no hardcoded numbers (every budget, size and switch in the data files); new behaviour can be
  switched off; build subagent-driven with a review of each task.
- Bots see only their observation. The safety rule works on what the bot's own ship can do, which the observation
  holds in full (its pose, speed, queued dials and command tokens).
- The compiled and pure geometry must keep giving identical records (`pytest -m parity`).
- Python 3.12 and later (`pyproject.toml`, and the server's `python_min`), standard library only in the engine
  and bots, as today. The type fix and the compiled build must work on 3.12.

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
- The ship may change speed in a round only if it can resolve navigate then. The model follows the rules exactly
  here, because leaving a legal way out uncounted would remove options that are in fact survivable:
  - a navigate dial revealed that round may be spent as a dial (speed change and added yaw), spent together with
    a held navigate token (the two speed changes add up), or kept as a token for a later round when the ship
    holds no navigate token and is under its token limit;
  - a held navigate token may be spent alone (speed change only), once.
  How far each half changes speed, and the yaw the dial adds, are read from the ruleset's command data
  (`command.navigate`), not written in the module. The search state is therefore pose, speed, round and whether
  a navigate token is held.
- Left out on purpose, each of which can only make the model see fewer ways out than the rules give: keeping a
  dial as a token when that would mean discarding another token, and anything an opponent or a damage card may
  later do to the ship's speed or dials (the `reduce_speed` block, a replaced or discarded dial). Face-up cards
  already in play are respected through the engine's own checks.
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
is reported as *unknown* to the caller (see 5.2), never as safe.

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
| `activate_ship` | Each of the player's own ships offered is graded as if it activated now, stopped by the ships in its way; a pass is not graded and always stays |
| `discard_command_token` | Each token is graded with the tokens left after discarding it |
| Crew Panic's choice (discard the dial or suffer the damage) | Discarding is graded without this round's dial; suffering the damage with it, and not graded if the damage is certain to destroy the ship |

Then: keep only the options with the best grade present. If every option has the same grade, nothing is removed
(this includes the case where all are `DOOMED`: the ship is lost whatever it does, and the bot's normal choice
decides how). The order is `SAFE`, then `NEEDS_NAVIGATE`, then *unknown* (budget ran out), then `DOOMED`. The seat
counts the decisions where every option was `DOOMED` (a *forced* loss) so the arena can report them.

`NEEDS_NAVIGATE` is honoured automatically: at the next `set_dial` for that ship, the commands that lead to `SAFE`
are exactly those that put navigate where it is needed.

Where it is applied:

- `HabitSeat.choose` and `SearchSeat.choose` filter the decision first. With one option left they answer at once.
  Otherwise the habit policy or the search runs on the filtered decision. The search's root then expands only
  filtered options (the search core already reads its options from the root game's pending decision; the seat
  wraps the root game so that the first pending decision is the filtered one).
- Playouts inside the search are not filtered in this step. The lab reached 0 of 120 with the filter at the
  seat's own decisions only, and a filter inside every playout would cost speed for no measured gain. The
  existing `edge_margin_mm` and `offboard_penalty` stay as they are. (A playout filter is a candidate experiment
  for step 3.)

Settings, in a new `[table_safety]` table of `armada/data/bots/habits.toml`, validated like the other keys:
`enabled` (true), `node_budget` and `fragile_courses` (a course does not take the last ways out of a fleet mate still
to move that has at most this many left; 0 switches that off; see section 8). A play style may override them like any
habit value. With `enabled = false` the bots play exactly as before this change.

### 5.3 The first-listed-course flaw in the search

The search tries a node's options in the order the engine lists them (`_select`, `armada/bots/ismcts.py`), and
`pick` takes the first of the most-visited. A ship at speed 3 can have about 90 courses and the beginner has 60
iterations, so the later-listed courses are never tried and the pick is the first in the list (the hardest turn to
one side). The fix has two parts, both behind one profile setting (`expansion = "listed"` keeps today's behaviour,
`"policy_first"` is the new default for the beginner):

- a node tries first the option its playout policy (the habits) would choose there, then the rest in an order
  shuffled by the search's own random stream;
- `pick` breaks ties among the most-visited options by the higher average reward, then by the order tried.

So with too few iterations the search falls back on the habit's choice instead of an arbitrary one. This is my
call, not something Carter chose. It stays in only if, on the paired mixed set, the beginner with it is not worse
than without it by more than the standard error; otherwise the setting ships as `"listed"`.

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
  the final state (a destroyed ship whose base is not inside the play area); `forced_off_table`, the seat's own
  count of all-doomed decisions from 5.2; and `standoffs`, the share of games that ended with no ship destroyed
  on either side. The command line prints them.
- A **test set** is a named list of match-ups in `armada/data/bots/benchmarks.toml`: each entry is a scenario file,
  or a recipe for a generated one (ruleset, play area, point limit, the two fleets' card lists, obstacle kinds,
  placement seed). The first set, `mixed`, holds the core learning scenario plus generated 400 point match-ups on
  the standard table that between them use ships of every size and faction, including flotillas and large ships
  (the lab's fleets had no flotillas).
  Generated scenarios come from `random_scenario` with the recipe's seed, so a set is the same every run.
- `arena(..., benchmark="mixed", paired=True)` and `--benchmark NAME`: every match-up is played twice with the
  seats swapped, on the same seed. The result adds the paired mean margin (the average over match-ups of seat A's
  mean margin from both sides), its standard error, and how many match-ups seat A came out ahead in.
- Feature switches follow each scenario's own pins and the arena's `--with`/`--without`, as today.

### 5.6 Tests re-measured

`tests/bots/data/strength.toml` and the style thresholds are measured again once 5.1 to 5.4 are in, with the
measurements in the file's comments as today.

One effect is known in advance. Ships flying off the table are, today, a large part of what these checks count.
In the lab, the edge-safe beginner against itself on the core scenario ended 28 of 40 games with nothing destroyed
on either side: the two fleets pass without closing. So `beginner_mirror`'s minimum damage and the play style
ordering (which adds destroyed and lost points) may stop telling anything apart. Making the beginner seek a fight
is tuning, which belongs to step 2. The rule for this step:

- a check whose ordering still holds is re-pinned to the new numbers;
- a check that no longer separates what it is meant to separate is not pinned to a meaningless number. It is
  marked as an expected failure with the measured numbers beside it, listed in the hand-back to Carter, and
  repaired in step 2 when the levels are tuned. The style step that already fails (9.5 against 10) is treated
  the same way.

The mixed-set checks are too slow for the routine slow run (one 400 point beginner game on the standard table
took about five minutes in the lab before the speed fixes). They get their own marker, `mixed`, run before
merging a change to the bots, with a target of about 30 minutes on 4 cores with compiled geometry; the builder
sizes the set to that. The beginner-against-habit check changes meaning: with neither side
flying off, the lab found them level (16 wins to 24, margin -2.3 over 40 games), so that check becomes "not worse
than the habit bot by more than a stated margin" on the paired mixed set. Carter's standing rule was that the
beginner need only match the habit bot.

## 6. Order of the build

1. Fast build repair and its test (unblocks compiled runs for everything after).
2. Attack options cache; course scoring without copying. After each, records on fixed seeds are compared with
   main's and must be identical.
3. Arena: `off_table`, test sets, paired play. Measure main's behaviour on the mixed set as the "before" numbers.
4. Table safety check and option filter; the search's expansion order and tie-break.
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
  scenario, with damage card effects on, and habit and beginner on the mixed set (under the `mixed` marker):
  **0 ships lost off the table**, counted absolutely. If a run shows one, the builder does not change the seed:
  a loss the seat counted as forced is reported with its game record so Carter can see it, and any other loss
  is a bug in the rule. The game counts live in the test data file.
- Speed: the beginner benchmark target is lowered to the new measurement; the goal is at least 1.5x with the
  safety rule on.
- Records identical to main for the speed fixes; `pytest -m parity` passes with the compiled build.

## 8. Known limits

- A ship can still be forced off when nothing it controls prevents it, for example a damage card that removes its
  turning after it has committed to a course, or a speed change forced on it. The filter then finds every option
  `DOOMED` and the ship is lost. This did not occur in the lab runs.
- The check ignores ships and obstacles in future rounds. A ship boxed in by other ships could in theory be
  graded `SAFE` and then have its move shortened; a shortened move never carries it further toward the edge than
  the planned one along the same course, but it can leave it facing differently than planned.
- The bot does not know the opponent's hidden dials; this rule does not need them.
- Face-up damage cards that make a way out cost damage (Thruster Fissure when changing speed, Crew Panic when
  keeping a dial, and cards like them) are not priced into later rounds. A ship one damage card from destruction
  can therefore be graded `SAFE` on a path it would not survive taking. Such a ship is lost on every branch
  (to its own card or to the edge), so the grade changes no outcome; found in review, accepted as a limit.
- Review also extended the filter (now in the table in 5.2): discarding a command token, and Crew Panic's choice
  to discard the dial, are graded too, because either can throw away the navigate a `SAFE` grade relied on.
- The long test runs then found 4 ships lost in about 1,000 games, each with a single safe course whose end spot
  was held by its own fleet mate that had not moved yet. Two more filters were added: only the best graded ships
  are activated, so every lower graded one waits (one whose way out is blocked right now, and also one that is
  `NEEDS_NAVIGATE` with nothing in its way: rare, 1 of 138 activation decisions in 30 habit core games), and a ship
  does not end its move on a fragile mate's only ways out (never at the cost of its own safety). Not covered: speed
  and navigate choices against mates, a mate blocked by a third ship, and blocking in later rounds.
- The node budget bounds one decision's work to protect the website's response time; a decision that used all of
  it could still take several seconds. No measured decision came near it.

## 9. Left to the builder

Module and function names beyond those given; the exact search order and memory within one check; cache key
layout; how the seat wraps the root game for the search; the match-ups in `mixed` (within the coverage stated in
5.5) and the game counts of the slow checks, chosen so the suite's running time stays near today's; wording of
the README and deploy notes.

## 10. Calls I made that Carter has not been asked about

- The search tries the habit's choice first and breaks ties by average reward (5.3), kept only if it does not
  cost strength.
- Checks that stop meaning anything once ships stay on the table are marked as expected failures, not re-pinned
  (5.6). The beginner will be safe but often passive against itself until step 2.
- The safety rule models navigate exactly, and playouts inside the search are not filtered (5.1, 5.2).
- The mixed-set checks run under their own `mixed` marker, about 30 minutes, outside the routine run (5.6).
- The website compiles geometry only when its site file says so (5.4.4), default off.
- The beginner-against-habit check becomes "not clearly worse" on the mixed set (5.6).
- The safety rule has an off switch in the habits file (5.2), on by default.
- The `random` seat and human players are not filtered.
