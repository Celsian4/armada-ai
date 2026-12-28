# Squadrons: what we measured

This file grows with the build. Each part says what was measured, how, and what it means for play.

## 1. Finding spots for a squadron, and who is engaged (2026-12-27)

**In short: fast enough.** Our limit was 3 thousandths of a second for working out one squadron's suggested spots, on
average. It takes about a third of a thousandth in normal positions, and about one and a half when all sixteen
squadrons are packed together. Nothing had to be made faster.

### What was measured

- **Suggested spots.** When a squadron moves, the game works out up to 24 good places for it: beside an enemy, within
  reach of a ship, beside a friend, or simply far away. The computer players will choose from this list, and the website
  can show it. A person may still pick any legal place.
- **Who is engaged.** The game works out which enemy squadrons are close enough, with nothing in between, to hold a
  squadron in place. The answer is remembered, so asking again about the same position is quicker.

### The figures

All times are in thousandths of a second (ms), for one squadron.

| | Average | 19 of 20 are faster than | Slowest seen |
| --- | --- | --- | --- |
| Suggested spots, positions from games | 0.36 | 0.85 | 1.4 |
| Suggested spots, everybody crowded together | 1.6 | 2.7 | 3.6 |
| Who is engaged, positions from games: first time asked | 0.019 | 0.032 | 0.10 |
| The same, asked again | 0.010 | 0.012 | 0.04 |
| Who is engaged, everybody crowded together: first time asked | 0.029 | 0.046 | 0.07 |
| The same, asked again | 0.011 | 0.014 | 0.05 |

The limit is about the average. Single cases in a crowd can go a little over 3 ms.

### What it means for play

- **For a person:** nothing to notice. The list is there in far less time than a screen needs to redraw once.
- **For the computer players:** listing the places for one squadron costs little. Judging each place is still to be
  built, and will cost more. The goal there is under 10 ms for a whole answer, and it is measured when that part exists.
- **What this does not show:** whole games against the computer with squadrons. The computer players do not know
  squadrons yet, so the positions come from games in which both sides chose at random.

### How it was measured

- 8 squadrons on each side and the three ships of the learning game, on the small table. The 89 positions are all the
  moments at which a squadron moved in 6 random games. All 16 squadrons were measured in each, which gives 1,424 cases.
- "Crowded" takes the first 60 of those positions and draws all 16 squadrons to the middle of the table, which gives 960
  cases. It is meant to be harder than a real game.
- One processor core (Intel Xeon, 2.1 GHz, a rented cloud machine with four), with the faster, compiled version of the
  geometry. No other test was running. The measurement was made three times. The averages differed by less than 5 in
  100, and the table shows the highest value of the three.
- Without the compiled geometry the averages are 0.49 ms and 2.2 ms for the suggested spots, which is also under the
  limit.

## 2. Whole games, with and without squadrons (2026-12-27)

**In short: a game with squadrons takes about twice as long to work through as the same game without, mostly because it
has more to decide. A game with only ships takes about as long as before squadrons were built.**

### What was measured

- **The same fleets with and without squadrons.** The nine match-ups we use to test the computer players (the learning
  game, and eight of about 400 points), once as they are and once with up to 134 points of squadrons added on each side.
  That is 9 to 12 squadrons a side. Both sides choose at random. By now squadrons move, attack, are commanded, and are
  placed beside a ship that moves over them.
- **Ship games against the version before squadrons.** The same nine match-ups with ships only, played by today's
  version and by the main version just before this build (commit 493ce60), which knows no squadrons. Once both sides
  chose at random, and once the rule-of-thumb computer player played both. Every game went exactly the same way in both
  versions, so the times can be compared.

### The figures

| | Time for a whole game | Questions asked in it |
| --- | --- | --- |
| Ships only, random choices, main version | 0.114 s | 472 |
| Ships only, random choices, today | 0.122 s | 472 |
| With squadrons, random choices, today | 0.248 s | 778 |
| Ships only, rule-of-thumb player, main version | 0.620 s | 526 |
| Ships only, rule-of-thumb player, today | 0.632 s | 526 |

In a game with squadrons, about 9 squadrons were placed beside a ship that had moved over them.

### What it means for play

- **For a person:** nothing to notice. The work of a whole game with squadrons is a quarter of a second.
- **For ship games:** 7 in 100 slower when choices are random and nothing else takes time, and 2 in 100 slower with the
  rule-of-thumb player. Our speed tests allow half as much again (50 in 100), so this is well within the limit. The rule
  about ships moving over squadrons adds nothing we could measure: just before it was built, ship games took the same.
