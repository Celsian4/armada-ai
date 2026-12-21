/**
 * Which control answers which decision.
 *
 * The server's pending decision has a `kind`. A kind listed in `CONTROLS` gets its own control;
 * every other kind (also one the engine gains tomorrow) gets `DecisionPanel`, which lists the
 * engine's options as buttons, so the whole game is always playable.
 *
 * To give a kind a control of its own: write a component that takes `DecisionProps` and add one
 * line to `CONTROLS`.
 */
import type { Component } from 'svelte'

import ActivateShip from '../components/ActivateShip.svelte'
import CommandDial from '../components/CommandDial.svelte'
import CourseStopgap from '../components/CourseStopgap.svelte'
import DecisionPanel from '../components/DecisionPanel.svelte'
import type { Catalog, GameView, PendingDecision } from './types'
import type { Speaker } from './wording'

/** What every decision control is given. The decision is the reader's own and not concealed. */
export interface DecisionProps {
  /** The reader's view of the game; `view.scene.pending` is `decision`. */
  view: GameView
  decision: PendingDecision
  who: Speaker
  /** The card catalog, once loaded: what the scene does not say of a ship (hull, command value). */
  catalog: Catalog | null
  /** True while an answer is on its way or the page is not connected: disable what answers. */
  busy: boolean
  /** The ship chosen on the table and in the tabs (its uid), and how to choose another. */
  selected: number | null
  select: (uid: number) => void
  /** Answer with one of `decision.options` by its `index`. The view's `answered` count is added for you. */
  answer: (option: number) => void
  /** Answer a course decision with the maneuver tool's setting. */
  course: (clicks: number[], side: string | null) => void
}

export type DecisionControl = Component<DecisionProps>

const CONTROLS: Record<string, DecisionControl> = {
  set_dial: CommandDial,
  activate_ship: ActivateShip,
  course: CourseStopgap, // Task 17 replaces this with the maneuver tool
}

/** The control for a decision of this kind. */
export function controlFor(kind: string): DecisionControl {
  return Object.hasOwn(CONTROLS, kind) ? CONTROLS[kind] : DecisionPanel
}

/** Whether the kind has a control of its own (for tests and reports). */
export function hasOwnControl(kind: string): boolean {
  return Object.hasOwn(CONTROLS, kind)
}
