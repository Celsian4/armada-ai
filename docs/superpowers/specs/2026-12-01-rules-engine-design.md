# Rules engine design

Date: 2026-12-01. Status: for Carter's review.
Related: [geometry design](2026-12-01-geometry-design.md), [option 1 vs option 3 comparison](https://claude.ai/artifact/UM9Fxp9SDcSGYpMNdzh4s6).

## 1. Intent

This engine runs games of Star Wars: Armada for the computer opponents and for people. Every bot (beginner,
intermediate, advanced ISMCTS, and later AlphaZero-style self-play) and every human player goes through the same
interface: the engine asks a question with a list of legal options, and the seat picks one.

In Carter's words, the goal is "a full game". We build ships first, but the design must grow into damage card
effects, upgrades, squadrons and objectives without a rewrite. The engine must serve agent self-play, and it must
be "agnostic to whether there is a person or AI in the seat". Updated rulesets and community variants such as ARC
should be "plug-and-play" as far as possible.

## 2. Goals, non-goals and anti-goals

**Goals**

1. Play the "standard rule-set": the AMG Rules Reference 1.6.0 with Errata 5.5, for the first slice described in
   section 16.
2. Seat-agnostic play: person vs AI, AI vs AI and person vs person all run the same loop.
3. Ready for self-play and search:
   - every decision is a list of legal options;
   - dice are explicit chance events;
   - each player gets a view that hides what they can't see;
   - search can fill in hidden information with consistent guesses;
   - games copy quickly;
   - any game replays exactly from its seed and answers;
   - the reward is the final score margin.
4. Plug-in rulesets: a ruleset is a folder; a variant is a folder that overlays another. Card-like rules are data
   entries; the game flow is made of named Python modules a ruleset can swap.
5. No hardcoded numbers (Carter's rule). Every number lives in a data or config file.
6. Card entries stay machine-readable, so the learning side can turn a card's effect into features (Carter asked
   whether bots can learn card effects; this keeps that door open).

**Non-goals for the first slice**: squadrons, upgrades, objectives, the full setup procedure, face-up damage card
effects, the contain, salvo and scatter defense tokens, fleet building, graphics, bots other than a random bot,
huge ships, ignition, and campaign obstacles. The design must leave room for each (section 16).

**Anti-goals** (failures even if the code works):

- A seat or bot reading the true game state, and so seeing hidden information.
- Data files turning into a programming language (free-form formulas, loops, variables).
- Numbers written into Python code.
- Rules logic living in a bot or the user interface instead of the engine.
- Any randomness or ordering that breaks exact replay (unseeded random numbers, set iteration order).
- Steps that can't be copied (Python generators, closures over mutable state), which would break search.

## 3. Constraints and inputs

- Python 3.12 or later, NumPy, pytest with Hypothesis; config in TOML read with `tomllib` into frozen
  dataclasses, as the geometry module does.
- Geometry comes from `armada/geometry` (already merged): `final_pose`, `tool_overlaps_final`,
  `all_final_poses`, `legal_clicks`, `in_arc`, `attack_range`, `line_of_sight` (`SightResult` with
  `clear`, `obstructed`, `blocked`), `components_overlap`, `overlapping`, `inside_play_area`,
  `in_deployment_zone`, `distance_band`. Measurements are placeholders marked unconfirmed in
  `armada/data/measurements.toml`. The table size is set per game (`PlayArea.from_preset` or `PlayArea.custom`).
- Ship cards come from the vendored rkbodenner data (MIT) through `armada/data/cards.py` (`load_ship_card`). It
  has ship and squadron cards but no damage cards yet.
- The dice face counts are not in the Rules Reference. They go in data, marked unconfirmed until Carter checks
  his dice.
- Rules notes extracted from these sources are in `docs/reference/rules-notes/` (summaries, not
  verbatim text; check the PDF before writing an entry). The core damage deck JSON comes from rkbodenner
  `star-wars-armada-data` when slice 2 vendors it.
- Rules sources: Rules Reference 1.6.0, Errata 5.5 (no core-rule changes and no errata for the starter ships
  were found), Tournament Regulations v4.0 (2025). ARC publishes versioned releases of points changes, card
  errata, rule balance changes and new content; its rules page could not be read, so no ARC data is planned yet.

## 4. Approaches considered

1. **Step engine with rules as Python modules.** Numbers in data, every rule a Python function. Flexible and
   quickest to a first game, but a variant that changes a card needs Python.
2. **One straightforward game loop** with variants as on/off settings. Fastest to build and run, but every new
   card or community change edits the core code. Carter ruled it out.
3. **Step engine with card-like rules as data files** (chosen by Carter on 2026-12-01). Card-like rules
   (commands, defense tokens, obstacles, damage cards, later upgrades, squadron keywords and objectives) are data
   entries built from a library of Python building blocks, compiled into steps when the ruleset loads. The flow
   (rounds, phases, activations, attack steps, passing, overlap) stays in Python modules, because it is procedure
   full of loops and geometry. A Python escape hatch covers effects the blocks can't express.

Writing the flow itself as data was rejected: it turns the data files into a programming language while each
step still needs Python. Search needs every effect broken into small copyable steps anyway, so option 3 costs
option 1 plus a file reader, a small condition vocabulary and a checker.

## 5. Overview

```
 ruleset folder (+ overlays)        engine                          seats
 ┌───────────────────────┐   load   ┌────────────────────────┐  view +   ┌──────────────────┐
 │ numbers (TOML)        │ ───────▶ │ GameState              │  question │ terminal (person)│
 │ card-like rules (TOML)│ compile  │ step stack             │ ────────▶ │ random bot       │
 │ flow module names     │          │ decisions, chance      │ ◀──────── │ later: AI bots   │
 └───────────────────────┘          │ observe / determinize  │  answer   └──────────────────┘
                                    └──────────┬─────────────┘
                                               │ asks
                                    ┌──────────▼─────────────┐
                                    │ geometry (merged)      │
                                    └────────────────────────┘
```

Proposed packages (names are the builder's to refine):

| Package | Holds |
|---|---|
| `armada/engine/` | game state, step stack, decisions, chance, observations, determinization, cloning, records |
| `armada/rules/` | Python flow modules, the building-block library, conditions, the entry compiler, registries |
| `armada/rulesets/<id>/` | built-in ruleset folders (TOML); variants may also load from any folder path |
| `armada/scenarios/` | scenario files that set up a game for the first slice, and the scenario randomizer |
| `armada/seats/` | the seat interface, the terminal seat, the random bot, and the game runner |

The engine never imports `armada/seats` or any future AI package.

## 6. Game state

The true game state holds everything, including hidden information. It is made of small mutable classes with
explicit `clone()` methods; `copy.deepcopy` is too slow for search.

- **Game:** ruleset (shared, read-only), round, phase, first player, the two players, ships, placed obstacles,
  damage deck or decks and discard piles, the step stack, the random number generator, and the answer history.
- **Player:** score, pass tokens, whether they used a pass token on their previous turn this Ship Phase.
- **Ship:** id, owner, ship card id, pose, speed, shields per hull zone, defense tokens (each ready, exhausted or
  discarded), the command dial stack (top first), the revealed dial if kept, command tokens, face-up and face-down
  damage cards (true identities), commands resolved this round, activated and destroyed flags.

Geometry shapes are caches derived from a ship's pose. A `PlacedShip` is built lazily and can be shared by
copies while the pose is unchanged.

The random generator lives in the state and is copied with it. A search that fills in hidden information
reseeds its copy.

## 7. Steps, decisions and chance

The game advances as a stack of steps. A step is an immutable (frozen) dataclass. Running a step pops it and
does one of three things:

1. changes the state and pushes any follow-on steps;
2. asks one player a **decision** and waits for the answer;
3. raises a **chance** event (a dice roll, or shuffling a discard pile into a new deck) and waits for the outcome.

Because steps never change after creation, copying the stack is a shallow list copy. Progress inside a
multi-step effect is a new step carrying a position and the names bound so far, not a changed step.

A **decision** has the player, a kind (from a fixed registry), a short prompt, the legal options, and context for
display (attacker, defender and so on). Each option has a payload (a small hashable value such as
`("zone", "front")`) and a label. Options are listed in a fixed, canonical order. Only legal options appear, and
every decision has at least one. A decision with exactly one option is applied automatically unless a setting
turns that off.

Big choices are split into small ones: attacking hull zone, then target ship, then defending hull zone. A
maneuver is one decision listing each legal end position (section 8.4).

**Chance:** by default the engine resolves chance events with its own generator. Search can instead supply an
outcome. Damage cards are not chance events at draw time: the deck has a true order, hidden from both players,
and drawing takes the top card. Shuffling is where chance happens.

Decision kinds for the first slice:

| Kind | Who answers | Options |
|---|---|---|
| `set_dial` | the ship's owner, hidden from the opponent | the four commands |
| `activate_ship` | the player whose turn it is | each unactivated ship, plus pass when a pass token may be spent |
| `dial_or_token` | active player | keep the revealed dial, or spend it for the matching token |
| `use_command` | active player, at that command's moment | dial, token, both, or not now |
| `repair_action` | active player | each repair action they can afford, with its target, or done |
| `attack_zone` | active player | each hull zone with a legal target that hasn't attacked, or no more attacks |
| `attack_target` | active player | each enemy ship that zone can legally attack |
| `defending_zone` | active player | each legal defending hull zone of that ship |
| `remove_obstructed_die` | attacker | each die in the pool |
| `spend_accuracy` | attacker | each defense token an accuracy icon can lock, or done |
| `spend_defense_token` | defender | each token that may be spent now, or done |
| `critical_effect` | attacker | the standard critical effect, or none |
| `change_speed` | active player | allowed speed changes from navigate |
| `add_yaw` | active player | each joint that can take one more click, or none |
| `course` | active player | each legal end position as (clicks per joint, side) |
| `block_choice` | named by the block | a die, a color, a hull zone, a damage card, an amount |
| `obstacle_order` | ship's owner | the order to resolve several overlapped obstacles |

## 8. Game flow in the first slice

The flow is Python. Each part is a named module that a ruleset lists, and a variant can swap. The flow opens
named **moments**, where card-like rules attach (section 11). It also asks **standing checks**, such as whether
a ship may spend accuracy icons, that damage cards and upgrades will answer later.

### 8.1 Round and phases

A game lasts the number of rounds in `game.toml` (6). Each round runs the Command, Ship, Squadron and Status
phases. The Squadron phase does nothing until squadrons exist.

- **Command phase:** each player tops up each ship's dial stack to its command value, one `set_dial` decision per
  new dial. New dials go under existing ones. Players answer one after the other, and the other player's view
  hides the choice, which is equivalent to setting dials simultaneously.
- **Ship phase:** players alternate turns, first player first. On a turn, a player activates an unactivated ship
  or passes:
  - with no unactivated ships, or when effects prevent activation, the pass is forced and costs no token;
  - a voluntary pass spends a pass token, under the Rules Reference conditions. The first player needs at
    least one activated ship and fewer unactivated ships than the second player. The second player must not
    have more unactivated ships than the first. Nobody may use a pass token on two of their own turns in a row
    in one Ship Phase.
- **Status phase:** ready exhausted defense tokens, flip the initiative token, then advance the round or end the
  game.

### 8.2 Ship activation

1. Reveal the top dial; the player keeps it or spends it for the matching command token. A ship holds at most
   command-value tokens and no duplicates.
2. Up to `attacks_per_activation` (2) attacks, each from a different hull zone.
3. Execute a maneuver.
4. Discard an unspent dial; mark the ship activated.

Commands resolve at their moments: repair (and squadron, which does nothing yet) after the reveal, concentrate
fire during Resolve Attack Effects, navigate during Determine Course. The same command resolves at most once per
round per ship; spending a dial and a token together counts as one resolution, with both effects.

### 8.3 Attack (ship against ship)

1. **Declare target:** attacking zone, target ship and defending zone, from targets in arc, at attack range
   and with line of sight. `line_of_sight` returning `obstructed` marks the attack obstructed; `blocked`
   removes that target.
2. **Roll:** gather the zone's battery dice usable at that range (black up to close, blue up to medium, red up to
   long, from `dice.toml`). If obstructed, the attacker removes one die first. Roll as one chance event.
3. **Resolve attack effects:** a moment for effects such as concentrate fire; the attacker may spend accuracy
   icons, each locking one defense token for this attack.
4. **Spend defense tokens:** the defender spends tokens one at a time: one of each type per attack, none that are
   locked, none if the defender is at speed 0. Spending a ready token exhausts it, and spending an exhausted
   token discards it.
5. **Resolve damage:** the attacker may resolve one critical effect (the standard one: the first damage card is
   dealt face up). The damage total is hits plus crits. Then brace and redirect apply, and damage goes to
   shields in the defending zone, then face-down damage cards. A ship with damage cards at or above its hull is
   destroyed.
6. The additional squadron target step is skipped until squadrons exist.

### 8.4 Maneuver

- **Determine course:** navigate may change speed (dial: ±1; token: ±1; both: up to ±2) and add one click of
  yaw to one joint (dial). Speed stays between 0 and the highest speed on the card's chart.
- **Course options:** every combination of clicks allowed by the yaw chart at the current speed, on either side
  of the tool, excluding any side where `tool_overlaps_final` is true. If both sides overlap the tool, that
  course is illegal (Rules Reference huge-ship example, p.9).
- **Move:** take the final pose. If the ship overlaps another ship, retry with speed reduced by one, keeping the
  first clicks, down to speed 0 if needed. At a reduced speed the ship may overlap the tool. Then the moving
  ship and the closest ship it overlapped are each dealt one face-down damage card (section 18 covers what
  "closest" means).
- **After moving:** resolve each overlapped obstacle (asteroid, debris, station), in the order the owner
  chooses. A ship with any part of its base outside the play area is destroyed.
- Speed 0 still counts as a maneuver and still resolves overlaps.

### 8.5 End of game and result

The game ends after the last round, or at once when a player has no ships left. A player's score is the fleet
points of destroyed enemy ships. The higher score wins, and a tie goes to the second player. The result reports
both scores, the winner and the margin. Self-play uses the margin as its reward.

## 9. Hidden information

- **Private to one player:** the contents of their command dial stacks until revealed. The opponent sees only
  how many dials each ship has.
- **Hidden from everyone:** the damage deck order and the identity of face-down damage cards, including from
  their owner. Discarded face-down cards stay unrevealed.

`observe(game, player)` returns an `Observation`: a separate read-only class, not a `Game`, holding only what that
player may know, plus the public events since that player's last observation (dice results, damage dealt, moves,
revealed dials; a face-down card appears only as "a face-down card"). Observations are hashable, so search can
recognize information sets.

