# Squadrons: design

Date: 2026-12-26. Status: approved by Carter on 2026-12-26 ("I approve the squadron design; write the build plan");
built on this branch, with the 43 cards of section 5. The second batch, the 63 aces with abilities of their own, is not
built. A fresh reader has checked it against the code and the Rules Reference. Size: a project (full
design). Build plan: `docs/superpowers/plans/2026-12-26-squadrons.md`.

**Which squadrons come first:** all regular squadrons, aces later (43 cards, section 5), approved with this design. The
63 aces with abilities of their own are the second batch.

## 1. Intent

Carter, 2026-12-26: "work on a design plan for the squadrons. They should seamlessly integrate in with existing
aspects of the game." Squadrons are the biggest missing part of Armada: a third of a fleet's points, a phase of the
round that is empty today, and a command on every dial that does nothing.

"Seamlessly" is read as: squadrons use the attack, dice, tokens, damage cards, commands, records, bots, fleet
builder, setup and table that exist, extended where they assume a ship. They do not get a parallel set.

## 2. What a player sees

- **Fleets:** a Squadrons tab beside Ships, with a counter ("Squadrons 96 of 134 points") and a stepper per card.
- **Setup:** on your turn you place one ship or two squadrons, as the rules say. Squadrons go near a ship of yours.
- **Table:** round bases with an original drawing of each type, in the side's colour, with hull left and a mark once
  activated. Pointing at one shows its card: speed, dice, keywords in plain words.
- **Squadron command:** the Squadron dial and token work. The ship's reach is drawn, you pick a squadron in it, and it
  moves and attacks in either order.
- **Moving:** drag the squadron, or click a spot. Its reach is drawn as a circle. The ghost turns red with the reason
  when the spot is not allowed, and shows whom it would engage and what it could attack from there. Then confirm.
- **Squadron phase:** players take turns activating two squadrons each, and the phase shows in the round tracker.
- **Bots** field squadrons and use them sensibly at every level.

```
 Squadron phase, round 2        Your turn: activate a squadron (1 of 2)

      .-- reach (speed 4) --.
     (        o  ghost       )      TIE fighter 3          hull 3 of 3
     (       /  engages X-2  )      Speed 4   vs squadrons BBB   vs ships B
     (  (T3)                 )      Swarm: reroll 1 die against a squadron
      '---------------------'              engaged with another of yours
                                    [ Move ]  [ Attack ]  [ Do nothing ]
```

## 3. Goals, non-goals, anti-goals

Goals:

1. The squadron rules of Rules Reference 1.6.0 work in full for the cards of section 5: phase, command, movement,
   engagement, attacks in all four pairings, additional squadron targets, overlap, obstacles, scoring, fleet
   building, deployment, and every keyword on those cards (Strategic excepted, section 7.4).
2. A game without squadrons plays exactly as before: the same decisions in the same order, the same answers from every
   bot, the same replays.
3. Squadrons are a feature switch, `squadrons`, on by default, listed in the lobby like the others.
4. People can place a squadron anywhere legal. Bots choose from a short list of useful spots.
5. Every bot plays them by habits that beat choosing at random by a clear margin (section 10).
6. Adding a squadron later is a card file and a drawing; adding an ace is that plus a rules entry.

Non-goals: aces with their own text (second batch); objectives, upgrades, commanders; planning squadrons by search or
by the move planner; proximity mines; obstacles we do not have (dust, purrgil, exogorth, gravity rifts); community
(ARC, Community Edition) points and texts.

Anti-goals:

- A second attack flow for squadrons that drifts from the ships'.
- `if feature_on:` checks in engine code, or a rule that names a card.
- Placement that feels like picking from a menu, or a bot turn that takes noticeably longer.
- Official card art or rules text in the repository. Keyword help is in our own words.
- Numbers typed into code.

## 4. Constraints

- Carter's rules: values in data and config; new features switchable; card-like rules as data entries, turn flow in
  Python; a subagent-driven build with each step reviewed.
