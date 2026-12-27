# AI levels: what we measured (2026-12-26 and 2026-12-27)

This is the hand-back for step 2 of the AI redesign: Beginner, Medium and Hard. The first sections give the whole
picture. Parts 1 to 3 after them hold the detail, in the order the work was done. Step 1's numbers are in
`2026-12-26-ai-foundations-measurements.md`.

## In short

- **The website now offers Beginner, Medium and Hard**, and they finished in that order on the mixed set.
- **Hard is stronger than the beginner, though only just by our rule.** It finished 70.8 points ahead per match-up, with
  a standard error of 33.3. That is past twice the standard error, but not by much.
- **Medium is not proven to sit between them.** It finished 26.6 ahead of the beginner (standard error 26.9), which is
  not measurable: Medium could be no stronger than the beginner. Hard finished 37.4 ahead of Medium (standard error
  24.2), which is not proven.
- **The beginner still does not fight more.** Half its games against itself on the small table end with nothing
  destroyed. The goal was at most 20%.
- **Four of the five play styles are in order on the check's games only.** On more games, passive and neutral are level,
  and the top two cannot be told apart.
- **No ship left the table with the final settings** in any of these runs.
- **Hard is fast enough on the machine we measured.** A few decisions run into its time limit of 4 seconds, so some
  games can go differently on a faster or slower computer. The live server will be slower: read "Before you play against
  Hard on the website".

The mixed set is nine match-ups, each played twice with the sides swapped, so 18 games. A match-up's margin is the first
bot's points minus the second's, averaged over its two games. The margin given here is the mean of the nine. Its
standard error says how far chance alone can move it. We call a difference inside one standard error "not measurable"
and one inside two "not proven".

### Your goals

| Goal in the design | Result |
| --- | --- |
| 1. Three levels, each more than twice the standard error ahead of the one below | **Partly met.** Hard over the beginner is. Neither step through Medium is. |
| 2. Hard is the planner with the drive; Medium is the same planner held back by one setting | Met. |
| 3. The beginner fights: at most 20% of its games against itself end with nothing destroyed | **Not met.** 50%, as before this step. |
| 4. The five play styles are in order | **Partly met.** Four are in order on the check's games; only the step from neutral to aggressive is near proof. |
| 5. No ship lost off the table; Hard's mean decision under 0.25 s and none over 5 s | Met in these measurements. |

## What changed from the design you approved

1. **The beginner was not retuned.** None of the 25 pairs of settings we tried made it fight more without making it much
   weaker, so it is unchanged and still passive against itself. Design goal 3 is not met (Part 1).
2. **The top two play styles cannot be told apart.** Only aggressive was changed. The style check passes because it
   tolerates a fall from aggressive to hyperaggressive of up to 11 points (Part 1).
3. **The drive was redesigned.** The drive is what makes Hard and Medium press for a fight. The lab's formula gave
   credit for the damage both sides had done, and review showed that it could rate destroying an enemy below leaving it
   alive. The lab's result of 37 games to 3 for the drive came from how ties between equal moves were broken, not from
   the drive. The drive is now only a pull towards attack range: it costs something to have a ship out of range of every
   enemy, and nothing once it can reach one. Whether it applies is decided once for each decision. What it is worth is
   in "The drive" below: not much that we can measure.
4. **Hard and Medium score a position differently from the beginner.** The beginner's score (`material`) counts a
   threatened attack even past what the target has left, so a crippled enemy could be worth more than a destroyed one.
   Hard and Medium use `material_capped`, which stops at what the target has left. The beginner keeps `material`, so its
   measurements still hold. On the small table the change made no measurable difference to strength.
5. **Hard and Medium do not count on a navigate token they are holding** to stay on the table in a later round
   (`rely_on_navigate_token = false`). The first version did, and lost 2 ships in 20 games when a damage card took the
   token. With the drive as it is now, turning the rule off again changed no result in the two 40 game runs on the small
   table where we checked, and the rule makes a decision take about half as long again. We kept it as a safeguard.
6. **Medium plans about three of every four activations** (`plan_share` 0.75), and neither step through Medium is
   proven. The three margins are: Hard over beginner +70.8 (standard error 33.3), Medium over beginner +26.6 (26.9),
   Hard over Medium +37.4 (24.2).
