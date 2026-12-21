<!--
  The speed dial, for a `change_speed` decision (a navigate command): a round gauge with the
  speeds from 0 to the fastest the decision offers around it and a needle on the speed chosen,
  turned with Slower and Faster or by picking a speed in the list under it (real radio buttons, so
  the arrow keys turn it too). Only the speeds the engine offers can be chosen; the others are
  printed dim. It starts at the ship's speed now when that is offered, so the button reads "Keep
  speed N"; "Set speed N" answers with that option's index.

  The needle turns with the theme's duration, so with reduced motion it simply stands at the new
  speed. Slower and Faster are marked `aria-disabled` at the ends (they keep the focus).
-->
<script lang="ts" module>
  /** Where speed 0 and the fastest speed sit on the gauge, in degrees clockwise from straight up. */
  const SWEEP = { from: -135, to: 135 } as const
  /** The gauge's drawing: radius of its face, of the ring of numbers, and the needle's length. */
  const GAUGE = { face: 56, numbers: 40, needle: 28, hub: 7, box: 60 } as const
</script>

<script lang="ts">
  import { untrack } from 'svelte'

  import type { DecisionProps } from '../lib/decisions'
  import type { DecisionOption } from '../lib/types'
  import { Button, ChoicePills } from '../lib/ui'
  import { decisionTitle, sentence, shipOf } from '../lib/wording'
  import OptionList from './OptionList.svelte'

  let { view, decision, who, busy, answer, highlight }: DecisionProps = $props()

  const wording = $derived({ scene: view.scene, who })
  type SpeedOption = Extract<DecisionOption, { kind: 'speed' }>
  /** The speeds offered, slowest first. */
  const speeds = $derived(
    (decision.options ?? []).filter((option): option is SpeedOption => option.kind === 'speed').sort((a, b) => a.speed - b.speed),
  )
  const ship = $derived(view.scene.ships.find((one) => one.uid === decision.ship) ?? null)
  const now = $derived(ship?.speed ?? null)
  const fastest = $derived(Math.max(0, ...speeds.map((option) => option.speed), now ?? 0))

  /** The option chosen, by its index (as a string, for the radio buttons). */
  let chosen = $state(untrack(() => String(speeds.find((option) => option.speed === now)?.index ?? '')))
  const picked = $derived(speeds.find((option) => String(option.index) === chosen) ?? null)
  const place = $derived(picked ? speeds.indexOf(picked) : -1)

  function step(by: number): void {
    const next = speeds[place === -1 ? (by > 0 ? 0 : speeds.length - 1) : place + by]
    if (next) chosen = String(next.index)
  }
  const closed = (by: number) => place !== -1 && !speeds[place + by]

  const angleOf = (speed: number) => SWEEP.from + ((SWEEP.to - SWEEP.from) * speed) / Math.max(1, fastest)
  const ticks = $derived(
    Array.from({ length: fastest + 1 }, (_, speed) => {
      const turn = (angleOf(speed) * Math.PI) / 180
      return {
        speed,
        x: GAUGE.numbers * Math.sin(turn),
        y: -GAUGE.numbers * Math.cos(turn),
        offered: speeds.some((option) => option.speed === speed),
        now: speed === now,
      }
    }),
  )
  const needleSpeed = $derived(picked?.speed ?? now ?? 0)
  const choices = $derived(speeds.map((option) => ({ value: String(option.index), label: `Speed ${option.speed}` })))
  const uid = $props.id()

  function set(): void {
    if (busy || !picked) return
    answer(picked.index)
  }
</script>

<div class="speed">
  <h2>{decisionTitle(decision, wording)}</h2>
  {#if speeds.length === 0}
    <OptionList {view} {decision} {who} {busy} {answer} {highlight} />
  {:else}
    {#if ship}<p class="small muted">{sentence(shipOf(wording, ship.uid))} is at speed {now}.</p>{/if}
    <div class="dial-row">
      <svg class="gauge" viewBox="{-GAUGE.box} {-GAUGE.box} {2 * GAUGE.box} {2 * GAUGE.box}" aria-hidden="true" focusable="false">
        <circle class="face" r={GAUGE.face} />
        {#each ticks as tick (tick.speed)}
          <text class={['number', { offered: tick.offered, chosen: tick.speed === needleSpeed }]} x={tick.x} y={tick.y}>{tick.speed}</text>
        {/each}
        <g class="needle" data-needle data-speed={needleSpeed} style:--needle-turn="{angleOf(needleSpeed)}deg">
          <path d="M-3 0 L0 {-GAUGE.needle} L3 0 Z" />
        </g>
        <circle class="hub" r={GAUGE.hub} />
      </svg>
      <div class="steps">
        <button type="button" class="step" aria-label="Slower" aria-disabled={closed(-1)} onclick={() => step(-1)}><span aria-hidden="true">−</span></button>
        <button type="button" class="step" aria-label="Faster" aria-disabled={closed(1)} onclick={() => step(1)}><span aria-hidden="true">+</span></button>
      </div>
    </div>
    <ChoicePills legend="New speed" name="{uid}-speed" {choices} bind:value={chosen} />
    <Button variant="primary" disabled={busy || !picked} onclick={set}>
      {!picked ? 'Choose a speed' : picked.speed === now ? `Keep speed ${picked.speed}` : `Set speed ${picked.speed}`}
    </Button>
  {/if}
</div>

<style>
  .speed {
    display: grid;
    gap: var(--space-3);
  }

  h2 {
    font-size: var(--text-md);
  }

  .small {
    font-size: var(--text-sm);
  }

  .dial-row {
    display: flex;
    align-items: center;
    gap: var(--space-4);
  }

  .gauge {
    flex: none;
    width: var(--speed-dial-size);
    height: var(--speed-dial-size);
  }

  .face {
    fill: var(--color-ground);
    stroke: var(--color-line-strong);
    stroke-width: var(--dial-line-width);
  }

  .number {
    fill: var(--color-text-muted);
    font-family: var(--font-display);
    font-size: var(--text-xs);
    text-anchor: middle;
    dominant-baseline: central;
    opacity: var(--opacity-disabled);
  }

  .number.offered {
    opacity: 1;
    fill: var(--color-text);
  }

  .number.chosen {
    fill: var(--color-accent);
    font-weight: var(--weight-display-strong);
  }

  .needle {
    fill: var(--color-accent);
    transform: rotate(var(--needle-turn));
    transition: transform var(--motion-duration-slow) var(--ease-in-out);
  }

  .hub {
    fill: var(--color-dial);
    stroke: var(--color-accent);
    stroke-width: var(--dial-face-line);
  }

  .steps {
    display: flex;
    gap: var(--space-2);
  }

  .step {
    width: var(--control-height);
    height: var(--control-height);
    border: var(--border-width) solid var(--color-line-strong);
    background: var(--color-panel);
    color: var(--color-text);
    font-family: var(--font-display);
    font-size: var(--text-lg);
    cursor: pointer;
  }

  .step:hover:not([aria-disabled='true']) {
    border-color: var(--color-text);
    background: var(--color-panel-raised);
  }

  .step[aria-disabled='true'] {
    cursor: not-allowed;
    opacity: var(--opacity-disabled);
  }
</style>
