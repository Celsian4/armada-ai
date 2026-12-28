<!--
  The defender's defense tokens, for the two decisions about them in an attack: `spend_accuracy`
  (the attacker locks a token with an accuracy) and `spend_defense_token` (the defender spends
  one). Every token of the defending ship or squadron is shown as a round token with its own icon, its
  name and its state in words (ready, exhausted; locked by an accuracy or spent in this attack); the ones
  the engine offers carry the button that answers with that option. Whatever else the engine
  offers (done) is a button under them. Pointing at a token's button marks the defending hull
  zone (or squadron) on the table, as every option that refers to one does.

  Which tokens may be chosen is the engine's word (the options): nothing is worked out here from
  the states.
-->
<script lang="ts" module>
  /** Each defense token's icon (original drawings), in a box from -10 to 10. A token not drawn shows its initial. */
  const ICONS: Record<string, string> = {
    brace: 'M-3 -7 H-7 V7 H-3 M3 -7 H7 V7 H3 M-4 0 H4',
    redirect: 'M-7 4 A7 7 0 0 1 7 4 M7 4 L2.5 2.5 M7 4 L8.5 -0.5',
    evade: 'M-8 4 L-4 -4 L0 4 L4 -4 L8 4',
    salvo: 'M6 7 V-1 A6 6 0 0 0 -6 -1 V6 M-9 3 L-6 6.5 L-3 3',
    contain: 'M0 -8 L7 -4 V2 C7 6 3 8 0 9 C-3 8 -7 6 -7 2 V-4 Z',
    scatter: 'M0 -8 V-3 M0 3 V8 M-8 0 H-3 M3 0 H8 M-5.5 -5.5 L-2.5 -2.5 M2.5 2.5 L5.5 5.5 M5.5 -5.5 L2.5 -2.5 M-2.5 2.5 L-5.5 5.5',
  }
  const DONE_KINDS = new Set(['done', 'pass', 'none'])
</script>

<script lang="ts">
  import { type DecisionProps, optionTarget } from '../lib/decisions'
  import type { DecisionOption } from '../lib/types'
  import { Button } from '../lib/ui'
  import { decisionTitle, optionLabels, plain, shipOf } from '../lib/wording'

  let { view, decision, who, busy, answer, highlight }: DecisionProps = $props()

  const wording = $derived({ scene: view.scene, who })
  const attack = $derived(view.scene.attack)
  const defenderId = $derived.by(() => {
    const named = decision.context.find(([key]) => key === 'defender')?.[1]
    return typeof named === 'number' ? named : (attack?.defender ?? null)
  })
  const defender = $derived(
    view.scene.ships.find((ship) => ship.uid === defenderId) ??
      view.scene.squadrons.find((squadron) => squadron.uid === defenderId) ??
      null,
  )
  const locking = $derived(decision.kind === 'spend_accuracy')
  const options = $derived(decision.options ?? [])
  const labels = $derived(optionLabels(decision, wording))

  const offered = (index: number) => options.some((option) => option.kind === 'token' && option.token_index === index)
  /** What a token's button says: told apart by place when two tokens of a name are offered. */
  function tokenWords(name: string, index: number): string {
    const same = (defender?.tokens ?? []).flatMap(([other], at) => (other === name && offered(at) ? [at] : []))
    const words = locking ? `Lock the ${plain(name)} token` : `Spend the ${plain(name)} token`
    return same.length > 1 ? `${words} (${same.indexOf(index) + 1})` : words
  }

  const tokens = $derived(
    (defender?.tokens ?? []).map(([name, state], index) => {
      const option = options.find((one) => one.kind === 'token' && one.token_index === index) ?? null
      const notes = [
        plain(state),
        ...(attack?.locked_tokens.includes(index) ? ['locked by accuracy'] : []),
        ...(attack?.spent_tokens.includes(index) ? ['spent in this attack'] : []),
      ]
      return { index, name, state, option, notes, words: tokenWords(name, index) }
    }),
  )
  /** The engine's other options: done, and any it may add. */
  const others = $derived(
    options.flatMap((option, place) => (option.kind === 'token' ? [] : [{ option, label: otherWords(option, labels[place]) }])),
  )
  function otherWords(option: DecisionOption, label: string): string {
    if (!DONE_KINDS.has(option.kind)) return label
    const already = (locking ? attack?.locked_tokens.length : attack?.spent_tokens.length) ?? 0
    if (locking) return already ? 'Lock no more tokens' : 'Lock no token'
    return already ? 'Spend no more tokens' : 'Spend no token'
  }

  const choose = (index: number) => {
    if (!busy) answer(index)
  }
  const point = (option: DecisionOption | null) => {
    const target = option ? optionTarget(decision, option, view.scene) : null
    if (target) highlight(target)
  }
  const unpoint = (option: DecisionOption | null) => {
    if (option && optionTarget(decision, option, view.scene)) highlight(null)
  }