7. **The ladder checks are weaker than the design's wording.** The design asked for Hard over the beginner to be held at
   twice the standard error, and for both of Medium's margins to stay above zero. Each check instead holds the measured
   margin less twice its standard error. A game in which a decision reaches the time limit depends on the speed of the
   computer, and a limit of 66.6 (twice the standard error) would leave only 4.2 points to spare and could fail by
   chance on another computer. The price is that Hard could lose about 67 points of its lead over the beginner without
   the check noticing.
8. **The website offers only Beginner, Medium and Hard**, as designed. The habit and random bots are still accepted, and
   old games that name them still show their labels. The picker always says "Difficulty".
9. **Smaller points.** Of Hard's other settings, only `close` and `course_cap` were measured again; `samples` and the
   scoring weights were not. One speed benchmark covers Hard and Medium, because they run the same code. The speed
   limits are checked on games played four at a time, each decision on one core; Part 2 has a run one game at a time.
   A fourth drive setting, `never`, was added so that the plain planner could be measured.

## The ladder

Every pairing of the levels on the mixed set, with the final settings. "Margin" is the first bot's points minus the
second's. "Nothing destroyed" is the share of games in which neither side scored.

| Pairing | Margin (standard error) | Ahead in | Games won of 18 | Nothing destroyed |
| --- | --- | --- | --- | --- |
| Hard against beginner | +70.8 (33.3) | 7 of 9 | 11 | 0.00 |
| Hard against Medium | +37.4 (24.2) | 5 of 9 | 11 | 0.06 |
| Medium against beginner | +26.6 (26.9) | 6 of 9 | 10 | 0.06 |
| Hard against habit | +105.4 (26.7) | 8 of 9 | 14 | 0.00 |
| Medium against habit | +99.9 (23.1) | 8 of 9 | 14 | 0.00 |
| Beginner against habit | +79.7 (28.6) | 6 of 9 | 13 | 0.00 |
| Hard against itself | (same bot) | | | 0.11 |
| Medium against itself | (same bot) | | | 0.00 |

A bot against itself plays each match-up's two games identically, so those are nine different games, and 0.11 is one of
them. The beginner against itself was not measured on the mixed set. Against the habit bot, all three levels are well
ahead, and Hard and Medium are close to each other.

## The drive

The setting `drive.when` says when the drive applies: unless ahead on points (`not_ahead`, the one in use), only if
losing, always, or never. Part 2 has the two full tables. Side by side:

| Drive | Margin against beginner | Margin against habit | Nothing destroyed against itself |
| --- | --- | --- | --- |
| **not_ahead (in use)** | **+70.8 (33.3)** | **+105.4 (26.7)** | 0.11 |
| losing | +59.1 (33.4) | +63.2 (26.8) | 0.00 |
| always | +63.7 (31.7) | +111.3 (23.9) | 0.11 |
| never | +12.1 (18.4) | +117.9 (39.0) | 0.11 |

- Against the beginner, Hard did 58.7 points better with the drive in use than with none. The standard error of that
  difference is 42.5, so this is not proven.
- Against the habit bot the drive showed no gain beyond one standard error.
- Against itself the drive in use did not leave fewer games with nothing destroyed than no drive at all: 0.11 for both.
  With so few games this cannot separate the settings.
- No setting did better than the one in use by more than the standard error. You can change it with one line in
  `hard.toml` and `medium.toml`.

## Speed

The limits are a mean under 0.25 s and no decision over 5 s. With one game running at a time, Hard's mean was 0.133 s
over 1001 decisions and its longest 4.01 s. With four games at once, in the runs with the settings in use, Hard's
longest was 4.25 s and Medium's 4.32 s. One planned choice of a course on the small table takes 32 ms on average,
against a target of 48 ms. More is in Parts 2 and 3.

## What each check now holds

| Check | What it holds |
| --- | --- |
| Hard over the beginner, mixed set | margin at least 4.2 points |
| Medium over the beginner, mixed set | margin at least -27.2 points |
| Hard over Medium, mixed set | margin at least -11.0 points |
| Beginner against habit, mixed set | not behind by more than 57.2 points |
| Beginner against itself, small table | at least 5.0 damage a game, and at most half the games with nothing destroyed |
| Play style order, small table | the total score rises by at least 4, 4 and 7 points over the first three steps, and does not fall by more than 11 over the last |
| No ship leaves the table, small table | none, now including Hard and Medium, each against itself and against the habit bot |
| No ship leaves the table, mixed set | none, now including Hard and Medium against the beginner, each other and the habit bot |
| Hard's speed, mixed set | mean under 0.25 s and no decision over 5 s |

