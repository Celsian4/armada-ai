/**
 * The shapes of everything the server sends and takes. The server is the truth: these mirror
 * armada/web/app.py (HTTP), armada/web/hub.py (live messages), `Lobby.to_json`, `SetupState.to_json`,
 * `CardInfo.to_json`, `SquadronInfo.to_json`, `GameRoom.view` with `game_scene`, `moves.preview`/`course_limits`
 * and `stats.summary`.
 *
 * Hidden information: the server sends each player only what their side may see. Where the other
 * side's information is hidden the field is `null` or absent (an opponent's `dials`, a concealed
 * decision's `options`, an opponent's `fleet` while fleets are built), so the types say so and the
 * page must draw "hidden", never guess.
 */

/** A player's index: 0 is the host's seat. */
export type PlayerIndex = number
/** A point on the table in millimetres, `[x, y]`. */
export type Point = [number, number]
/** A closed outline on the table. */
export type Polygon = Point[]
/** `[x, y, heading in radians]`. */
export type Pose = [number, number, number]
/** Hull zone name as the rules data spells it (`front`, `left`, `right`, `rear`). */
export type Zone = string
/** Pairs in the server's order, used where the order of zones matters. */
export type ByZone<T> = [Zone, T][]

// ---- HTTP API ----

export interface RulesetOption {
  id: string
  title: string
}

export interface PlayAreaPreset {
  /** What a game's settings take as `play_area`. */
  name: string
  /** What the page calls it. */
  label: string
  width_in: number
  length_in: number
}

export interface BotStyle {
  /** What `set_bot` takes to ask for this style, e.g. `beginner@aggressive`. */
  name: string
  style: string
  label: string
}

export interface BotOption {
  /** The bot's own name; `set_bot` takes it as it is only for a bot without play styles. */
  name: string
  /** What the page calls it. */
  label: string
  /** Its play styles in the server's order; empty for a bot that has none. */
  styles: BotStyle[]
}

/** One of a ruleset's feature switches, as its own data declares it. */
export interface FeatureOption {
  /** What a game's `features` take. */
  name: string
  /** What the page calls it. */
  title: string
  /** What it does, shown as its help text. */
  description: string
  /** Whether a new game has it on unless it is switched. */
  default: boolean
}

/** A side a player can choose. */
export interface FactionOption {
  /** What `set_bot` and `fleet` take, and what a card's `faction` says. */
  id: string
  /** What the page calls it. */
  name: string
}

/** What the screens start from, each one of the things offered. */
export interface OptionDefaults {
  /** Fleet points; within the bounds, but not always one of the presets. */
  points: number
  /** A play-area preset's `name`. */
  play_area: string
  /** A bot's `name`. */
  bot: string
  /** The `style` of one of that bot's play styles; null when that bot has none. */
  bot_style: string | null
}

/** The move timers a new game can be given, in seconds. */
export interface MoveTimerOptions {
  presets: number[]
  /** The bounds of a custom time. */
  min: number
  max: number
  /** What a new game starts from; 0: off. */
  default: number
  /** A clock with less than this left is about to run out. */
  warn: number
}

/** `GET /api/options`: what a new game can be set to. */
export interface Options {
  rulesets: RulesetOption[]
  default_ruleset: string
  /** By ruleset id: the sides a player can choose under those rules. */
  factions: Record<string, FactionOption[]>
  /** By ruleset id: the switches a new game under those rules can be given; empty when it has none. */
  features: Record<string, FeatureOption[]>
  defaults: OptionDefaults
  points: { presets: number[]; min: number; max: number }
  play_areas: { presets: PlayAreaPreset[]; custom: { min_in: number; max_in: number } }
  /** The bots the lobby offers, in order. */
  bots: BotOption[]
  /** Every bot's label by name, offered or not: for naming a seat of a saved lobby or game. */
  bot_labels: Record<string, string>
  move_timer: MoveTimerOptions
  name_max_chars: number
  /** The longest name a ship can be given; the server cuts a longer one. */
  ship_name_max_chars: number
  passcode_length: number
  passcode_alphabet: string
}

/** One ship card a fleet can hold (`CardInfo.to_json` of the server). */
export interface ShipCardInfo {
  id: string
  name: string
  kind: 'ship'
  faction: string
  points: number
  size: string
  hull: number
  command: number
  squadron: number
  engineering: number
  shields: Record<Zone, number>
  /** By hull zone: how many dice of each colour, in `dice_colors` order. */
  battery: Record<Zone, number[]>
  /** How many dice of each colour, in `dice_colors` order. */
  anti_squadron: number[]
  /** Speed (as text) to the most clicks each joint of the maneuver tool may take. */
  speed_chart: Record<string, number[]>
  defense_tokens: string[]
  /** `[width, length]` of the base in millimetres. */
  base_mm: [number, number]
  /** The model the card is, shared by the cards of one hull (`hull` is the card's hull points). */
  hull_id: string
  /** The hull whose drawing the card uses. */
  art: string
  flotilla: boolean
  dice_colors: string[]
}