`determinize(observation, rng)` builds a full `Game` that matches the observation:

- the opponent's unrevealed dials are drawn uniformly from the four commands by default; a bot may pass its own
  sampler;
- the unrevealed damage cards (deck, face-down cards and face-down discards) are the deck list minus every
  revealed card, shuffled into those slots.

## 10. Seats and running games

A seat implements one method, `choose(observation, decision) -> option`. It sees nothing else.

- `TerminalSeat`: prints a text summary of the view and the numbered options, and reads the player's pick.
- `RandomSeat`: picks uniformly using its own seeded generator.

`play(ruleset, scenario, seats, seed)` runs the loop and returns a `GameRecord`: ruleset id and content hash,
scenario, seed, engine version, and the answers as option payloads (not indexes, so records survive changes in
option order). `replay(record)` reproduces the game exactly.

The core loop for any bot or person:

```python
game = Game.new(ruleset, scenario, seed)
while not game.is_over():
    point = game.current()                 # a Decision or a Chance
    if point.is_chance:
        game.resolve_chance()              # engine's generator; search may pass an outcome
    else:
        view = game.observe(point.player)
        game.apply(seats[point.player].choose(view, point))
result = game.result()                     # scores, winner, margin
```

## 11. Rulesets as folders

A ruleset is a folder with a `ruleset.toml` manifest:

```toml
# armada/rulesets/amg-1.6.0/ruleset.toml
id = "amg-1.6.0"
title = "Rules Reference 1.6.0 with Errata 5.5"
data  = ["game.toml", "dice.toml", "scoring.toml", "damage_deck.toml"]
rules = ["commands.toml", "defense_tokens.toml", "obstacles.toml"]
flow  = ["round.standard", "command_phase.standard", "ship_phase.standard", "squadron_phase.none",
         "status_phase.standard", "activation.ship", "attack.ship_vs_ship", "maneuver.standard",
         "damage.standard", "end.standard"]
```

A variant names the ruleset it extends:

```toml
# armada/rulesets/tournament-2025/ruleset.toml
id = "tournament-2025"
extends = "amg-1.6.0"
data = ["tournament.toml"]   # per-player damage decks, margin-of-victory table
```

**Merge rules.** Load the base, then each overlay in order (chains allowed). Tables merge key by key, so an
overlay can change one field of one entry. Scalars and arrays in the overlay replace the base value.
`remove = ["defense_token.scatter", ...]` deletes entries. `flow_replace = { "attack.ship_vs_ship" = "..." }`
swaps a flow module, and `flow_add` adds one.

**Python in variants.** Built-in flow modules and escape-hatch functions live in the package. A variant folder
may ship a `python/` directory that registers more. Loading it runs code, so the loader requires an explicit
`allow_python=True` for folders outside the package.

