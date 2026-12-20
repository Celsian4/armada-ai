<!--
  A real <button> with cut corners. `variant`: primary (the one main action of a screen),
  secondary (everything else) or quiet (text only). Any other attribute (disabled, type,
  aria-pressed, onclick...) goes to the <button>.

  The button itself is not clipped, so its focus ring shows; the cut shape is the layers inside.
-->
<script lang="ts">
  import type { Snippet } from 'svelte'
  import type { HTMLButtonAttributes } from 'svelte/elements'

  interface Props extends HTMLButtonAttributes {
    variant?: 'primary' | 'secondary' | 'quiet'
    size?: 'normal' | 'small'
    children: Snippet
  }

  let { variant = 'secondary', size = 'normal', type = 'button', children, ...rest }: Props = $props()
</script>

<button {type} class="button {variant} {size}" {...rest}>
  <span class="edge chamfer">
    <span class="face chamfer">{@render children()}</span>
  </span>
</button>

<style>
  .button {
    --edge: var(--color-line-strong);
    --fill: var(--color-panel);
    --ink: var(--color-text);
    --height: var(--control-height);
    display: inline-flex;
    padding: 0;
    border: 0;
    background: none;
    cursor: pointer;
    font-family: var(--font-display);
    font-size: var(--text-sm);
    font-weight: var(--weight-display-strong);
    letter-spacing: var(--tracking-label);
    text-transform: uppercase;
  }

  .small {
    --height: var(--control-height-small);
    font-size: var(--text-xs);
  }

  .primary {
    --edge: var(--color-accent);
    --fill: var(--color-accent);
    --ink: var(--color-on-accent);
  }

  .quiet {
    --edge: transparent;
    --fill: transparent;
    --ink: var(--color-accent);
  }

  .edge {
    --chamfer: var(--chamfer-size-small);
    display: flex;
    flex: 1;
    padding: var(--border-width);
    background: var(--edge);
    transition: background-color var(--motion-duration) var(--ease-out);
  }

  .face {
    --chamfer: var(--chamfer-size-small);
    display: flex;
    flex: 1;
    align-items: center;
    justify-content: center;
    gap: var(--space-2);
    min-height: calc(var(--height) - 2 * var(--border-width));
    padding: 0 var(--space-5);
    background: var(--fill);
    color: var(--ink);
    transition:
      background-color var(--motion-duration) var(--ease-out),
      color var(--motion-duration) var(--ease-out);
  }

  .small .face {
    padding: 0 var(--space-3);
  }

  .button:hover:not(:disabled) {
    --fill: var(--color-panel-raised);
    --edge: var(--color-text);
  }

  .primary:hover:not(:disabled) {
    --fill: var(--color-accent-bright);
    --edge: var(--color-accent-bright);
  }

  .quiet:hover:not(:disabled) {
    --fill: var(--color-panel-raised);
    --edge: transparent;
    --ink: var(--color-accent-bright);
  }

  .button:disabled {
    cursor: not-allowed;
    opacity: var(--opacity-disabled);
  }
</style>