/** A keyword of a squadron card. */
export interface SquadronKeyword {
  /** The rules' name for it (`ai_battery`). */
  name: string
  title: string
  /** The number printed with it; null for a keyword without one. */
  value: number | null
  /** What it does, in the game's own words. */
  help: string
  /** False while the keyword has no effect in this game; the help says why. */
  works: boolean
}

/** One squadron card a fleet can hold, in a game with squadrons (`SquadronInfo.to_json`). */
export interface SquadronCardInfo {
  id: string
  name: string
  kind: 'squadron'
  faction: string
  /** Which cards count as the same type of squadron; its drawing too. */
  type: string
  /** A fleet may hold it once. */
  unique: boolean
  /** One model on a single peg. */
  irregular: boolean
  speed: number
  hull: number
  /** How many dice of each colour, in `dice_colors` order. */
  anti_squadron: number[]
  /** How many dice of each colour against ships, in `dice_colors` order. */
  battery: number[]
  defense_tokens: string[]
  keywords: SquadronKeyword[]
  points: number
  dice_colors: string[]
}

/** Any card a fleet can hold: `kind` says which. */
export type CardInfo = ShipCardInfo | SquadronCardInfo

export interface FleetRules {
  one_faction: boolean
  factions: string[]
  /** The most flotillas a fleet may hold; 0: no limit. */
  max_flotillas: number
  /** The most of the point limit squadrons may cost, as a fraction `[part, whole]`, rounded up to a point. */
  squadron_share: [number, number]
  /** One unique squadron with defense tokens for every so many points of the limit, rounded down. */
  points_per_ace: number
  /** Whether a unique squadron may be in a fleet once, and one unique squadron of an irregular type. */
  unique_squadrons: boolean
}

/** `GET /api/catalog`. */
export interface Catalog {
  /** The ships, then the squadrons, whatever a game's `squadrons` switch says. */
  cards: CardInfo[]
  /** By ruleset id. */
  fleet_rules: Record<string, FleetRules>
  /** By ruleset id, then by the name a scene's `faceup` calls the card. */
  damage_cards: Record<string, Record<string, DamageCardInfo>>
}

/** What one damage card says, and whether the rules give it an effect. */
export interface DamageCardInfo {
  title: string
  text: string
  /**
   * The rules' switches the effect needs, all of them: with any one off, the card does nothing. One for most cards;
   * more for a card about squadrons (`damage_effects` and `squadrons`), so never read the first alone. Empty for a
   * card that does not work.
   */
  switches: string[]
  /** False when the rules give the card no effect even with every switch on. */
  works: boolean
}

/** A preset's name, or `[width, length]` in inches for a custom table. */
export type PlayAreaChoice = string | [number, number]

export interface Settings {
  ruleset: string
  points_limit: number
  play_area: PlayAreaChoice
  /** Every switch the rules declare, by name: whether the game runs with it on. */
  features: Record<string, boolean>
  /** The move timer: each person's time for a turn, in whole seconds; null: off. */
  move_seconds: number | null
}

/**
 * What `POST /api/lobbies` takes: without a ruleset the server uses its default, a switch left out
 * keeps the rules' default, and the move timer is off when it is left out, null or 0.
 */
export type NewSettings = Omit<Settings, 'ruleset' | 'features' | 'move_seconds'> & {
  ruleset?: string
  features?: Record<string, boolean>
  move_seconds?: number | null
}

/** A seat in a game: what `POST /api/lobbies` and `POST /api/join` answer, and what the browser keeps. */
export interface Seat {
  passcode: string
  token: string
}

// ---- lobby ----

export type Stage = 'lobby' | 'fleets' | 'setup' | 'playing' | 'finished' | 'ended_by_update'

export interface LobbySeat {
  taken: boolean
  name: string
  is_you: boolean
  /** Whether this is the seat of the player who made the game; the same for every reader. */
  host: boolean
  is_bot: boolean
  /** The bot's name (see `BotOption`), or null for a person or an empty seat. */
  bot: string | null
  /** Empty until a side is chosen. */
  faction: string
  ready: boolean
  /** Number of ship cards in the fleet (known even when the fleet itself is hidden). */
  ships: number
  /** Number of squadron cards in the fleet, known as `ships` is. */
  squadron_count: number
  /** What the ships and squadrons cost. */
  points: number
  /** The ships' card ids. Absent for the opponent's seat while fleets are being built. */
  fleet?: string[]
  /** The squadrons' card ids. Absent when `fleet` is. */
  squadrons?: string[]
  /** The ships' names, one for each card of `fleet`, empty for an unnamed ship. Absent when `fleet` is. */
  names?: string[]
}

export interface Lobby {
  passcode: string
  stage: Stage
  settings: Settings
  /** One per player, the host first. */
  seats: LobbySeat[]
  is_host: boolean
  /** Why your own fleet is not legal yet, as sentences; empty when it is. */
  problems: string[]
}

// ---- setup ----

/**
 * The shapes a ship's token is drawn from (`ship_geometry` in armada/view/scene.py). The game scene
 * sends them for every ship and the setup message for every ship placed, both in table coordinates;
 * the setup message's `next.local` is the same four in the ship's own frame.
 */
