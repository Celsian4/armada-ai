# Squadron card check

Every squadron card in `armada/data/squadron_cards/` was compared with its picture in the Armada Vassal module
(`ArmadaModule_-_4.16.1_3.7.27.vmod`, `images/squadcard_*.png`, about 250 x 350 pixels) on 2026-12-26. The pictures are
not in this repository.

How: the pictures were enlarged three times and title, speed, hull, anti-squadron and battery dice, keywords with their
numbers, defense tokens and points were read off and written down. The readings were compared by script with the two
sources, and values on which an unstamped picture and a source differ were enlarged further and read again. The faction
emblem and the dot of a unique card were checked by eye. Last, the loaded card files were compared with the readings:
the 36 cards taken from their picture all agreed.

**The rule.** The picture decides, points included, unless it is stamped COMMUNITY. A stamped picture shows a fan-made
version of the card, so nothing is taken from it: the values are Flagship's, compared with the vendored data where that
has the card. Seven pictures are stamped.

- "Vendored data": `vendor/star-wars-armada-data`. The newer copy of the same project (its master branch) has the same
  values for these cards. It has no Republic or Separatist cards.
- "Flagship": `squadronFactory.ts` of https://github.com/videege/flagship (MIT, notice in
  `armada/data/ship_cards/SOURCES.md`). It is where the card files started.
- A difference reads old -> new, and our file has the new value. "Taken" says where the card's values come from.
- Titles are spelled as on the pictures, and for stamped ones as in the vendored data where it has the card. Flagship
  writes "-Wing" and "-Class" with a capital; that is not listed.