- The engine stays seat-agnostic and replays exactly. Bots see only their observation.
- Two other builds touch the same files: AI levels (habits, evaluator, profiles; approved, in progress) and ship names,
  move timer and damage card hover (fleets, scene, ship panel; approved, in progress). **This build starts from main
  after both are merged.** The hover text that says Point-Defense Failure does nothing goes away here.
- Changed after this design was written: Carter decided on 2026-12-26 that the move timer covers a whole activation and,
  at zero, moves for the player, doing as little as the rules allow (`2026-12-26-names-timer-card-text-design.md`,
  section 5.2). For squadrons that means:

  | Decision | Answer when time has run out |
  |---|---|
  | Squadron command: use it; which squadron | not now; no more |
  | `activate_squadron` (Squadron phase; it cannot be declined) | the first one, which then does nothing |
  | `squadron_action`, a further squadron target, keyword effects and rerolls, `clear_raid_tokens` | done, or not used |
  | `squadron_move` | stay (always the first suggestion) |
  | `overlapped_squadron`, `place_squadron` (they cannot be declined) | the first one; the first suggested spot |

  A turn of the Squadron phase (up to two squadrons) refills the clocks as a ship's activation does. The dial set on a
  timeout stays Squadron. It was picked because that command did nothing, which stops being true here, but no dial acts
  by itself: using the command is always a separate choice, and a timeout answers it "not now".

## 5. Cards

43 cards: every card without ability text of its own.

| Faction | Regular | Named, keywords only |
|---|---|---|
| Empire (17) | TIE Fighter, Interceptor, Bomber, Advanced, Defender, Phantom; Aggressor, Firespray-31, JumpMaster 5000, Lambda shuttle, Mandalorian Gauntlet, VT-49 Decimator, YV-666 | Black, Gamma, Saber, Tempest Squadron |
| Rebels (17) | A-, B-, E-, X-, Y-wing; Z-95; HWK-290, Lancer, Scurrg H-6, VCX-100, YT-1300, YT-2400 | Gold, Green, Dagger, Rogue Squadron, Corran Horn |
| Republic (4) | ARC-170, BTL-B Y-wing, Delta-7, V-19 Torrent | none |
| Separatists (5) | Belbullab-22, Droid Tri-Fighter, Hyena bomber, Vulture | Wat Tambor |

- One file per card, `armada/data/squadron_cards/<faction-folder>/<card-id>.json`: name, faction, `type` (which
  drawing; which cards count as the same type), `unique`, `irregular`, speed, hull, anti-squadron and battery dice as
  `[red, blue, black]`, defense tokens, keywords as `{name: value}` (value 1 for one without a number), points, and
  empty `text`. A `SquadronCard` dataclass and `load_squadron_card` / `squadron_ids` beside the ships' loader. A card
  with an unknown keyword is an error at load.
- **Sources, as for the ships:** Flagship (MIT) is the starting text and the card picture in the Vassal module
  (`images/squadcard_*.png`, module 4.16.1, address in the more-ships design) decides, points included, unless the
  picture is stamped COMMUNITY. A stamped picture shows a fan-made version, so nothing is taken from it: the card's
  values are Flagship's, compared with rkbodenner's data where that has the card.
  `docs/reference/squadron-card-check.md` records what each card was checked against and corrected. An unreadable card
  is left out and reported, not guessed. Pictures stay out of the repository.
- **Known differences.** Stamped COMMUNITY, picture ignored: TIE Phantom (14 points, no Dodge), Lambda (15), VCX-100
  (15), Delta-7 (17), Belbullab (15), YV-666 (keeps Heavy), Wat Tambor (20). Flagship gives Dagger Squadron two braces;
  its unstamped picture shows no tokens, so it has none. Not stamped, marked as printed by AMG, and cheaper than in both data sources, so
  the picture is used: Aggressor (15, not 16), Mandalorian Gauntlet (18, not 20), E-wing (14, not 15), Lancer (14, not
  15). No official list was found that confirms those four; the check document says so.
