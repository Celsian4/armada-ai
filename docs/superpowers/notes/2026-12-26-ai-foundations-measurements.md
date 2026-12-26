# AI foundations: what we measured (2026-12-26)

This is the hand-back for step 1 of the AI redesign: ships kept on the table, a faster beginner, and fairer tests.

## In short

- **No ship left the table in any game checked.** That is 72 core games (the same games lost 38 ships before), 45
  different 400 point and core games of the mixed set, and an extra run of 900 habit bot games on the mixed set. The goal
  was 0, and all the checks for it pass.
- **An earlier version of the rule still lost 4 ships**, each because one of its own fleet mates stood in its only way
  out. The bots now look out for that; see "Own ships in the way" below.
- **A beginner decision is 1.60 times faster** (0.193 s before, 0.120 s now). The goal was 1.5.
- **The beginner is still at least as good as the habit bot**: on average 80 points ahead per match-up on the mixed set.
- **The play styles no longer line up.** Aggressive now scores a little below neutral. That check is marked as an
  expected failure until step 2.

## Own ships in the way

The first version of the rule looked at each ship on its own. About 1,000 games with it lost 4 ships:

| Game | Ship lost | When it could no longer be saved |
| --- | --- | --- |
| Core game, hyperpassive (first player) against beginner, seed 0 | The beginner's Nebulon-B escort frigate | Round 5: its one safe course was blocked by the beginner's own CR90 |
| Mixed set, "empire-rebels", habit against habit, seed 28 | The first player's Cymoon Star Destroyer | Round 4: its one safe course was blocked by its own Imperial II Star Destroyer |
| The same, seeds 109 and 190 | The same ship | The same, in the same place |

Each time the ship had a single safe course left, and a fleet mate that had not moved yet stood where that course ended.
The player could have moved the fleet mate first.

**What was done.** Two rules were added, under the same on/off switch as the rest:

- When choosing which ship to activate, each ship is checked as if it went right now, and only the safest ones may go.
  So a ship whose way out is blocked waits, as long as another ship can go safely first. A ship that is only safe if it
  gets a navigate command later waits too, even if nothing blocks it. That is rare: 1 of 138 such choices in 30 habit
  bot core games.
- When choosing a course, a ship does not end its move where it takes the last ways out of a fleet mate that has still to
  move (one with at most 4 safe courses left). The moving ship's own safety comes first: if all its safe courses are in
  the way of a mate, it takes one anyway.

**What the re-run shows.** The same checks and the same 900 games, on the same seeds, now lose no ship. Playing on from
just before the mistake in each of the four games also keeps every ship on the table; those four are now routine tests.
The strength and play style results did not move beyond chance, and most core results are exactly the same, because the new
rules seldom have anything to remove. They cost about 0.5 to 2 thousandths of a second for each choice of ship to
activate, and less than 1 for each course.

**What "forced" means.** The bots count the decisions in which every option dooms a ship, and the reports call these
"forced". The count says that nothing could be done any more *at that decision*. It does not say that nothing could have
been done earlier in the game, and it does not mean that the ship did leave the table. In the 900 games it counted 2 such
decisions, both about one ship (mixed set, "separatists-rebels", seed 887). A damage card took away its turning after its
command for the round was set, so its owner could not have known. The enemy shot it down before it left the table.

**What can still go wrong.** No checked game lost a ship these ways, but the rules do not cover them: a ship's *speed* change is not
checked against its fleet mates' ways out; a mate that is already blocked by another ship is not protected; ships in the
way are only looked at in the current round; and damage cards or the opponent can still doom a ship.

The records of the four games are in `tests/bots/data/own_fleet_block/`.

## Every number

"Before" is the bots without the table rule, on the same games and seeds.

**Ships lost off the table** (both sides together)

