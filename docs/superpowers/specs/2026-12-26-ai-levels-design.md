# AI levels: a move planner as hard, medium held back, and a beginner that fights

Date: 2026-12-26. Status: built (approved by Carter 2026-12-26, "Go ahead with the build"). Size: a project
(full design).
Measurements: `docs/superpowers/notes/2026-12-26-ai-levels-measurements.md`, which lists where the build departs from
this design.

Step 2 of the planner ladder Carter chose on 2026-12-26. Step 1 (merged in PR 13) gave the foundations: bots stay
on the table, a faster engine, and a fair test set. Background and lab numbers: the options document
(https://claude.ai/artifact/SzsU4posTC2QvTgvSpT2X9), step 1's measurements
(`docs/superpowers/notes/2026-12-26-ai-foundations-measurements.md`), and the throwaway lab scripts in the project
files under `ai-redesign/lab/` (`plan.py`, class `PlanSeat`; for ideas, not to be copied).

## 1. Why

Carter asked for medium and hard levels and a way to make the AI strong. What the lab found:

- Today's beginner search is no stronger than its own rules of thumb, even with four times the thinking time.
- A **move planner** is: for the ship being activated it tries every maneuver it could make (use of navigate,
  speed, added yaw, course), plays the rest of that activation out, and keeps the one that leaves the best
  position. On mixed 400 point fleets played from both sides it beat the habit bot by 86.6 points a match-up
  (standard error 17.8), ahead in 20 of 24, at about 0.06 s a move.
- Left alone the planner never closes with an equal planner (all 80 mirror games ended 0-0). With a **drive** (when
  it would lose as things stand, it values fighting and closing the distance) it beat the plain planner 37 games
  to 3 and the edge-safe beginner 35 to 5.
- After step 1 the beginner is safe but passive: half its games against itself on the small table end with
  nothing destroyed, and the play style check no longer holds (aggressive scores below neutral).

## 2. Goals, non-goals, anti-goals

Goals:

1. Three levels a player can pick on the website: **Beginner, Medium, Hard**, in that order of strength, measured
   on the mixed test set played from both sides: each level ahead of the one below by more than twice the standard
   error of the comparison. What happens if the measurements fall short is in 5.6.
2. Hard is the move planner at full strength with the drive. Medium is the same planner held back by one setting.
3. The beginner seeks a fight again: against itself on the core table, at most a stated share of games end with
   nothing destroyed (target: 20% or less; it was 15% before step 1 and is 50% now), without becoming weaker
   against the habit bot than it is now beyond chance.
4. The five play styles of the beginner are ordered again, and their check passes without the expected-failure
   mark.
5. No ship lost off the table by any level (step 1's rule applies to the new seats), and a hard move stays fast
   enough for the website: mean under 0.25 s and no move over 5 s on the mixed set, on one core.

Non-goals: looking further ahead than one activation, planning which ship to activate, self-play learning, tuning
of the evaluator's weights (all step 3 or 4; the lab found no gain from the first two yet). Play styles for
medium and hard. Squadrons, upgrades, objectives. A per-move thinking-time setting for players.

Anti-goals:

- A medium that is "hard with random blunders" a player can see (flying past an open shot, turning away for no
  reason). Holding back must look like plainer play, not broken play.
- A hard level that wins by refusing to fight when it is behind, or that stalls the website.
- Changing how recorded games replay, or what the rules engine computes.
- Hardcoded numbers: every weight, share, cap and threshold lives in the data files.

## 3. Constraints

- Carter's rules: values in config, features switchable, subagent-driven build with a review of each task.
- Bots see only their observation; the planner works on a determinization of it like the other bots.
- Step 1's table rule filters every level's choices before anything else.
- Python 3.12 and later, standard library only in engine and bots.
- The website's lobby already lists the bots of `armada/seats/seats.toml` with labels from `armada/web/web.toml`
  and shows a play style picker for a bot that has styles.

## 4. Approaches considered

How hard is built:

1. **Move planner, one activation deep, with the drive** (chosen by Carter as the "planner ladder"). Measured
   strong and fast.
2. Planner plus a look at the opponent's reply. Lab: 31 of 64 with dice sampled, 32 of 64 without, 1.4 s a move.
   No gain yet; an experiment for step 3.
3. Today's search with more time. Lab: 240 iterations lost 11-13 to 60. Rejected.

How medium is held back (all keep the table rule on):

1. **Plan only part of the time** (chosen): each activation, with probability `plan_share` the ship's maneuver is
   planned, otherwise the habits choose it. One number, monotone in strength, and the fallback is the habit bot's
   ordinary play, so a held-back move looks plain, not broken.
2. Pick at random among the best few planned maneuvers. Also one number, but the "worse" picks can look like
   blunders (a turn away from the enemy scored third-best).
3. A weaker evaluator for medium (no threat term). Changes character, not just strength, and the lab's weight
   variants made no measurable difference, so the knob may do nothing.

How the beginner is made to fight:

1. **Tune the two existing knobs** (chosen): the search's `aggression` (rates a position by damage dealt as well as
   the difference) and the evaluator's `threat` weight, both already in `beginner.toml`, re-measured now that ships
   no longer fly off. The styles are then re-centred around the new neutral.
2. Give the beginner the planner's drive. Mixes two designs in the level that is meant to stay the simple one.
3. Leave it passive. Rejected: Carter was told this would be repaired in step 2.

## 5. Design

### 5.1 The planner seat (`armada/bots/planner.py`, new)

`PlannerSeat` extends step 1's table-safe seat base, so every decision is filtered first. It answers:

- **Maneuver decisions of its own activating ship** (`use_command` for navigate, `change_speed`, `add_yaw`,
  `course`) by planning. From the determinized game it tries each kept option; for each it plays on with the
  habits answering every other decision of both players and the game's own dice, recursing through the later
  maneuver decisions of the same activation (so a navigate choice is judged by the best speed, yaw and course it
  leads to), until the next `activate_ship` or `set_dial` decision that is actually asked, or the end of the
  game. (The engine answers a decision with a single option by itself, so when the next player has only one ship
  left to activate the playout runs on through that activation too. The lab's planner did the same, and its
  results include it; this is kept, not corrected.) It scores that position
  and keeps the option with the best score; ties go to the habits' choice, then to list order.
- **Every other decision** by the habits, as the habit bot does.

Score of a position for the player: the profile's evaluator with the profile's weights. Hard and Medium use
`material_capped`: the beginner's `material`, except that a threatened attack counts for no more than its target has
left (added during the build: `material` could rate a crippled enemy above a destroyed one). When the drive
applies (5.2) it subtracts `drive.close` times the summed closing distance of the player's surviving ships: for
each, the distance to the nearest enemy beyond that ship's own longest attack range (never below 0, capped at
`drive.distance_cap_mm`). So the drive only pulls ships into range; once a ship can shoot, the term is 0 and the
evaluator judges the rest.

