<!--
  A ship or squadron of setup's side column as a button: one to take from the tray (SetupTray.svelte), or one on the
  table to find there (screens/Setup.svelte). The chosen one is pressed (`aria-pressed`) as well as lit. What cannot
  be taken now stays in the page and says so with `aria-disabled`, as every control of setup does. Its words are the
  caller's: `name`, and what goes before and after it.
-->
<script lang="ts">
  import type { Snippet } from 'svelte'

  interface Props {
    pressed: boolean
    off?: boolean
    onclick: () => void
    /** The drawing beside the words. */
    drawing?: Snippet
    children: Snippet
  }

  let { pressed, off = false, onclick, drawing, children }: Props = $props()
</script>

<button type="button" class="piece" aria-pressed={pressed} aria-disabled={off} onclick={() => !off && onclick()}>
  {@render drawing?.()}
  <span class="words">{@render children()}</span>
</button>

<style>
  /* As a ship's tab at the game table. */
  .piece {
    display: flex;
    align-items: center;
    gap: var(--space-2);
    width: 100%;
    min-width: 0;
    min-height: var(--control-height);
    padding: var(--space-1) var(--space-2);
    border: var(--border-width) solid var(--color-line);
    background: none;
    color: var(--color-text-muted);
    font-family: var(--font-display);
    font-size: var(--text-sm);
    text-align: left;
    cursor: pointer;
  }

  .piece:hover:not([aria-disabled='true']) {
    border-color: var(--color-line-strong);
    color: var(--color-text);
  }

  .piece[aria-pressed='true'] {
    border-color: var(--color-accent);
    background: var(--color-dial);
    color: var(--color-text);
  }

  .piece[aria-disabled='true'] {
    opacity: var(--opacity-disabled);
    cursor: default;
  }

  .words {
    display: grid;
    min-width: 0;
    overflow-wrap: anywhere;
  }
</style>
