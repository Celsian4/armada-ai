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