- **For the computer players:** they play many games forward in their heads, so games with squadrons will cost them
  more. Part of it is the larger number of questions (two thirds more), part is that each takes about a quarter longer. The
  design already plans for this: they will stop looking ahead where the squadrons' turn begins.
- **What this does not show:** how fast the computer players are with squadrons. They do not know them yet, and the
  rule-of-thumb player cannot finish every such game. That is measured when they learn it.

### How it was measured

- Random choices: 90 games for each figure (10 for each match-up). Rule-of-thumb player: 18 games. Everything was
  repeated five times, taking turns between the versions, and the table shows the average. The repeats differed by less
  than 5 in 100.
- One processor core of the same machine as in part 1, with the compiled geometry. No other test was running; an earlier
  long test had ended before.

## 3. Computer players with squadrons (2026-12-28)

**In short:**

- **The squadron play is worth something.** The rule-of-thumb player finished 37.6 points ahead of a copy of itself that
  moves and attacks with its squadrons at random. Our test asked for more than 34.2, so it passed, but not by much.
- **It is fast enough** by every limit in the design, after we removed wasted work twice. Before that the beginner was
  only just inside its limit, and Hard was over its own. Hard's average is still close to it.
- **Hard is the strongest player with squadrons too.** Medium comes second, too close behind to tell them apart.
- **The beginner is not better than the rule-of-thumb player with squadrons.** With ships only it was clearly ahead.
- **One ship flew off the table**, in one game of Hard against Medium. We wanted none. The cause is an old limit of the
  table check, not squadrons. It needs your decision: see "The ship that left the table".

"The rule-of-thumb player" is the habit bot. It follows fixed rules and does not look ahead. All the other levels use
its rules for their squadrons.

### The test set

Eight new match-ups of about 400 points, each with 110 to 121 points of squadrons a side. Every one of the 43 squadron
cards is used at least once, and every faction plays four times. The nine ship match-ups we had are unchanged. Each
match-up is played twice with the sides swapped, so a comparison is 16 games.

| Match-up | First side: points, of which squadrons (number) | Second side |
| --- | --- | --- |
| Empire – Rebels | 382, 117 (11) | 382, 121 (9) |
| Empire – Republic | 384, 117 (11) | 387, 113 (9) |
| Separatists – Empire | 381, 118 (12) | 382, 118 (7) |
| Rebels – Republic | 389, 118 (11) | 394, 115 (10) |
| Separatists – Rebels | 395, 118 (11) | 383, 116 (9) |
| Republic – Separatists | 380, 117 (9) | 392, 118 (11) |
| Rebels – Empire | 396, 115 (10) | 386, 110 (9) |
| Republic – Separatists, second | 391, 118 (9) | 394, 119 (13) |

As before, a margin is the first player's points minus the second's, averaged over the match-ups. The standard error in
brackets says how far chance alone can move it. We call a difference inside one standard error "not measurable" and one
inside two "not proven".

### Is the squadron play worth anything?

The rule-of-thumb player against the same player with every decision about squadrons made at random:

| Games | Margin (standard error) | Needed | Ahead in | Games won of 16 |
| --- | --- | --- | --- | --- |
| **The test** | **+37.6 (17.1)** | more than 34.2 | 7 of 8 match-ups | 11 |
| Other dice, 1 | +72.2 (22.6) | for information | | |
| Other dice, 2 | +36.6 (22.7) | for information | | |
| Other dice, 3 | +31.9 (19.6) | for information | | |
| Other dice, 4 | +61.1 (21.7) | for information | | |

- **Decided: the rules for squadrons stay as they are.** The build allowed three rounds of tuning if this failed. It did
  not fail, so none was done. The values are still first guesses.
- Two of the four extra runs would not have passed alone. All five point the same way, which is why we trust the result.
- The random copy still sets its ships' dials and decides on Squadron commands by the rules. So this does not show
  whether those decisions are good.
- Squadrons mostly survive. The player lost 0.6 squadrons a game, its random copy 1.9.

### How much should squadrons count when a player looks ahead?

The players that look ahead give a position a score. Two values say what squadrons add to it: the damage they have
taken, and what they threaten to do. We tried half and double of each, against the rule-of-thumb player.

**Hard** (16 games each):