export interface ShipGeometry {
  /** The outline of the base. */
  base: Polygon
  /** The outline of each hull zone. */
  zones: ByZone<Polygon>
  /** Each hull zone's firing arc: a region that reaches far beyond the table, so clip it. */
  arcs: ByZone<Polygon>
  /** Each hull zone's targeting point. */
  targeting: ByZone<Point>
}

export interface ObstacleShape {
  name: string
  kind: string
  pieces: Polygon[]
  /** `[centre, radius]` for a round obstacle. */
  circle: [Point, number] | null
}

export interface SetupShip extends ShipGeometry {
  card_id: string
  /** The hull whose drawing it uses. */
  art: string
  /** The card's name. */
  name: string
  /** The name its player gave it; null when it has none. */
  given_name: string | null
  owner: PlayerIndex
  x: number
  y: number
  heading_deg: number
  speed: number
}

/** A squadron on the table during setup. */
export interface SetupSquadron {
  card_id: string
  name: string
  /** The type of squadron, which its drawing goes by. */
  type: string
  owner: PlayerIndex
  /** The centre of its base. */
  x: number
  y: number
  /**
   * The server put it here itself: there was no place left within `squadron_reach_mm` of its player's ships, and this
   * was the free one nearest to them.
   */
  nearest_free: boolean
}

/** The ship to place next: enough to draw its ghost and offer its speeds. */
export interface SetupNext {
  player: PlayerIndex
  /** Its place in that player's fleet. */
  index: number
  card_id: string
  /** The hull whose drawing it uses. */
  art: string
  /** The card's name. */
  name: string
  /** The name its player gave it; null when it has none. */
  given_name: string | null
  base_size: string
  base_mm: { width_mm: number; length_mm: number }
  speeds: number[]
  /**
   * Its shapes in the ship's own frame: millimetres, the origin at the centre of the base, +x toward
   * the ship's front, +y to its left. For a ship at `(x, y)` with heading `h` (anticlockwise from
   * +x) a point `(px, py)` of it is on the table at
   * `(x + px·cos h − py·sin h, y + px·sin h + py·cos h)`: turned by the heading, then moved. In SVG,
   * inside the table's group: `translate(x y) rotate(heading_deg)`.
   */
  local: ShipGeometry
}

/** The table during setup (`SetupState.to_json`). Nothing in it is hidden: both players see the same. */
export interface SetupView {
  play_area: { width_mm: number; depth_mm: number }
  /** Each player's deployment zone. */
  zones: Polygon[]
  obstacles: ObstacleShape[]
  ships: SetupShip[]
  squadrons: SetupSquadron[]
  first_player: PlayerIndex
  /**
   * Whose turn it is to place a ship or squadrons. Null only when everything is down and the game
   * could not be started (a fault of the server's, told with an `error` message): otherwise the
   * game begins with the last piece and no further `setup` message comes.
   */
  to_place: PlayerIndex | null
  /** What that player may put down now: one of them or either; empty when `to_place` is null. */
  may_place: ('ship' | 'squadron')[]
  /** The ship `to_place` may put down now; null when `may_place` has no `ship`. */
  next: SetupNext | null
  /** Card ids still to place, per player. */
  unplaced: string[][]
  /** The names of those ships, per player in the same order, empty for an unnamed ship. */
  unplaced_names: string[][]
  /** Card ids of the squadrons still to place, per player; they go down in any order. */
  unplaced_squadrons: string[][]
  /** Card ids of the squadrons that are not in the game, per player: the setup area had no free place for them. */
  left_out_squadrons: string[][]
  /** How far a squadron may start from a ship of its player's, from edge of base to edge of base. */
  squadron_reach_mm: number
  /** The radius of a squadron's base. */
  squadron_radius_mm: number
  done: boolean
}

// ---- game ----

export interface SceneShip extends ShipGeometry {
  uid: number
  owner: PlayerIndex
  /** The ship's card. */
  card_id: string
  /** The hull whose drawing it uses. */
  art: string
  /** The card's name. */
  name: string
  /** What to call the ship: the name its player gave it (`given_name`), or else its `class_title`. */
  title: string
  /** Its card's name, numbered when its fleet holds several of that card. */
  class_title: string
  /** The name its player gave it; null when it has none. */
  given_name: string | null
  /** Its place in its owner's fleet, from 1. */
  number: number
  /** From its card: the damage cards that destroy it, its command dials, each hull zone's most shields. */
  hull: number
  command: number
  max_shields: ByZone<number>
  pose: Pose
  speed: number
  shields: ByZone<number>
  /** Defense tokens: `[name, state]`. */
  tokens: [string, string][]
  /** The ship's command dials, top first; null when they are the opponent's (hidden). */
  dials: string[] | null
  dial_count: number
  /** The command of the dial the ship revealed when it was activated; null when none is showing. */
  revealed_dial: string | null
  command_tokens: string[]
  /** The commands the ship cannot resolve until it is rid of the raid token of each. */
  raid_tokens: string[]
  /** The names of its face-up damage cards, as the damage deck spells them (`structural_damage`). */
  faceup: string[]
  facedown_count: number
  destroyed: boolean
  activated: boolean
}

