/** For tests of decision controls: the props a control gets, from a real view of the game. */
import { vi } from 'vitest'

import type { DecisionProps } from '../lib/decisions'
import type { DecisionOption, GameView, OptionFields, PendingDecision } from '../lib/types'
import type { Speaker } from '../lib/wording'

const NAMES = ['Ada', 'Grace']

/** The reader is "You"; the players are Ada (seat 0) and Grace (seat 1). */
export function speakerOf(you: number | null): Speaker {
  return { you, names: NAMES.map((name, index) => (index === you ? 'You' : name)) }
}

/**
 * An option written by hand. The server also says what an option is about (`payload` and named fields:
 * `OptionFields`); pass them as `fields` when the test is about what the option means. Without them it is the
 * kind with no fields, which the page words by the engine's label.
 */
export function option(index: number, label: string, fields: OptionFields = { kind: 'value' }): DecisionOption {
  return { index, label, payload: label, ...fields }
}

/** The view with another pending decision, to be read by the player who decides it. */
export function withDecision(view: GameView, decision: Partial<PendingDecision> & { kind: string }): GameView {
  const pending: PendingDecision = {
    type: 'decision', player: view.you, prompt: decision.kind, context: [], options: [], hidden: false,
    is_course: false, ship: null, open: false, spot: null, ...decision,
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
    view, decision, who: speakerOf(view.you), busy: false, selected: null,
    select: vi.fn(), highlight: vi.fn(), answer: vi.fn(), course: vi.fn(), preview: vi.fn(), previewed: null,
    spot: null, ...over,
  }
}