The ladder limits are each the measured margin less twice its standard error. They guard against a level getting worse.
They do not prove the order, and two of them would still pass with the higher level slightly behind. The checks replay
the same games each time, so they add no new evidence. The full run of the mixed set checks was made with the earlier
ladder limits (66.6, -53.8 and 0) and passed. It was not repeated with the limits above. All three measured margins
(+70.8, +26.6 and +37.4) clear them. It takes 57 minutes on four cores. The long checks of the bots on the small table
take 8 minutes 43 seconds, of which the new Hard and Medium pairings are about 38 seconds.

## Before you play against Hard on the website

- **The server will be slower than the machine measured here.** It runs the game's geometry uncompiled (the deploy
  setting `compile_geometry` is off). The README's measurement on four beginner games was 42 s uncompiled against 27 s
  compiled, so about one and a half times as long; its "about 2x" compares with code without a cache.
- **That matters for the 4 second limit.** The limit is checked only between options. On the server Hard's moves will
  take longer than measured here and more of them will reach the limit, which may make Hard play somewhat weaker there.
- **Switching `compile_geometry` on at the next deploy avoids that slowdown.** It needs a C compiler and Python's
  headers on the server (see `deploy/README.md`).
- None of this was measured on the server.

## For you to decide

1. **Can you accept a beginner that is passive against itself?** The two ways out both reopen the design: give the
   beginner the planner's drive, which the design rejected, or try the capped score on it, which is untested and made no
   measurable difference to Hard on the small table.
2. **Is Medium good enough to offer?** It is offered now. It may be no stronger than the beginner.
3. **Do we need five play styles?** In these measurements they behave more like three.
4. **Do you want a different drive setting?** `not_ahead` was our recommendation, not your choice. The table above has
   the numbers.

## What is left for step 3

- **Sparing a crippled enemy can still outscore destroying it.** `material_capped` caps each attack by itself, so two
  attacks on one ship count the same hull twice, and the threat weight of 2.0 makes threatened points worth double. In
  2304 positions placed by hand, with the enemy at one hull left and the drive off, the kill scored lower in 12% when
  the target had no shields and in 57% when it had one in each zone. The reach is small: the planner chooses only
  maneuvers, so in the ordinary case only a ram can decide between killing and sparing inside one decision. Capping a
  ship's attacks on one target together, or a lower threat weight, would go further.
- **Replace the time limit by a fixed amount of work**, so that the same game goes the same way on every computer. In
  the two runs of Hard against the beginner and the habit bot, 6 of 2090 planned decisions went over 4 seconds. In the
  one we timed, about 45% of the time went on the check that the ship can stay on the table, repeated at each later
  choice. Those results could be saved and reused.
- **The table rule does not protect against every damage card.** Three ships left the table in these measurements after
  the token rule, all with drive settings we do not use:
  - `losing` against `losing`, small table, seed 35, on an earlier version of the drive: Thrust Control Malfunction cut
    the Victory's turning when it had one safe course left.
  - `never` against `never`, small table, seed 36: the same card, on a Nebulon-B.
  - `never` against the beginner, mixed set, seed 4: one ship, which we did not trace.

  The final settings lost none in any of these runs, but that card could do the same to them.
- **Make the beginner fight**, by one of the two ways in "For you to decide".
- **Medium is not proven to be in the middle.** More match-ups might prove it, or show that it needs another design.
  Against the beginner the three shares did not rise steadily (0.25 gave -16.7, 0.5 gave -39.3, 0.75 gave +26.6), but
  none of those differences is proven. Hard's lead over Medium did shrink steadily as the share rose.
- **Looking further ahead is where the lab left it.** Looking at the opponent's reply showed no gain (31 and 32 of 64
  games, at 1.4 s a move), and more search time for the old kind of bot did not help. Nothing new was measured here.

## Known limits

- Hard plans one activation. It does not choose which ship to activate or which command to set by planning (the habit
  rules do), and it does not think about the opponent's reply.
- Hard has not been tested against a person. Some wins are decided by the tie rule with nothing destroyed; the tables
  give the share of such games.
