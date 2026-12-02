# Beginner bot design

Date: 2026-12-02. Status: for Carter's review.
Related: [rules engine design](2026-12-01-rules-engine-design.md) (sections 9 and 10: observations,
`determinize`, seats).

## 1. Intent

The project's end goal is three computer opponents, beginner, intermediate and advanced, that later improve through
self-play. This is the first of them. In Carter's words, the beginner should have "a real lookahead search so that
it is more like a real player, with replayability", and "getting that in place would make it easier to implement
intermediate and advanced bots later on". Carter also asked for "a dummy bot that follows simple habits".

So this work builds two seats and one shared search:

- a **habit bot**: fast, hand-written rules of thumb, no lookahead;
- a **search core** (ISMCTS, below) that every difficulty level will use;
- the **beginner bot**: the search core with a small budget, the habit bot playing games out, and some randomness.

"Replayability" is read as varied play: the beginner should not play the same game twice against the same moves,
yet any game can still be replayed exactly from its record (stated to Carter on 2026-12-02).

## 2. Goals, non-goals, anti-goals

**Goals**

1. A beginner bot that searches ahead and plays like a weak but sensible person: it heads for the enemy, shoots,
   uses defense tokens, and usually avoids obvious blunders, but misses deeper plans.
2. A habit bot that plays a whole game sensibly with no search, and is quick enough to be the search's playout
   policy.
3. One search core that intermediate and advanced reuse by changing a profile (budget, playout policy, position
   score, dial guesser), not by rewriting the search.
4. Both bots play any seat through the existing seat interface: bot vs bot, person vs bot, in the runner CLI and
   self-play.
5. Every tunable number (budgets, weights, temperatures, habit thresholds) lives in data files, one profile per
   difficulty (Carter's rule).
6. Bot games are reproducible: the same seeds give the same game.

**Non-goals**

- Intermediate and advanced profiles (the design leaves room; this work ships beginner only).
- A smarter model of the opponent's hidden dials. Dials are guessed uniformly at random for now (Carter,
  2026-12-01); the design keeps a slot for a better guesser.
- Learning from self-play, neural networks, opening books.
- Keeping the search tree between decisions (a later speed-up).
- Any display work. The bot doesn't depend on the display thread, and the display doesn't depend on the bot
  beyond the seat interface.
