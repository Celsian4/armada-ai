# More ships (batch 1): design

Status: approach and scope approved by Carter 2026-12-25 ("Yes, include that now"). Batch 2 (Onager, Super Star
Destroyer) gets its own design.

## 1. Intent

Carter and a few friends play on the website with three ships (Victory II, CR90 A, Nebulon-B Escort). Carter wants
"more ships": real, varied fleets from all four factions. Adding a ship should be a data job from now on, not a code
job.

## 2. Goals, non-goals, anti-goals

Goals:

- 57 more ship cards are playable: 52 regular ships and 5 flotillas (list in section 5). With the three there are
  today that is 60. The Galactic Republic and the Separatist Alliance become sides a player can choose.
- Every playable ship has firing arcs and targeting points measured from the Vassal module's images (Carter:
  "we can use those as is"), including the three current ships, whose arcs are placeholders today.
- Every card's stats are checked against the picture of its card.
- The rules these ships need exist: the Contain, Salvo and Scatter defense tokens, and the flotilla rules. Each is a
  feature switch (Carter's rule: new features can be switched on and off). Bots know how to use them.
- The website draws each new hull in its own original style and shows the new tokens and sides.
- A game or replay saved before this change is never replayed silently with the new ship data: it is refused, as a
  rules change is today.

Non-goals:

- Onager (ignition attack) and the Super Star Destroyer classes (huge ship). Batch 2.
- Upgrades, titles, commanders, squadrons, objectives.
- Ships that exist only in the Vassal module and not as official cards (Pinnace, Quarren gunship, Venator Imperator
  refit, Arquitens assault/escort/GAR, Munificent command frigate, Victory I GAR variant card image aside from the
  official Republic Victory I).
- Tuning bot strength for the new ships. Bots get sensible habits for the new tokens; the search plays the real
  rules.
- Community (ARC) points changes. Stats are the official cards with Errata 5.5.

Anti-goals:

- Vassal's or anyone's ship art, card art or logos in the repository or on the site. We keep numbers measured from
  the images, and the script that measures them; the images stay out of the repository.
- Numbers typed into code. Card stats, arc points, the token rules, bot preferences and colours are data.
- A per-ship code path. A ship is a card file, a hull geometry file and a drawing.
- `if feature_on:` checks in engine code.

## 3. Approaches

For how a ship is described:

1. **Chosen: a card file per ship, a geometry file per hull.** Cards that share a model (CR90 A and B) share one
   geometry file, which lists its cards. Our own card folder sits beside the vendored data and wins over it, so
   corrections and new cards never edit the vendored copy. Adding a ship later is two small files and a drawing.
2. A geometry file per card, as today. No new loader code, but 60 files of which half are copies; a correction to
   one hull must be made in several places.
3. Import Flagship's TypeScript at build time. Its data disagrees with the cards in places and would become a
   dependency we cannot correct.

For the arc measurements:

1. **Chosen: a committed script measures the images and writes the geometry files.** Repeatable, reviewable, and it
   can be rerun if Carter ever measures a real token. The images are fetched to a scratch folder, not committed.
2. Measure by hand. 28 hulls times 8 points invites slips and cannot be re-checked.

For the new rules there is one sensible way, the one the engine already uses: each token is a rules entry in the
ruleset, switched by a feature; what cannot be said with existing blocks gets a new block.

## 4. Ship data

### 4.1 Cards

- New folder `armada/data/ship_cards/<faction-folder>/<card-id>.json`, same schema as the vendored
  `ship-card` JSON, plus an optional `"flotilla": true`. `load_ship_card` and `ship_ids` read both folders; a card
  in our folder replaces the vendored card of the same id. `ShipCard` gains `flotilla: bool` (default false).
- A card goes in our folder when it is new (Clone Wars ships, dual-faction cards), when it is a flotilla, or when the
  vendored card disagrees with the printed card. Known disagreement: Imperial I is 112 points in the vendored data
  and 110 on the card.
- Faction names as the vendored data spells them: `Galactic Empire`, `Rebel Alliance`, and new `Galactic Republic`,
  `Separatist Alliance`.
- A card printed for two factions is one card per faction with its own id: `venator-ii-class-star-destroyer`
  (Republic) and `venator-ii-class-star-destroyer-imperial`; `providence-class-carrier` (Separatist) and
  `providence-class-carrier-rebel`; `victory-i-class-star-destroyer` (Empire) and
  `victory-i-class-star-destroyer-republic`; `gozanti-class-cruisers` (Empire) and
  `gozanti-class-cruisers-separatist`. Each has the stats printed on its own card.
- Source order for stats: the card picture in the Vassal module (`images/shipcard_*.png`) decides every stat except
  points; for points the official value stands (the pictures of six cards show Community Edition points). Flagship
  (MIT) and the vendored data are the starting text. `docs/reference/ship-card-check.md` records, per card, the picture
  it was checked against and every value that was corrected. A card whose picture cannot be read with confidence is
  listed there as unchecked and reported to Carter, not guessed.
- Speed charts are written in the vendored notation (`-`, `|`, `||` per joint).

### 4.2 Hull geometry

- `armada/data/ship_geometry/<hull>.toml`, one per hull, in today's format plus `cards = [card ids]`,
  `source = "vassal-4.16.1"` and the existing `confirmed` flag. `load_ship_geometry(card_id)` finds the hull that
  lists the card. A card listed by no hull, or by two, is an error at load.
- `[inner_points]` has exactly `front` and `rear`, or exactly `left` and `right`. With `left` and `right` (mc75,
  starhawk, munificent) both arc lines of a side start at that side's inner point: the left and right zones are
  wedges, and the front and rear zones share the crosswise line between the points, which also bounds their arcs.
- A card is playable when a hull lists it and a card file exists (today: when a geometry file is named after it).
- `ShipGeometry` gains `hull: str` and `art: str` (the hull whose drawing it uses; its own name unless the file
  says `art = "<hull>"`). The website catalog sends each card's `art`, and the site picks the drawing by it instead
  of by the start of the card id. `pelta-republic` uses pelta's drawing and `gozanti-separatist` gozanti's: 25 new
  hulls are measured, 23 are drawn.
- `confirmed = false` stays on measured files, with `source` saying where the numbers are from. My call: "confirmed"
  in this project means measured from the real component, and these are measured from fan-made images.

28 hulls (card lists in section 5): victory, cr90, nebulon-b (existing, re-measured), imperial, arquitens,
gladiator, gozanti, gozanti-separatist, interdictor, quasar-fire, raider, venator, assault-frigate, gr-75,
hammerhead, mc30c, mc75, mc80-home-one, mc80-liberty, pelta, pelta-republic, starhawk, providence, acclamator,
consular, munificent, hardcell, recusant. Where the module uses one arc overlay for two hulls (pelta and
pelta-republic; victory for both Victory cards) the hulls share numbers but pelta-republic stays its own file,
because the module gives it its own base image (targeting points may differ).

### 4.3 Measuring

`tools/measure_ship_geometry.py` (kept out of the installed package).

The module is `https://obj.vassalengine.org/gls/d/c/ArmadaModule_-_4.16.1_3.7.27.vmod` (a zip, 271 MB; the builder
downloads it to a scratch folder, the host is allowed from the cloud environment). The arc and base images alone
are also in the project files at `/mnt/project-files/ship-references/vassal-4.16.1-arcs-and-bases.zip`. Seen in
the real module on 2026-12-25: `images/arcs_v4_*.png` and `arcs_v5_*.png` overlays (1547x1615 for small bases,
1593x1687 medium, 1627x1751 large, transparent with thin coloured arc lines that meet at the inner points; some
also have a short horizontal line of another colour, which is not an arc line); `images/ship_<name> yesFade.png` base
images (143x211, 189x283, 223x347) with a black token area, yellow dots, and a red and a yellow square outline that
are not targeting points (`yesFade` shows the ship half transparent; in the `noFade` images it hides most of the
dots); `images/shipcard_<card>.png` card pictures (300x516); `buildFile.xml` names the overlay
and base image of each piece. The line colour differs per ship, so the script finds lines by saturation, not hue.

- Input: a folder with the module's images and its `buildFile.xml`, and `tools/ship_geometry_sources.toml`, which
  maps each hull to its `arcs_*.png` overlay and `ship_* yesFade.png` base image, its base size and its cards. The
  build file is the check that a base image and an overlay belong together.
- Arc lines: the overlay is centred on the base and drawn at a fixed scale (2.37 px per mm: every overlay is the
  base plus 722 px on each side, which is the 1 ft range ruler; derivation in `tools/README.md`). The script fits the
  coloured line segments,
  takes their meeting points as the front and rear inner points, and takes where each line crosses the token edge
  as the four arc points. Lines that meet at one point give equal front and rear inner points, which the geometry
  already supports. When the front lines would meet behind the rear ones, the inner points are `left` and `right`:
  where each side's front and rear lines meet.
- Targeting points: the centres of the yellow dots in the base image, assigned to front, left, right, rear by
  position.
- Output: fractions of the token as the geometry files define them, rounded to a precision set in the sources
  file. The scale and colour thresholds are in the sources file, not in the script.
- Self-checks that fail the run: left and right arc points mirror each other within a tolerance; every targeting
  point lies inside its own hull zone; exactly four dots and four arc lines are found. A hull that fails is
  reported, not written.
- A hull that cannot be measured, and a card whose picture cannot be read, do not block the batch: those cards
  are left out of every hull's `cards` (so they are not playable), and the final report to Carter names them.
- A second mode draws each measured hull over its base image into a scratch folder, for a person (or reviewer) to
  look at. These pictures are never committed.

### 4.4 Old games

Ship cards and geometry are not part of the ruleset hash, so a saved game would replay with the new arcs and
could go differently without anyone noticing.

- A game record stores `data_hash`: a hash over the card and geometry of every card id in its scenario and over the
  measurements. Replaying refuses a record whose hash differs, with the same kind of message as a changed ruleset.
  A record without the field (made before this change) is refused the same way.
- The website already handles a record that cannot be replayed: an unfinished game is ended ("ended by an update"),
  a finished one keeps its summary and loses its replay. Carter accepted this.

## 5. The ships

Regular ships (52). Rebel Alliance: CR90 Corvette B; Nebulon-B Support Refit; Assault Frigate Mark II A and B;
Hammerhead Scout and Torpedo Corvette; MC30c Scout and Torpedo Frigate; MC75 Armored and Ordnance Cruiser; MC80
Assault and Command Cruiser (Home One hull); MC80 Battle and Star Cruiser (Liberty hull); Modified Pelta Assault and
Command Ship; Starhawk Mark I and II; Providence Carrier (Rebel). Galactic Empire: Victory I; Imperial I and II,
Cymoon 1 Refit, Kuat Refit; Arquitens Command and Light Cruiser; Gladiator I and II; Interdictor Combat and
Suppression Refit; Quasar Fire I and II; Raider I and II; Venator II (Imperial). Galactic Republic: Acclamator I and
II; Consular Charger c70 and Armed Cruiser; Pelta Medical and Transport Frigate; Venator I and II; Victory I
(Republic). Separatist Alliance: Munificent Comms and Star Frigate; Hardcell Battle Refit and Transport; Providence
Carrier and Dreadnought; Recusant Light and Support Destroyer.

Flotillas (5): Gozanti Cruisers and Assault Carriers (Empire); GR-75 Medium Transports and Combat Retrofits (Rebel);
Gozanti Cruisers (Separatist).

## 6. Rules

Four feature switches in `amg-1.6.0`, all on by default, each a rules or data file of its own:
`contain_token`, `salvo_token`, `scatter_token`, `flotillas`. With a token's switch off its entry is not loaded and
the token cannot be spent (the attack flow already skips a token with no entry).

### 6.1 Scatter

Spent at the defense token step: cancel every die in the attack pool. New block `cancel_all_dice`.

### 6.2 Contain

Spent at the defense token step: the attacker cannot resolve the standard critical effect in this attack. New block
`prevent_critical = { effect = "standard" }`, recorded on the attack; the critical effect step does not offer a
prevented effect.

### 6.3 Salvo

Rules Reference, Defense Tokens. When the defender spends salvo, then after this attack's damage is resolved it
performs a salvo attack against the attacking hull zone, with its printed rear battery.

- It is a new attack: its own roll, accuracy, defense tokens (the first attacker may spend its own), damage.
- Range, obstruction and line of sight are the first attack's; arcs are not checked. The dice are the rear battery
  dice usable at that range, less one if the first attack was obstructed.
- Dice cannot be added to it; other changes to dice apply. Only the standard critical effect can be resolved.
- Salvo cannot be spent during a salvo attack.
- A defender destroyed by the first attack still performs its salvo: its destruction (and the check whether a fleet
  is gone) waits until the salvo attack has ended.
- The salvo attack's attacking hull zone is the salvo ship's rear (the battery it fires); its defending zone is the
  first attack's attacking zone.
- The salvo ship's standing rules about range and obstruction apply (a ship that cannot attack at long range fires
  no salvo at long range); the cap on attacks on ships per round does not, and the salvo is not counted by it.