- Rules on a picture that the Rules Reference has replaced (Intel on HWK-290 and JumpMaster) follow the Rules Reference.
- **Base size:** `measurements.toml` has 38 mm as a placeholder. The module's squadron base is 82 px at the 2.37 px per
  mm its ship bases use: 34.6 mm. Use 34.6, still `confirmed = false`.

## 6. Approaches

Carter leaves how things are built to us, so these are picks made here, with what each gives up.

**How a squadron is stored.** (1) *Chosen: its own list, `GameState.squadrons`, with uids in the same number space as the
ships', after them.* An attack's `attacker` and `defender` stay plain uids, and the loops over ships (movement, dials,
"is the fleet gone") stay right untouched. (2) Optional squadron fields on `ShipState`: about 20 files loop over ships
and would all need a filter; one missed is a silent bug. (3) Separate uid spaces: every binding and event would need a
kind beside each uid.

**How it attacks.** (1) *Chosen: the one attack flow, with armament, damage and critical rules that depend on who attacks
whom.* Accuracy, tokens, obstruction, Concentrate Fire, damage cards and salvo work from the start. (2) A squadron
attack module of its own: quicker to write, two versions of every later change.

**How it moves.** Every decision in the engine is a finite list, but a squadron may stop anywhere in its reach. (1)
*Chosen: an open decision.* The step lists suggested spots and also accepts any legal spot. Bots and self-play use the
list; a person drags freely. The engine already does this for chance (`resolve_chance` takes an unlisted outcome the step
validates). Replays store the spot itself, so better suggestions later never break an old game. (2) A fixed grid for
everyone: fine enough to feel free it is hundreds of options a move, coarse it cannot hug a ship. (3) Direction, then
distance: two finite choices, but it is not how anyone thinks about the move, and contact with a target falls between
the steps.

## 7. Engine

### 7.1 State and observation

- `SquadronState`: uid, owner, card_id, centre, hull, tokens, activated, destroyed; `clone()` and `placed()` like a
  ship's. `ShipState` gains `raid_tokens`.
- `conditions.py` gets `_unit(g, uid)` (ship or squadron) and `is_squadron(g, uid)` beside `_ship`, which keeps refusing
  a uid that is not a ship. Code that is right only for ships keeps calling `_ship`. Code that must take either moves to
  `_unit`: the `who` roles of blocks (`_player`: `attacker`, `defender`), the attack steps that read owner or tokens,
  `has_token`, `attacker_size` (never true with a squadron on either side), and the standing checks.
- `checks.standing_rules` reads a ship's face-up cards as now, and a squadron's keywords. So `checks.cannot` and its
  callers work for both, and the second batch's aces have a place to plug in.
- `Observation.squadrons`: everything about them is public. `determinize` copies them.
- `EngineContext` gets the squadron cards. A scenario fleet may list `squadrons = [{ card, x, y }]`; the writer leaves the
  key out when there are none.
- `new_game` refuses a scenario with squadrons under a ruleset without the feature, with a clear message.

### 7.2 Open decisions

- `Decision` gains `open: bool = False`. For an open decision `Game.apply` also accepts a payload that is not listed,
  once the pending step's `validate(g, ctx, payload)` accepts it (it raises `ValueError` with a reason otherwise, before
  anything changes). An open decision is never answered automatically, even with one option listed.
  `web/room.py`'s own auto-answer follows the same rule.
- A spot is `("spot", x, y)`, finite floats in mm. Records keep floats exactly.
- `armada/rules/spots.py` holds the geometry, free of game flow: whether a spot is legal and why not (`off_table`,
  `too_far`, `overlaps_ship`, `overlaps_squadron`, `not_touching`, `leaves_no_room`), and the suggestions.
- **Suggested moves**, in a fixed order without duplicates: stay; for each enemy squadron in reach, the nearest legal spot
  engaging it, and one that engages it while staying clear of others where there is one; for each enemy hull zone in
  reach, the nearest spot at distance 1 of it; beside each friendly ship and squadron in reach (between it and the
  nearest enemy); a ring of directions at full speed. The ring size, gaps and the cap (first value 24) are in
  `armada/data/squadron_spots.toml`. They are not part of a ruleset or a record, because they decide nothing about what
  is legal.