/** A squadron of the game, a destroyed one too. Everything about it is public. */
export interface SceneSquadron {
  /** No ship has the same. */
  uid: number
  owner: PlayerIndex
  card_id: string
  /** The type of squadron, which its drawing goes by. */
  type: string
  /** The card's name. */
  name: string
  /** Its place among its owner's squadrons, from 1. */
  number: number
  /** What to call it: its card's name, numbered when its owner has several of that card. */
  title: string
  /** The centre of its base, a circle of `radius`; all in millimetres. */
  centre: Point
  radius: number
  /**
   * The hull points it has left. 0 while `destroyed` is false is a real state: a squadron attacked it and it may
   * still answer with a counter; it is destroyed once that is over.
   */
  hull: number
  max_hull: number
  /** Defense tokens: `[name, state]`. */
  tokens: [string, string][]
  activated: boolean
  destroyed: boolean
  /** The enemy squadrons it is engaged with now, by uid. */
  engaged: number[]
}

/** What an open decision asks a spot for. */
export interface PendingSpot {
  squadron: number
  /** A move: how far its centre may go from where it is. Null for a placement. */
  reach_mm: number | null
  /** A placement: the ship that moved over it, which it is put down beside. Null for a move. */
  ship: number | null
}

/**
 * What an option is about (`armada/view/options.py`): never read it out of the label. Ships and squadrons are uids,
 * hull zones their names; `token_index` is an index into the defender's `tokens`, `die_index` into the attack's
 * `pool`, `card_index` into the ship's `faceup` (or its face-down cards), `obstacle` into the scene's
 * `obstacles`, `joint` counts the tool's joints from 0.
 */
export type OptionFields =
  | { kind: 'ship'; ship: number }
  | { kind: 'squadron'; squadron: number }
  /** A suggested spot for the centre of the squadron of `pending.spot`; the decision takes others too. */
  | { kind: 'spot'; x: number; y: number }
  /** What an activated squadron does next. */
  | { kind: 'move' | 'attack' }
  /** `range` (`close`, `medium`, `long`) only on the options of a `defending_zone` decision: how far that zone is. */
  | { kind: 'zone'; zone: string; range?: string }
  | { kind: 'token'; token_index: number }
  /** A die of that color, not yet rolled (removed from an obstructed attack). */
  | { kind: 'die'; color: string }
  | { kind: 'pool_die'; die_index: number }
  | { kind: 'color'; color: string }
  | { kind: 'joint'; joint: number }
  /** The clicks of each joint (positive turns left) and the tool's side. */
  | { kind: 'course'; clicks: number[]; side: string }
  | { kind: 'obstacle'; obstacle: number }
  | { kind: 'faceup'; card_index: number; card: string }
  | { kind: 'facedown'; card_index: number }
  | { kind: 'command'; command: string }
  /** The command token to discard for the raid token of that command. */
  | { kind: 'command_token'; command: string }
  /** `dial`, `token`, `both`, `not_now`: which half of a command to spend. */
  | { kind: 'choice'; choice: string }
  /** `standard` or `none`: the critical effect. */
  | { kind: 'effect'; effect: string }
  | { kind: 'speed'; speed: number }
  | { kind: 'amount'; amount: number }
  /** A line of a menu paid for with points: its cost and what it does. */
  | { kind: 'item'; cost: number; item: string }
  /** A rule that applies now (`command.navigate`), and the object it belongs to. */
  | { kind: 'entry'; entry: string; key: unknown[] }
  /** `pass`, `none`, `done`: say no; `value`: a payload the server has no fields for (read `payload`). */
  | { kind: 'pass' | 'none' | 'done' | 'value' }

export type DecisionOption = {
  /** What `answer {option}` takes. */
  index: number
  label: string
  /** The engine's own value for the option, tuples as lists; what it means is in the fields beside it. */
  payload: unknown
} & OptionFields

/** One die of an attack's pool, as it lies. */
export interface PoolDie {
  color: string
  /** The face showing, as the ruleset's dice name it (`hit_crit`). */
  face: string
  /** How many of each icon that face shows: `hit`, `crit`, `accuracy`. */
  icons: Record<string, number>
  /** Spent (an accuracy): it no longer counts and cannot be chosen. */
  spent: boolean
  /** It may not be modified (rerolled, removed). */
  locked: boolean
}

/**
 * The attack being resolved, under the engine's names (`armada.rules.attack.AttackState`). Public: both players
 * are sent the same. Ships and squadrons are uids; `spent_dice` and `locked` are indexes into `pool`, `locked_tokens` and
 * `spent_tokens` into the defender's `tokens`.
 */
