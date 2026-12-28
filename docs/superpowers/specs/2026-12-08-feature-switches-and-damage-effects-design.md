# Feature switches and damage card effects: design

Status: built (2026-12-08). Approved by Carter 2026-12-08; its four questions are settled in 4.1, 4.3 and 5.4.

## 1. Intent

Carter wants the rest of Star Wars: Armada in the engine, in this order: damage card effects, squadrons, a real
game setup (fleet building, objectives, deployment), upgrades and commanders, then more ships. While building them,
he wants **each added feature to be switchable on and off**, mainly so **bots can train on a simpler game first and
get features added one at a time**.

This design covers the first step: the feature switch mechanism, and damage card effects as the first feature to
use it. Squadrons and the rest each get their own design later, but they must fit the switch built here.

## 2. Goals, non-goals, anti-goals

Goals:

- A ruleset names its optional features. A game is started with some of them off. The arena, the runner and the
  dev display can turn them off, and the website lobby can list them later.
- A game record keeps which features were on, so replay always gives the same game.
- All 22 core damage cards have their printed effects, written as rules data where possible (Carter's rule: rules
  in data, no hardcoded numbers).
- With damage card effects off, the game is exactly today's game: face-up cards count as damage and do nothing
  else. Records made before this change still replay.
- Seat-agnostic as before: the new choices (such as Comm Noise, where the *opponent* chooses) are ordinary
  decisions any seat can answer.

Non-goals:

- Squadrons. Point-Defense Failure (it only affects attacks on squadrons) is written down but cannot fire until
  squadrons exist.
- Per-card switches. One switch covers all damage card effects; a ruleset overlay can still `remove` single
  cards.
- Smarter bot play around damage cards. Bots get a plain default habit for each new choice; the search sees the
  effects because it plays the real rules forward.
- Any website work. The engine exposes the feature list; the UI thread decides how to show it.

Anti-goals (a failure even if it works):

- On/off checks for features written into the engine code (`if damage_effects_on:`). A feature is data that is
  loaded or not.
- A separate ruleset per combination of features.
- A switch that silently changes old records, or two games with the same seed and switches that play differently.
- Hidden information leaking: a card flipped face down by its own effect becomes hidden again.

## 3. Approaches considered

For the switch (Carter picked 1 on 2026-12-08):

1. **Named features in the ruleset manifest, chosen per run.** Each feature is a bundle of rule files, data files
   and flow changes. A game's ruleset is loaded with a set of features turned off. Adding a feature later is
   adding one more named bundle.
2. **A ruleset per combination.** Simple now, but five features make dozens of rulesets.
3. **Checks in the engine code.** Fast to write, but scatters rules through the code and breaks the rules-as-data
   rule.

For damage card effects there is one sensible way, the one the rules engine design already planned (its sections
12.1 and 12.5): each card is a rules entry belonging to the ship holding it face up; "you cannot…" and "your value
is…" cards are **standing** entries the engine asks at fixed checks; one-shot cards and triggered cards are
ordinary moment entries. Writing each card as Python was ruled out by the approved engine design (option 3).

## 4. Feature switches

### 4.1 In the manifest

A ruleset manifest gains a `features` table. Each feature names what it adds, with the same keys a manifest
already uses:

```toml
# armada/rulesets/builtin/amg-1.6.0/ruleset.toml
[features.damage_effects]
title = "Damage card effects"
description = "Face-up damage cards apply their printed effects. Off: they only count as damage."
default = true
rules = ["damage_cards.toml"]
# also allowed: data = [...], flow_replace = {...}, flow_add = [...], requires = ["other_feature"]
# and: rules_with = { other_feature = [...] }, rules files loaded only when that feature is on too
```

Squadrons later will be a feature like `flow_replace = { "squadron_phase.none" = "squadron_phase.standard" }` plus
its rule files; that shape is why features carry flow changes.

Rules:

- A feature's files are merged after the layer's own files, in the order the features are listed.
- An overlay (`extends`) inherits its base's features. It may add features, or change a base feature's keys under
  the same name; the `features` table merges like any other table (tables key by key, lists replace). A feature's
  file paths are relative to the folder of the layer that names them, and its files are merged at that layer's
  place in the chain, right after that layer's own files.