- Every margin here comes from nine match-ups. One match-up going differently can change a result.
- The 5 s limit is checked by measurement. The planner's time limit covers planning only. Step 1's table check has a
  limit on its work, not on its time: it took up to 0.5 s on the mixed set, and 6.7 s when forced to use all of it.
- Medium's strength depends on one number tuned on bots playing bots. It may not feel that way to a player.
- The drive does nothing for a ship without attack dice (the GR-75 transports), or when no enemy is left.
- A bot with play styles that is not offered on the website would show its internal name, such as `name@style`. This
  cannot happen with the settings in use.

## Part 1: the beginner and its play styles

### Summary of this part

- **The beginner does not fight more than before.** No setting we tried made it fight more without making it much
  weaker, so its settings are unchanged. Half its games against itself on the small table still end with nothing
  destroyed. The goal was at most 20%.
- **On the bigger fleets this problem does not show.** In the 18 mixed set games against the habit bot, something was
  destroyed every time. (The beginner against itself was not measured there.)
- **Four of the five play styles are in order again on the check's games:** hyperpassive, passive, neutral,
  aggressive. Aggressive and hyperaggressive cannot be told apart. The check is no longer marked as an expected
  failure. Only aggressive changed.
- **Aggressive now wins less often than before against the neutral beginner.** On the check's games (seeds 0 to 19)
  it won 2 of 20, where it had won 7. There it destroys 2.2 points a game and loses 47. On 40 new games (seeds 20 to
  59) it won 16, where it had won 19, and it destroys 8.35 points a game and loses 33.1.

### Before and after

| | Goal | Before | Now |
| --- | --- | --- | --- |
| Beginner against itself, 20 core games, share with nothing destroyed | 0.20 or less | 0.50 | 0.50 |
| Beginner against habit, mixed set | not worse than before | +79.7 (standard error 28.6) | the same, since nothing changed |
| Style check: hyperpassive | rising | 17.95 | 17.95 |
| Passive | | 26.65 | 26.65 |
| Neutral | | 35.15 | 35.15 |
| Aggressive | | 29.6 | 49.2 |
| Hyperaggressive | | 49.45 | 49.45 |

The style numbers are points destroyed plus lost per game against the neutral beginner, 20 core games each.

### The beginner's settings

Two settings were tried in 25 pairs: `aggression` (how much a fight counts whoever wins it) and `threat` (how much it
counts to have an enemy in its sights). Each pair played itself 20 times on the core table, seeds 0 to 19. The table
gives the games out of 20 with nothing destroyed, and the damage per game in brackets. Today's pair is 0 and 2.

| Aggression | threat 2 | threat 3 | threat 4 | threat 6 | threat 10 |
| --- | --- | --- | --- | --- | --- |
| 0 | 10 (7.30) | 7 (8.55) | 10 (7.70) | 15 (5.45) | 14 (6.05) |
| 0.15 | 13 (7.15) | 11 (6.65) | 15 (5.95) | 14 (7.10) | 15 (5.65) |
| 0.3 | 12 (6.65) | 9 (7.85) | 14 (6.95) | 11 (7.70) | 13 (6.30) |
| 0.5 | 11 (6.75) | 15 (7.20) | 14 (7.75) | 14 (7.65) | 13 (8.00) |
| 0.75 | 10 (9.15) | 11 (8.95) | 12 (8.05) | 14 (7.00) | 18 (7.20) |

No ship left the table in any of these games. More aggression did not bring more fights.

The best pairs then played the habit bot on the mixed set. Third place was a tie, so both were measured.

| Aggression, threat | Nothing destroyed, of 20 core games against itself | Margin against habit (standard error) | Ahead in |
| --- | --- | --- | --- |
| 0, 3 | 7 | +10.4 (33.2) | 4 of 9 |
| 0.3, 3 | 9 | -26.1 (33.6) | 3 of 9 |
| **0, 2 (today)** | 10 | **+79.7 (28.6)** | 6 of 9 |
| 0, 4 | 10 | -3.5 (25.0) | 5 of 9 |
| 0.75, 2 | 10 | -31.4 (20.3) | 3 of 9 |

The rule was: take the pair with the fewest such games that is not worse against habit than today's by more than the
standard error. Only today's pair passes. The two pairs that fought more often both fell short of today's beginner by
more than the standard error: their margins were +10.4 and -26.1, against +79.7 today.

