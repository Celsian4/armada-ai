# Ship names, move timer and damage card text: design

Status: approved by Carter 2026-12-26 (names, timer over a whole activation that forces the move at zero with a
preference for inaction, card text). Items marked *call* are the author's, open to change.

## 1. Why

Carter and friends play each other on the website. Three things from Carter's list make a game nicer to follow
without changing how it plays: calling a ship by a name, an optional clock so a game does not stall, and reading what a
damage card does without looking it up.

**Goals.** Names a player gives are used wherever the ship is named. A game can be given a move timer; it is off unless
chosen. A face-up damage card's text is one hover (or tap, or Tab key) away.

**Non-goals.** Official ship titles as upgrades; names for bots' ships; timing ship placement or bots; a pause button; a
total-time chess clock; text for other cards or tokens; the dev display.

**It fails if** a saved game or finished replay stops loading, an opponent sees names before setup, a timeout leaves a
game stuck or makes an illegal move, or an unattended game plays itself out.

## 2. Constraints

- The rules, the engine, the bots and the game record do not change. Nothing under `armada/engine`, `armada/rules`,
  `armada/rulesets` is edited: a ruleset's files are hashed, and a changed hash ends saved games.
- Lobbies saved before this load as they are: no names, no timer.
- Every number, limit and default is in `armada/web/web.toml`. Every sentence a player reads is a whole sentence.
- Hidden information stays hidden: names are part of the fleet, which is hidden until setup.

## 3. Approaches

- **Website layer (picked).** Names, clock and card text live in `armada/web`, `armada/view` and the page. Saved games
  keep working and bots are untouched. The website must carry names and timeouts beside the game record.
- **In the engine and record.** Names and timeouts would travel with the record, but the record format and hash change
  and saved games end. Rejected.
- **Timer in the browser only.** Simplest, but a closed or altered page would never time out. Rejected: the server keeps
  the time, the page only shows it.

## 4. Ship names

- The fleet screen's list shows each ship on its own line with an optional name box and its points. The catalog's
  add/remove buttons work as now; "Remove" takes the last ship of that card, with its name. *Call:* each line also has
  its own remove button, since lines now differ.
- A name is trimmed like a player's name and cut to `ship_name_max_chars` (24). Characters that set the direction of
  text are dropped, so a name cannot turn the words around it; a name with nothing in it to see is no name. Two ships
  of one fleet may not share a name (ignoring case): a fleet problem, which blocks "ready" and says so. Both fleets may
  use the same name.
- Changing a name counts as changing the fleet ("ready" is taken back). Names are fixed once setup starts. A rematch
  keeps them.
- A named ship is called by its name everywhere: setup list and table, ship tabs, decisions, battle log, summary,
  replay. The ship panel and the setup list also show its class and number ("CR90 Corvette A 2"). An unnamed ship is
  shown exactly as today.

## 5. Move timer

### 5.1 The clock

- Chosen when a game is made: off (default), 1, 2, 3 or 5 minutes, or a custom number of minutes from 0.5 to 30.
- Each person has a clock. Both refill to the full time when a **turn** starts: when a player is asked which ship to
  activate, and when a round's command phase starts. So one clock covers choosing a ship and its whole activation.
- A person's clock runs only while the game waits for that person. The defender's own clock runs while they choose
  defense tokens in the other's activation.
- Bots have no clock. Placing ships is not timed.
- Clocks stop while nobody is connected to the game, so a game left overnight, or one against a bot with the page
  closed, does not play itself out. *Call:* if one of two people leaves, their clock keeps running while the other is there.
- After a server restart both clocks start full. *Call.*
- The server decides. It allows `move_timer_grace_seconds` (1) past zero so an answer sent in time is not lost on the way.

### 5.2 When it reaches zero

Every decision the game has for that person for the rest of the turn is answered at once, doing as little as the rules
allow. A person whose clock ran out in the other player's activation spends no more defense tokens in it.

| Decision | Answer |
|---|---|
| Anything that can be declined (attack, defense token, accuracy, effect, spending points, added yaw, optional card choice) | Decline |
| Use a command | Not now |
| Dial or token | Keep the dial (unused, it is discarded at the end of the activation) |
| Choose a ship to activate | Pass if a pass token may be spent; else the first ship in fleet order |
| Set a command dial | `timeout_dial` in `web.toml`: `squadron`, which has no effect today (*call*) |
| Critical effect | None |
| Change speed | Keep the current speed |
| Course | The straightest course that keeps the ship on the table; straight ahead if every course leaves it (*call*) |
| Redirect damage | 0 |
| Crew Panic | Discard the dial rather than suffer damage |
| Anything else that must be chosen | The first option |

An attack already declared when time runs out is finished this way; no new one is started.

### 5.3 What the players see

- The top bar shows both clocks while the timer is on, the running one marked. Under `move_timer_warn_seconds` (15) it
  turns to the alert colour and says so once to a screen reader. The page counts down between the server's messages.
- The battle log says "Your time ran out." / "Grace's time ran out." once per timeout, live and in the replay.
- The lobby and fleet screens say what timer the game has.

### 5.4 Records and replays

Forced answers are ordinary answers in the record, so reloading, replays and statistics need nothing new. Which answers
began a timeout is saved beside the record (`timeouts.json`, a list of answer indexes) for the log line only. Missing
or damaged, the game loads without those lines; beside a game without a move timer the file is not read.

## 6. Damage card text

- In the ship panel each face-up card is a control: hovering, focusing or tapping it shows the card's title and text;
  Escape, moving away or tapping elsewhere closes it. Face-down cards stay a plain count. The replay screen has no ship panel, so it lists the face-up cards of the step shown, with the same popup.
- The text is the vendored card text. `[Redirect]` is written "redirect". Blinded Gunners' misprint ("[Scatter] icons")
  is corrected to "accuracy icons" by an override file of the website's own.
- When the card has no effect in this game the popup says why: damage card effects are switched off for this game, or
  (Point-Defense Failure) the card is about squadrons, which are not in the game yet. This is read from the rules, not
  listed by hand.

## 7. Left to the builder

Names of components, markup and styling within the existing look; how the page keeps its countdown smooth.