| Damage / threat | Margin (standard error) | Compared with 1 / 1 |
| --- | --- | --- |
| 1 / 1 (the start) | +35.3 (21.7) | |
| 1 / 0.5 | +39.3 (19.9) | +4.0 (5.3) |
| **1 / 2, chosen** | **+71.6 (17.5)** | **+36.3 (13.3)** |
| 1 / 4 | +69.3 (19.7) | 2.3 worse than 1 / 2 (8.2) |
| 0.5 / 1 and 2 / 1 | the same games as 1 / 1 | none |

**The beginner** (16 games, then 16 more with other dice):

| Damage / threat | First 16 | Second 16 | All 32 |
| --- | --- | --- | --- |
| **1 / 1, kept** | −12.2 (25.9) | +29.9 (24.7) | +8.9 (18.1) |
| 0.5 / 1 | +29.8 (30.1) | +14.1 (27.0) | +21.9 |
| 2 / 1 | +15.1 (33.4) | −3.4 (20.4) | +5.8 |
| 1 / 0.5 | +18.6 (43.2) | +18.5 (11.1) | +18.6 |
| 1 / 2 | +10.9 (30.5) | −37.5 (28.1) | −13.3 |

**Hard**, the start and the chosen value once more with other dice, 16 games each:

| Damage / threat | First 16 | Second 16 | All 32 |
| --- | --- | --- | --- |
| 1 / 1 | +30.2 (19.3) | +87.7 (24.2) | +59.0 (16.7) |
| **1 / 2** | +66.6 (17.2) | +89.8 (19.3) | +78.2 (12.8) |
| Difference | +36.3 (13.3) | +2.1 (12.3) | +19.2 (9.8) |

The first 16 were played again here with the faster program. That changed one match-up, by the same amount for both
values.

- **Decided: threat counts double for Hard.** The second 16 games showed hardly any gain, but over all 32 it is better
  by more than the standard error of the difference, which is our rule. It is not twice that, so it is not proven.
- **Medium takes Hard's value.** It is the same player held back by one setting. The value was not measured for Medium.
- **Decided: the beginner keeps the start values.** Our rule was to change a value only if it was better by more than
  the standard error of the difference. In the first 16 games two values seemed to be. In the second 16 both were worse
  than the start, so it was chance.
- What damage to squadrons counts for makes no difference to Hard in these games.

### Is it fast enough?

Compiled geometry, nothing else running, one processor core for each game, the same machine for every row. The limits
for Hard are those of its speed check, which plays four games at once.

| What | Limit in the design | Measured | |
| --- | --- | --- | --- |
| The rule-of-thumb player's answer about squadrons, average | under 10 ms | 0.78 ms (slowest 5.8) | Met |
| A beginner's searched decision, against the ship set | at most 2 times as long | 1.63 times (1.09 s against 0.67 s) | Met |
| Hard's planned decision, average | at most 0.25 s | 0.235 s against Medium, 0.21 s and 0.20 s against the others | Met, close |
| Hard's planned decision, slowest | at most 5 s | 4.35 s | Met |
| Maneuvers Hard gets to try before its time runs out | at least 90 in 100 | 99.6 in 100 against Medium, 99.3 against the rule-of-thumb player | Met |
| Games with ships only | within our speed tests (half as much again) | at most 4 in 100 slower than before squadrons; Hard a third faster | Met |

- **Wasted work removed, twice.** At first the beginner took 1.97 times as long (1.40 s against 0.71 s), just inside its
  limit. The players were working out every squadron that could be commanded, also when no answer depended on it. Later
  the check found Hard over its limit: 0.276 s on average against Medium. Most of what we could save there was in the
  check that keeps ships on the table. It measured the whole base of a ship even in the middle of the table, two million
  times in 86 decisions. Now it does so only near an edge.
- **Play did not change.** Every game we compared before and after went exactly the same way. The two further remedies
  the design allows, looking at fewer spots and ignoring Squadron commands when looking ahead, were not needed.
- **The factor 1.63 compares two sets with different ships.** The same ships with their squadrons taken away needed only
  0.40 s for a decision. Against that, squadrons make it 2.7 times as long.
- **A beginner's slowest decision was 4.2 s**, and one in twenty takes 2.8 s or more. It has no time limit.
- **Hard reached its time limit of 4 seconds** in 2 of 693 decisions against the rule-of-thumb player, and in 2 of 690
  against Medium. On a slower computer, such as the live server, this will happen more often.
- What remains is mostly the work of placing squadrons beside a ship that moved over them, about a quarter of a
  beginner's decision.