- My calls: the token is offered only when the salvo may happen and would roll at least one die (spending it for nothing helps no
  one and trips bots); the salvo ship may spend a concentrate fire token for its reroll, as a token is not an added
  die; a salvo attack does not count toward the ship's attacks per activation or toward damage cards that count
  attacks on ships.

How: the attack state gains `kind` (`"ship"` or `"salvo"`) and the prevented critical effects. A new block
`salvo = { battery = "rear" }` marks the attack; when the attack ends, a salvo step builds the second attack from the
first one's range and obstruction and runs the same attack steps. A new condition `attack_kind` lets the salvo entry
say "not during a salvo attack", and `add_dice` does nothing in an attack whose kind forbids added dice (the list of
such kinds is ruleset data). The damage module can be asked to hold the destruction check; the attack flow runs it
after the salvo.

### 6.4 Flotillas

- Overlap (Rules Reference, Flotillas): when a flotilla overlaps a ship or is overlapped, only flotillas among the
  two are dealt the overlap card. Ruleset data `overlap_spares_non_flotillas`, false in the base data and set true by
  the `flotillas` feature's data file. A flotilla is a small ship in every other rule.
- The switch covers only the overlap rule. With it off the five flotilla cards are still playable, as ordinary small
  ships. The tournament rules below are `tournament-2025` data and do not depend on the switch.
