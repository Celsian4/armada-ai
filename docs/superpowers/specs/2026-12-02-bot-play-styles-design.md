# Bot play styles design

Date: 2026-12-02. Status: approved by Carter 2026-12-02, with two extra styles (section 2).
Related: [beginner bot design](2026-12-02-beginner-bot-design.md), [game display design](2026-12-02-game-display-design.md).

## 1. Intent

Carter, 2026-12-02: "Currently, the bots may play very passively. I want to try to encourage add a passive, neutral,
aggressive toggle to make games fun for each search bot." His idea: rate positions "not just [by] the gap between
the two player scores, but also a desire for maximum overall score". He wants the style as "another selection
option" next to the seat picker, not as separate bots, and picked approach A (style carried in the seat name) on
2026-12-02.

## 2. Goals, non-goals, anti-goals

**Goals**

1. Five styles, hyperpassive, passive, neutral, aggressive and hyperaggressive (Carter added the two extremes on
   2026-12-02: hyperaggressive is aggression = 1, hyperpassive is aggression = −1), selectable for the beginner bot
   in the display (a second dropdown beside each seat), in `--seats`, and in the arena. (The habit bot had styles
   too until the final review on 2026-12-02 took them off: see section 8.)
2. ~~Neutral plays exactly as the bots do today.~~ Changed by Carter's choice on 2026-12-02 (Task 7): measuring the
   styles showed the neutral beginner never engaged. Its search is cut off at round end, and nothing a ship's speed
   or course does shows before then, so all speeds tied and it picked the first, speed 0: against itself no ship was
   damaged in 20 games, and the passive styles could not be told apart from it. Carter chose to fix neutral's
   passivity too, accepting that neutral plays differently from before. The evaluator now credits each side with
   the damage its ships threaten next round (`threat` in `[search.weights]`), so neutral closes in and fights.
   Neutral is still aggression 0 and still the plain `beginner` seat.
3. Aggressive bots trade damage more readily and close in sooner; passive bots protect their ships and hang back.
   The difference shows up in measured play (damage dealt and total points scored per game), not just in config.
4. Styles are data: one small file per style. Adding a fourth style is adding a file.
5. Saved games remember each seat's style, with no change to the saved-game format.

**Non-goals**

- Styles for the random seat or a human seat.
- Keeping each style as strong as neutral. Styles are for fun; aggressive or passive may win less often.
- A style slider in the browser (five fixed choices for now; the data allows any value).
- Modelling the opponent's style (the bot assumes its opponent plays neutral).

**Anti-goals**