**The tournament overlay** is the first variant, to prove overlays early. It holds per-player damage decks and
the margin-of-victory table (0–59: 6/5, 60–139: 7/4, 140–219: 8/3, 220–299: 9/2, 300–400: 10/1). It also holds
the rule that a fleet with all ships destroyed counts as at least 400 points destroyed.

## 12. Card-like rules as data

### 12.1 Entries

Each card-like rule is a TOML table such as `[defense_token.brace]`. Keys:

| Key | Meaning |
|---|---|
| `when` | the moment it applies at, such as `attack.spend_defense_tokens` |
| `if` | an optional condition (12.3) |
| `optional` | whether the player may decline; defaults per entry kind |
| `cost` | what is spent, as blocks; defense tokens default to exhaust-or-discard |
| `steps` | the blocks to run, in order |
| `dial`, `token` | for commands: the steps for each half |
| `then` | for commands: steps run once after whichever halves were used |
| `limit` | such as `once_per_attack` |
| `python` | the escape hatch, `"module:function"`, returning steps; not combined with `steps` |
| `summary` | required with `python`: the moment and the block-like actions it performs, for the learning side |
| `standing` | a standing rule instead of a moment (12.5) |

Each entry kind says which object an entry belongs to: a defense token entry to the defender's token, a command
entry to the activating ship, an obstacle entry to the overlapped obstacle, and later a damage card entry to the
ship holding that card face up. At a moment, the engine gathers entries from the objects in that moment's
context. Mandatory ones resolve first-player first, as the Rules Reference requires. Optional ones are offered
as decisions until the player is done.