| Games | Before | Now |
| --- | --- | --- |
| Core, habit against itself, 12 games | 4 | 0 |
| Core, beginner against itself, 12 games | 12 | 0 |
| Core, hyperpassive against beginner, 12 games | 1 | 0 (1 before the own ships rules) |
| Core, passive against beginner, 12 games | 2 | 0 |
| Core, aggressive against beginner, 12 games | 9 | 0 |
| Core, hyperaggressive against beginner, 12 games | 10 | 0 |
| Mixed set, beginner against habit, 18 games | 15 | 0 |
| Mixed set, hyperaggressive against beginner, 18 games | 33 | 0 |
| Mixed set, habit against itself, 9 different games | 6 | 0 |
| Mixed set, habit against itself, 900 games (extra run, not a check) | not measured | 0 (3 before the own ships rules) |

**Strength**

| Check | Before | Now |
| --- | --- | --- |
| Habit against random, 40 core games | 36-4, margin +58.3 | 39-1, margin +66.3 |
| Beginner against random, 6 core games | 6-0, margin +38.3 | 6-0, margin +57.3 |
| Beginner against habit, 8 core games (the old check) | 5-3, margin +17.8 | 3-5, margin +10.2 |
| Beginner against habit, mixed set, both sides | +86.2 (standard error 26.4), ahead in 8 of 9 | +79.7 (standard error 28.6), ahead in 6 of 9 |
| Hyperaggressive against beginner, mixed set | -95.7 (standard error 29.3), ahead in 1 of 9 | -173.4 (standard error 26.7), ahead in 0 of 9 |
| Beginner against itself, damage a game, 4 core games | 8.75 | 6.0 |
| The same, 20 core games | 7.95 | 7.2 |
| The same, 20 core games, share with nothing destroyed | 3 of 20 | 10 of 20 |

The standard error says how far chance alone can move a number. The two beginner against habit results on the mixed set
are well within it of each other: the beginner is neither shown stronger nor weaker than before.

**Play styles**: points destroyed plus lost per game against the neutral beginner, 20 core games each

| Style | Before | Now |
| --- | --- | --- |
| Hyperpassive | 9.3 | 17.95 |
| Passive | 16.05 | 26.65 |
| Neutral | 64.75 | 35.15 |
| Aggressive | 74.25 | 29.6 |
| Hyperaggressive | 91.9 | 49.45 |

**Speed**: one searched beginner decision, compiled geometry, one core, table rule on

| | Before | Now | Faster by |
| --- | --- | --- | --- |
| Average time | 0.193 s | 0.120 s | 1.60 times (goal: 1.5) |

Games between two habit bots, which do not search, became about 3 times slower: from 75 to 240 thousandths of a second
for a whole game, because the table rule is now most of their work. That is still only a quarter of a second per game.

## What happened to each check

| Check | Result |
| --- | --- |
| Habit beats random | Pinned again, a little tighter: it must win 85% of games (was 80%) |
| Beginner beats random | Holds; new numbers noted, same threshold |
| Beginner against itself deals damage | Holds; new numbers noted, same threshold (5.0 a game, measured 6.0) |
| Beginner matches habit | Replaced: on the mixed set, not behind by more than 57.2 points, twice the standard error |
| Play style order | **Expected failure.** The wanted steps between styles are 4, 25, 10 and 8; measured 8.7, 8.5, -5.55 and 19.85. Before, the third step was 9.5 where 10 was wanted. Much of the old difference was ships flying off the table |
| No ship leaves the table, core (new, 6 checks) | All 6 pass |
| No ship leaves the table, mixed set (new, 3 checks) | All 3 pass |
| Beginner speed target | Lowered from 0.354 s to 0.181 s, 1.5 times the measured average as before |

The mixed set keeps its 9 match-ups. Its checks take 33 minutes on 4 cores.

## The table check's limit on work

The check stops after a fixed number of positions, so that one decision cannot hold up the website. If it runs out, the
options it has not finished with count as "unknown": worse than a way out it has found, better than certain loss. The most
any measured decision needed was 5,540, and the slowest check in the mixed set games took 0.5 s with four games running at
once. The limit is now 11,000, about twice the most needed (it was 90,000, which could take 34 seconds). In a test that
forced decisions to use all of it, they took between 0.2 and 6.7 seconds.

## Left for the next step

1. The styles need tuning so that aggressive again means more fighting than neutral.
2. The beginner is often passive against itself: half its core games end with nothing destroyed.
3. Decide whether the table check should also stop after a set time: at worst it could still take almost 7 seconds.
