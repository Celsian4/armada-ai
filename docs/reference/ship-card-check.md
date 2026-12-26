# Ship card check

Every playable ship card was compared with its picture in the Armada Vassal module (`ArmadaModule_-_4.16.1_3.7.27.vmod`,
`images/shipcard_*.png`, about 300 x 516 pixels) on 2026-12-25. The pictures are not in this repository.

How: the pictures were enlarged three times and every value was read off and written down before it was compared with
any data. That covers hull, anti-squadron dice, command, squadron, engineering, defense tokens, the four batteries and
shields, the speed chart, the upgrade slots, points, title and faction emblem. The readings were then compared by
script with the two sources, and most of the values on which picture and source differ were enlarged further and read
again. The card file has the picture's value, except for the points of the six cards below. Finally the loaded card
files were compared with the readings: all 60 agreed. The six points values were changed after that.

## Community Edition points

Card pictures in the module may show points from the fan-made Community Edition. This project uses the official cards,
so for these six the card files keep the official points:

| Card | Picture (Community Edition) | Card file (official) |
|---|---|---|
| `interdictor-combat-refit` | 85 | 93 |
| `modified-pelta-class-assault-ship` | 52 | 56 |
| `venator-i-class-star-destroyer` | 86 | 90 |
| `acclamator-ii-class-assault-ship` | 67 | 71 |
| `victory-i-class-star-destroyer-republic` | 71 | 73 |
| `munificent-class-comms-frigate` | 65 | 70 |

Sources of the official values: the two older data sources (the vendored data and Flagship) where they agree, and the
changelog at https://armada.wiki/changelog (read 2026-12-25). The vendored data has only the first two of these cards,
and Flagship agrees with it on both. The other four are only in Flagship. For
`victory-i-class-star-destroyer-republic` Flagship says 75 and the changelog's official baseline says 73; 73 is used.
The 73 comes from the armada.wiki changelog as read by the build's coordinator on 2026-12-25; no local source confirms it.
`tests/data/official_points.toml` holds the six values, and a test compares the card files with it.

- "Vendored data": `vendor/star-wars-armada-data`. A card that matches is used from there, unless it is a flotilla
  (our file adds the `flotilla` flag). A correction reads old -> new, and our file has the new value.
- "Flagship": the other source (see `armada/data/ship_cards/SOURCES.md`), again as its value -> the picture's.
- Dice are `[red, blue, black]`. Speed charts list the joints from the ship outwards.
- The size is printed only on the newer cards (a letter S, M or L); for the others it is the size of the hull's base
  image and of both sources.