### The ladder with squadrons

Every pairing on the new set, with the final settings, 16 games each.

| Pairing | Margin (standard error) | Ahead in | Games won of 16 | |
| --- | --- | --- | --- | --- |
| Hard – beginner | +90.8 (36.4) | 6 of 8 | 12 | Proven |
| Medium – beginner | +58.8 (27.7) | 5 of 8 | 11 | Proven, just |
| Hard – Medium | +22.9 (36.7) | 4 of 8 | 9 | Not measurable |
| Hard – rule-of-thumb | +66.6 (17.2) | 7 of 8 | 11 | Proven |
| Medium – rule-of-thumb | +36.3 (18.7) | 5 of 8 | 9 | Not proven |
| Beginner – rule-of-thumb | −12.2 (25.9) | 3 of 8 | 6 | Not measurable |

Hard against the rule-of-thumb player gave +71.6 in the tuning and +66.6 here with the same settings. Decisions that run
into the time limit depend on how busy the computer is, so a few games can go differently.

No squadron was ever off the table or on top of another base, in any game measured. Something was destroyed in
every game of the ladder.

### The ship that left the table

In one of the 96 games of the ladder, Hard lost an Assault Frigate over the edge (match-up 4, Rebels – Republic,
against Medium). It flew towards the edge in round 3 and could still turn away. In round 4, after it had set its dial,
an attack gave it the damage card Thrust Control Malfunction, which takes away part of its turn. From then on every way
led off the table.

The table check never promised to cover this. It looks at the damage cards a ship has, not at cards it may still get. It
can happen without squadrons just as well, but with the settings in use it did not in our ship tests.

**For you to decide:** should the players keep a margin for such a card? They would then stay further from the edge in
all games, which changes how they fly with ships only, and everything measured so far. We did not do that in this
build.

**How it is watched.** The check names this one loss: the match-up, the dice, the side and one ship of Hard. Any other
ship off the table makes it fail: in another game, a second one in this game, or one of Medium's. It does not fail if
the loss stops happening. Hard runs into its time limit twice in this game, so on a slower computer the game can go
another way.

### What is weak

- The squadron play passes its test, but only just, and its values are untuned.
- The beginner gains nothing measurable over the rule-of-thumb player with squadrons (+8.9 (18.1) over 32 games). With
  ships only it was ahead by 79.7 (28.6).
- Hard and Medium cannot be told apart with squadrons.
- Waiting times: a beginner with squadrons can think for several seconds.

### Did anything change for ships only?

No. The checks from the earlier builds pass as they are, and none of their limits was touched. Played again on the ship
set, the margins are the same to the last digit as before squadrons: beginner over the rule-of-thumb player +79.7
(28.6), Medium over it +99.9 (23.1), Hard over it +105.4 (26.7), and Hard over Medium +37.4 (24.2).

### What is checked from now on

These run with the long checks (`-m mixed`, about 81 minutes in all, of which 18 are for squadrons):

| Check | Limit |
| --- | --- |
| The rule-of-thumb player against its random copy | ahead by more than twice the standard error |
| Squadrons off the table or on another base, five pairings | none |
| Ships off the table, five pairings | none, but for the one known loss of Hard against Medium |
| Hard's speed against Medium | average at most 0.25 s, none over 5 s |

The ladder with squadrons is not a check. Two of its pairings take a quarter of an hour each.

### How it was measured

- The same machine as in part 1: four cores, a rented cloud machine, compiled geometry. Strength was measured with four
  games at a time. So were Hard's times, as in its speed check, but for the share of maneuvers it gets to try against
  the rule-of-thumb player. The other times were measured with one game at a time. Nothing else was running.
- The beginner's times: every tenth searched decision in games of the rule-of-thumb player against itself, 285 with
  squadrons and 413 on the ship set. Hard's times: its 16 games against each of
  the other three.
- Ship games: our speed tests, run on this version and on the version before squadrons (commit 493ce60) directly after
  each other. The tests with their enforced limits passed.
- In the test set squadrons are placed after everything else, so ships and obstacles stand where they would without
  them.

## 4. What was built, and what it cannot do (2026-12-28)

**In short: squadrons are in the whole game, from building a fleet to the replay, for people and for the computer
players. The aces with special abilities are not, and the computer players' squadron play is a first version.**

### What was built

- **43 squadron cards in four factions:** 17 each for the Empire and the Rebels, 5 for the Separatists, 4 for the
  Republic. These are all the squadrons whose card has no text of its own.