The best of 25 is partly luck, so 0 with 3 and today's pair also played 40 new games each (seeds 20 to 59). Both ended
with nothing destroyed in 22 of 40. This extra run did not decide anything, but it agrees with the choice.

The check now allows a share of 0.50, which is what was measured, not the 0.20 we wanted. It only guards against the
beginner becoming more passive still.

### The play styles

Aggressive scored below neutral, so it was tuned in three rounds, the most the plan allowed. Before the last round we
decided that a candidate had to land between neutral and hyperaggressive on the check's 20 games and also on 40 new
ones. Of 15 candidates one did.

| Round | Aggressive with | Seeds 0 to 19 (the check) | Seeds 20 to 59 |
| --- | --- | --- | --- |
| | *neutral, for comparison* | 35.15 | 26.00 |
| | *hyperaggressive, for comparison* | 49.45 | 46.88 |
| | *aggressive before: aggression 0.5; course by habit* | 29.60 | 26.03 |
| 1 | aggression 0.5; speed and course by habit | 30.90 | 44.60 |
| 1 | aggression 0.5; course by habit; engage distance 3 | 28.85 | 34.77 |
| 1 | aggression 0.25; course by habit | 34.50 | 27.67 |
| 1 | aggression 0.5; speed by habit, course searched | 20.95 | 41.65 |
| 2 | as the first, engage distance 3 | 32.20 | 38.95 |
| 2 | as the first, engage distance 2 | 20.95 | 25.45 |
| 2 | as the first, no tokens spent early, never repairs | 30.25 | 39.40 |
| 2 | aggression 0.75; speed and course by habit; engage distance 2 | 23.80 | 21.12 |
| 2 | as the first, engage distance 3, brace at 4, never repairs | 30.15 | 37.67 |
| 2 | aggression 0.5; speed by habit, course searched; engage distance 3 | 20.95 | 36.72 |
| 3 | aggression 0.75; speed and course by habit | 27.80 | 26.15 |
| 3 | the same, brace at 6, no tokens spent early, never repairs | 31.25 | 34.55 |
| 3 | **aggression 0.9; speed and course by habit (chosen)** | 49.20 | 41.45 |
| 3 | aggression 0.5; speed and course by habit; brace at 6, no tokens spent early, never repairs | 22.20 | 39.25 |
| 3 | aggression 0.75; as hyperaggressive in everything else | 24.45 | 31.45 |

The normal values are engage distance 5, brace at 3, and repair when shields are low. A version of hyperaggressive with
engage distance 5 was tried in round 3 too: 34.20 and 49.98. It was not taken.

How sure is the order? Over all 60 games:

| Step | Difference | Standard error |
| --- | --- | --- |
| Neutral to aggressive | +15.0 | 7.4 |
| Aggressive to hyperaggressive | +3.7 | 5.5 |

- Neutral to aggressive is about twice its standard error. As the best of 15 tries, the real step may be smaller.
- Aggressive to hyperaggressive is not proven. On the check's own 20 games it is 0.25 points, far less than chance.
- On the 40 new games passive (26.82) and neutral (26.00) are level too.

The check always plays the same games, so it passes every time. But a small change to the bots could turn the order
around. The least steps it asks for went from 4, 25, 10 and 8. The first three are now 4, 4 and 7, about half of what
was measured. The last step is different: the check only asks that hyperaggressive does not score more than 11 points
below aggressive, which is twice the standard error of that difference.

The new aggressive setting was the only one of 15 candidates that passed on the check's own games, so part of its
result may be luck.

"Aggressive" does not mean that it hits harder. It flies in and loses ships.

### What happened to each check

| Check | Result |
| --- | --- |
| Beginner against itself, share with nothing destroyed (new) | Pinned at 0.50; the goal of 0.20 was not reached |
| Play style order | No longer an expected failure; smaller steps, and the last one only catches a clear fall |
| Beginner matches habit, mixed set | Same limit, 57.2 points; the beginner did not change |
| No ship leaves the table | Same checks, with the new aggressive style |

See "For you to decide" above.

## Part 2: the first strength test of Hard

### Summary of this part

- **Hard passed.** On the mixed set it finished on average 70.8 points ahead of the beginner per match-up. The standard
  error is 33.3, so the rule (more than twice the standard error, here 66.6) is met. The build went on.