- Suggestions depend on public facts only, so they are the same in every determinization.

### 7.3 Flow

**Feature.** In `amg-1.6.0/ruleset.toml`:

```toml
[features.squadrons]
title = "Squadrons"
description = "Fleets may hold squadrons, with the Squadron phase and command. Off: ships only."
default = true
rules = ["squadrons.toml"]            # command.squadron's steps, keywords, the station's effect on squadrons
data = ["squadron_attacks.toml"]      # attack kinds squadron, snipe and counter; squadrons activated per turn
flow_replace = { "squadron_phase.none" = "squadron_phase.standard" }
rules_with = { damage_effects = ["squadron_damage_cards.toml"] }
```

`rules_with` is a small new key of the ruleset loader: files loaded only when the named feature is on too. Nothing is
edited in the existing rules files, so the content hash of a ruleset with squadrons off is unchanged and old games
still replay (`record_switches` turns features a record does not know off). The attack, status and maneuver modules keep
their registered names for the same reason, `attack.ship_vs_ship` included; its docstring says what it covers now.

**Squadron phase** (`squadron_phase.standard`). From the first player, turns of up to `squadrons_per_turn` (2)
activations; the second is chosen after the first is done; a player with one left activates one, with none passes
without being asked. Decision `activate_squadron`, which only this phase asks. In this phase a squadron moves *or*
attacks; Rogue does both, in either order. Doing nothing is allowed. Then the moment `squadron_phase.end` opens (Cloak).

**Squadron command.** The entry follows Repair: `dial` gains points from the ship's `squadron` value, `token` gains 1,
`then` runs a new block `activate_squadrons`, which spends one point per squadron. Dial and token together are one
resolution. Offered: friendly squadrons not yet activated, at close to medium range of the ship (closest points of the
bases), or through Relay. Decision `command_squadron`, with "no more". Each may move and attack in either order. The
next is chosen after the last is done.

**One activation:** decision `squadron_action`: move, attack or done, offering only what is possible now, until done or
used up. The activation remembers whether a command caused it (the AI keyword asks). The squadron is then marked
activated.

**Movement.** Open decision `squadron_move`. Legal: within reach (`squadron_can_reach`), whole base on the table, no
overlap with a ship or squadron. Staying put counts as moving. Not offered to a squadron held by an engagement. After
the move, a station under its base may give back 1 hull, not above the card's; asteroids and debris do nothing.

**Engagement** is computed when asked, never stored: enemies within distance 1 whose centre-to-centre line of sight is
not obstructed. A cached helper, keyed as the attack options cache is.

**A ship's move over squadrons.** After the ship's final pose and any ship overlap damage, and before obstacles, the
opponent of the moving player places every overlapped squadron, one at a time in the order they choose (decisions
`overlapped_squadron` and, open, `place_squadron`): touching the ship, on the table, overlapping nothing. A spot is
refused when it would leave room for fewer of the others than possible (`leaves_no_room`): the free stretches of the
line at one base radius around the ship are filled greedily to count what fits. When the ship is full, the rest touch
a squadron that touches it. Obstacles have no effect on squadrons placed this way. If the ship was destroyed by the
overlap damage, nothing is placed. The maneuver preview (`view/moves.py`) runs the engine to its next question to say
where the ship ends and whether it is destroyed; on its copy it answers these placements with the first suggestion and
goes on, so a preview still shows obstacle damage and a ship lost off the table.

**Status phase** readies squadrons' tokens and clears `activated`. **End:** only ships keep a fleet alive, as now.
Destroyed squadrons score their points.

### 7.4 Attacks