### 12.2 Blocks

A block is one registered Python class with a name, a typed parameter schema and the context names it needs. In
an entry, a block call is a one-key inline table, `{ reroll_die = "die" }` or `{ suffer_damage = { zone = "zone",
amount = 2 } }`. Control blocks:

- `{ choose = "<what>", who = "<role>", save_as = "<name>" }` asks a `block_choice` decision;
- `{ if = <condition>, then = [...], else = [...] }`;
- `{ at = "<later moment>", do = [...] }` defers steps to a later moment in the same attack or activation.

Blocks for the first slice: `choose`, `if`, `at`, `change_speed`, `add_yaw`, `add_dice`, `reroll_die`,
`cancel_die`, `halve_damage`, `redirect_damage`, `suffer_damage`, `deal_damage_card`, `discard_damage_card`,
`gain_points`, `spend_points`, `move_shield` and `recover_shield`. New blocks are added only when an entry needs
one.

### 12.3 Conditions and values

A condition is a named check with parameters, such as `{ range = "long" }`, `{ range = ["close", "medium"] }`,
`{ speed = 0 }` or `{ attacker_size = "larger" }`, combined with `all`, `any` and `not`. A value is a number, a
named quantity such as `"engineering"`, or `{ half = <value>, round = "up" }`. There are no formulas or
variables beyond `save_as` names. Anything more needs a new named check or quantity in Python, or the escape
hatch.

