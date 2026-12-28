<!--
  Where a squadron goes: its move (`squadron_move`), or its place beside the ship that moved onto it
  (`place_squadron`). The ghost, its reach and the suggested spots are drawn on the table (SpotOverlay), where it can be
  dragged or a spot clicked; this is the same with buttons and keys, and in words: what the server says of the spot, the
  suggested spots one after the other, and what answers. All of it is one tool, `spot` (lib/spotTool.svelte.ts).

  The arrow keys and Escape work wherever in here the focus is, as they do on the table.

  What is in reach from a spot is said as just that: in the Squadron phase a squadron moves or attacks, so it is no
  promise of an attack after this move.
-->
<script lang="ts">
  import { COARSE_POINTER_QUERY, SPOT_STEPS, TEXT } from '../config'
  import type { DecisionProps } from '../lib/decisions'
  import { mediaQuery } from '../lib/media.svelte'
  import { Button } from '../lib/ui'
  import { decisionTitle, shipTitle } from '../lib/wording'
  import OptionList from './OptionList.svelte'

  let { view, decision, who, busy, answer, highlight, spot }: DecisionProps = $props()

  const wording = $derived({ scene: view.scene, who })
  const uid = $props.id()

  /** How it is set, by a finger or with a mouse and keyboard. */
  const finger = mediaQuery(COARSE_POINTER_QUERY)
  const help = $derived.by(() => {
    if (finger.matches) return spot?.ship ? TEXT.setPlacementTouch : TEXT.setMoveTouch
    return `${spot?.ship ? TEXT.setPlacement : TEXT.setMove} ${TEXT.setSpotKeys}`
  })

  const ARROWS = [
    { name: 'Move the ghost up', sign: '↑', where: 'up', right: 0, up: 1 },
    { name: 'Move the ghost left', sign: '←', where: 'left', right: -1, up: 0 },
    { name: 'Move the ghost down', sign: '↓', where: 'down', right: 0, up: -1 },
    { name: 'Move the ghost right', sign: '→', where: 'right', right: 1, up: 0 },
  ] as const

  const named = (uids: number[]) => uids.map((one) => shipTitle(view.scene, one)).join(', ')

  const line = $derived.by(() => {
    if (!spot) return { text: '', refused: false }
    const { verdict, asking } = spot
    if (asking === 'given_up') {
      const no = spot.ship ? TEXT.spotUncheckedPlacement : TEXT.spotUncheckedMove
      return { text: spot.suggested === null ? no : TEXT.spotSuggested, refused: false }
    }
    if (!verdict) return { text: asking === 'asked' ? TEXT.checkingSpot : TEXT.spotNotChecked, refused: false }
    if (!verdict.legal) return { text: verdict.reason ?? TEXT.spotRefused, refused: true }
    const { engages, attacks } = verdict
    const engaged = engages.length ? `Engaged there with ${named(engages)}.` : 'Engaged there with no squadron.'
    const reached = attacks.length ? `In reach from there: ${named(attacks)}.` : 'No enemy in reach from there.'
    return { text: `${engaged} ${reached}`, refused: false }
  })
  const state = $derived.by(() => {
    if (spot?.verdict) return spot.verdict.legal ? 'legal' : 'illegal'
    return spot?.asking === 'given_up' ? 'unchecked' : 'checking'
  })

  const suggestedWords = $derived.by(() => {
    const count = spot?.suggestions.length ?? 0
    if (spot && spot.suggested !== null) return `Suggested spot ${spot.suggested + 1} of ${count}`
    return count === 1 ? '1 suggested spot' : `${count} suggested spots`
  })
</script>

{#if spot}
  <!-- svelte-ignore a11y_no_noninteractive_element_interactions (keys for the controls in it, each a button too) -->
  <div class="spot" role="group" aria-labelledby="{uid}-title" onkeydown={(event) => spot.keyed(event, false)}>
    <h2 id="{uid}-title">{decisionTitle(decision, wording)}</h2>
    <p class="small muted">{help}</p>

    <p class={['small', 'line', { refused: line.refused }]} role="status" data-spot-verdict={state}>{line.text}</p>

    <div class="steering">
      <div class="arrows" role="group" aria-label="Move the ghost">
        {#each ARROWS as arrow (arrow.where)}
          <span class={arrow.where}>
            <Button
              size="small"
              aria-label={arrow.name}
              title={arrow.name}
              aria-disabled={busy}
              onclick={() => spot.nudge(arrow.right * SPOT_STEPS.nudgeMm, arrow.up * SPOT_STEPS.nudgeMm)}
            >
              <span aria-hidden="true">{arrow.sign}</span>
            </Button>
          </span>
        {/each}
      </div>
      {#if spot.suggestions.length}
        <div class="suggested" role="group" aria-label="Suggested spots">
          <output class="small" aria-live="polite" data-suggested={spot.suggested}>{suggestedWords}</output>
          <span class="pair">
            {#each [{ word: 'Previous', by: -1 }, { word: 'Next', by: 1 }] as const as { word, by } (by)}
              <Button
                size="small"
                aria-label="{word} suggested spot"
                aria-disabled={busy}
                onclick={() => spot.step(by)}
              >
                {word}
              </Button>
            {/each}
          </span>
        </div>
      {/if}
    </div>

    <div class="answers">
      <!-- Never `disabled`: that would drop the focus, and with it the arrow keys, at the first step of the ghost. -->
      <Button variant="primary" aria-disabled={!spot.ready} onclick={spot.confirm}>
        {spot.ship ? 'Confirm placement' : 'Confirm move'}
      </Button>
      {#if !spot.ship}<Button disabled={busy} onclick={spot.stay}>Stay</Button>{/if}
      <Button variant="quiet" size="small" aria-disabled={busy || spot.atStart} onclick={spot.back}>
        Put the ghost back
      </Button>
    </div>
  </div>
{:else}
  <!-- The view does not name the squadron: the engine's own list of spots still answers. -->
  <h2>{decisionTitle(decision, wording)}</h2>
  <OptionList {view} {decision} {who} {busy} {answer} {highlight} />
{/if}

<style>
  .spot {
    display: grid;
    gap: var(--space-3);
  }

  h2 {
    font-size: var(--text-md);
  }

  .small {
    font-size: var(--text-sm);
  }

  .line.refused {
    color: var(--color-alert);
    font-weight: var(--weight-body-strong);
  }

  .steering {
    display: flex;
    flex-wrap: wrap;
    align-items: end;
    gap: var(--space-4);
  }

  /* The four arrows as on a keyboard: up over down, left and right beside them. */
  .arrows {
    display: grid;
    grid-template-areas:
      '. up .'
      'left down right';
    gap: var(--space-1);
  }

  .arrows :global(.button) {
    min-width: var(--height);
  }

  .up {
    grid-area: up;
  }

  .left {
    grid-area: left;
  }

  .down {
    grid-area: down;
  }

  .right {
    grid-area: right;
  }

  .suggested {
    display: grid;
    gap: var(--space-1);
  }

  .pair,
  .answers {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-2);
  }

  .spot :global(.button[aria-disabled='true']) {
    opacity: var(--opacity-disabled);
    cursor: default;
  }

  @media (pointer: coarse) {
    .spot :global(.button.small) {
      --height: var(--control-height);
    }
  }
</style>