| Attacker, defender | Reach and arc | Dice | Damage counts |
|---|---|---|---|
| Ship, ship | as today | battery | hits and crits |
| Ship, squadron | hull zone's arc and range | anti-squadron, by range | hits |
| Squadron, squadron | distance 1, all round | anti-squadron | hits |
| Squadron, ship | distance 1 of a hull zone, all round | battery | hits; with Bomber also crits |

- **Ship attacking:** `attack_zone` offers a zone with a legal ship or squadron target; `attack_target` lists both
  (`("ship", uid)` or `("squadron", uid)`). After a squadron defended, the same zone may take another squadron it has not
  attacked yet, or stop. Each is a new attack for effects and limits; together they are one of the ship's two attacks.
  If an attack is cancelled for want of dice (obstruction took the only one), no further target may be declared from
  that zone, as the rules say.
- **Squadron attacking:** `attack_target`, then `defending_zone` for a ship. While engaged it is offered enemy
  squadrons only, if it can legally attack one it is engaged with; it may also attack a squadron at distance 1 that is
  not engaged because sight is obstructed.
- A squadron's attack has range `close` in the attack state, so every die is usable and Evade works as at close range,
  which is what the rules say for distance 1 and 2. `attacking_zone` and `defending_zone` are None for squadrons.
  Obstructed attacks lose a die, as now.
- `pool_damage` is told who attacks whom, so the total, the scene and the bots all count crits only where they count.
- **Damage** on a squadron lowers its hull, no cards. At 0 it is destroyed (event `squadron_destroyed`, points scored).
  The standard critical effect is offered only when the defender is a ship and the attacker is a ship or has Bomber.
- **Tokens:** Brace, Evade and Scatter work for squadrons that have them, through the existing entries. The speed 0 rule
  and Evade's size bonus are for ships only.
- **Salvo** against a squadron uses the ship's printed anti-squadron dice, all colors.
- **Damage cards:** `may_attack_ship` moves from the whole attack to the choice of a ship target (Coolant Discharge).
  Cards on a ship are gathered only when the attacker is a ship. `squadron_damage_cards.toml` adds the condition
  `defender_is = "ship"` to Damaged Munitions and adds its mirror, Point-Defense Failure.
- Commands at attack moments are gathered only for an attacking ship.
- Squadrons never obstruct, so the cached ship targets need no squadron in their key. Squadron targets get a cache of
  their own.

### 7.5 Keywords

A new entry kind, `keyword`: `[keyword.swarm]` and so on. At attack moments its gatherer names the attacking and the
defending squadron's keywords; at `squadron_phase.end`, which binds no squadron, those of every squadron in play. What
cannot be said with blocks is a standing rule in the same entry that the flow asks about through `checks.py`; the flow
never names a keyword.

An entry needs to know its own squadron and value, and today an entry sees only what its moment binds. So an entry kind
may register extra bindings (names for the compiler, values from the gathered object); `keyword` adds `own` (the uid) and
`x` (the value). `add_dice`'s count and the new reroll block take a value rather than a literal number, so `x` fits.
`x` is checked at load like every other name. Kinds without extra bindings compile as before.

`keyword_value(g, ctx, uid, name)` is the one place that adds up printed and granted values (numbered keywords add).

| Keyword | Effect | How |
|---|---|---|
| Adept X | attacking: reroll up to X dice | entry, `resolve_attack_effects` |
| AI X | activated by a command: add X dice of colors in the pool; one entry each for battery and anti-squadron | entry |
| Assault | attacking a ship: spend a die with a hit to give a raid token of your choice | entry, new block |
| Bomber | crits count against ships, and a critical effect may be resolved | standing |
| Cloak | end of the Squadron phase: move up to distance 1, even engaged | entry, `squadron_phase.end` |
| Counter X | after a *squadron's* non-counter attack against it: attack that squadron with X blue dice, even when destroyed | attack kind `counter` |
| Dodge X | attacked by a squadron: X dice of its choice are rerolled | entry, `spend_defense_tokens` |
| Escort | squadrons engaged with it cannot attack squadrons without Escort, counter attacks excepted | standing |
| Grit | not held by a single engaged squadron | standing |
| Heavy | does not hold engaged squadrons or stop them attacking ships | standing |
| Intel | friendly squadrons at distance 1 have Grit | standing (grants) |
| Relay X | in command range: up to X of the command's squadrons may be at distance 1 to 3 of it instead | standing |
| Rogue | moves and attacks in the Squadron phase | standing |
| Screen | attacked by a squadron: Dodge 1 for each other friendly squadron without Screen engaged with the attacker, up to 3 | standing (grants) |
| Snipe X | may attack a squadron at distance 2 with X blue dice; no Counter; Escort still limits it | attack kind `snipe` |
| Strategic | moves objective tokens | **no effect until there are objectives**; the card says so |
| Swarm | attacking a squadron engaged with another squadron: reroll 1 die | entry |