</script>

<div class="tokens">
  <h2>{decisionTitle(decision, wording)}</h2>
  {#if defender}
    <p class="small muted">
      {locking
        ? `Each accuracy you spend locks one of the defense tokens of ${shipOf(wording, defender.uid)}: it cannot be spent against this attack.`
        : `The defense tokens of ${shipOf(wording, defender.uid)}: spend one against this attack, or none.`}
    </p>
    <ul class="row" aria-label="Defense tokens of {shipOf(wording, defender.uid)}">
      {#each tokens as token (token.index)}
        <li class={['token', `state-${token.state}`, { offered: token.option }]} data-token={token.name} data-token-index={token.index}>
          <svg class="disc" viewBox="-12 -12 24 24" aria-hidden="true" focusable="false">
            <circle class="rim" r="11" />
            {#if ICONS[token.name]}
              <path class="icon" d={ICONS[token.name]} />
            {:else}
              <text class="initial">{plain(token.name).slice(0, 1).toUpperCase()}</text>
            {/if}
          </svg>
          <span class="about">
            <span class="name">{plain(token.name)}</span>
            <span class="small muted">{token.notes.join(', ')}</span>
          </span>
          {#if token.option}
            <Button
              size="small"
              disabled={busy}
              data-option={token.option.index}
              aria-label={token.words}
              onclick={() => token.option && choose(token.option.index)}
              onpointerenter={() => point(token.option)}
              onpointerleave={() => unpoint(token.option)}
              onfocus={() => point(token.option)}
              onblur={() => unpoint(token.option)}
            >
              {locking ? 'Lock' : 'Spend'}
            </Button>
          {/if}
        </li>
      {/each}
    </ul>
  {/if}
  <div class="others">
    {#each others as { option, label } (option.index)}
      <Button size="small" variant={defender ? 'quiet' : 'secondary'} disabled={busy} data-option={option.index} onclick={() => choose(option.index)}>
        {label}
      </Button>
    {/each}
    {#if !defender}
      <!-- No defender in the view: each token option in the engine's words. -->
      {#each options as option, place (option.index)}
        {#if option.kind === 'token'}
          <Button size="small" disabled={busy} data-option={option.index} onclick={() => choose(option.index)}>{labels[place]}</Button>
        {/if}
      {/each}
    {/if}
  </div>
</div>

<style>
  .tokens {
    display: grid;
    gap: var(--space-3);
  }

  h2 {
    font-size: var(--text-md);
  }

  .small {
    font-size: var(--text-sm);
  }

  .row {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-2) var(--space-4);
    margin: 0;
    padding: 0;
    list-style: none;
  }

  /* A token's disc beside its name and state, the button under them. */
  .token {
    display: grid;
    grid-template-columns: auto 1fr;
    align-content: start;
    gap: var(--space-1) var(--space-2);
    min-width: var(--stat-width);
  }

  .token > :global(.button) {
    grid-column: 1 / -1;
  }

  .about {
    display: grid;
    align-content: center;
  }

  .disc {
    width: var(--token-size);
    height: var(--token-size);
  }

  .rim {
    fill: var(--color-dial);
    stroke: var(--color-line-strong);
    stroke-width: var(--token-line);
  }

  .offered .rim {
    stroke: var(--color-accent);
  }

  .icon {
    fill: none;
    stroke: var(--color-text);
    stroke-width: var(--token-line);
    stroke-linecap: round;
    stroke-linejoin: round;
  }

  .initial {
    fill: var(--color-text);
    font-family: var(--font-display);
    font-size: var(--text-sm);
    text-anchor: middle;
    dominant-baseline: central;
  }

  /* An exhausted token lies turned over: its back, dimmed. The word says it too. */
  .state-exhausted .rim {
    fill: var(--color-dial-back);
    stroke-dasharray: var(--table-dash);
  }

  .state-exhausted .icon,
  .state-discarded .disc {
    opacity: var(--opacity-disabled);
  }

  .name {
    font-family: var(--font-display);
    font-size: var(--text-sm);
  }

  .others {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-2);
  }
</style>