export interface Attack {
  attacker: number
  /** Null when a squadron attacks. */
  attacking_zone: string | null
  defender: number
  /** Null when a squadron is attacked. */
  defending_zone: string | null
  /** The attack range band: `close`, `medium`, `long`. */
  range: string
  obstructed: boolean
  /**
   * `ship` (by a ship, on a ship or a squadron), `squadron` (by one), `snipe` (by one from farther away), and what the
   * defender of the attack before answers with: `salvo` (a ship), `counter` (a squadron).
   */
  kind: string
  /** Empty until the dice are rolled. */
  pool: PoolDie[]
  spent_dice: number[]
  locked: number[]
  /** The defender's tokens an accuracy locked: they cannot be spent in this attack. */
  locked_tokens: number[]
  /** The defender's tokens spent in this attack, in order; `spent_types` their names. */
  spent_tokens: number[]
  spent_types: string[]
  /** The critical effect the attacker chose (`standard`); null before the choice and when none is taken. */
  critical: string | null
  /** The critical effects the attacker cannot resolve in this attack (`standard`, after contain). */
  prevented_criticals: string[]
  /** The engine's damage total, once it has totaled it (defense tokens then change it); null before. */
  damage: number | null
  /** What the engine would total from the pool as it lies now: the hits and criticals of the dice not spent. */
  pool_damage: number
  /** Damage the defender sends to other hull zones' shields: `[zone, amount]`. */
  redirects: [string, number][]
}

export interface PendingDecision {
  type: 'decision'
  player: PlayerIndex
  kind: string
  prompt: string
  /** `[key, value]` pairs describing what the decision is about. */
  context: [string, unknown][]
  /** null when the decision is the opponent's and concealed from you. */
  options: DecisionOption[] | null
  hidden: boolean
  /** True when it is answered with the maneuver tool (`course`), not an option. */
  is_course: boolean
  /** The uid of the ship it concerns; null for a decision about no ship in particular (which ship to activate). */
  ship: number | null
  /** True when its options are only suggestions: any legal spot (`spot {x, y}`) answers it too. */
  open: boolean
  /** Of an open decision; null for any other. */
  spot: PendingSpot | null
}

/**
 * What the game waits on. Always a decision: the server takes the steps nobody chooses (dice, cards
 * drawn) itself before it sends a view, so a browser never sees one pending.
 */
export type Pending = PendingDecision

export interface SceneEvent {
  kind: string
  data: unknown
}

/** What the ruleset fixes for the whole game. */
export interface SceneRules {
  /** How many rounds the game lasts. */
  rounds: number
  /** The phases of a round, in order: the values `Scene.phase` takes while the game runs (it ends as `over`). */
  phases: string[]
  /** The hull zones in their cyclic order: each is adjacent to its neighbours. */
  hull_zones: string[]
}

/**
 * The measuring tools (`armada/data/measurements.toml`): lengths in millimetres (the table's unit), angles in
 * degrees.
 */
export interface Measures {
  /** The far end of each attack range band, measured from the attacking hull zone. */
  range_ruler: { close_mm: number; medium_mm: number; long_mm: number }
  /** The far end of distance 1, 2, ... */
  distance_band_end_mm: number[]
  maneuver_tool: {
    /** From the ship's guides to joint 1. */
    start_length_mm: number
    /** Joint 1 to 2, 2 to 3, ... */
    segment_lengths_mm: number[]
    segment_width_mm: number
    /** The yaw of one click. */
    click_deg: number
    /** How far behind the base's front edge the tool's guides sit. */
    notch_from_front_mm: number
    /** `after_joint`: the yaw at the last joint turns the ship; `before_joint`: it does not. */
    final_heading: string
  }
}

/** Whose defense token it is: a ship's or a squadron's. */
type TokenOwner = { ship: number; squadron?: undefined } | { squadron: number; ship?: undefined }

interface LogStamp {
  /** The round and phase it happened in. */
  round: number
  phase: string
}

/**
 * One line of the log (`armada/view/log.py`), as this player may know it. Ships and squadrons are uids (`ship`,
 * `squadron`, and `attacker` and `defender`, either), a squadron's hull zone is null, `token_index` an index into the
 * `tokens` of the ship or squadron, poses `[x mm, y mm, heading radians]`.
 */