- **The 17 keywords** on them. One, Strategic, does nothing yet: it moves objective tokens, and there are no
  objectives.
- **The rules around them:** squadrons that hold each other engaged, attacks between ships and squadrons in both
  directions, ships that move over squadrons, the station that repairs them, and raid tokens, which block a ship's
  command.
- **The Squadron command and the Squadron phase.** The phase was empty before and the command did nothing.
- **Computer players at every level** bring squadrons and play them.
- **The website:** choosing squadrons for a fleet, placing them in setup, moving and attacking with them on the table,
  the replay, and the summary with squadrons lost and points from squadrons.
- **The move timer:** a turn of the Squadron phase counts like a ship's turn. When the time runs out, the squadrons of
  that turn count as activated, but do not move or attack, and the game goes on.
- **A switch when a game is made.** It is on. With it off, a game has ships only and plays as before.
- **The two ways to play for developers**, the plain page and the text version, know squadrons too.

### What the computer players do not do well

- **They do not plan squadrons ahead**, and ships do not strike together with them. When a computer player looks ahead,
  it stops where the Squadron phase begins.
- **The squadron play is better than chance, but not by much:** 37.6 points ahead of squadrons moved at random
  (standard error 17.1). Its values are first guesses. So is how much the threat of squadrons counts for Hard (double).
- **The beginner is not measurably better** than the rule-of-thumb player when there are squadrons: 8.9 points ahead,
  with a standard error of 18.1.
- **Hard lost one ship over the table's edge** in its 16 games against Medium with squadrons. The cause is in how ships
  fly: a damage card came after the ship's course was set. Our check knows this one loss and fails on any other. A fix
  would change games with ships only as well, so it is left for a change of its own (part 3 has the details).

### Rules and measurements to know about

- **Two sizes are not measured from real pieces:** the squadron's base (34.6 mm, from a picture) and the range ruler's
  bands. Squadrons depend on the short distances more than anything so far. Correcting them later is a small change of
  data, but the replays of games that used the old values then stop working.
- **A squadron cannot leave the table on purpose.** The rules allow it, and destroy the squadron. Here it is refused.

### Setup

- **A squadron never stops setup.** If it has no legal place, the server puts it at the nearest free one. If nothing is
  free at all, the squadron is left out of the game.
- **If a ship has no room, both players go back to building fleets**, with a sentence that says why. So a player can
  force a new start by crowding their own zone on purpose, and has by then seen the other fleet.
- **In a crowded setup zone, one placement can keep the server busy for up to about a second.** Every other game on the
  site waits that long, and nothing limits how often a player asks for one. That is fine for a site among friends.
- **When the server places the very last piece, the game starts at once.** The note about where that piece went is then
  never shown.
- **On your own turn, a click or tap on a placed squadron sets the spot there**, which is then shown as not allowed.
  The list of fleets tells you which squadron it is. A click or tap on a placed ship names the ship. While the other
  player places, both are named.

### On the website

- **On a phone, squadrons are small in setup**, about 13 pixels wide. Some drawings are hard to tell apart at that
  size: X-wing, E-wing and ARC-170; Y-wing and BTL-B; TIE bomber and TIE Advanced; A-wing and Belbullab. This is why
  the lists, and what appears when you point at or tap a squadron, name its type in words.
- **Touch was tried in one browser only**, Chromium, the basis of Chrome. It was not tried in Safari on an iPhone.
- **A damage card that does nothing now says which switch is off**, in games with ships only too. It is the one
  sentence that changed in those games.
- **The page works out for itself how far a Squadron command reaches** when it draws it; the server does not send it.
  If that rule ever changes, both places must be changed. What is allowed is always decided by the server.
- **The setup screen says "two squadrons" as fixed words**, while the number for each turn is a setting
  (`squadrons_per_setup_turn` in `armada/web/fleet_rules.toml`). If the setting is changed, the words are wrong until
  they are changed too, in `web/src/screens/Setup.svelte`.

### Found by the games in a real browser

- **In setup, a click on a placed ship did not name it**, although the help under the table says so. The ghost of the
  piece being placed follows the mouse and lay in between. This was so with ships only too, before squadrons. It is
  mended.

### What the second batch needs

- **The 63 aces have text of their own**, and each needs its own piece of rules. The place for them is prepared, but it
  is a design of its own.
- **Objectives must come before Strategic does anything.**