(Changed during the build, 2026-12-26. The lab's formula also credited both sides' earned total. Review showed
that it rates destroying an enemy below leaving it alive, and the build found the lab's 37 to 3 for it came from
how ties were broken, not from the drive. The fight credit was removed.)

Dice: a playout uses one roll of the dice from a random stream seeded per decision, the same stream for every
option of that decision (common random numbers, so options are compared on equal luck). `samples` in the profile
sets how many such rolls are averaged (default 1; the lab used 1).

Cost bounds, all in the profile: `course_cap` (when a decision offers more courses than this, an evenly spaced
subset is tried, always including the habits' choice), and `time_cap_s` for one decision (when it runs out the
best option found so far is played; the habits' choice is tried first so there is always an answer).

`plan_share` (0 to 1): at the first maneuver decision of each activation the seat draws once; with probability
`plan_share` it plans that activation's maneuver decisions, otherwise the habits answer them. 1 is hard.

### 5.2 The drive

When does the drive apply? It is decided once for each decision, from the position before any option is tried, so
an option cannot switch its own drive off. One setting, `drive.when`, with these values (plus `"never"`, the plain
planner, for measuring):

- `"not_ahead"`: whenever the player is not ahead on points. At 0-0 both sides press.
- `"losing"`: only when the engine's result for the position, were the game to end now, is not a win for the
  player. The tie rule gives a drawn game to the second player, so a second-player bot at 0-0 counts as winning
  and never presses: it can hang back for the whole game. This is what the lab measured (37 to 3).
- `"always"`.

Hard and medium ship with `"not_ahead"`, so that a person moving first does not meet a Hard that refuses to
come out. Carter has not chosen this: it is my recommendation, taken as the working choice on 2026-12-26 because
it is one setting and easy to change. The build measures all three on the mixed set and the notes report margins
and stand-off shares for each, so Carter can switch with the numbers in hand.

### 5.3 Profiles, seats and levels

- `armada/data/bots/hard.toml` and `medium.toml`: planner profiles (`kind = "planner"`, habits file, evaluator
  and weights, `[drive]`, `plan_share`, `samples`, `course_cap`, `time_cap_s`). The profile loader gains the
  planner kind beside the search kind; unknown keys are refused as today.
- `armada/seats/seats.toml`: `medium` and `hard` seats (factories in `armada/bots/seats.py`), no play styles.
- Starting values: the lab's (`close = 0.02` per mm, cap 2000 mm, `course_cap = 400`,
  `samples = 1`, beginner's weights). The builder re-measures them on the mixed set after the build, because the
  lab ran without step 1's final table rule.
- `plan_share` for medium is set by measurement: the value at which medium's paired margin against the beginner
  and hard's paired margin against medium are closest to equal, searched over a small grid named in the test data
  file. The measured ladder goes in the notes.

### 5.4 The beginner fights again

The neutral beginner's `aggression` and `weights.threat` are re-measured over a small grid (in the test data
file). They are set in `beginner.toml` and repeated in `armada/data/bots/styles/neutral.toml`, which is what the
website's default plays and which a test requires to match; both files change together.
The pick is the pair with the lowest share of nothing-destroyed mirror games on the core table among those not
worse than today's beginner against the habit bot on the mixed set by more than the standard error. If no pair
reaches the 20% target, the best pair is kept, the target in the check is set to what was measured, and the notes
say so plainly.