- Grit with several engaged squadrons: held if at least one of them lacks Heavy.
- **Counter** follows Salvo's pattern: the defender's destruction is held, the attack ends, the counter attack runs, the
  destruction is released. Unlike Salvo it is optional.
- **Raid tokens** (only Assault gives them): a ship cannot resolve a command it has a raid token for. When it reveals its
  dial it may discard the dial to remove all of them, or a command token to remove the matching one (decision
  `clear_raid_tokens`).

### 7.6 Records

- `ship_data_hash` takes the squadron cards too, and adds a `squadrons` part only when a game has some. For a game
  without squadrons it hashes `[squadron_base]` as it stood before this change (a constant beside the unhashed field
  lists, with the reason), because such a game never reads it. So the corrected base size leaves every old record valid.
- Suggested spots are not hashed (7.2).

## 8. Fleet building and setup (website)

- `CardInfo` gains the squadron fields (`kind = "squadron"` is already there). `catalog()` holds both kinds; with the
  feature off the page is sent ships only, and a fleet that still holds squadrons is refused in one sentence.
- `fleet_rules.toml` gains: `squadron_share` (1 of 3, rounded up: 134 at 400 points, 60 at 180), `points_per_ace` (100:
  one unique squadron with defense tokens per 100 points of the limit), `unique_squadrons` (a unique name once; one
  unique squadron of an irregular type). Unique *ships* are still not limited; that is an existing gap.
- **Setup turns** are one ship or two squadrons. `SetupState` stores whose turn it is and what was placed in it instead of
  deriving it from counts; a stored setup without these fields is read as today. Ships go down in fleet order as now;
  squadrons in any order, picked from a tray. A squadron must be within distance 1 to 2 of a friendly ship on the table,
  inside the setup area, overlapping nothing (obstacles included, as for ships on the site). A player with one squadron
  left places it alone only when all their ships are down.
- **Auto-place** puts ships first, then squadrons in pairs near ships that have a squadron value.
- `auto_fleet` for bots leaves `bot_squadron_share` of the points for squadrons and fills it by cycling through a list of
  cards per faction, both in `fleet_rules.toml`.
- `fleet_max_cards` (40) in `web.toml` is raised to hold a legal squadron-heavy fleet at the largest point limit.

## 9. Website table and other displays

- **Scene:** a `squadrons` list (uid, owner, card, name and number, centre, radius, hull, tokens, activated, engaged with,
  destroyed). The attack part allows a squadron on either side. Names and numbers use the same helper as ships, with the
  ship names feature's rules once that is merged.
- **`SquadronToken`**, a round sibling of `ShipToken`, drawn above obstacles and below overlays; its touch area is larger
  than its drawing on small screens. `art/squadrons.ts` has two drawings and gets the other 31 types. Named squadrons
  use their type's drawing.
- **Controls** in `CONTROLS`: `activate_squadron` and `squadron_action` (buttons plus clicking the table),
  `squadron_move` and `place_squadron` (drag, click, or arrow keys, then confirm; suggested spots as faint dots). Every
  other new kind falls back to the option list, as today.