export type LogEntry = LogStamp &
  (
    | { kind: 'round_started' | 'phase_started' }
    | { kind: 'ship_activated' | 'ship_destroyed'; ship: number }
    | { kind: 'dial_revealed' | 'command_resolved'; ship: number; command: string }
    /** A token lost over the ship's limit is `discarded`. */
    | { kind: 'command_token_gained' | 'command_token_spent' | 'command_token_discarded'; ship: number; command: string }
    /** `command` only for your own ships. */
    | { kind: 'dial_set'; ship: number; command?: string }
    | { kind: 'speed_changed'; ship: number; speed: number; was: number }
    | { kind: 'ship_moved'; ship: number; speed: number; from: Pose; to: Pose }
    | {
        kind: 'attack_declared'
        attacker: number
        attacking_zone: string | null
        defender: number
        defending_zone: string | null
        range: string
        obstructed: boolean
        /** As an attack's `kind`: `ship`, `squadron`, `snipe`, `salvo`, `counter`. */
        attack_kind: string
      }
    /** `dice_changed`: a die was added, rerolled or removed; `pool` is the whole pool after it. */
    | { kind: 'dice_rolled' | 'dice_changed'; attacker: number; pool: { color: string; face: string }[] }
    /** The defender's token the accuracy locks. */
    | { kind: 'accuracy_spent'; attacker: number; defender: number; token_index: number; token_type: string }
    /** `state`: what the token is now (`exhausted`, `discarded`). */
    | ({ kind: 'defense_token_spent' } & TokenOwner & { token_index: number; token_type: string; state: string })
    /** A defense token changed state other than by being spent in an attack (readied: `state` `ready`); `was` before. */
    | ({ kind: 'defense_token_changed' } & TokenOwner & {
          token_index: number
          token_type: string
          state: string
          was: string
        })
    /** `was`: the total before a defense token changed it. */
    | { kind: 'damage_totaled'; attacker: number; defender: number; damage: number; was?: number }
    /** `shields`: what the zone has left; `redirected`: an attack's damage sent to a zone other than the one attacked. */
    | {
        kind: 'shields_lost'
        ship: number
        zone: string
        amount: number
        shields: number
        attack: boolean
        redirected: boolean
      }
    | { kind: 'shields_gained'; ship: number; zone: string; amount: number; shields: number }
    | { kind: 'shields_moved'; ship: number; from_zone: string; to_zone: string; amount: number }
    /** `amount` damage cards; `zone` when they are an attack's damage on the hull zone attacked. */
    | { kind: 'hull_damaged'; ship: number; amount: number; attack: boolean; zone?: string }
    /** `card`: the name of a face-up card; a face-down one has none. */
    | { kind: 'damage_card_dealt' | 'damage_card_discarded'; ship: number; face: 'faceup' | 'facedown'; card?: string }
    /**
     * Closes every `attack_declared`, after that attack's damage lines. `damage`: shields and damage cards, or a
     * squadron's hull points, the defender lost to it (0 when it did nothing or was cancelled); `destroyed`: the
     * defender was destroyed. A squadron with no hull left that may still answer with a counter is not yet: its
     * `squadron_destroyed` follows the counter.
     */
    | {
        kind: 'attack_ended'
        attacker: number
        attacking_zone: string | null
        defender: number
        defending_zone: string | null
        damage: number
        destroyed: boolean
      }
    /** `by_command`: by a ship's squadron command, not in the squadron phase. */
    | { kind: 'squadron_activated'; squadron: number; by_command: boolean }
    /** `from` and `to` are the same when it stayed where it was. */
    | { kind: 'squadron_moved'; squadron: number; from: Point; to: Point }
    /** Put down beside `ship`, which moved over it. */
    | { kind: 'squadron_placed'; squadron: number; ship: number; to: Point }
    /** `hull`: the hull points it has left (0: it is about to be destroyed) or has again. */
    | { kind: 'squadron_damaged' | 'squadron_recovered'; squadron: number; amount: number; hull: number }
    /** `points`: what the opponent of `owner` scores. */
    | { kind: 'squadron_destroyed'; squadron: number; owner: PlayerIndex; points: number }
    /** The ship cannot resolve `command` until the raid token is cleared. */
    | { kind: 'raid_token_gained'; ship: number; command: string }
    | { kind: 'raid_tokens_cleared'; ship: number; commands: string[] }
    | { kind: 'pass_token_spent'; player: PlayerIndex }
    | { kind: 'score_changed'; player: PlayerIndex; score: number; was: number }
    /** The player's time ran out: what follows was answered for them. Told once per player and turn. */
    | { kind: 'time_ran_out'; player: PlayerIndex }
    | { kind: 'deck_reshuffled'; deck: number }
    /** An event of the engine the log has no fields for. */
    | { kind: 'event'; event: string; data: unknown }
  )

export interface GameResult {
  scores: number[]
  /** The rules always name a winner: there is no draw. */
  winner: PlayerIndex
  margin: number
}

/** The last course answered: where the tool put the ship against where it ended. */
export interface Trace {
  ship: number
  start: Polygon
  tool: Polygon[]
  planned: Polygon
  actual: Polygon
  differs: boolean
}

/** The table as one player sees it (`game_scene` with `table`). */
export interface Scene {
  game_over: boolean
  result: GameResult | null
  play_area: { width: number; depth: number }
  rules: SceneRules
  measures: Measures
  obstacles: ObstacleShape[]
  round: number
  phase: string
  first_player: PlayerIndex
  turn_player: PlayerIndex
  players: { index: PlayerIndex; score: number; pass_tokens: number }[]
  ships: SceneShip[]
  /** Empty in a game without squadrons. */
  squadrons: SceneSquadron[]
  /** The attack being resolved; null when there is none. */
  attack: Attack | null
  pending: Pending | null
  /** The engine's own events, positional; `GameView.log` tells the same and more, with names. */
  events: SceneEvent[]
  trace: Trace | null
}

/** Limits of the maneuver tool for the pending course decision. */
export interface CourseLimits {
  ship: number
  speed: number
  /** The most clicks each joint may take, either way. */
  max_clicks: number[]
  /** The sides of the ship the tool may sit on; empty at speed 0. */
  sides: string[]
}

