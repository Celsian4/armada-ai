<!--
  Setting a command dial, as at the table: a round dial under a cover plate with one window. The
  disc carries one face per command the engine offers (the decision's options, in the server's
  order) and turns to bring the chosen face under the window; "Lock in dial" answers with that
  option's index. Nothing is sent before that.

  Three ways to turn it, each complete: the turn buttons (one face at a time, round and round),
  the list of commands (real radio buttons: the arrow keys move the choice), and a click on the
  dial itself (one face on). The disc turns the short way and keeps count of whole turns, so it
  never spins back the long way round; with reduced motion it simply shows the new face.

  Under it lies the ship's stack as it will be: the dials already set (the server's list, the next
  to be revealed first) and the new one at the bottom.
-->
<script lang="ts">
  import { DIAL_ART, TURN_ARROW, commandFace, dialFacePath, dialWindowPath, ringPath } from '../lib/commands'
  import type { DecisionProps } from '../lib/decisions'
  import { Button } from '../lib/ui'
  import { decisionTitle, shipTitle } from '../lib/wording'
  import DialStack from './DialStack.svelte'

  let { view, decision, who, catalog, busy, answer }: DecisionProps = $props()

  const wording = $derived({ scene: view.scene, who })
  const faces = $derived((decision.options ?? []).map((option) => ({ option, ...commandFace(option.label) })))
  const count = $derived(faces.length)
  /** The angle between two faces of the disc, in degrees. */
  const step = $derived(count ? 360 / count : 0)

  /** How many faces the disc has been turned on from its first (it may be more than one whole turn, or negative). */
  let turns = $state(0)
  const position = $derived(count ? ((turns % count) + count) % count : 0)
  const chosen = $derived(faces[position] ?? null)

  /** Turn to a face by the shorter way round. */
  function turnTo(target: number): void {
    let by = (((target - position) % count) + count) % count
    if (by > count / 2) by -= count
    turns += by
  }

  const ship = $derived(decision.ship === null ? null : (view.scene.ships.find((one) => one.uid === decision.ship) ?? null))
  /** How many dials this ship's stack holds when full: its command value, which only the catalog says. */
  const full = $derived(ship ? (catalog?.cards.find((card) => card.id === ship.card_id)?.command ?? null) : null)

  // ---- the drawing (lib/commands.ts holds its measures) ----
  const art = DIAL_ART
  const iconScale = $derived(Math.min(art.icon.scale, (art.icon.scale * art.iconFaces) / Math.max(count, 1)))
  const windowPath = $derived(dialWindowPath(step))
  const facePath = $derived(dialFacePath(step))
  const uid = $props.id()
</script>