- **It passed narrowly.** The lead is 4.2 points more than the rule asks. There are only nine match-ups, and one of
  them going differently could have failed it. Hard was ahead in 7 of the 9 and won 11 of the 18 games.
- **No other setting of the drive did better than the one in use** by more than the standard error.
- **It was not clear that Medium would fit in between with proof.** It did not: see Part 3.
- **Hard is fast enough**, but a few decisions run into its time limit of 4 seconds (see below).

### How it was measured

The mixed set is nine match-ups, each played twice with the sides swapped, so 18 games, with the set's default seeds
(0 to 8). A match-up's margin is Hard's points minus the opponent's, averaged over its two games. The paired margin is
the mean of the nine, and its standard error says how far chance alone can move it. "Ahead in" counts the match-ups
with a margin above zero. "Nothing destroyed" is the share of games in which neither side scored. Four games ran at
once on four cores. The setting measured is when the drive (the pull towards the enemy) applies: unless ahead on
points (`not_ahead`, in use), only if losing, always, or never.

### Against the beginner

| Drive | Margin (standard error) | Ahead in | Games won of 18 | Nothing destroyed | Hard's ships off the table | Mean / longest decision, seconds |
| --- | --- | --- | --- | --- | --- | --- |
| **not_ahead (in use)** | **+70.8 (33.3)** | 7 of 9 | 11 | 0.00 | 0 | 0.136 / 4.19 |
| losing | +59.1 (33.4) | 6 of 9 | 11 | 0.00 | 0 | 0.153 / 4.05 |
| always | +63.7 (31.7) | 7 of 9 | 11 | 0.00 | 0 | 0.140 / 4.05 |
| never | +12.1 (18.4) | 5 of 9 | 10 | 0.00 | 1 | 0.139 / 3.93 |

The beginner lost no ship off the table in any of these games.

### Against the habit bot

| Drive | Margin (standard error) | Ahead in | Games won of 18 | Nothing destroyed | Ships off the table | Mean / longest decision, seconds |
| --- | --- | --- | --- | --- | --- | --- |
| **not_ahead (in use)** | **+105.4 (26.7)** | 8 of 9 | 14 | 0.00 | 0 | 0.127 / 4.01 |
| losing | +63.2 (26.8) | 6 of 9 | 13 | 0.00 | 0 | 0.136 / 4.00 |
| always | +111.3 (23.9) | 9 of 9 | 15 | 0.00 | 0 | 0.129 / 4.00 |
| never | +117.9 (39.0) | 6 of 9 | 14 | 0.00 | 0 | 0.133 / 4.01 |

For comparison, the beginner against the habit bot on this set is +79.7 (standard error 28.6).

### What the tables say about the drive

- Against the beginner, Hard did 58.7 points better with the drive than without (`never`). Compared match-up by
  match-up, the standard error of that difference is 42.5, so this is not proven.
- Against the habit bot the drive showed no gain beyond one standard error. `never` and `always` are 12.5 and 5.8 points
  above `not_ahead`, and neither is more than one standard error of the difference (54.3 and 5.8).
- On the small table we had found no gain from the drive either. That was measured on an earlier version of Hard, and
  the run without the drive was not repeated.
- `never` lost one ship off the table. It is not the setting in use, but it shows that the table rule is not a
  guarantee.

### Hard against itself

With the drive in use, nothing was destroyed in 2 of 18 games (0.11), and no ship left the table. Each match-up's two
games are identical here, because both sides are the same bot, so these are really nine games and 1 of the 9 ended with
nothing destroyed. On the small table the same figure was 0.57, over 40 games of Hard against itself.

### Speed

The bounds are a mean under 0.25 s and no decision over 5 s, on one core. Run one game at a time against the habit bot,
Hard's mean was 0.133 s over 1001 decisions and its longest 4.01 s. The longest anywhere above was 4.19 s.

The longest decisions are the ones the time limit of 4 seconds cut off. They come from two match-ups,
separatists against empire and rebels against republic. In such a decision Hard plays the best of the options it had
time to try, so on a slower or busier computer the same game can go differently.

The speed check times one kind of decision, the choice of a course, on the small table: 32 ms on average, with a
target of 48 ms. It covers Medium too, because Medium plans with the same code and settings and only plans fewer of its
activations.