### 12.4 Examples

```toml
[defense_token.brace]
when  = "attack.spend_defense_tokens"
steps = [ { at = "attack.damage_totaled", do = [ { halve_damage = { round = "up" } } ] } ]

[defense_token.redirect]
when  = "attack.spend_defense_tokens"
steps = [ { choose = "adjacent_hull_zone", who = "defender", save_as = "zone" },
          { at = "attack.apply_damage", do = [ { redirect_damage = { to = "zone" } } ] } ]

[obstacle.debris]
when  = "ship.overlaps_obstacle"
steps = [ { choose = "hull_zone", who = "owner", save_as = "zone" },
          { suffer_damage = { zone = "zone", amount = 2 } } ]

[command.repair]
when  = "activation.after_reveal"
dial  = [ { gain_points = { pool = "repair", amount = "engineering" } } ]
token = [ { gain_points = { pool = "repair", amount = { half = "engineering", round = "up" } } } ]
then  = [ { spend_points = { pool = "repair", menu = [
            { cost = 1, do = "move_shield" },
            { cost = 2, do = "recover_shield" },
            { cost = 3, do = "discard_damage_card" } ] } } ]
```

Evade's entry is written from the verbatim Rules Reference text when it is built. Per our notes: at long range
cancel one die; at medium or close range reroll one; at extreme range cancel one and one more; against a larger
attacker, one more die and the token is discarded. The exact wording must be checked before the entry is
written.

### 12.5 Standing rules

Damage cards and upgrades often say "you cannot" or change a value. These become standing entries:
`standing = { cannot = "spend_accuracy" }` or `standing = { modify = { stat = "engineering", add = -1 } }`. The
flow asks named checks at fixed points, such as `may_spend_accuracy(ship)` or `stat(ship, "engineering")`. The
first slice builds the checks with no entries behind them; slice 2 fills them.

### 12.6 Loading and checking

At load, the engine merges the ruleset, then checks every entry:

- keys are known;
- every block, condition and named quantity is registered;
- parameters have the right types;
- each moment exists (flow modules declare their moments and the context names each provides);
- each name an entry uses is available at its moment.

Errors name the file, entry and field. The compiler then turns entries into immutable step templates. At run
time a step holds its template, its position and its bound names.

### 12.7 Moments in the first slice

`command_phase.start`, `ship_phase.start`, `activation.start`, `activation.after_reveal`,
`attack.declared`, `attack.dice_rolled`, `attack.resolve_attack_effects`, `attack.spend_defense_tokens`,
`attack.resolve_damage`, `attack.damage_totaled`, `attack.apply_damage`, `attack.end`,
`maneuver.determine_course`, `maneuver.executed`, `ship.overlaps_obstacle`, `ship.overlaps_ship`,
`status_phase.start` and `round.end`. Later slices add moments as they need them; adding one is a flow change.

## 13. Data files

| File | Holds | Status |
|---|---|---|
| `game.toml` | round count, attacks per activation, command token rules | from the Rules Reference |
| `dice.toml` | faces per color: red 2 blank, 2 hit, 2 crit, 1 double hit, 1 accuracy; blue 4 hit, 2 crit, 2 accuracy; black 2 blank, 4 hit, 2 hit plus crit; and each color's maximum range | `confirmed = false` until Carter checks his dice |
| `scoring.toml` | tie goes to the second player | from the Rules Reference |
| `damage_deck.toml` | core deck composition: 52 cards of 22 types | from rkbodenner `damage-card-core.json`, to vendor |
| `commands.toml`, `defense_tokens.toml`, `obstacles.toml` | the card-like rules | written from the Rules Reference |
| ship cards | stats, speed charts, tokens, points | vendored card data; an overlay may change points |
| `measurements.toml`, `obstacles.toml` (geometry), `ship_geometry/` | physical shapes | existing, placeholders |

## 14. Scenarios

