/** For tests of decision controls: the props a control gets, from a real view of the game. */
import { vi } from 'vitest'

import type { DecisionProps } from '../lib/decisions'
import type { DecisionOption, GameView, PendingDecision } from '../lib/types'
import type { Speaker } from '../lib/wording'

const NAMES = ['Ada', 'Grace']

/** The reader is "You"; the players are Ada (seat 0) and Grace (seat 1). */
export function speakerOf(you: number | null): Speaker {
  return { you, names: NAMES.map((name, index) => (index === you ? 'You' : name)) }
}

/**
 * An option written by hand. The server also says what an option is about (`payload` and its fields); a test of
 * how options are listed and answered does not read that, so it is the kind with no fields.
 */
export function option(index: number, label: string): DecisionOption {
  return { index, label, payload: label, kind: 'value' }
}

/** The view with another pending decision, to be read by the player who decides it. */
export function withDecision(view: GameView, decision: Partial<PendingDecision> & { kind: string }): GameView {
  const pending: PendingDecision = {
    type: 'decision', player: view.you, prompt: decision.kind, context: [], options: [], hidden: false,
    is_course: false, ship: null, ...decision,
  }
  return { ...view, you: pending.player, scene: { ...view.scene, pending } }
}

/** The view as its pending decision's own player reads it (a test may only have the opponent's copy). */
export function asDecider(view: GameView): GameView {
  const pending = view.scene.pending
  return pending?.type === 'decision' ? { ...view, you: pending.player } : view
}

export function propsFor(view: GameView, over: Partial<DecisionProps> = {}): DecisionProps {
  const decision = view.scene.pending
  if (decision?.type !== 'decision') throw new Error('the view has no pending decision')
  return {
    view, decision, who: speakerOf(view.you), catalog: null, busy: false, selected: null,
    select: vi.fn(), answer: vi.fn(), course: vi.fn(), ...over,
  }
}