/** One player's view of the game (`GameRoom.view`). */
export interface GameView {
  scene: Scene
  /**
   * As the server sends it: the lines of the log from line `log_from` on that this connection has not been sent
   * yet, oldest first, as this player may know it. The connection joins them (lib/connection.ts), so the
   * `game` store's view holds the whole log, with `log_from` 0.
   */
  log: LogEntry[]
  /** Where `log` starts in the whole log: 0 (a new connection, a new game) means `log` is all of it. */
  log_from: number
  /** The number of answers so far: send it back with an answer, so a stale one is told apart. */
  answered: number
  /** Who sits where: `human` or a bot's name, per player. */
  seats: string[]
  you: PlayerIndex
  /** Present only while the pending course decision is yours. */
  course?: CourseLimits
}

/**
 * The clocks of a game with a move timer (`MoveClock.to_json` in armada/web/clock.py). The server keeps the time
 * and moves for a person a moment after zero; the page counts down from the last message.
 */
export interface GameClock {
  /** A full clock: each person's time for a turn. */
  seconds: number
  /** The seconds each player has left in this turn, never below zero; null for a bot, which has no clock. */
  left: (number | null)[]
  /** The player whose clock runs; null while none does (a bot is to move). */
  running: PlayerIndex | null
}

/** Where the engine would leave the ship after a course: it may have been stopped short, or destroyed. */
export interface PreviewActual {
  base: Polygon
  destroyed: boolean
}

/**
 * What a setting of the maneuver tool would do (`moves.preview`).
 *
 * Legal: `reason` is null, `option_index` names the course among the decision's options, and `planned`, `tool`
 * and `actual` are all there. Not legal: `reason` says which rule it breaks, as a whole sentence to show as it
 * is (the one a refused `course` answer gets), `option_index` and `actual` are
 * null and `differs` is false; `planned` and `tool` are still there when the course can be drawn (too many
 * clicks, the tool over the ship's end position), and null and empty when it cannot (the wrong number of
 * joints, no course asked).
 */
export interface PreviewResult {
  legal: boolean
  reason: string | null
  option_index: number | null
  /** Where the tool alone would put the ship. */
  planned: Polygon | null
  /** One rectangle per segment of the tool; empty at speed 0 and when it cannot be drawn. */
  tool: Polygon[]
  /** Only when legal. */
  actual: PreviewActual | null
  /** Whether the engine leaves the ship somewhere other than `planned`. */
  differs: boolean
}

/**
 * A `preview` this page sent on the current connection, and what came of it. The server's answer names the
 * setting it is about (`clicks` and `side`, as asked), so an answer is only ever taken for that setting.
 */
export interface CoursePreview {
  clicks: number[]
  side: string | null
  /** The server's answer; null while it has not come. */
  result: PreviewResult | null
  /** The server would not check it (an `error` came in place of the answer): it is not asked again by itself. */
  refused: boolean
}

/**
 * What a spot would do for the squadron being moved or placed (`GameRoom.preview_spot`), for the player asked only.
 *
 * Not legal: `reason` says why, as a whole sentence to show as it is (the one a refused `spot` gets), and the lists
 * are empty.
 */
export interface SpotPreviewResult {
  legal: boolean
  reason: string | null
  /** The uids of the enemy squadrons it would be engaged with there. */
  engages: number[]
  /** The uids of the enemy squadrons and ships it could attack from there, if it attacked next. */
  attacks: number[]
}

/**
 * A `preview_spot` this page sent on the current connection, and what came of it. The server's answer names the spot
 * it is about, as asked, so an answer is only ever taken for that spot.
 */
export interface SpotPreview {
  x: number
  y: number
  /** The server's answer; null while it has not come. */
  result: SpotPreviewResult | null
  /** The server would not check it (an `error` came in place of the answer): it is not asked again by itself. */
  refused: boolean
}

// ---- summary ----

export interface UnitDamage {
  player: PlayerIndex
  uid: number
  /** The name its player gave the ship, or else its card's, numbered from the second one of that card on. */
  name: string
  damage: number
}

export interface ShipLost {
  player: PlayerIndex
  /** The ship, as `damage_by_unit` and the game's scenes name it. */
  uid: number
  name: string
  round: number
}

export interface DiceLuck {
  player: PlayerIndex
  actual: number
  expected: number
}

/**
 * The statistics of a finished game (`stats.summary`); lists "per player" are indexed by player.
 * The server works a summary out only once a game is over, so one always has a winner.
 */
export interface Summary {
  /** Always true in a `summary` message. */
  finished: boolean
  scores: number[]
  winner: PlayerIndex
  margin: number
  rounds: number
  /** Per player: points for destroyed enemy ships and squadrons, cumulative, one entry per round begun. */
  points_by_round: number[][]
  /** The ships, then the squadrons. */
  damage_by_unit: UnitDamage[]
  /** Per player: damage received that no attack did (obstacles, overlaps). */
  other_damage: number[]
  ships_lost: ShipLost[]
  /** Per player: how many squadrons they lost. Absent, like the next, in a summary saved before there were any. */
  squadrons_lost?: number[]
  /** Per player: what they scored for the enemy squadrons destroyed; their other points are for ships. */
  points_from_squadrons?: number[]
  /** Per player: damage their defense tokens stopped. */
  damage_stopped: number[]
  dice: DiceLuck[]
}