<div class="set-dial">
  <div class="head">
    <h2>{decisionTitle(decision, wording)}</h2>
    {#if ship}
      <p class="small muted">
        For {shipTitle(view.scene, ship.uid)}{#if full !== null && ship.dial_count < full}: dial {ship.dial_count + 1} of {full}{/if}.
      </p>
    {/if}
  </div>

  <div class="work">
    <div class="dial-column">
      <!-- A pointer's shortcut for "next command"; the buttons under it and the list beside it do the same. -->
      <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
      <div class="dial" onclick={() => !busy && count && (turns += 1)}>
        <svg viewBox="{-art.box} {-art.box} {2 * art.box} {2 * art.box}" aria-hidden="true" focusable="false">
          <circle class="rim" r={art.rim} />
          <g class="disc" data-dial-disc data-face={position} style:--turn="{-turns * step}deg">
            <circle class="plate" r={art.plate} />
            <circle class="grip" r={art.grip} />
            {#each faces as face, index (face.option.index)}
              <g transform="rotate({index * step})">
                <line class="spoke" transform="rotate({step / 2})" y1={-art.spoke.from} y2={-art.spoke.to} />
                <path class="face-plate" d={facePath} />
                <g data-dial-face={face.id} transform="translate(0 {-art.icon.radius}) scale({iconScale})">
                  <path class="icon" d={face.icon} />
                </g>
              </g>
            {/each}
          </g>
          <!-- The cover plate: everything but the window. -->
          <path class="cover" fill-rule="evenodd" d="{ringPath(art.cover)} {windowPath}" />
          <circle class="cover-edge" r={art.cover} />
          <path class="window" d={windowPath} />
          <circle class="hub" r={art.hub} />
          <path class="pointer" d={art.pointer} />
        </svg>
      </div>
      <div class="turning">
        <Button size="small" aria-label="Turn dial to the previous command" disabled={busy || count < 2} onclick={() => (turns -= 1)}>
          <svg class="arrow" viewBox="-12 -12 24 24" aria-hidden="true" focusable="false"><path d={TURN_ARROW} transform="scale(-1 1)" /></svg>
        </Button>
        <Button size="small" aria-label="Turn dial to the next command" disabled={busy || count < 2} onclick={() => (turns += 1)}>
          <svg class="arrow" viewBox="-12 -12 24 24" aria-hidden="true" focusable="false"><path d={TURN_ARROW} /></svg>
        </Button>
      </div>
    </div>

    <fieldset class="faces" disabled={busy}>
      <legend class="label">Command in the window</legend>
      {#each faces as face, index (face.option.index)}
        <label class={['face', { on: index === position }]}>
          <input
            type="radio"
            class="visually-hidden"
            name="dial-{uid}"
            value={face.id}
            checked={index === position}
            onchange={() => turnTo(index)}
          />
          <svg viewBox="-16 -16 32 32" aria-hidden="true" focusable="false"><path class="icon" d={face.icon} /></svg>
          <span>{face.label}</span>
        </label>
      {/each}
    </fieldset>
  </div>

  {#if ship && chosen}
    <div class="stack">
      <span class="label">Dial stack, next to be revealed first. Your opponent sees them face down.</span>
      <DialStack dials={ship.dials ?? []} count={ship.dial_count} incoming={chosen.id} />
    </div>
  {/if}

  <Button variant="primary" disabled={busy || !chosen} onclick={() => chosen && answer(chosen.option.index)}>Lock in dial</Button>
</div>

<style>
  .set-dial {
    display: grid;
    gap: var(--space-3);
  }

  h2 {
    font-size: var(--text-md);
  }

  .small {
    font-size: var(--text-sm);
  }

  .work {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-4);
  }

  .dial-column {
    display: grid;
    justify-items: center;
    gap: var(--space-2);
  }

  .dial {
    width: var(--dial-size);
    height: var(--dial-size);
    cursor: pointer;
  }

  .dial svg {
    display: block;
    width: 100%;
    height: 100%;
  }

  .turning {
    display: flex;
    gap: var(--space-2);
  }

  .arrow {
    width: var(--text-lg);
    height: var(--text-lg);
    fill: none;
    stroke: currentcolor;
    stroke-width: var(--dial-icon-width);
    stroke-linecap: round;
    stroke-linejoin: round;
  }

  /* ---- the dial's drawing ---- */
  .rim {
    fill: var(--color-ground);
    stroke: var(--color-line-strong);
    stroke-width: var(--dial-line-width);
  }

  .disc {
    transform: rotate(var(--turn));
    transition: transform var(--motion-duration-slow) var(--ease-in-out);
  }

  .plate {
    fill: var(--color-dial);
  }

  /* The milled edge you turn it by. */
  .grip {
    fill: none;
    stroke: var(--color-line-strong);
    stroke-width: var(--dial-grip-width);
    stroke-dasharray: var(--dial-grip-dash);
  }

  /* The printed face of each command: the one under the window shows bright, the others dimly through the cover. */
  .face-plate {
    fill: var(--color-panel);
    stroke: var(--color-line-strong);
    stroke-width: var(--dial-face-line);
  }

  .spoke {
    stroke: var(--color-line);
    stroke-width: var(--dial-line-width);
  }

  .icon {
    fill: none;
    stroke: var(--color-text);
    stroke-width: var(--dial-icon-width);
    stroke-linecap: round;
    stroke-linejoin: round;
  }

  .cover {
    fill: var(--color-ground);
    fill-opacity: var(--dial-cover-opacity);
  }

  .cover-edge {
    fill: none;
    stroke: var(--color-line-strong);
    stroke-width: var(--dial-line-width);
  }

  .window {
    fill: none;
    stroke: var(--color-accent);
    stroke-width: var(--dial-window-line);
    stroke-linejoin: round;
  }

  .hub {
    fill: var(--color-panel);
    stroke: var(--color-line-strong);
    stroke-width: var(--dial-line-width);
  }

  .pointer {
    fill: var(--color-accent);
  }

  /* ---- the list of commands ---- */
  .faces {
    display: grid;
    flex: 1 1 var(--stat-width);
    gap: var(--space-1);
    min-width: 0;
    margin: 0;
    padding: 0;
    border: 0;
  }

  .faces legend {
    margin-bottom: var(--space-1);
    padding: 0;
  }

  .face {
    display: flex;
    align-items: center;
    gap: var(--space-2);
    min-height: var(--control-height-small);
    padding: 0 var(--space-2);
    border: var(--border-width) solid var(--color-line);
    color: var(--color-text-muted);
    font-size: var(--text-sm);
    cursor: pointer;
  }

  .face svg {
    flex: none;
    width: var(--text-lg);
    height: var(--text-lg);
  }

  .face .icon {
    stroke: currentcolor;
  }

  .face.on {
    border-color: var(--color-accent);
    background: var(--color-dial);
    color: var(--color-text);
  }

  .face:hover {
    color: var(--color-text);
  }

  .face:has(:focus-visible) {
    outline: var(--focus-ring-width) solid var(--focus-ring-color);
    outline-offset: var(--focus-ring-offset);
  }

  .faces:disabled .face {
    cursor: not-allowed;
    opacity: var(--opacity-disabled);
  }

  .stack {
    display: grid;
    gap: var(--space-2);
  }
</style>