- An overlay's `remove` of an entry that only exists in a feature that is off is skipped, not an error; so is one of
  an entry that only exists in a `rules_with` file that is not loaded, because one of its two features is off. An
  overlay that wants to change a feature's entries puts its file in that feature (`[features.damage_effects] rules = [...]`
  in its own manifest), so the file is only loaded with the feature on. (Builder's call, from the builder check.)
- `requires` lists other features that must be on. Turning on a feature whose requirement is off is a
  `RulesetError` naming both.
- Unknown feature names passed in are a `RulesetError` (a typo must not silently play the full game).

### 4.2 Loading

`load_raw_ruleset(ref, ..., features=None)` and `load_ruleset(ref, ..., features=None)` take a mapping of feature
name to on/off. Missing names use the feature's `default`. The result carries the resolved map
(`RawRuleset.features: tuple[tuple[str, bool], ...]`, sorted) and is part of the compile-cache key. The content
hash stays the hash of the loaded data, rules and flow, so **a ruleset with every feature off hashes the same as
today's ruleset**.

A small public helper `list_features(ref) -> tuple[FeatureInfo, ...]` (name, title, description, default,
requires) lets the CLIs, the dev display and later the website list them without loading the rules.

### 4.3 Choosing them

- **Arena and runner:** `--without damage_effects` and `--with damage_effects` (repeatable). Seats and bots use
  the same compiled ruleset as the game, so a bot's search plays the same rules.
- **Scenario files:** an optional `[features]` table (`damage_effects = false`), so a training scenario can pin
  its switches. A pin is binding: the CLIs start from the defaults, apply the scenario's pins, then the flags, and
  a flag that contradicts a pin is an error. `new_game` rejects a compiled ruleset whose switches differ from the
  scenario's pins, so self-play code cannot ignore a pin by accident. Random scenarios have no pins.
- **Dev display:** the same flags on `python -m armada.display`, and a checkbox per feature in the new-game
  controls.
- **Self-play code:** `new_game` and `play` take a compiled ruleset as now; callers compile it with the features
  they want.

### 4.4 Records and replay

`GameRecord` gains `features` (the resolved map). Replay loads the ruleset with exactly those switches and checks
the hash as today. A record without the field (made before this change) replays with **every feature off**, which
is the game it was made under; its hash check proves it.

## 5. Damage card effects

### 5.1 How a card becomes rules

The 22 card types live in `armada/rulesets/builtin/amg-1.6.0/damage_cards.toml`, loaded only when
`damage_effects` is on. Each is a `[damage_card.<slug>]` entry; the slug is the one `rulesets/data.py` already
makes from the card title (`blinded_gunners`). A new entry kind `damage_card` belongs to each ship that holds that
card face up; its gatherer looks at the ship(s) in the moment's context. A face-down card has no effect.

Three shapes:

- **When dealt face up** (one-shot): a new moment `damage_card.dealt_faceup` (context: `ship`, `owner`, `card`)
  fires once for each card dealt face up, right after it is placed. Entries for that moment run their steps; most
  end with a new block `flip_facedown` (the card becomes face down and its identity hidden again).
- **Standing:** `standing = { cannot = "<check>", ... }` or `standing = { modify = { ... } }`. The flow asks the
  named checks in `armada/rules/checks.py`; today they return the card's own answer, and now they also consult the
  standing entries on that ship's face-up cards.
- **Triggered:** an ordinary moment entry (`when = "maneuver.executed"`, etc.) gathered from the face-up card.

A card discarded (Repair, station, destruction) or flipped face down stops applying at once, because the gatherer
only looks at face-up cards.

### 5.2 The cards

Card text is from the vendored core deck JSON. Each row: the shape, and what is new in the engine for it.

| Card (copies) | Shape | Engine additions |
|---|---|---|
| Blinded Gunners (2) | standing: cannot spend accuracy icons while attacking | fills `may_spend_accuracy` (see 7.1 on the data's text) |
| Capacitor Failure (2) | standing: a zone with no shields cannot recover shields or have shields moved to it; if the defending zone has none, cannot spend redirect | checks `may_recover_shields(zone)`, `may_move_shield_to(zone)`, `may_spend_token(type)` |
| Comm Noise (2) | dealt face up: the **opponent** chooses: reduce the ship's speed by 1, or change the command on its top dial; then flip face down | decision for the opponent; blocks `reduce_speed`, `set_top_dial` |
| Compartment Fire (2) | standing: cannot ready defense tokens | check `may_ready_tokens` in the Status Phase |
| Coolant Discharge (2) | standing: only one attack per round may target a ship | check `may_target(target)` plus a per-ship, per-round count of attacks on ships |
| Crew Panic (2) | triggered before the ship reveals a dial: suffer 1 damage, or discard that dial and reveal none this round | new moment `activation.before_reveal`; choice block; "no dial revealed" path in activation |
| Damaged Controls (2) | triggered when the ship overlaps a ship or obstacle: dealt 1 face-down card | entries at `ship.overlaps_ship` and `ship.overlaps_obstacle` |
| Damaged Munitions (2) | triggered when attacking a ship, before rolling: remove 1 die of the attacker's choice | new moment `attack.before_roll`; block `remove_die` |
| Depowered Armament (2) | standing: cannot attack at long range | check `may_attack_at(range)` |
| Disengaged Fire Control (2) | standing: cannot target a defender if the attack would be obstructed | check `may_target(target)` with obstruction known |
| Faulty Countermeasures (2) | standing: cannot spend exhausted defense tokens | check `may_spend_token(type, state)` |
| Injured Crew (4) | dealt face up: choose and discard 1 own defense token; then flip face down | block `discard_defense_token` with a choice |
| Life Support Failure (2) | dealt face up: discard all command tokens; standing: cannot have any | block `discard_command_tokens`; check `may_gain_command_token` |
| Point-Defense Failure (2) | triggered when attacking a squadron | written now, inert until squadrons exist |
| Power Failure (2) | standing: engineering value is half, rounded down | `modify = { stat = "engineering", half = "down" }` in `stat()` |
| Projector Misaligned (2) | dealt face up: the zone with the most shields loses all; owner breaks ties; then flip face down | block `lose_all_shields` with a tie choice |
| Ruptured Engine (2) | triggered after the ship executes a maneuver: if its speed dial is above 1, suffer 1 damage | `when = "maneuver.executed"`, `if = { speed = { above = 1 } }`; damage with no zone: owner picks the zone (Rules Reference, Damage) |
| Shield Failure (2) | dealt face up: the opponent may choose up to 2 zones, each loses 1 shield; then flip face down | opponent decision, optional, up to 2 distinct zones |
| Structural Damage (8) | dealt face up: deal 1 face-down card to this ship; then flip face down | uses `deal_damage_card`; may destroy the ship |
| Targeter Disruption (2) | standing: cannot resolve critical effects while attacking | check `may_resolve_critical` |
| Thrust-Control Malfunction (2) | standing: the last adjustable joint's yaw at the current speed is 1 lower | check `yaw_limits(ship, speed)` with `modify` |
| Thruster Fissure (2) | triggered when the ship's speed changes by 1 or more: suffer 1 damage | new moment `ship.speed_changed` fired wherever speed changes (Navigate, Comm Noise, overlap retries do not count, see 7.2) |

Every number on these cards (1 die, 2 zones, speed above 1, half rounded down) goes in the entry data, not in
code. Each new check, block, moment and condition is registered the way the engine already registers them, and the
compiler checks entries against them at load.

### 5.3 Timing

- `damage_card.dealt_faceup` fires right after that card is placed face up, before the rest of the same damage
  is dealt. This matters for Structural Damage dealing more cards and for destruction checks: the destruction check
  after the whole deal still runs, and a card dealt to a ship that is already destroyed does nothing.
- Several face-up cards dealt in one go (rare: only the first is face up from the standard critical) resolve one at
  a time in deal order.
- Standing entries apply from the moment the card is face up until it leaves or flips.

### 5.4 Hidden information

Face-up cards are public, as now. When a card flips face down, the ship view shows only one more face-down card and
`determinize` treats it as unknown (it goes back into the shuffled pool). The public event log keeps the earlier
"dealt face up" event, because both players saw the card; bots simply do not use that memory yet. This fits the
noted later work on a smarter bot model of hidden information. The leak tests run with the feature on and off.

Comm Noise follows the same policy. The opponent picks from every command on the ruleset's dial, the current one
included, so the list of choices reveals nothing. The ship's top dial is set to the pick. The chooser's
observation does not keep it: the dial stays hidden like any other, and `determinize` draws it as usual. If the
ship has no unrevealed dial left, only the speed option is offered. A dial Crew Panic discards is not revealed to
the opponent.

## 6. Bots

- **Habits:** one default rule for each new decision, with its numbers in `armada/data/bots/habits.toml`:
  Comm Noise (as the opponent: reduce speed if the ship is at its top speed, otherwise turn its dial to the command
  it least wants), Shield Failure (as the opponent: strip the zones with the most shields), Crew Panic (suffer the
  damage while the ship has shields left in a zone, otherwise discard the dial), Injured Crew (discard the token
  the ship values least, from a ranked list in data), Projector Misaligned ties (the zone least likely to be
  attacked: the rear first, from a list in data).
- **Search:** no change; it plays the real rules forward.
- **Strength and style tests:** stay pinned to damage effects off, the game they were tuned on. One new arena smoke
  test runs beginner vs habit with the feature on and checks the games finish and replay.

## 7. Open points and the builder's calls

1. **Blinded Gunners text.** The vendored JSON says "[Scatter] icons"; the printed core card reads "accuracy
   icons" (scatter is a defense token, not a die icon). The entry follows the printed card, with a comment; the
   builder should confirm against the card image if one is to hand.
2. **Thruster Fissure.** "When you change your speed": Navigate (dial or token) and Comm Noise change speed.
   The temporary reduction while resolving an overlap is not a change of the speed dial and does not count.
3. **Coolant Discharge** counts attacks the ship *performs* that target a ship, per round, reset in the Status
   Phase.
4. **Crew Panic** with no dial left to reveal does nothing (the moment does not fire).
5. Default of `damage_effects` is **on**, because the real game has them; bot tests pin it off.
6. Hidden information after a flip or a Comm Noise pick: bots forget it for now (5.4). Remembering it means a
   "known hidden item" slot in observations and determinize; left for the later bot-model work.
7. Left to the builder: exact names of the new checks and blocks, file layout inside `armada/rules`, and how the
   CLI flags are parsed, as long as the names in this document stay recognisable.
