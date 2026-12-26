# AI foundations: what we measured (2026-12-26)

This is the hand-back for step 1 of the AI redesign: ships kept on the table, a faster beginner, and fairer tests.

## In short

- **Ships almost never leave the table now, but not never.** In the 72 core games checked, 1 ship left the table; the
  same games lost 38 before. In the 45 different 400 point and core games of the mixed set, none did. In an extra run of
  900 habit bot games on the mixed set, 3 did. The goal was 0, so **one check fails today and is left failing**.
- **All four losses have one cause.** The ship had a single way left to stay on the table, and one of its own fleet
  mates, which had not moved yet, was standing in it. The rule does not look at other ships in later rounds.
- **A beginner decision is 1.60 times faster** (0.193 s before, 0.121 s now). The goal was 1.5.
- **The beginner is still at least as good as the habit bot**: on average 77 points ahead per match-up on the mixed set.
- **The play styles no longer line up.** Aggressive now scores a little below neutral. That check is marked as an
  expected failure until step 2.

## The ships that left the table

| Game | Ship lost | When it could no longer be saved |
| --- | --- | --- |
| Core game, hyperpassive (first player) against beginner, seed 0 | The beginner's Nebulon-B escort frigate | Round 5: its one safe course was blocked by the beginner's own CR90 |
| Mixed set, "empire-rebels", habit against habit, seed 28 | The first player's Cymoon Star Destroyer | Round 4: its one safe course was blocked by its own Imperial II Star Destroyer |
| The same, seeds 109 and 190 | The same ship | The same, in the same place |

In each game the bot's own count calls the loss *forced*: when the ship came to move, every course led off the table. It
was not unavoidable earlier in the game. Moving the fleet mate first, or keeping more than one way out, could have saved
the ship. The bot does not weigh either today; the design lists ships in the way as a known limit (section 8). The rule
graded each position as it was designed to, so nothing was changed.

The game records are in `.superpowers/sdd/2026-12-26-ai-foundations/logs/` (`off-table-*.json`, each with the scenario it
was played on). No seed was changed. `pytest -m slow` therefore shows one failure:
`test_no_ship_leaves_the_table_on_core[beginner@hyperpassive-beginner]`.

## Every number

"Before" is the bots without the table rule, on the same games and seeds.

**Ships lost off the table** (both sides together)

| Games | Before | Now |
| --- | --- | --- |
| Core, habit against itself, 12 games | 4 | 0 |
| Core, beginner against itself, 12 games | 12 | 0 |
| Core, hyperpassive against beginner, 12 games | 1 | **1** |
| Core, passive against beginner, 12 games | 2 | 0 |
| Core, aggressive against beginner, 12 games | 9 | 0 |
| Core, hyperaggressive against beginner, 12 games | 10 | 0 |
| Mixed set, beginner against habit, 18 games | 15 | 0 |
| Mixed set, hyperaggressive against beginner, 18 games | 33 | 0 |
| Mixed set, habit against itself, 9 different games | 6 | 0 |
| Mixed set, habit against itself, 900 games (extra run, not a check) | not measured | **3** |

**Strength**

| Check | Before | Now |
| --- | --- | --- |
| Habit against random, 40 core games | 36-4, margin +58.3 | 39-1, margin +66.3 |
| Beginner against random, 6 core games | 6-0, margin +38.3 | 6-0, margin +57.3 |
| Beginner against habit, 8 core games (the old check) | 5-3, margin +17.8 | 3-5, margin +10.2 |
| Beginner against habit, mixed set, both sides | +86.2 (standard error 26.4), ahead in 8 of 9 | +77.1 (standard error 29.3), ahead in 6 of 9 |
| Hyperaggressive against beginner, mixed set | -95.7 (standard error 29.3), ahead in 1 of 9 | -175.5 (standard error 23.7), ahead in 0 of 9 |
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
| Average time | 0.193 s | 0.121 s | 1.60 times (goal: 1.5) |

## What happened to each check

| Check | Result |
| --- | --- |
| Habit beats random | Pinned again, a little tighter: it must win 85% of games (was 80%) |
| Beginner beats random | Holds; new numbers noted, same threshold |
| Beginner against itself deals damage | Holds; new numbers noted, same threshold (5.0 a game, measured 6.0) |
| Beginner matches habit | Replaced: on the mixed set, not behind by more than 58.6 points, twice the standard error |
| Play style order | **Expected failure.** The wanted steps between styles are 4, 25, 10 and 8; measured 8.7, 8.5, -5.55 and 19.85. Before, the third step was 9.5 where 10 was wanted. Much of the old difference was ships flying off the table |
| No ship leaves the table, core (new, 6 checks) | 5 pass, **1 fails** (above) |
| No ship leaves the table, mixed set (new, 3 checks) | All 3 pass |
| Beginner speed target | Lowered from 0.354 s to 0.181 s, 1.5 times the measured average as before |

The mixed set keeps its 9 match-ups. Its checks take 33 minutes on 4 cores.

## The table check's limit on work

The check stops after a fixed number of positions, so that it cannot run on. The most any measured decision needed was
4,629, and the slowest check took 0.5 s with four games running at once. The limit is now 90,000 (it was 50,000), about 20
times the most needed. If a decision ever did use it all, it would take far longer than first thought: between 2.5 and 34
seconds in a test that forced it. No measured game came near that.

## Left for the next step

1. Own ships in the way: let the bot count its own unmoved ships as obstacles, or move the blocking ship first. Until
   then a rare ship is lost and the check above stays red.
2. The styles need tuning so that aggressive again means more fighting than neutral.
3. The beginner is often passive against itself: half its core games end with nothing destroyed.
4. Decide whether the table check should also stop after a set time, which matters for the website.