The first slice starts games from a scenario file instead of the full setup procedure:

- the ruleset id and play area (preset or custom size);
- each player's fleet, with the ships' starting poses and speeds;
- obstacles with their poses;
- the first player.

Pass tokens follow from the fleet sizes, using the Rules Reference rule. A randomizer builds scenarios for
self-play. It places obstacles and ships under the setup rules using the geometry checks: obstacles in the setup
area, beyond distance 3 of the edges and beyond distance 1 of each other; ships in their deployment zones, at a
speed on their chart. The full setup procedure, with initiative, obstacle placement and deployment as player
decisions, comes later as a flow module.

## 15. Testing and speed

- **Scenario tests:** each rule and each data entry gets tests that set up a position and check the result,
  using Rules Reference examples where they exist, such as the pass-token example with Anna and Max.
- **Loader tests:** overlay merging, `remove`, flow swaps, and that each kind of mistake gives an error naming
  file, entry and field.
- **Random games with checks:** random seats play many full games, while invariants hold:
  - shields stay between 0 and their maximum;
  - token states and dial counts are valid;
  - no ship activates twice in a round;
  - games end by the last round.
- **Property checks:**
  - the same seed and answers give the same final state;
  - a copy equals its original and changing it leaves the original alone;
  - two states differing only in what a player can't see give that player the same observation;
  - observing a determinized state gives back the original observation.
- **Benchmarks:** copy time, decisions per second, and a full random game, with targets in
  `armada/data/benchmark_targets.toml` set after a first measurement.

## 16. Slices

1. **Slice 1 (this design):** the core set ships (Victory II against CR90 A and Nebulon-B Escort), no upgrades
   or squadrons. It includes:
   - all four commands (squadron does nothing yet);
   - brace, redirect and evade, and the standard critical;
   - face-down and face-up damage cards, without face-up card effects;
   - the asteroid, debris and station obstacles;
   - ship overlap, leaving the play area, scoring and the end of the game;
   - scenarios and the randomizer, the tournament overlay, the terminal seat and the random bot.
2. **Slice 2:** vendor the core damage deck and write its 22 card types as entries, with standing rules.
3. **Later:** the full setup procedure; contain, salvo and scatter; upgrades; squadrons (Squadron phase, the
   squadron command, engagement, keywords); objectives; ARC overlays; graphics; the bots.

## 17. Who decided what

Carter decided:
- option 3 (2026-12-01);
- ships first, built for the full game;
- seat-agnostic play;
- plug-and-play rulesets;
- the standard rule-set;
- core-set fleets with no upgrades;
- no hardcoded numbers, with placeholders marked unconfirmed;
- adjustable table size;
- score margin as the reward;
- face-up damage effects after the first slice.

Carter approved a three-part playback of this design on 2026-12-01, which included the scenario files, the
tournament overlay and the way decisions are split.

Claude's calls, for Carter to check:

- scenario files instead of the full setup procedure in slice 1;
- the tournament rules as the first overlay;
- TOML, with built-in rulesets inside the package;
- immutable steps, with chance resolved by the engine unless search supplies an outcome;
- how decisions are split, including one `course` decision per maneuver;
- single-option decisions applied automatically by default;
- Python in outside variants needs explicit permission;
- face-down card identities live in the true state and are reshuffled by `determinize`;
- uniform sampling of the opponent's dials by default;
- the readings in section 18.

## 18. Rules readings to confirm

- **"Closest" overlapped ship:** when a ship overlapped several ships, the closest is the one nearest to the
  moving ship's final position, and the moving ship's owner breaks ties. The Rules Reference doesn't define it.
- **Both sides overlap the tool:** that course is illegal, based on the huge-ship example on p.9.
- **Discarded face-down cards** stay unrevealed.
- **Tournament damage decks:** each player's ships draw from their own deck. This needs checking against the
  Tournament Regulations text.

## 19. Left to the builder

- exact class and module names;
- the full decision-kind registry beyond the table in section 7;
- the terminal display format;
- internal data layouts for speed;
- the order of work inside the slice.

Any block, condition or moment needed beyond the lists here may be added, if it stays within section 12's
limits.
