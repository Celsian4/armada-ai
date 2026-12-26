<!--
  Setting a command dial, as at the table: a round dial under a cover plate with one window. The
  disc carries one face per command the engine offers (the decision's options, in the server's
  order) and turns to bring the chosen face under the window; "Lock in dial" answers with that
  option's index. Nothing is sent before that.

  The dial starts with no command chosen: the window shows the gap before the first face, "Lock in
  dial" is off and a line says to choose. So a stray click on "Lock in dial" (the second click of a
  double click that answered the last decision) can never lock a command nobody picked.

  Three ways to turn it, each complete: the turn buttons (one face at a time, round and round),
  the list of commands (real radio buttons: the arrow keys move the choice), and a click on the
  dial itself (one face on). "Next" turns the disc clockwise, as its arrow shows, "previous" the
  other way. The disc turns the short way and keeps count of whole turns, so it never spins back
  the long way round; with reduced motion it simply shows the new face.

  Under it lies the ship's stack as it will be: the dials already set (the server's list, the next
  to be revealed first) and the new one at the bottom.
-->
<script lang="ts">
  import { TEXT } from '../config'
  import { DIAL_ART, TURN_ARROW, commandFace, dialFacePath, dialWindowPath, ringPath } from '../lib/commands'
  import type { DecisionProps } from '../lib/decisions'
  import { Button } from '../lib/ui'
  import { decisionTitle, shipTitle } from '../lib/wording'
  import DialStack from './DialStack.svelte'

  let { view, decision, who, busy, answer }: DecisionProps = $props()

  const wording = $derived({ scene: view.scene, who })
  /** A face per option; its command is the option's own field (the label only when a newer server sends another kind). */
  const faces = $derived(
    (decision.options ?? []).map((option) => ({ option, ...commandFace(option.kind === 'command' ? option.command : option.label) })),
  )
  const count = $derived(faces.length)
  /** The angle between two faces of the disc, in degrees. */
  const step = $derived(count ? 360 / count : 0)

  /**
   * How many faces the disc has been turned on from its first (it may be more than one whole turn,
   * or negative); null until the player has turned it: no command is chosen yet.
   */
  let turns = $state<number | null>(null)
  const position = $derived(turns === null || !count ? null : ((turns % count) + count) % count)
  const chosen = $derived(position === null ? null : (faces[position] ?? null))
  /**
   * The disc's turn in degrees, clockwise. The faces are printed anticlockwise round the disc, so
   * turning it clockwise brings the next one under the window. Before anything is chosen it rests
   * half a face short of the first: the window shows the gap between two faces.
   */
  const turnDeg = $derived(turns === null ? -step / 2 : turns * step)

  /** One face on (`by` 1) or back (-1); from the rest position, to the first face or the last. */
  function turnBy(by: 1 | -1): void {
    if (!count) return
    turns = turns === null ? (by === 1 ? 0 : -1) : turns + by
  }

  /** Turn to a face by the shorter way round. */
  function turnTo(target: number): void {
    if (position === null || turns === null) {
      turns = target > count / 2 ? target - count : target
      return
    }
    let by = (((target - position) % count) + count) % count
    if (by > count / 2) by -= count
    turns += by
  }

  const ship = $derived(decision.ship === null ? null : (view.scene.ships.find((one) => one.uid === decision.ship) ?? null))
  /** How many dials this ship's stack holds when full: its command value (the scene's). */
  const full = $derived(ship && typeof ship.command === 'number' ? ship.command : null)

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
      <div class="dial" onclick={() => !busy && turnBy(1)}>
        <svg viewBox="{-art.box} {-art.box} {2 * art.box} {2 * art.box}" aria-hidden="true" focusable="false">
          <circle class="rim" r={art.rim} />
          <g class="disc" data-dial-disc data-face={position ?? ''} style:--turn="{turnDeg}deg">
            <circle class="plate" r={art.plate} />
            <circle class="grip" r={art.grip} />
            {#each faces as face, index (face.option.index)}
              <g transform="rotate({-index * step})">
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
      <!-- Each arrow is drawn the way its button turns the disc: previous anticlockwise, next clockwise. -->
      <div class="turning">
        <Button size="small" aria-label="Turn dial to the previous command" disabled={busy || count < 2} onclick={() => turnBy(-1)}>
          <svg class="arrow" viewBox="-12 -12 24 24" aria-hidden="true" focusable="false" data-turn="anticlockwise"><path d={TURN_ARROW} transform="scale(-1 1)" /></svg>
        </Button>
        <Button size="small" aria-label="Turn dial to the next command" disabled={busy || count < 2} onclick={() => turnBy(1)}>
          <svg class="arrow" viewBox="-12 -12 24 24" aria-hidden="true" focusable="false" data-turn="clockwise"><path d={TURN_ARROW} /></svg>
        </Button>
      </div>
    </div>

    <fieldset class="faces" disabled={busy}>
      <legend class="label">Commands</legend>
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

  <!-- What "Lock in dial" would lock, in words, whatever ship (or none) the dial is for. -->
  <p class={['window-line', { unset: !chosen }]} data-in-window>
    {#if chosen}
      <span class="muted">Command in the window:</span> <strong>{chosen.label}</strong>
    {:else}
      {TEXT.chooseCommand}
    {/if}
  </p>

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
    /* The commands' own words stay whole; only a ship's name may break within a word (the table's `.turn`). */
    overflow-wrap: normal;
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

  .window-line {
    font-size: var(--text-sm);
  }

  .window-line.unset {
    color: var(--color-accent);
  }

  .stack {
    display: grid;
    gap: var(--space-2);
  }
</style>