- **Messages:** `spot {x, y, answered}` answers an open decision; `preview_spot {x, y}` returns legal or the reason,
  whom the squadron would engage and what it could attack from there. They mirror `course` and `preview`; each refusal is a
  whole sentence. Setup places a squadron with `place_squadron {card, x, y}` beside the ships' `place`. The answer is checked by the engine again.
- **Side panel:** squadrons grouped by type with hull and activated marks; the card view for squadrons.
- **Battle log:** lines for activated, moved, placed, damaged, recovered and destroyed squadrons, and raid tokens. Attack
  lines name squadrons.
- **Summary** (`web/stats.py`): owners, damage taken and dice statistics read ships only and count every crit; they take
  squadrons (hull lost) and `pool_damage`'s rule. New figures per side: squadrons lost, points from squadrons.
- **Replays:** a replay step names its answer by option index, and a free spot has none (`web/replay.py` would fail on
  it). A step gets `spot: [x, y]` beside `answer`, set for an answer to an open decision that is not listed; the Replay
  screen draws it. Old replays read as before.
- **Dev display and terminal:** squadrons drawn or listed, suggested spots as options, and `x y` typed for a free spot
  (the display's own "is it offered" check asks the step for open decisions). No more than that.

## 10. Bots

- One habit per new decision, thresholds in a `[squadrons]` table in `habits.toml`:
  - *dial and command:* set Squadron when enough unactivated friendly squadrons will be in range with an enemy in reach;
  - *which squadron:* the one with the most valuable attack now or after a move, engaged ones that can attack first;
  - *spot:* score each suggestion by expected damage dealt from there (in points of the target), less what the enemies in
    reach would deal back, plus a bonus for holding enemy bombers and shielding friendly ships; ties to the shorter move;
  - *targets:* expected damage times the target's points per hull; finish a target when likely;
  - *keyword rerolls:* dice below their color's average; Dodge on the attacker's best dice; Counter always;
  - *overlapped squadrons:* own ones in contact with something to attack, enemy ones out of the way;
  - *raid tokens:* the command matching the ship's position by the dial habit.
- **Existing habits keep their answers when no squadron is involved.** A decision whose options and attack hold only ships
  gets today's rule (`attack_target`: fewest hull points left; `attack_zone`: best battery; rerolls: the worst die), in a
  game with squadrons too. The new rules apply when an option or a side of the attack is a squadron. A zone that offers
  only squadrons is rated by its anti-squadron dice. Better ship targeting is a separate change.
- **What the search leaves to habits:** the new decision kinds join `habit_only`. Existing kinds stay searched as they
  are, except when the acting unit is a squadron, or the choice is only among squadrons (a new profile setting,
  `habit_for_squadrons = true`). Medium and Hard play squadrons by the same habits.
- **Playouts must stay cheap.** A beginner decision plays the round out 60 times, and Hard plays every course on, so a
  Squadron phase inside each of them would cost more than everything else together, and Hard's time cap would silently
  leave it with few courses tried. So:
  - search and planner playouts stop at the next `activate_squadron` decision, besides where they stop today, and rate
    the position there. The evaluator's squadron threat stands in for the phase not played. Without squadrons nobody is
    asked that, so nothing changes;
  - squadrons activated by a ship's *command* inside a playout are played with a smaller look: the habits score at most
    `playout_spots` suggestions (first value 4) instead of all.
- The evaluator counts squadrons in material (points times share of hull lost) and threat (a squadron's expected damage
  against its best target in reach), with their own weights. With no squadrons its value is unchanged to the last bit.
- The table safety rule stays about ships: squadrons cannot leave the table here and never block a ship.

**Checks** (a mixed set of 400 point fleets with squadrons, both sides, beside the existing one, which stays as it is):

- The habit bot beats the same bot with random squadron decisions by more than twice the standard error. If not, the
  build stops and reports.
- No ship lost off the table; no squadron ever off the table or overlapping.
- Speed, one core, compiled geometry, always comparing the squadron set with the ship-only mixed set on the same machine:
  ship-only games are not slower beyond the benchmarks' tolerance; an actual habit answer about squadrons averages under
  10 ms; a searched beginner decision takes at most twice as long; a hard maneuver meets its own design's bound *and*
  tries at least 9 in 10 of the courses it would without a time cap. Measured first in step 3 (suggestions and spot
  scoring alone), again in step 5, and checked in step 7. If a bound is missed: profile; then lower `playout_spots`; then
  let playouts decline Squadron commands. If that is not enough, stop and report.

## 11. Tests

- **Nothing changes without squadrons:** before the first engine change, the full answer histories of seeded games (habit,
  random, beginner, medium and hard; core and mixed fleets; all features on) are stored. After every task they are
  identical, and records made on main before the build still replay.
- **Rules:** each bullet of section 7 on small positions, each keyword with a case where it applies and one where it does
  not, and the combinations the rules' questions and answers name (Grit with a Heavy and a non-Heavy; Snipe engaged with
  an Escort; Counter with Swarm; an obstructed pair at distance 1; more overlapped squadrons than fit).