| Card | Picture | Vendored data | Flagship |
|---|---|---|---|
| `arquitens-class-command-cruiser` | `shipcard_arquitens-class-command-cruiser.png` | matches | matches |
| `arquitens-class-light-cruiser` | `shipcard_arquitens-class-light-cruiser.png` | matches | squadron: 2 -> 1 |
| `gladiator-i-class-star-destroyer` | `shipcard_gladiator-i-class-star-destroyer.png` | matches | matches |
| `gladiator-ii-class-star-destroyer` | `shipcard_gladiator-ii-class-star-destroyer.png` | matches | matches |
| `gozanti-class-assault-carriers` | `shipcard_gozanti-assault-carrier.png` | matches | hull: 1 -> 3 |
| `gozanti-class-cruisers` | `shipcard_gozanti-cruiser.png` | matches | hull: 1 -> 3 |
| `imperial-i-class-star-destroyer` | `shipcard_imperial-i-class-star-destroyer.png` | points: 112 -> 110 | speed 1: [\|\|] -> [\|] |
| `imperial-ii-class-star-destroyer` | `shipcard_imperial-ii-class-star-destroyer.png` | matches | speed 1: [\|\|] -> [\|] |
| `imperial-star-destroyer-cymoon-1-refit` | `shipcard_imperial-star-destroyer-cymoon-1-refit.png` | matches | squadron: 4 -> 3; speed 1: [\|\|] -> [\|] |
| `imperial-star-destroyer-kuat-refit` | `shipcard_imperial-star-destroyer-kuat-refit.png` | slots: Turbolasers -> Ordnance | squadron: 4 -> 2; speed 1: [\|\|] -> [\|] |
| `interdictor-combat-refit` | `shipcard_interdictor-combat-refit.png` | points: 93 official, kept in the card file; the picture shows the Community Edition's 85 | matches the official 93 |
| `interdictor-suppression-refit` | `shipcard_interdictor-suppression-refit.png` | matches | matches |
| `quasar-fire-i-class-cruiser-carrier` | `shipcard_quasar-fire-i-class-cruiser-carrier.png` | matches | matches |
| `quasar-fire-ii-class-cruiser-carrier` | `shipcard_quasar-fire-ii-class-cruiser-carrier.png` | matches | matches |
| `raider-i-class-corvette` | `shipcard_raider-i-class-corvette.png` | matches | rear shield: 1 -> 2 |
| `raider-ii-class-corvette` | `shipcard_raider-ii-class-corvette.png` | matches | rear shield: 1 -> 2 |
| `venator-ii-class-star-destroyer-imperial` | `shipcard_venator-ii-class-star-destroyer-imp.png` | not in it | matches |
| `victory-i-class-star-destroyer` | `shipcard_victory-i-class-star-destroyer.png` | matches | matches |
| `victory-ii-class-star-destroyer` | `shipcard_victory-ii-class-star-destroyer.png` | matches | matches |
| `acclamator-i-class-assault-ship` | `shipcard_acclamator-i-class-assault-ship.png` | not in it | matches |
| `acclamator-ii-class-assault-ship` | `shipcard_acclamator-ii-class-assault-ship.png` | not in it | points: 71 official, kept in the card file; the picture shows the Community Edition's 67 |
| `consular-class-armed-cruiser` | `shipcard_consular-class-armed-cruiser.png` | not in it | matches |
| `consular-class-charger-c70` | `shipcard_consular-class-charger-c70-refit.png` | not in it | matches |
| `pelta-class-medical-frigate` | `shipcard_pelta-class-medical-frigate.png` | not in it | matches |
| `pelta-class-transport-frigate` | `shipcard_pelta-class-transport-frigate.png` | not in it | matches |
| `venator-i-class-star-destroyer` | `shipcard_venator-i-class-star-destroyer.png` | not in it | points: 90 official, kept in the card file; the picture shows the Community Edition's 86 |
| `venator-ii-class-star-destroyer` | `shipcard_venator-ii-class-star-destroyer.png` | not in it | matches |
| `victory-i-class-star-destroyer-republic` | `shipcard_victory-i-class-star-destroyer-gar.png` | not in it | points: 73 official, kept in the card file; the picture shows the Community Edition's 71; Flagship says 75 |
| `assault-frigate-mark-ii-a` | `shipcard_assault-frigate-mark-II-a.png` | matches | matches |
| `assault-frigate-mark-ii-b` | `shipcard_assault-frigate-mark-II-b.png` | matches | matches |
| `cr90-corvette-a` | `shipcard_cr90a-corvette.png` | slots: Ion Cannons -> Turbolasers | matches |
| `cr90-corvette-b` | `shipcard_cr90b-corvette.png` | matches | matches |
| `gr-75-combat-retrofits` | `shipcard_gr-75-combat-retrofits.png` | matches | matches |
| `gr-75-medium-transports` | `shipcard_gr-75-medium-transports.png` | matches | matches |
| `hammerhead-scout-corvette` | `shipcard_hammerhead-scout-corvette.png` | matches | matches |
| `hammerhead-torpedo-corvette` | `shipcard_hammerhead-torpedo-corvette.png` | matches | matches |
| `mc30c-scout-frigate` | `shipcard_mc30c-scout-frigate.png` | matches | matches |
| `mc30c-torpedo-frigate` | `shipcard_mc30c-torpedo-frigate.png` | matches | matches |
| `mc75-armored-cruiser` | `shipcard_mc75-armored-cruiser.png` | matches | front attack: [0, 2, 3] -> [0, 3, 2] |
| `mc75-ordnance-cruiser` | `shipcard_mc75-ordnance-cruiser.png` | matches | squadron: 3 -> 2 |
| `mc80-assault-cruiser` | `shipcard_mc80-assault-cruiser.png` | matches | matches |
| `mc80-battle-cruiser` | `shipcard_mc80-battle-cruiser.png` | matches | matches |
| `mc80-command-cruiser` | `shipcard_mc80-command-cruiser.png` | matches | squadron: 3 -> 4 |
| `mc80-star-cruiser` | `shipcard_mc80-star-cruiser.png` | matches | matches |
| `modified-pelta-class-assault-ship` | `shipcard_modified-pelta-class-assault-ship.png` | points: 56 official, kept in the card file; the picture shows the Community Edition's 52 | matches the official 56 |
| `modified-pelta-class-command-ship` | `shipcard_modified-pelta-class-command-ship.png` | matches | matches |
| `nebulon-b-escort-frigate` | `shipcard_nebulon-b-escort-frigate.png` | matches | matches |
| `nebulon-b-support-refit` | `shipcard_nebulon-b-support-refit.png` | matches | squadron: 2 -> 1 |
| `providence-class-carrier-rebel` | `shipcard_providence-class-carrier-reb.png` | not in it | speed 1: [\|\|] -> [\|]; speed 2: [\|, \|] -> [\|, -] |
| `starhawk-class-battleship-mark-i` | `shipcard_starhawk-class-battleship-mark-1.png` | matches | front attack: [3, 2, 2] -> [4, 2, 2] |
| `starhawk-class-battleship-mark-ii` | `shipcard_starhawk-class-battleship-mark-2.png` | matches | front attack: [3, 3, 1] -> [4, 3, 1] |
| `gozanti-class-cruisers-separatist` | `shipcard_gozanti-cruiser-cis.png` | not in it | hull: 1 -> 3; slots: Boarding Team, Title, Fleet Support, Fleet Command -> none |
| `hardcell-class-battle-refit` | `shipcard_hardcell-class-battle-refit.png` | not in it | speed 1: [\|] -> [\|\|] |
| `hardcell-class-transport` | `shipcard_hardcell-class-transport.png` | not in it | engineering: 2 -> 3; speed 1: [\|] -> [\|\|] |
| `munificent-class-comms-frigate` | `shipcard_munificent-class-comms-frigate.png` | not in it | points: 70 official, kept in the card file; the picture shows the Community Edition's 65 |
| `munificent-class-star-frigate` | `shipcard_munificent-class-star-frigate.png` | not in it | matches |
| `providence-class-carrier` | `shipcard_providence-class-carrier.png` | not in it | defense-tokens: Evade -> Redirect |
| `providence-class-dreadnought` | `shipcard_providence-class-dreadnought.png` | not in it | right attack: [2, 2, 2] -> [3, 1, 2]; defense-tokens: Evade -> Redirect |
| `recusant-class-light-destroyer` | `shipcard_recusant-class-light-destroyer.png` | not in it | matches |
| `recusant-class-support-destroyer` | `shipcard_recusant-class-support-destroyer.png` | not in it | matches |

## Unchecked

No card is unchecked. One value was read with help: the third upgrade icon of `providence-class-carrier` is smeared in
the picture. It is one of the two grey icons (Fleet Command, Experimental Retrofit), and lacks the bright centre of the
second; Flagship also has Fleet Command. The engine does not use upgrade slots yet.

## Printed on the cards but not in the card files

- `providence-class-carrier-rebel` and `venator-ii-class-star-destroyer-imperial` have the dot of a unique card before
  their title. The card files have no field for it, so a fleet may hold two of them.
- The Clone Wars cards have traits under the title (such as "Clone. Transport."). They matter to upgrades only.
- The title of `gozanti-class-cruisers-separatist` is printed in the singular, "Gozanti-class Cruiser". The file has
  that title; the id keeps the plural of the Empire card.
