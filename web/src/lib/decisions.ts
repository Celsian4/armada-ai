/**
 * Which control answers which decision.
 *
 * The server's pending decision has a `kind`. A kind listed in `CONTROLS` gets its own control;
 * every other kind (also one the engine gains tomorrow) gets `DecisionPanel`, which lists the
 * engine's options as buttons, so the whole game is always playable.
 *
 * To give a kind a control of its own: write a component that takes `DecisionProps` and add one
 * line to `CONTROLS`.
 *
 * What an option or a whole decision points at on the table is told here too (`optionTarget`,
 * `decisionShip`), from the option's own fields and the decision's `context`: never from a label.
 */
import type { Component } from 'svelte'

import ActivateShip from '../components/ActivateShip.svelte'
import CommandDial from '../components/CommandDial.svelte'
import DecisionPanel from '../components/DecisionPanel.svelte'
import DefenseTokens from '../components/DefenseTokens.svelte'
import ManeuverTool from '../components/ManeuverTool.svelte'
import PickSquadron from '../components/PickSquadron.svelte'
import SpeedDial from '../components/SpeedDial.svelte'
import SquadronAction from '../components/SquadronAction.svelte'
import SquadronMove from '../components/SquadronMove.svelte'
import YawControl from '../components/YawControl.svelte'
import type { SpotTool } from './spotTool.svelte'
import { inside } from './table'
import type { CoursePreview, DecisionOption, GameView, PendingDecision, Point, Scene, SceneSquadron } from './types'
import type { Speaker } from './wording'

/** What every decision control is given. The decision is the reader's own and not concealed. */
export interface DecisionProps {
  /** The reader's view of the game; `view.scene.pending` is `decision`. */
  view: GameView
  decision: PendingDecision
  who: Speaker
  /**
   * True while nothing may be answered: an answer is on its way, the page is not connected, or the
   * control has only just come up (the screen's lockout against a double click: config.ts
   * `DECISION_LOCKOUT_MS`). Disable what answers; `answer` and `course` do nothing meanwhile anyway.
   */
  busy: boolean
  /** The ship chosen on the table and in the tabs (its uid), and how to choose another. */
  selected: number | null
  select: (uid: number) => void
  /**
   * Point at a ship (and a hull zone of it) or a squadron on the table, or at nothing (null): it is outlined there
   * and shown in its panel for as long. Call it while an option is under the pointer or has
   * focus (`optionTarget` says what an option points at), and with null when it no longer is.
   */
  highlight: (target: TableTarget | null) => void
  /** Answer with one of `decision.options` by its `index`. The view's `answered` count is added for you. */
  answer: (option: number) => void
  /** Answer a course decision with the maneuver tool's setting. */
  course: (clicks: number[], side: string | null) => void
  /**
   * Ask the server where a setting of the maneuver tool would take the ship (a `preview` message;
   * no answer). False when it could not be sent. The answer comes as `previewed`, and the screen draws it on the table.
   */
  preview: (clicks: number[], side: string | null) => boolean
  /** The last `preview` sent for this decision and what came of it (lib/connection.ts); null when there is none. */
  previewed: CoursePreview | null
  /** The spot being set for a squadron that moves or is placed (lib/spotTool.svelte.ts); null for other decisions. */
  spot: SpotTool | null
}

export type DecisionControl = Component<DecisionProps>

const CONTROLS: Record<string, DecisionControl> = {
  set_dial: CommandDial,
  activate_ship: ActivateShip,
  course: ManeuverTool,
  change_speed: SpeedDial,
  add_yaw: YawControl,
  spend_accuracy: DefenseTokens,
  spend_defense_token: DefenseTokens,
  activate_squadron: PickSquadron,
  command_squadron: PickSquadron,
  overlapped_squadron: PickSquadron,
  squadron_action: SquadronAction,
  squadron_move: SquadronMove,
  place_squadron: SquadronMove,
}

/** The control for a decision of this kind. */
export function controlFor(kind: string): DecisionControl {
  return Object.hasOwn(CONTROLS, kind) ? CONTROLS[kind] : DecisionPanel
}

/** Whether the kind has a control of its own (for tests and reports). */
export function hasOwnControl(kind: string): boolean {
  return Object.hasOwn(CONTROLS, kind)
}

// ---- what a decision points at on the table ----

/** A ship and perhaps one of its hull zones, or a squadron, to show on the table. */
export type TableTarget =
  | { ship: number; zone: string | null; squadron?: undefined }
  | { squadron: number; ship?: undefined; zone?: undefined }