- **Properties** on random games with squadrons: no overlap, all on the table, each activated at most once a round, exact
  replay, `observe(determinize(obs)) == obs`, every suggestion passes `validate`, and random free spots are accepted
  exactly when an independent check says they are legal.
- **Switches:** every combination of `squadrons` with `damage_effects` and `salvo_token` loads and plays.
- **Bindings:** every existing entry compiles to the same thing as before the compiler change.
- **Website:** a replay and a summary of a game with free spots; a maneuver preview over squadrons; fleet rules, setup
  turns, messages with hostile values; and one browser game with squadrons from fleet to summary, on a wide and a
  phone-sized screen.

## 12. Known limits

- Bots do not plan squadrons ahead or coordinate a strike across ships, and their look ahead stops where the Squadron
  phase starts. That is a later AI step.
- The base size and the distance bands are not measured from real components. Squadrons lean on distance 1 and 2 more
  than anything so far. Measuring them later is a data change (and ends replays of games that used them).
- Moving a squadron off the table on purpose is legal in the rules (it is destroyed). Here it is refused.

## 13. Order of the build

1. Stored histories; the switch and `rules_with`; cards with their check document; base size and hash.
2. State, observation, scenario and records; open decisions.
3. Movement, suggestions, engagement, the Squadron phase (move only). First speed measurement.
4. Attacks in all pairings, damage, scoring, tokens, salvo and damage cards.
5. The Squadron command; ships moving over squadrons; the station. Second speed measurement.
6. Entry bindings, keywords, then raid tokens with Assault.
7. Bots: habits, evaluator, playout stops, mixed set. **Gates:** section 10's first check and its speed bounds.
8. Website: catalog and fleet rules, setup, scene and log, table controls, panels, summary; drawings.
9. Dev display and terminal; README; rulings note; notes for Carter in plain words.

The site gets nothing half done: one pull request, merged when all of it works. **Second batch, its own design:** the
63 aces, as entries of a kind `squadron_card` gathered like keywords. Built here so that they fit: `keyword_value`
(abilities that grant keywords), attack moments with squadrons bound, and one helper that finds the friendly squadrons
at distance 1.

## 14. Calls made that Carter has not been asked about

- The switch is on by default. Games already saved are not affected.
- Free placement for people, suggested spots for bots (section 6).
- Official cards, not the fan-made versions, as with the ships; for four cards the newer printed points (section 5).
- Squadron base 34.6 mm from the module's picture instead of the 38 mm placeholder.
- Squadrons cannot be placed or moved off the table, or deployed on obstacles.
- Beginner, Medium and Hard all play squadrons by the same habits for now.
- Strategic does nothing until objectives exist. Raid tokens are included although one card uses them.
- The build waits for the two builds in progress to be merged.

## 15. Left to the builder

Names beyond those given; how `spots.py` searches for the nearest legal spot; the split of `attack.py` if it grows too
long; exact layout, wording and drawings within the site's look; habit thresholds and evaluator weights (by
measurement, recorded in the notes); test game counts.
