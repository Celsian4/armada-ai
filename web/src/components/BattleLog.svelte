<!--
  The battle log: every line so far, oldest first, in a list that scrolls by itself and keeps the
  newest line in sight. The server sends the whole log with each view, so the list is simply
  redrawn; a screen reader is told only the lines that were not there before (a separate polite
  region: the list itself is silent, or a reconnect would read the whole battle again).
-->
<script lang="ts">
  import { tick } from 'svelte'

  interface Props {
    /** The log as sentences, oldest first. */
    lines: string[]
  }

  let { lines }: Props = $props()

  let list = $state<HTMLElement>()
  /** The lines that came since the last time, for the screen reader. */
  let fresh = $state<string[]>([])
  /** How many lines were shown last time; null before the first. */
  let shown: number | null = null

  $effect(() => {
    const now = lines.length
    const before = shown
    shown = now
    // The log it starts with is not news; nor is a shorter one (another game's).
    const news = before !== null && now > before ? lines.slice(before) : []
    fresh = news
    void tick().then(() => {
      if (list) list.scrollTop = list.scrollHeight
    })
  })
</script>

<section class="log">
  <h2 class="label" id="battle-log-title">Battle log</h2>
  {#if lines.length === 0}<p class="muted none">Nothing has happened yet.</p>{/if}
  <!-- svelte-ignore a11y_no_noninteractive_tabindex (a region that scrolls must be reachable by keyboard to be scrolled) -->
  <ol bind:this={list} role="log" aria-live="off" aria-labelledby="battle-log-title" tabindex="0" data-log-scroll>
    {#each lines as line, index (index)}
      <li>{line}</li>
    {/each}
  </ol>
  <div class="visually-hidden" aria-live="polite" data-announce>
    {#each fresh as line, index (index)}<p>{line}</p>{/each}
  </div>
</section>

<style>
  .log {
    display: flex;
    flex-direction: column;
    gap: var(--space-1);
    min-height: 0;
  }

  ol {
    flex: 1;
    min-height: 0;
    margin: 0;
    padding: 0;
    overflow-y: auto;
    list-style: none;
    font-size: var(--text-sm);
  }

  li {
    padding: var(--space-1) 0;
    border-top: var(--border-width) solid var(--color-line);
    color: var(--color-text-muted);
  }

  /* The newest line is the one to read. */
  li:last-child {
    color: var(--color-text);
  }

  .none {
    font-size: var(--text-sm);
  }
</style>
