/**
 * The shapes of everything the server sends and takes. The server is the truth: these mirror
 * armada/web/app.py (HTTP), armada/web/hub.py (live messages), `Lobby.to_json`, `SetupState.to_json`,
 * `CardInfo.to_json`, `GameRoom.view` with `game_scene`, `moves.preview`/`course_limits` and `stats.summary`.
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

/** `GET /api/options`: what a new game can be set to. */
export interface Options {
  rulesets: RulesetOption[]
  default_ruleset: string
  /** By ruleset id: the sides a player can choose under those rules. */
  factions: Record<string, FactionOption[]>
  defaults: OptionDefaults
  points: { presets: number[]; min: number; max: number }
  play_areas: { presets: PlayAreaPreset[]; custom: { min_in: number; max_in: number } }
  bots: BotOption[]
  name_max_chars: number
  passcode_length: number
  passcode_alphabet: string
}

/** One card a fleet can hold (`CardInfo.to_json`). */
export interface CardInfo {
  id: string
  name: string
  kind: 'ship' | 'squadron'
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
  dice_colors: string[]
}

export interface FleetRules {
  one_faction: boolean
  factions: string[]
}

/** `GET /api/catalog`. */
export interface Catalog {
  cards: CardInfo[]
  /** By ruleset id. */
  fleet_rules: Record<string, FleetRules>
}

/** A preset's name, or `[width, length]` in inches for a custom table. */
export type PlayAreaChoice = string | [number, number]

export interface Settings {
  ruleset: string
  points_limit: number
  play_area: PlayAreaChoice
}

/** What `POST /api/lobbies` takes: without a ruleset the server uses its default. */
export type NewSettings = Omit<Settings, 'ruleset'> & { ruleset?: string }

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
  is_bot: boolean
  /** The bot's name (see `BotOption`), or null for a person or an empty seat. */
  bot: string | null
  /** Empty until a side is chosen. */
  faction: string
  ready: boolean
  /** Number of ship cards in the fleet (known even when the fleet itself is hidden). */
  ships: number
  points: number
  /** Card ids. Absent for the opponent's seat while fleets are being built. */
  fleet?: string[]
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


export interface ObstacleShape {
  name: string
  kind: string
  pieces: Polygon[]
  /** `[centre, radius]` for a round obstacle. */
  circle: [Point, number] | null
}

export interface SetupShip {
  card_id: string
  name: string
  owner: PlayerIndex
  x: number
  y: number
  heading_deg: number
  speed: number
  base: Polygon
}

/** The ship to place next: enough to draw its ghost and offer its speeds. */
export interface SetupNext {
  player: PlayerIndex
  /** Its place in that player's fleet. */
  index: number
  card_id: string
  name: string
  base_size: string
  base_mm: { width_mm: number; length_mm: number }
  speeds: number[]
}

/** The table during setup (`SetupState.to_json`). Nothing in it is hidden: both players see the same. */
export interface SetupView {
  play_area: { width_mm: number; depth_mm: number }
  /** Each player's deployment zone. */
  zones: Polygon[]
  obstacles: ObstacleShape[]
  ships: SetupShip[]
  first_player: PlayerIndex
  to_place: PlayerIndex | null
  next: SetupNext | null
  /** Card ids still to place, per player. */
  unplaced: string[][]
  done: boolean
}

// ---- game ----

export interface SceneShip {
  uid: number
  owner: PlayerIndex
  card_id: string
  name: string
  pose: Pose
  speed: number
  shields: ByZone<number>
  /** Defense tokens: `[name, state]`. */
  tokens: [string, string][]
  /** The ship's command dials, top first; null when they are the opponent's (hidden). */
  dials: string[] | null
  dial_count: number
  revealed_dial: string | null
  command_tokens: string[]
  faceup: string[]
  facedown_count: number
  destroyed: boolean
  activated: boolean
  base: Polygon
  zones: ByZone<Polygon>
  arcs: ByZone<Polygon>
  targeting: ByZone<Point>
}

export interface DecisionOption {
  /** What `answer {option}` takes. */
  index: number
  label: string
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
  /** The uid of the ship it concerns, when there is one. */
  ship: number | null
}

export interface PendingChance {
  type: 'chance'
  kind: string
}

export type Pending = PendingDecision | PendingChance

export interface SceneEvent {
  kind: string
  data: unknown
}

export interface GameResult {
  scores: number[]
  winner: PlayerIndex | null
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

/** The table as one player sees it (`game_scene`). */
export interface Scene {
  game_over: boolean
  result: GameResult | null
  play_area: { width: number; depth: number }
  obstacles: ObstacleShape[]
  round: number
  phase: string
  first_player: PlayerIndex
  turn_player: PlayerIndex | null
  players: { index: PlayerIndex; score: number; pass_tokens: number }[]
  ships: SceneShip[]
  pending: Pending | null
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
  /** The number of answers so far: send it back with an answer, so a stale one is told apart. */
  answered: number
  /** Who sits where: `human` or a bot's name, per player. */
  seats: string[]
  you: PlayerIndex
  /** Present only while the pending course decision is yours. */
  course?: CourseLimits | null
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
 * and `actual` are all there. Not legal: `reason` says which rule it breaks, `option_index` and `actual` are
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

// ---- summary ----

export interface UnitDamage {
  player: PlayerIndex
  uid: number
  name: string
  damage: number
}

export interface ShipLost {
  player: PlayerIndex
  name: string
  round: number
}

export interface DiceLuck {
  player: PlayerIndex
  actual: number
  expected: number
}

/** The statistics of a game (`stats.summary`); lists "per player" are indexed by player. */
export interface Summary {
  /** False for a game that did not reach its end: then `winner` and `margin` are null. */
  finished: boolean
  scores: number[]
  winner: PlayerIndex | null
  margin: number | null
  rounds: number
  /** Per player: points for destroyed enemy ships, cumulative, one entry per round begun. */
  points_by_round: number[][]
  damage_by_unit: UnitDamage[]
  /** Per player: damage received that no ship's attack did (obstacles, overlaps). */
  other_damage: number[]
  ships_lost: ShipLost[]
  /** Per player: damage their defense tokens stopped. */
  damage_stopped: number[]
  dice: DiceLuck[]
}

// ---- live messages ----

export type ServerMessage =
  | { type: 'lobby'; lobby: Lobby }
  | { type: 'setup'; setup: SetupView }
  | { type: 'game'; view: GameView }
  | { type: 'summary'; summary: Summary }
  | { type: 'ended'; message: string }
  | { type: 'thinking'; player: PlayerIndex | null }
  | { type: 'preview'; result: PreviewResult }
  | { type: 'error'; message: string }

/** The server message of one `type`. */
export type ServerMessageOf<T extends ServerMessage['type']> = Extract<ServerMessage, { type: T }>

export type ClientMessage =
  | { type: 'set_bot'; seat: PlayerIndex; bot: string; faction: string }
  | { type: 'fleet'; faction: string; cards: string[] }
  | { type: 'ready'; ready: boolean }
  /** Host only. */
  | { type: 'remove_player'; seat: PlayerIndex }
  | { type: 'place'; x: number; y: number; heading_deg: number; speed: number }
  | { type: 'auto_place' }
  | { type: 'answer'; option: number; answered: number }
  | { type: 'course'; clicks: number[]; side: string | null; answered: number }
  | { type: 'preview'; clicks: number[]; side: string | null }
  | { type: 'rematch' }

export type ConnectionStatus = 'connecting' | 'open' | 'closed'