## Part 3: Hard's settings, Medium, and the ladder of levels

### Summary of this part

- **The three levels finished in the intended order on the mixed set.** Hard finished 70.8 points per match-up ahead of
  the beginner, Hard 37.4 ahead of Medium, and Medium 26.6 ahead of the beginner.
- **Only the outer step passes the rule of twice the standard error, and narrowly.** That is Hard over the beginner,
  4.2 points more than the rule asks.
- **Neither step through Medium is proven.** Medium over the beginner (+26.6, standard error 26.9) is within one
  standard error of zero, so it is not measurable: Medium could be no stronger than the beginner. Hard over Medium
  (+37.4, standard error 24.2) is more than one standard error and less than two.
- **Medium plans about three of every four activations** (`plan_share` 0.75). In the others the ship moves exactly as
  the habit bot would move it.
- **Hard's other settings did not change.** None of the three other values tried did better.

This is the second of the three cases the design allows for: Hard is ahead of the beginner by more than twice the
standard error, but with nine match-ups neither step through Medium is proven. The levels are kept in this order.

### Hard's settings

Each value was tried alone against the beginner on the mixed set (seed 0, 18 games), and compared match-up by match-up
with the starting values. A value was to be kept only if it did better by more than the standard error of that
difference.

| Setting | Value | Margin against the beginner (standard error) | Difference from the start (standard error) |
| --- | --- | --- | --- |
| **starting values** | close 0.02, course cap 400 | **+70.8 (33.3)** | |
| `close` | 0.01 | +69.9 (32.2) | -0.9 (4.6) |
| `close` | 0.04 | +70.8 (33.3) | 0 in every match-up |
| `course_cap` | 200 | +70.8 (33.3) | 0 in every match-up |

`close` is how strongly the bot is pulled towards an enemy it cannot yet reach. `course_cap` is the most courses it
tries in one decision. All starting values stay.

### Medium's share of planned activations

| `plan_share` | Medium against beginner (standard error) | Ahead in | Games won of 18 | Hard against Medium (standard error) | Ahead in | Games Hard won of 18 |
| --- | --- | --- | --- | --- | --- | --- |
| 0.25 | -16.7 (21.4) | 4 of 9 | 10 | +89.9 (23.8) | 8 of 9 | 13 |
| 0.5 | -39.3 (28.2) | 3 of 9 | 8 | +54.3 (20.9) | 6 of 9 | 10 |
| **0.75** | **+26.6 (26.9)** | 6 of 9 | 10 | **+37.4 (24.2)** | 5 of 9 | 11 |

The design asked for the value at which the two margins are closest to equal. That is 0.75, and it is also the only
value with both margins above zero. No ship of Medium's left the table in any of these games. With the share at 0.75,
nothing was destroyed in 1 of 18 games of Medium against the beginner (0.06) and in 1 of 18 games of Hard against Medium
(0.06). Hard against the beginner had no such game (0.00).

These margins are noisy. Medium at 0.5 came out below Medium at 0.25 against the beginner. Match-up by match-up that
difference is -22.6 with a standard error of 16.5, so it may well be chance. The step from 0.5 to 0.75 against the
beginner is +65.8 with a standard error of 38.9, which is not proven either.

In the activations it does not plan, Medium plays the habit bot's move, so holding back should look like plainer play.
With no planning at all Medium is the habit bot, which finished 79.7 points behind the beginner on this set (Part 1).

### Decisions cut off by the time limit

In the two runs of Hard with its settings in use against the beginner and against the habit bot, 6 of 2090 planned
decisions took longer than the limit of 4 seconds (0.29%): 1 against the beginner and 5 against the habit bot. All were
in the first round of one match-up, rebels against republic. In other runs a second match-up, separatists against
empire, reached the limit too. No run in this part had more than 0.5% of a bot's decisions over the limit.

We timed one of them. It is the choice whether to use the navigate command. For each answer Hard tries every speed, for
each speed every added turn, and for each of those every course, and plays each one out, so the numbers multiply. With
the limit taken off, that one decision tried 599 courses and took 16 seconds with the measuring tool running. About 45%
of the time went on the check that the ship can stay on the table, which is repeated at each later choice inside the
tries. About 27% went on the habit rules picking courses inside the tries.

In such a decision the bot plays the best option it had time to try, so on a slower or busier computer these games can
go differently. The limit was not changed.
