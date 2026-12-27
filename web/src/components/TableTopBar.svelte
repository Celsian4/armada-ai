<!--
  The game table's top row: the screen's heading and the round ("Round 2 of 6": how many rounds
  there are is the game's own, `scene.rules.rounds`), the phases of the round, whose decision it
  is, the clocks of the move timer (when the game has one), the score, the connection, and the way out.

  "Leave game" asks first while the game is still being played, in the row itself (no browser
  dialog): "Stay" has the focus, so a stray Enter keeps the player at the table. Once the game is
  over there is nothing to lose and it leaves at once.
-->
<script lang="ts">
  import { type ComponentProps, tick } from 'svelte'
  import type { Readable } from 'svelte/store'

  import type { TablePlayer } from '../lib/table'
  import type { ConnectionStatus as Status, PlayerIndex, Scene } from '../lib/types'
  import { Button, ConnectionStatus } from '../lib/ui'
  import MoveClock from './MoveClock.svelte'
  import PhaseTracker from './PhaseTracker.svelte'
  import SideMark from './SideMark.svelte'

  interface Props {
    /** The game as the reader sees it; null before the first view. */
    scene: Scene | null
    /** By player index: names (the reader is "You") and colours. */
    players: TablePlayer[]
    /** Who the game waits for, in words; null when for nobody (the game is over, or no view yet). */
    turnOf: { player: PlayerIndex; text: string } | null
    /** The move timer's clocks as they stand now; null in a game without one. */
    clocks: Omit<ComponentProps<typeof MoveClock>, 'players' | 'stacked'> | null
    status: Readable<Status>
    /** The screen is in its one-column layout (a narrow window): the row may wrap. */
    stacked?: boolean
    onleave: () => void
  }

  let { scene, players, turnOf, clocks, status, stacked = false, onleave }: Props = $props()

  const playing = $derived(scene !== null && !scene.game_over)
  let asking = $state(false)
  let question = $state<HTMLElement>()
  let leaveButton = $state<HTMLElement>()

  async function askOrLeave(): Promise<void> {
    if (!playing) return onleave()
    asking = true
    await tick()
    question?.querySelector<HTMLElement>('[data-stay]')?.focus()
  }

  async function stay(): Promise<void> {
    asking = false
    await tick()
    leaveButton?.querySelector<HTMLElement>('button')?.focus()
  }
</script>

<header class={['top', { stacked }]}>
  <div class="title">
    <h1 class="label">Game table</h1>
    <p class="round" data-round>
      Round <span class="number">{scene?.round ?? '–'}</span>{#if scene?.rules?.rounds}{' '}<span class="of">of <span class="number">{scene.rules.rounds}</span></span>{/if}
    </p>
  </div>
  <PhaseTracker phases={scene?.rules?.phases ?? []} phase={scene?.phase ?? ''} over={scene?.game_over ?? false} />
  <span class="gap"></span>
  {#if turnOf}
    <span class="whose"><SideMark player={turnOf.player} tone={players[turnOf.player]?.tone ?? 'plain'} /><span class="text">{turnOf.text}</span></span>
  {/if}
  {#if clocks}<MoveClock {...clocks} {players} {stacked} />{/if}
  {#if scene}
    <span class="score">
      <span class="muted">Score</span>
      {#each scene.players as player, index (player.index)}
        {#if index}<span class="muted" aria-hidden="true">–</span>{/if}
        <span><span class="visually-hidden">{players[player.index]?.name}: </span><span class="number">{player.score}</span></span>
      {/each}
    </span>
  {/if}
  <ConnectionStatus {status} />
  {#if asking}
    <span class="leave" role="group" aria-label="Leave game" bind:this={question}>
      <span id="leave-question">Leave the game?</span>
      <Button size="small" data-stay aria-describedby="leave-question" onclick={stay}>Stay</Button>
      <Button size="small" variant="quiet" aria-describedby="leave-question" onclick={onleave}>Leave game</Button>
    </span>
  {:else}
    <span bind:this={leaveButton}><Button size="small" variant="quiet" onclick={askOrLeave}>Leave game</Button></span>
  {/if}
</header>

<style>
  .top {
    display: flex;
    align-items: center;
    gap: var(--space-2) var(--space-4);
    min-width: 0;
    border-bottom: var(--border-width) solid var(--color-line);
  }

  .title {
    white-space: nowrap;
  }

  .round {
    font-family: var(--font-display);
    font-size: var(--text-lg);
    font-weight: var(--weight-display-strong);
    line-height: var(--leading-tight);
  }

  .of {
    color: var(--color-text-muted);
    font-size: var(--text-sm);
    font-weight: var(--weight-display);
  }

  /* Takes what is left, and with nothing left no more than the space between two things. */
  .gap {
    flex: 1;
    margin-left: calc(-1 * var(--space-4));
  }

  /*
   * Where the row is too narrow for all of it, the phases go into two lines first (the space under the row has room
   * for that); then what says whose decision it is and the names beside the clocks are cut short. Nothing else gives.
   */
  .top:not(.stacked) > :global(:not(.phases, .whose, .clocks)) {
    flex-shrink: 0;
  }

  .top:not(.stacked) > :global(.phases) {
    flex: 100 0 var(--phases-width-min); /* before the gap, so one line whenever there is room for it */
    max-width: max-content;
  }

  .whose,
  .score,
  .leave {
    display: inline-flex;
    align-items: center;
    gap: var(--space-2);
    font-size: var(--text-sm);
    white-space: nowrap;
  }

  .whose {
    min-width: 0;
    font-family: var(--font-display);
    font-weight: var(--weight-display-strong);
  }

  .text {
    overflow: hidden;
    text-overflow: ellipsis;
  }

  /* A narrow window: the row wraps instead of being cut off. */
  .stacked {
    flex-wrap: wrap;
    padding: var(--space-2) 0;
  }

  .stacked .leave {
    flex-wrap: wrap;
    white-space: normal;
  }
</style>