- Numbers in code (Carter's rule): aggression values and habit adjustments live in the style files.
- Breaking saved games, records or seat names that exist today.
- A style that is only a label: if measurement shows no difference in play, the style isn't done.
- Slower bots: every style stays within the beginner's time target (about 0.5 s per searched decision).

## 3. How the style changes the search

Today the search rates a position for player p as `earned[p] − earned[o]` (o is the opponent), where *earned* is
the score so far plus the evaluator's credit for damage and shield losses inflicted on the other side. The style
adds Carter's "overall score" term with one number, `aggression` (a), between −1 and 1:

    reward[p] = (earned[p] − earned[o]) + a × (earned[p] + earned[o])
              = (1 + a) × earned[p] − (1 − a) × earned[o]

- a > 0 (aggressive): damage dealt is worth more than damage taken, so trading blows looks good.
- a < 0 (passive): damage taken costs more than damage dealt pays, so caution looks good.
- a = 0 (neutral): the plain margin, as before styles; the rating itself now also credits the damage each side
  threatens next round (the `threat` term, 2026-12-02: see section 2, goal 2).
- a = 1 (hyperaggressive): reward = 2 × earned[p]; the bot ignores its own losses entirely.
- a = −1 (hyperpassive): reward = −2 × earned[o]; the bot cares only about not losing points and gains nothing
  from hitting the opponent.

The rating stays divided by the profile's `reward_scale`, as today.

**The game is no longer zero-sum for the search.** Today each search tree uses the negated reward for the
opponent. With styles, each player's tree uses that player's own reward: the bot's tree uses its style, and the
opponent's tree uses `opponent_aggression` from the profile (0, neutral, by default). Otherwise an aggressive bot
would model its opponent as "aggressive against itself", which is wrong.

Code changes this implies:

- The evaluator returns both players' *earned* values instead of one difference. `material` is split into
  `earned(game, weights) -> (float, float)`; the difference it returns today is `earned[p] − earned[o]`, so neutral
  play is unchanged.
- At game end, *earned* is the final scores.
- The search core computes each tree owner's reward from *earned* and that owner's aggression. It takes the two
  aggression values as an argument.
- Playouts match the same assumption: decisions of the bot's side use the styled habits, decisions of the
  opponent's side use neutral habits. The playout hook gets the habit config per player.

## 4. How the style changes the habits

The search's playouts and the habit bot use the habit rules, and much of the passivity likely comes from there.
A style file can override any habit value. The ones expected to matter, to be tuned during the build:

- `engage_distance_band`: how close an enemy must be before the habits switch from closing in to firing;
- the speed habit (when to speed up or slow down);
- `brace_damage_threshold` and which tokens are spent eagerly.

A style may also override search values within the time target, for example `cutoff` if looking to the end of the
game turns out affordable for one style. The build decides from measurement.

## 5. Style files

`armada/data/bots/styles/<style>.toml`, one per style:

    # aggressive.toml
    label = "Aggressive"
    [search]
    aggression = 0.5          # first guess, tuned with the arena
    [habits]
    engage_distance_band = 6  # overrides habits.toml for this style

- `neutral.toml` sets `aggression = 0` and overrides nothing.
- A style may only override keys that already exist in the profile or habits files, at any depth (for example
  `search.weights.damage`, `search.exploration` or `search.reward_scale`). Unknown keys are rejected at load,
  naming the file and key, as profiles already do. `aggression` and `opponent_aggression` are new profile keys
  (0 in `beginner.toml`).
- The style list is the files in the folder, in the order given by an `order` key (so the dropdown reads
  hyperpassive, passive, neutral, aggressive, hyperaggressive). The two hyper styles fix `aggression` at −1 and 1;
  the build tunes their habit overrides and the middle styles' values.

## 6. Choosing a style: seat names

A styled seat is named `<seat>@<style>`, for example `beginner@aggressive`.

- **Seat registry** (`armada/seats/registry.py`, `seats.toml`): an entry may declare that it takes styles, for
  example `beginner = { factory = "armada.bots.seats:beginner_seat", styles = "armada.bots.styles:style_names" }`.
  Plain string entries keep working. `make_seat("beginner@aggressive", ...)` calls the factory with
  `style="aggressive"`; a style on a seat that takes none, or an unknown style, raises an error naming both.
  `beginner` alone means neutral.
- **Factories**: `beginner_seat` gains an optional `style` argument that loads the style file and applies its
  overrides to its profile and habits. (`habit_seat` had one too until 2026-12-02: see section 8.)
- **Display**: the options the server sends list each seat's styles. Each seat picker gets a style dropdown,
  greyed out for seats without styles, defaulting to neutral. The page joins the two choices into the seat name.
  When a saved game is loaded, the page splits the name back into both dropdowns. Neutral is sent as the plain
  name, so today's records and seat names are unchanged.
- `seat_names()` keeps listing bare names; a style is validated when the seat is made. The server validates the
  seat name and style the same way for new and loaded games.
- **Runner and arena**: both switch to the seat registry (the follow-up noted when the bots merged), so
  `--seats terminal beginner@aggressive` and `armada.bots.arena beginner@aggressive beginner@passive` work and every
  seat list comes from one place.

## 7. Measuring that styles differ

The arena reports, per seat, the mean points it destroyed and lost (the final scores) and the mean damage it dealt
(damage cards on enemy ships plus the hull of enemy ships destroyed, read from the final game state; no engine
change), besides wins and margin. Each style is measured against the neutral beginner, about 20 games per style,
with sides alternating. Tuning aims for the five styles to be ordered: each more aggressive style destroys and
loses more than the one before it (neutral changed on 2026-12-02: see section 2, goal 2). Results go in the style files' comments and the PR, as the beginner's
tuning did. A long test (its own pytest marker, `-m styles`, about 40 minutes; not part of `-m slow`) checks
the ordering of the total score across the five styles over fixed seeds, with thresholds kept in the test data file.

**What the ordering covers (measured 2026-12-02).** The five styles are ordered by total score (points destroyed
plus points lost) only. Points destroyed and damage dealt are not ordered: against the neutral beginner, aggressive
destroys 27.95 points a game and hyperaggressive 19.55, where neutral against itself destroys about 26.6 per seat;
damage dealt is about 3.4 a game for neutral, 3.5 for aggressive and 3.2 for hyperaggressive. The aggressive styles
mainly trade badly (they lose far more) rather than hit harder, and aggressive's character comes from its habit
course (straight at the nearest enemy), not from its `aggression`.

## 8. Calls made on Carter's behalf (open to correction)

- ~~The habit bot gets styles too, through the same habit overrides (it has no search, so `aggression` doesn't
  apply to it).~~ Decided 2026-12-02 (final review): the habit bot no longer gets styles. Carter asked for styles
  "for each search bot", and giving them to the habit bot was our call. Measured, its styles were a label or
  inverted: `habit@aggressive` played identically to `habit` (the aggressive file overrides no habits),
  and `habit@passive` and `habit@hyperpassive` played more recklessly than neutral, because `engage_distance_band`
  also drives the speed habit, so hanging back meant speeding in. The style files' `[habits]` sections stay: they
  still apply to the styled beginner's own habit-only and playout decisions.
- The bot assumes its opponent plays neutral (`opponent_aggression = 0` in the profile).
- Neutral is sent as the plain seat name, so seat names and records are unchanged. (Neutral's play itself changed
  on 2026-12-02 by Carter's choice: see section 2, goal 2.)
- If the styles can't be told apart within the time target after tuning, ship the best separation found, set the
  test thresholds to what is honestly achieved, and report it rather than slow the bot down.
- The runner and arena reject `human` (it needs the browser).
- Styles may cost strength. Neutral keeps its current strength checks; the other styles are checked only for being
  different, legal and within the time target.

## 9. Left to the builder

- The tuned values in the style files.
- The exact shape of the registry's style declaration, as long as plain entries keep working.
- Page layout of the style dropdown.