const contextOf = (decision: PendingDecision, key: string): unknown => decision.context.find(([name]) => name === key)?.[1]
const shipIn = (decision: PendingDecision, key: string): number | null => {
  const uid = contextOf(decision, key)
  return typeof uid === 'number' ? uid : null
}

/** What an option is read against: the attack, and the squadrons, whose uids no ship has. */
type OnTable = Pick<Scene, 'attack'> & Partial<Pick<Scene, 'squadrons'>>

const isSquadron = (squadrons: SceneSquadron[] | undefined, uid: number) =>
  squadrons?.some((one) => one.uid === uid) ?? false

/**
 * The ship (and hull zone) or squadron an option refers to, from the option's fields: a ship or squadron option is
 * that one; "move" is the squadron that would move; a hull zone is a zone of the defender when the decision
 * chooses where to hit, otherwise of
 * the ship the decision is about; a defense token is the defender's. Null for every other option.
 */
export function optionTarget(decision: PendingDecision, option: DecisionOption, scene: OnTable): TableTarget | null {
  if (option.kind === 'squadron') return { squadron: option.squadron }
  if (option.kind === 'move') {
    const squadron = shipIn(decision, 'squadron')
    return squadron === null ? null : { squadron }
  }
  if (option.kind === 'ship') return { ship: option.ship, zone: null }
  if (option.kind === 'zone') {
    const ship =
      decision.kind === 'defending_zone'
        ? shipIn(decision, 'defender')
        : (decision.ship ?? shipIn(decision, 'ship') ?? shipIn(decision, 'attacker'))
    return ship === null ? null : { ship, zone: option.zone }
  }
  if (option.kind === 'token' && scene.attack) {
    const { defender, defending_zone: zone } = scene.attack
    return isSquadron(scene.squadrons, defender) ? { squadron: defender } : { ship: defender, zone }
  }
  return null
}

/** The ship or squadron a decision is about and what it is to the decision, for the panel. */
export type DecisionShip = ({ ship: number; squadron?: undefined } | { squadron: number; ship?: undefined }) & {
  /**
   * `defender`: the one being attacked; `target`: one that may be attacked (the first offered); `subject`: the one
   * that acts.
   */
  role: 'defender' | 'target' | 'subject'
}

/** The decisions that ask which of several to take next: they are about none in particular. */
const CHOOSES_ONE = new Set(['activate_ship', 'activate_squadron'])

/**
 * The ship or squadron to look at while a decision is pending. An attack is decided with the defender in
 * sight (its shields, its tokens), whoever decides: the defender named in the context; before one
 * is chosen (`attack_target`), the first one offered. Otherwise the one that acts. Null when the
 * decision is about none in particular (which ship to activate).
 */
export function decisionShip(decision: PendingDecision, squadrons: SceneSquadron[] = []): DecisionShip | null {
  const as = (uid: number, role: DecisionShip['role']): DecisionShip =>
    isSquadron(squadrons, uid) ? { squadron: uid, role } : { ship: uid, role }
  const defender = shipIn(decision, 'defender')
  if (defender !== null) return as(defender, 'defender')
  if (CHOOSES_ONE.has(decision.kind)) return subjectOf(null)
  for (const option of decision.options ?? []) {
    if (option.kind === 'ship') return { ship: option.ship, role: 'target' }
    if (option.kind === 'squadron' && decision.kind === 'attack_target')
      return { squadron: option.squadron, role: 'target' }
  }
  return subjectOf(shipIn(decision, 'squadron'))

  function subjectOf(squadron: number | null): DecisionShip | null {
    const subject = squadron ?? decision.ship ?? shipIn(decision, 'ship') ?? shipIn(decision, 'attacker')
    return subject === null ? null : as(subject, 'subject')
  }
}

/**
 * The option a click on the table chooses: the one option that points at this ship or squadron and, when the
 * option is a hull zone, at the hull zone of that ship the click is in (`point`, in table
 * coordinates; null when the screen could not tell where on the ship it was). Null when no option
 * or more than one fits: the click then only chooses the ship to look at, and the panel's buttons
 * remain the way to answer.
 */
export function optionAt(
  decision: PendingDecision,
  scene: OnTable & Pick<Scene, 'ships'>,
  uid: number,
  point: Point | null,
): number | null {
  const ship = scene.ships.find((one) => one.uid === uid)
  const zone = point && ship ? (ship.zones.find(([, outline]) => inside(point, outline))?.[0] ?? null) : null
  const fits = (decision.options ?? []).filter((option) => {
    const target = optionTarget(decision, option, scene)
    if (!target) return false
    if (target.squadron !== undefined) return target.squadron === uid
    return target.ship === uid && (target.zone === null || target.zone === zone)
  })
  return fits.length === 1 ? fits[0].index : null
}