The five style files are then re-tuned so that points destroyed plus lost against the neutral beginner rise from
hyperpassive to hyperaggressive, and the style check's steps are re-pinned from the new measurements and its
expected-failure mark removed. If an ordering cannot be reached with the existing style settings, the builder
stops and reports the measurements instead of inventing new settings.

### 5.5 Website

- `web.toml`: labels `Medium` and `Hard`; a new list `bots_offered` (the bots the lobby shows, in order:
  beginner, medium, hard), so `random` and `habit` stay usable from the command line and tests without being
  offered to players. `default_bot` stays `beginner`. The options endpoint returns only the offered bots.
- The lobby's bot picker needs no new control: it already lists the bots it is given and hides the style picker for
  a bot without styles. Its label reads "Difficulty" when every offered bot is a level.
- Saved lobbies and games that name `random` or `habit` keep working: the list limits what is offered, not what is
  accepted. The page takes bot names from the list it is sent, so the options endpoint also sends the labels of
  every bot (offered or not) for showing old games.
- `bot_workers` stays 2. A hard move is short, so no progress display is added.

### 5.6 Checks

In the test data file, measured then pinned with step 1's rules (no seed changed or count shrunk to get a pass):

- **Ladder** (marker `mixed`): hard against medium and medium against beginner, each paired margin above twice its
  standard error; hard against beginner as well.
  The lab never ran the planner against the beginner on mixed fleets (35 to 5 was the core table), so the first
  thing built and measured is hard against the re-tuned beginner on the mixed set, before medium, the website or
  the styles. Then:
  - hard ahead of the beginner by more than twice the standard error, and room for medium between them with both
    steps above twice theirs: goal 1 as written;
  - hard clearly ahead, but the two steps cannot both clear twice their standard error with the set's size: the
    check pins hard above the beginner at twice the standard error and medium's two margins as positive, the
    notes give the numbers, and Carter is told the ladder is ordered but its middle step is not proven;
  - hard not ahead of the beginner by twice the standard error: the build stops there and reports. Making hard
    stronger is a design question (step 3), not something to improvise.
- **Off the table**: medium and hard added to the core and mixed off-table checks: 0.
- **Beginner fights**: share of nothing-destroyed games in the beginner mirror at or below the target.
- **Styles**: ordering holds, mark removed.
- **Speed**: benchmark targets for a hard and a medium maneuver decision; the hard maximum over the mixed set
  under the stated bound.
- **Planner unit tests** on small positions: prefers the course that ends with a shot over one that does not;
  the drive applies only when not winning (and always with `drive.always`); `plan_share` 0 plays exactly as the
  habit seat on the same seed and 1 always plans; the time cap returns the habits' choice when nothing else was
  tried; equal seeds give equal games.

## 6. Order of the build

1. Beginner's aggression and threat; styles re-tuned; checks re-pinned (first, because the ladder is measured
   against this beginner).
2. Planner seat with profiles and unit tests (no drive), then the drive; seats, loader kinds, speed benchmarks.
3. Gate: hard against the beginner on the mixed set, with each `drive.when` (5.6).
4. Hard's settings, then medium's `plan_share`; ladder and off-table checks.
5. Website list and labels, with the site's own tests; README.
6. Notes for Carter with every number, in plain words, as in step 1.

## 7. Known limits

- Hard plans one activation. It does not choose which ship to activate or set dials by planning (the habits do),
  and it does not model the opponent's reply. Step 3 tests additions one at a time against the ladder and keeps
  only what wins.
- Hard has not been tested against a person. The lab's wins include games decided by the tie rule with nothing
  destroyed (13 of 35 against the beginner); the stand-off share of each pairing is reported in the notes.
- The 5 s bound of goal 5 is checked by measurement. The planner's own time cap covers planning only; step 1's
  table check has a work budget, not a time limit, and took up to 0.5 s on the mixed set (6.7 s when forced to
  use the whole budget). A hard time limit there is a step 3 option.
- Medium's strength depends on one number tuned on bot-against-bot results, which may not match how it feels to
  a player. It is a setting in a data file and easy to move.

## 8. Left to the builder

Names beyond those given; how the planner shares code with the habit and search seats; the exact grids (within
"small": at most about 5 values a knob); game counts sized so the `mixed` checks stay near an hour on 4 cores;
wording of labels' help text, README and notes.

## 9. Calls I made that Carter has not been asked about

- Hard and medium press for a fight unless ahead on points (5.2); the other two ways are one setting away.
- If hard is not clearly ahead of the beginner on the mixed set, the build stops and reports (5.6).
- Playouts run on through an automatic single-ship activation, as the lab's did (5.1).
- Medium is held back by planning only a share of its activations (section 4).
- The beginner is made to fight by its existing aggression and threat settings, not by the planner's drive (5.4).
- Medium and hard have no play styles (non-goal).
- The lobby offers only Beginner, Medium and Hard; Random and Habit are no longer offered to players (5.5).
- Hard's time bound: mean under 0.25 s, no move over 5 s (goal 5). The options document floated "about 10 s per
  ship" for a later, deeper hard; that belongs to step 3.