- Squadrons, upgrades and objectives (not in the engine yet; the bots fall back to safe defaults for decision
  kinds they don't know, section 5.4).

**Anti-goals** (failures even if the code works)

- A bot reading the true game state or anything hidden from its player. A bot's choice depends only on its
  `Observation`, the public, immutable rules data, its seed and its profile. Inside the search, playouts and the
  evaluator may read the *determinized* game directly (a sampled world built from the observation, not the true
  game), for speed.
- Rules logic in a bot. A bot never decides what is legal; it picks among the engine's options and learns
  consequences only by running the engine.
- Numbers written into bot code.
- A beginner so slow that a person waits noticeably between its moves, or so slow that bot-vs-bot self-play is
  impractical.
- Non-reproducible bot play: unseeded randomness, wall-clock budgets by default, or set iteration order.

## 3. Constraints and facts from the engine

- Seats implement `choose(obs, decision) -> payload`. `Decision.options` is the full legal list, in canonical
  order.
- `determinize(obs, ctx, rng, dial_sampler=None)` builds a full `Game` matching an observation: the opponent's
  unrevealed dials drawn uniformly (or by `dial_sampler`), unknown damage cards shuffled into hidden slots.
- Measured 2026-12-02 on the cloud container, core learning scenario, random vs random: a whole game is about 15
  ms and about 115 decisions; `determinize` about 35 µs; `Game.clone` about 30 µs. Most decisions have 2 to 4
  options; `course` averages 10 and reaches about 50.
- Decision kinds seen in play: `set_dial`, `use_command`, `course`, `dial_or_token`, `attack_zone`,
  `spend_defense_token`, `block_choice`, `activate_ship`, `spend_points`, `defending_zone`, `critical_effect`,
  `change_speed`, `spend_accuracy`, `redirect_amount`, `use_effect`, `add_yaw`, `discard_command_token`,
  `remove_obstructed_die`, `attack_target`, `obstacle_order`.
- The game's reward is the final score margin (`Game.result()`): fleet points of destroyed enemy ships.
- `determinize` needs an `EngineContext`. The context is immutable public data (ruleset, cards, shapes, play area)
  and holds no game state, so giving it to a bot doesn't leak hidden information.

## 4. Approaches considered

1. **Flat Monte Carlo.** For each current option, sample determinizations, play out, pick the best average.
   Simplest; no tree, so it can't see an opponent's reply, and intermediate would need a new search.
2. **ISMCTS with beginner as a small profile.** A tree search over both players' decisions, each iteration on a
   fresh determinization; the beginner is a small budget plus randomness. Same code scales to intermediate and
   advanced (the engine spec already names ISMCTS for advanced). More work now, no rewrite later.
3. **Fixed-depth lookahead with a position score.** Poor fit: one ship's activation is about ten small decisions,
   so a few decisions deep sees almost nothing.

**Carter picked approach 2 on 2026-12-02.**

## 5. Design

### 5.1 Package layout

New package `armada/bots/`:

| Module | Contents |
|---|---|
| `profiles.py` | load and validate bot profiles from data (`BotProfile`, `HabitConfig`, `SearchConfig`) |
| `habits.py` | the habit policy: one small function per decision kind, plus the default |
| `evaluate.py` | position scores for cut-off playouts |
| `ismcts.py` | the search core: tree, iteration loop, final pick |
| `seats.py` | `HabitSeat`, `SearchSeat` (the beginner is a `SearchSeat` with the beginner profile) |

Data in `armada/data/bots/`: `habits.toml` (habit thresholds and preferences) and one file per difficulty,
starting with `beginner.toml`. A profile is plain data: search budget, exploration constant, playout settings,
evaluation weights, final-pick temperature, and the names of the playout policy, evaluator and dial guesser to
use (looked up in small registries, so a later level adds a name, not a code path).

### 5.2 Giving bots the rules context

Bots need the `EngineContext` for `determinize` and to simulate. The seat protocol stays one method; seats may
also implement an optional `begin_game(ctx, player)` that the runner calls once before the first decision when
present. `play()` builds the game, then calls `begin_game` on each seat that has it. The display thread's seats
and the terminal seat need no change.

### 5.3 The search core (ISMCTS)

Multiple-observer information-set MCTS (MO-ISMCTS): one tree per player, each keyed by what that player can see.
This is the form that copes with hidden choices on both sides, so intermediate and advanced keep it:

- **Root.** The bot's current observation and decision. Each iteration draws a new determinization with the bot's
  own seeded generator and the profile's dial guesser (uniform for beginner).
- **Trees.** Each player has a tree. A node is reached by that player's view of the decision path: payloads of
  decisions the player saw, with a placeholder for each opponent decision hidden from them (`hidden_from_opponent`).
  Edges are keyed by option payload, with visit counts and total reward from the tree owner's point of view. Each
  iteration descends all trees in step; the tree of the player who is deciding picks the option. The same node
  serves every determinization; at each node only the options legal in this determinization are considered
  ("availability counts", so an option seen rarely isn't unfairly punished).
- **Selection.** UCB1 with the profile's exploration constant, in the deciding player's tree, maximising that
  player's reward (the reward is the zero-sum margin).
- **Hidden choices.** Because each tree is keyed by its owner's view, the bot's tree never branches on the
  opponent's hidden dial (it sees only "a dial was set"), and the modelled opponent never sees the bot's dials.
  Neither side plays as if it knew the other's dials.
- **Chance.** Dice and shuffles are not tree levels: each iteration resolves them with the determinized game's
  own generator. Nodes are keyed by the decision path, so different dice under the same path share statistics
  (open-loop). This keeps the tree small enough for a small budget.
- **Expansion.** One new node per iteration.
- **Playout.** From the new node the playout policy (the habit policy for beginner) plays on until the game ends
  or the profile's playout cut-off is reached (by default the end of the current round), then the evaluator
  scores the position.
- **Reward.** The bot's margin at game end, or the evaluator's estimate at a cut-off, divided by a scale from the
  profile so rewards fall roughly in −1..1 for UCB.
- **Budget.** A number of iterations per decision from the profile. Iteration counts, not clock time, keep play
  reproducible. An optional wall-clock cap exists for interactive play and is off by default.
- **Trivial decisions.** Single-option decisions never reach seats (the engine answers them). Decisions whose kind
  is listed in the profile's `habit_only` set are answered by the habit policy without search; the beginner lists
  none at first and the build measures whether any should be.
- **Final pick.** Most-visited option, or, for the beginner, an option drawn with probability proportional to
  visits ^ (1 / temperature). The temperature is in the profile. This is the main source of variety and of
  beginner mistakes.

The core is a plain function over an observation, a decision, the context, a profile and a generator, so tests
and self-play can call it without a seat.

### 5.4 The habit policy

The habit bot answers each decision kind with a short rule of thumb. All thresholds and preferences live in
`habits.toml`. Where a rule needs to know where a ship would end up or what a choice does, it determinizes,
applies the option to a copy and looks (one step only, no search). First rules:

| Decision | Habit |
|---|---|
| `set_dial` | navigate while the closest enemy is beyond a set range, concentrate fire once in range, repair when a hull zone's shields fall low (thresholds in data) |
| `activate_ship` | the ship closest to an enemy first; pass only if no ship can do anything useful |
| `dial_or_token` | keep the dial if its command is useful this activation, else take the token |
| `use_command` | always use a command that applies now |
| `change_speed`, `add_yaw`, `course` | the end position closest to the nearest enemy that keeps the ship on the table, out of obstacles and ships and away from the edge by a margin in data |
| `attack_zone`, `attack_target`, `defending_zone` | the zone or target with the most expected damage; the weakest shields when choosing where to hit |
| `spend_defense_token` | spend a token when the incoming damage reaches a threshold, preferring tokens in an order from data |
| `spend_accuracy`, `critical_effect`, `remove_obstructed_die`, `redirect_amount`, `spend_points`, `block_choice` | a fixed preference from data (for example, lock the brace first) |
| anything else, including kinds added later | a uniformly random option, with its own seeded generator |

"Expected damage" uses the dice faces in the ruleset data; the habit bot reads them, never hard-codes them.

### 5.5 The evaluator

`evaluate(game, player, profile) -> float`, used when a playout stops before the game ends:

    current score margin
    + weight_damage   × Σ over enemy ships of points × damage taken / hull
    − weight_damage   × the same for own ships
    + weight_shields  × (enemy shields lost − own shields lost)

Weights are in the profile. It reads only the determinized game, which already hides what the bot can't know.
Intermediate and advanced can register better evaluators by name.

### 5.6 Seats and the CLI

- `HabitSeat(seed, config)` and `SearchSeat(seed, profile)`, both implementing `choose` and `begin_game`.
- The runner CLI's `--seats` gains `habit` and `beginner` alongside `random` and `terminal`, so
  `python -m armada.seats.runner --seats terminal beginner` plays against it.
- The display thread is adding a seat registry (`armada/seats/registry.py` + `armada/seats/seats.toml`, name ->
  `"module:factory"`, called as `factory(seed=int, player=int)`). The bots register `habit` and `beginner` there with
  factories that load their default data. Whichever branch merges second adds its lines to that file.
- An `armada.bots.arena` command plays many games between two seat kinds with fixed seeds and prints wins and
  average margin, for tuning and for tests.

### 5.7 Testing

- **No peeking:** a test runs the search seat against games whose true hidden dials and deck order are changed
  after the observation is taken, and checks the bot's choice is identical (it can only depend on the
  observation, its seed and the profile).
- **Reproducible:** same seeds give the same full game record, bot vs bot.
- **Legal and complete:** many seeded games of habit vs random, beginner vs habit and beginner vs random finish
  without an illegal answer, on the core learning scenario and random scenarios.
- **Unit tests per habit** on hand-built positions, with expectations stated relative to the data (thresholds read
  from `habits.toml`, not literals).
- **Search core on toy games:** tests with a tiny fake game (a few decisions, known best move) check that the
  search finds it and that hidden opponent choices aren't branched on.
- **Strength checks** (slower, marked so they can be skipped): over a fixed set of seeds, habit beats random and
  beginner beats habit and random by win-rate thresholds kept in a test data file.
- **Speed benchmark:** beginner time per decision added to `benchmark_targets.toml`, enforced the same way as the
  existing benchmarks.

## 6. Calls made on Carter's behalf (open to correction)

- Beginner speed target: see section 8 (Carter's answer pending).
- Playouts stop at the end of the current round and use the evaluator, rather than play to the end of the game,
  to fit the speed target.
- The beginner's variety comes from the final-pick temperature and from its random dial guesses, not from
  deliberate blunders.
- The habit bot gets one-step lookahead (copy the game, apply an option, look) for moves and attacks. Without it,
  choosing a course would need geometry rules inside the bot.
- No tree reuse between decisions yet.
- Playouts and the habit policy inside them read the determinized game directly; only the root decision goes
  through an `Observation`. Going through `observe()` at every playout step would roughly double the cost.
- Multiple-observer ISMCTS (one tree per player) rather than single-observer, so the modelled opponent can't see
  the bot's dials. It costs a little more per iteration and stays the architecture for every level.
- The context reaches bots through an optional `begin_game(ctx, player)` hook called by `play()`. The display
  thread is building its own game loop in parallel; I'll tell it about the hook so it calls it too.
- Playouts stop at the end of the round, so `set_dial` (which takes effect in later rounds) gets little signal
  from search. The build measures this and will probably list `set_dial` as `habit_only` for the beginner.

## 7. Left to the builder

- Exact node and edge data structures, and how option payloads key edges.
- The first numbers in `beginner.toml` and `habits.toml` (to be tuned with the arena and the benchmark).
- How the habit rules break ties (must be deterministic given the seed).
- Whether `habit_only` kinds help speed enough to list any for the beginner.

## 8. Open question for Carter

**If speed and strength can't both be met, which gives way?** A rough estimate: with half a second per decision the
beginner gets about 30 to 80 iterations, each playing about 20 decisions to the end of the round. That is enough
to compare the options in front of it, but too little to see the opponent's reply reliably, so the beginner may
only edge past the habit bot. The options are:

- keep about half a second per move, and accept a beginner that is only a bit better than the habit bot;
- allow up to about 2 seconds per move, which makes bot-vs-bot games about four times slower;
- keep half a second and do speed-up work in this build (a cheaper playout policy, a lighter copy path), which
  makes the build bigger.
