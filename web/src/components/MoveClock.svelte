<!--
  The move timer in the game table's top row: the time each person has left in this turn, with their
  name. A bot has no clock. The one that runs has a pointer before its time and is said to be running.

  A clock with little left (`warn` seconds, the server's word; unknown until it has said) turns to
  the alert colour, heavier and underlined, and one sentence says so to a screen reader. The sentence
  stays the same while the clock goes on, so it is said once a turn; only a full clock takes it back,
  not the moment more that a message can give than was counted down here (config.ts `CLOCK_JITTER_S`).
  The time itself is never read out by itself (`role="timer"`).
-->
<script lang="ts">
  import { untrack } from 'svelte'

  import { CLOCK_JITTER_S } from '../config'
  import { clockText, shownSeconds } from '../lib/clock'
  import { durationText } from '../lib/format'
  import type { TablePlayer } from '../lib/table'
  import type { PlayerIndex } from '../lib/types'
  import SideMark from './SideMark.svelte'

  interface Props {
    /** By player index: the seconds left now; null for a bot. */
    left: readonly (number | null)[]
    /** Whose clock runs; null for nobody's. */
    running: PlayerIndex | null
    /** With no more than this many seconds a clock is about to run out; null while not known. */
    warn: number | null
    /** By player index: names (the reader is "You") and colours. */
    players: TablePlayer[]
    /** The screen is in its one-column layout. */
    stacked: boolean
  }

  let { left, running, warn, players, stacked }: Props = $props()

  /** By player index: whether the clock is about to run out (or has). */
  let low = $state.raw<boolean[]>([])
  $effect(() => {
    const before = untrack(() => low)
    low = left.map((seconds, player) =>
      seconds !== null && warn !== null && shownSeconds(seconds) <= warn + (before[player] ? CLOCK_JITTER_S : 0),
    )
  })

  function warning(player: number): string {
    const name = players[player]?.name
    return `${name} ${name === 'You' ? 'have' : 'has'} less than ${durationText(warn ?? 0)} left.`
  }
</script>

<ul class={['clocks', { stacked }]} aria-label="Move timer">
  {#each left as seconds, player (player)}
    {#if seconds !== null}
      <li
        class={{ running: player === running, low: low[player] }}
        data-clock={player}
        data-low={low[player] || undefined}
      >
        <SideMark {player} tone={players[player]?.tone ?? 'plain'} />
        <span class="name">{players[player]?.name}</span>
        <span class="time" role="timer">{clockText(seconds)}</span>
        {#if player === running}<span class="visually-hidden">running</span>{/if}
        <span class="visually-hidden" aria-live="polite">{low[player] ? warning(player) : ''}</span>
      </li>
    {/if}
  {/each}
</ul>

<style>
  /* One under the other: side by side, two names and times do not fit in the row beside all else it holds. */
  .clocks {
    display: grid;
    /* Where the row is tight the names are cut short, down to nothing: the mark and the time stay whole. */
    min-width: calc(var(--side-mark-size) + var(--clock-width) + 2 * var(--space-2));
    margin: 0;
    padding: 0;
    font-size: var(--text-sm);
    list-style: none;
  }

  /* In the narrow layout the row wraps, and they have a line of their own. */
  .stacked {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-1) var(--space-3);
  }

  li {
    display: flex;
    align-items: center;
    gap: var(--space-2);
    min-width: 0;
    color: var(--color-text-muted);
    white-space: nowrap;
  }

  .name {
    flex: 1;
    max-width: var(--clock-name-width);
    overflow: hidden;
    text-overflow: ellipsis;
  }

  /*
   * As wide as the longest time, so that nothing beside it moves; the pointer's room is there when it is not. In the
   * text font: the display font has no digits of one width.
   */
  .time {
    font-variant-numeric: tabular-nums;
    min-width: var(--clock-width);
    text-align: right;
  }

  .time::before {
    content: '';
    float: left;
    width: 0;
    height: 0;
    margin-top: calc((1lh - var(--clock-pointer-size)) / 2);
    border: calc(var(--clock-pointer-size) / 2) solid transparent;
    border-right-width: 0;
  }

  .running {
    color: var(--color-text);
  }

  .running .time::before {
    border-left-color: currentcolor;
  }

  .low {
    color: var(--color-alert);
  }

  .low .time {
    font-weight: var(--weight-body-strong);
    text-decoration: underline;
    text-underline-offset: var(--clock-underline-offset);
  }
</style>