| Card | Picture | Vendored data | Flagship | Taken |
|---|---|---|---|---|
| `tie-fighter-squadron` | `squadcard_tie-fighter-squadron.png` | matches | matches | picture |
| `tie-interceptor-squadron` | `squadcard_tie-interceptor-squadron.png` | matches | matches | picture |
| `tie-bomber-squadron` | `squadcard_tie-bomber-squadron.png` | matches | matches | picture |
| `tie-advanced-squadron` | `squadcard_tie-advanced-squadron.png` | matches | matches | picture |
| `tie-defender-squadron` | `squadcard_tie-defender-squadron.png` | matches | matches | picture |
| `tie-phantom-squadron` | `squadcard_tie-phantom-squadron.png`, stamped COMMUNITY, not used (it shows Dodge 1 as well, and 13 points) | agrees with Flagship | used as it is | Flagship |
| `aggressor-assault-fighter` | `squadcard_aggressor-assault-fighter.png` | points: 16 -> 15 | points: 16 -> 15 | picture |
| `firespray-31` | `squadcard_firespray-31.png` | matches | matches | picture |
| `jumpmaster-5000` | `squadcard_jumpmaster-5000.png` | matches | matches | picture |
| `lambda-class-shuttle` | `squadcard_lambda-class-shuttle.png`, stamped COMMUNITY, not used (it shows 14 points) | agrees with Flagship | used as it is | Flagship |
| `mandalorian-gauntlet-fighter` | `squadcard_mandalorian-gauntlet-fighter.png` | points: 20 -> 18 | points: 20 -> 18 | picture |
| `vt-49-decimator` | `squadcard_vt-49-decimator.png` | points: 27 -> 22 | matches | picture |
| `yv-666` | `squadcard_yv-666.png`, stamped COMMUNITY, not used (it lacks Heavy) | agrees with Flagship | used as it is | Flagship |
| `black-squadron` | `squadcard_black-squadron.png` | matches | matches | picture |
| `gamma-squadron` | `squadcard_gamma-squadron.png` | matches | matches | picture |
| `saber-squadron` | `squadcard_saber-squadron.png` | matches | matches | picture |
| `tempest-squadron` | `squadcard_tempest-squadron.png` | matches | matches | picture |
| `a-wing-squadron` | `squadcard_a-wing-squadron.png` | matches | matches | picture |
| `b-wing-squadron` | `squadcard_b-wing-squadron.png` | matches | matches | picture |
| `e-wing-squadron` | `squadcard_e-wing-squadron.png` | points: 15 -> 14 | points: 15 -> 14 | picture |
| `x-wing-squadron` | `squadcard_x-wing-squadron.png` | matches | matches | picture |
| `y-wing-squadron` | `squadcard_y-wing-squadron.png` | matches | matches | picture |
| `z-95-headhunter-squadron` | `squadcard_z-95-headhunter-squadron.png` | matches | matches | picture |
| `hwk-290` | `squadcard_hwk-290.png` | matches | matches | picture |
| `lancer-class-pursuit-craft` | `squadcard_lancer-class-pursuit-craft.png` | points: 15 -> 14 | points: 15 -> 14 | picture |
| `scurrg-h-6-bomber` | `squadcard_scurrg-h6-bomber.png` | matches | name: Skurrg H-6 Bomber -> Scurrg H-6 Bomber | picture |
| `vcx-100-freighter` | `squadcard_vcx-100-freighter.png`, stamped COMMUNITY, not used (it shows 14 points) | agrees with Flagship | used as it is | Flagship |
| `yt-1300` | `squadcard_yt-1300.png` | matches | matches | picture |
| `yt-2400` | `squadcard_yt-2400.png` | matches | matches | picture |
| `gold-squadron` | `squadcard_gold-squadron.png` | matches | matches | picture |
| `green-squadron` | `squadcard_green-squadron.png` | matches | matches | picture |
| `dagger-squadron` | `squadcard_dagger-squadron.png` | matches | defense tokens: brace, brace -> none | picture |
| `rogue-squadron` | `squadcard_rogue-squadron.png` | matches | matches | picture |
| `corran-horn` | `squadcard_corran-horn.png` | matches | matches | picture |
| `arc-170-starfighter-squadron` | `squadcard_arc-170.png` | not in it | matches | picture |
| `btl-b-y-wing-squadron` | `squadcard_btl-b-y-wing.png` | not in it | matches | picture |
| `delta-7-aethersprite-squadron` | `squadcard_delta-7-aethersprite.png`, stamped COMMUNITY, not used (it shows 15 points) | not in it | used as it is | Flagship |
| `v-19-torrent-squadron` | `squadcard_v-19-torrent.png` | not in it | matches | picture |
| `belbullab-22-starfighter-squadron` | `squadcard_belbullab-22.png`, stamped COMMUNITY, not used (it shows 14 points) | not in it | used as it is | Flagship |
| `droid-tri-fighter-squadron` | `squadcard_droid-tri-fighter.png` | not in it | matches | picture |
| `hyena-class-droid-bomber-squadron` | `squadcard_hyena-bomber.png` | not in it | matches | picture |
| `vulture-class-droid-fighter-squadron` | `squadcard_vulture-droid.png` | not in it | matches | picture |
| `wat-tambor` | `squadcard_wat-tambor.png`, stamped COMMUNITY, not used (it shows 18 points) | not in it | used as it is | Flagship |

## Cheaper on the picture than in both sources

The pictures of the Aggressor (15), the Mandalorian Gauntlet (18), the E-wing (14) and the Lancer (14) are not stamped
and carry AMG's copyright mark, where the older ones carry FFG's. They are read as later printings with new points, so
the picture is used. No official list was found that confirms these four values.

## Checked against one source only

`delta-7-aethersprite-squadron` (17), `belbullab-22-starfighter-squadron` (15) and `wat-tambor` (20) have a stamped
picture and are not in the vendored data. Their values are Flagship's alone.

## Not printed, or printed otherwise

- `irregular` is not printed on a card. It is Flagship's, and fits the Rules Reference (p.10): these are the 13 cards
  with a single model, whose title does not say "Squadron".
- `type` is ours: it names the drawing and says which cards are the same type of squadron. A unique card has the type of
  the title under its name.
- The reminder text of Intel on `hwk-290` and `jumpmaster-5000` is older than the Rules Reference 1.6.0, which replaced
  the rule. The card files hold only the keyword; what it does follows the Rules Reference.

## Unchecked

No card is unchecked and no value was unreadable.