- In `tournament-2025`: a fleet with only flotillas left has lost (checked where the fleets are checked today), the
  wipe floor applies then too, and a fleet may hold at most two flotillas (`max_flotillas` in the website's fleet
  rules for that ruleset). The base ruleset keeps the Rules Reference's "all ships destroyed".

## 7. Bots

- `habits.toml`: `scatter`, `salvo` and `contain` join `token_order`, `accuracy_order` and `eager_tokens` where
  they belong (scatter is locked first and spent like brace; salvo is spent whenever offered; contain is spent when
  the pool shows a critical icon the attacker could resolve). `injured_crew_token_order` gets the three too.
- The existing test that every defense token of the ruleset has a habit keeps this honest.
- The bots' automatic fleet (most expensive ships first) works unchanged on the larger catalog.
- Strength and benchmark checks stay on the three-ship scenario with the new switches off. The corrected arcs may
  move their numbers: the builder reruns the slow strength check and the benchmarks once, at the end, and re-pins
  thresholds that moved, with the old and new values in the build notes. A bot that stops beating the random seat
  is a bug to find, not a number to re-pin. The 40-minute style-ordering check is run once and its result reported;
  a changed ordering is reported to Carter, not tuned here.

## 8. Website and dev display

- Sides: `fleet_rules.toml` lists four factions. The site gets a colour for each new side beside the two it has,
  with the side's name always written out as today.
- Fleet screen: the catalog can be long (about 20 cards for a side). Cards are grouped by hull; the list scrolls.
- Drawings: 23 new hull drawings in `art.ts`, in the existing layered style, drawn from general knowledge of the
  ships' shapes. A flotilla is drawn as its two small ships. A hull without a drawing still shows as base outline
  and name, as today.
- Tokens: `salvo` gets an icon (contain and scatter have one). The log and the decision headings say a salvo attack
  is a salvo ("fires back").
- Dev display: nothing new; it draws from the same scene data.

## 9. Constraints

- The vendored data folder is not edited.
- With all four new switches off and only the three old ships on the table, a game plays as it does today apart
  from the corrected arcs.
- Hidden information is unchanged: nothing here adds hidden state.
- The engine stays seat-agnostic: every new choice is an ordinary decision.

## 10. Left to the builder

File layout inside `tools/`, the exact line-fitting method, test names, the icon and hull drawings, the two new side
colours (must meet the contrast the theme tests check), and wording of log lines.

## 11. After this

Batch 2: Onager (special arc, ignition tokens and attack) and huge ships (six hull zones, two bases, own movement,
three attacks, crippled scoring).