// ---- live messages ----

export type ServerMessage =
  | { type: 'lobby'; lobby: Lobby }
  | { type: 'setup'; setup: SetupView }
  | {
      type: 'game'
      view: GameView
      /** The move timer when the message was made; null when the game has none or is over. */
      clock: GameClock | null
    }
  | { type: 'summary'; summary: Summary }
  | { type: 'ended'; message: string }
  /** The bot at seat `player` is working out its answer. */
  | { type: 'thinking'; player: PlayerIndex }
  /** The answer to a `preview`, naming the setting asked about. */
  | { type: 'preview'; clicks: number[]; side: string | null; result: PreviewResult }
  /** The answer to a `preview_spot`, naming the spot asked about. */
  | { type: 'preview_spot'; x: number; y: number; result: SpotPreviewResult }
  | { type: 'error'; message: string }

/** The server message of one `type`. */
export type ServerMessageOf<T extends ServerMessage['type']> = Extract<ServerMessage, { type: T }>

export type ClientMessage =
  | { type: 'set_bot'; seat: PlayerIndex; bot: string; faction: string }
  /**
   * `cards`: the ships. `names`: one for each ship, empty for an unnamed one; left out, no ship has a
   * name. `squadrons`: left out, the fleet has none.
   */
  | { type: 'fleet'; faction: string; cards: string[]; names?: string[]; squadrons?: string[] }
  | { type: 'ready'; ready: boolean }
  /** Host only. */
  | { type: 'remove_player'; seat: PlayerIndex }
  | { type: 'place'; x: number; y: number; heading_deg: number; speed: number }
  /** One of your squadrons, with the centre of its base at `(x, y)`. */
  | { type: 'place_squadron'; card: string; x: number; y: number }
  /** The rest of your turn: a ship, or squadrons. */
  | { type: 'auto_place' }
  | { type: 'answer'; option: number; answered: number }
  | { type: 'course'; clicks: number[]; side: string | null; answered: number }
  /** Where the squadron asked about goes, when `pending.open`: the centre of its base, anywhere legal. */
  | { type: 'spot'; x: number; y: number; answered: number }
  | { type: 'preview'; clicks: number[]; side: string | null }
  | { type: 'preview_spot'; x: number; y: number }
  | { type: 'rematch' }

export type ConnectionStatus = 'connecting' | 'open' | 'closed'

// ---- the replay of a finished game (`POST /api/replay`: armada/web/replay.py) ----

/** A ship of a replay's `open` scene: nothing is hidden after the game, so `dials` is never null. */
export interface ReplayShip extends Omit<SceneShip, 'dials'> {
  dials: string[]
  /** The names of its face-down damage cards. */
  facedown: string[]
}

/** A step nobody chose: dice rolled, a card drawn. A live view never rests on one; a replay shows every step. */
export interface PendingChance {
  type: 'chance'
  kind: string
}

/**
 * The position at one step of a replay as the player who asked saw it then: the other side's dials
 * and face-down cards hidden, as on their live table, and a decision of theirs that was hidden
 * without its options. Unlike a live scene's, its `events` are only the ones this step's answer
 * logged (the log is not sent again with every step).
 */
export interface ReplayScene extends Omit<Scene, 'pending'> {
  pending: PendingDecision | PendingChance | null
}

/** The true position at one step of a replay: both sides' dials and face-down cards. */
export interface OpenReplayScene extends Omit<ReplayScene, 'ships'> {
  ships: ReplayShip[]
}

/**
 * What was answered to reach a step of a replay: the `index` of the option chosen among the
 * `pending.options` of the step before (its `open` scene's; its `scene`'s too, unless the decision
 * was hidden from the reader). Null for the first step, after a chance step, and when the answer was a
 * free spot (the step's `spot`). (The first two are
 * in the example tests/web/test_replay_route.py makes, `testing/replay.ts`; the examples of
 * tests/web/test_fixtures.py are of the live messages.)
 */
export type ReplayAnswer = number | null

export interface ReplayStep {
  /** The step from the reader's side: what the replay shows first. */
  scene: ReplayScene
  /** The same step with nothing hidden, shown when the reader asks (the game is over). */
  open: OpenReplayScene
  answer: ReplayAnswer
  /** The free spot a squadron was sent to by this step's answer; null when the answer was a listed option. */
  spot: Point | null
  /**
   * The log lines this step added, for the player who asked: the ones the live table gave them for the same
   * step. The first step holds the opening lines; all the steps' lines together are that player's whole log.
   */
  log: LogEntry[]
}

/** A finished game, step by step: one step for its start and one after every answer. */
export interface Replay {
  /** The seat of the player who asked: the table is turned their way. */
  you: PlayerIndex
  /** Who sat where: `human` or a bot's name, per player. */
  seats: string[]
  steps: ReplayStep[]
}
