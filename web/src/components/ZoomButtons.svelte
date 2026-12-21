<!--
  The buttons of a zoomable table's view: closer, further, the whole table. `zoom` is the view
  (lib/zoom.ts; bind it to the `PlayArea`'s). `PlayArea` shows these in its own corner unless the
  screen puts them elsewhere.
-->
<script lang="ts">
  import { TABLE_ZOOM } from '../config'
  import { type Zoom, WHOLE_TABLE, zoomAt } from '../lib/zoom'

  let { zoom = $bindable() }: { zoom: Zoom } = $props()

  const zoomedIn = $derived(zoom.scale > TABLE_ZOOM.min)
  /** Closer or further about the middle of what is in sight. */
  const by = (factor: number) => (zoom = zoomAt(zoom, factor, 0.5, 0.5, TABLE_ZOOM))
</script>

<div class="zoom" role="group" aria-label="Table view">
  <button type="button" aria-label="Zoom in" disabled={zoom.scale >= TABLE_ZOOM.max} onclick={() => by(TABLE_ZOOM.step)}>
    <span aria-hidden="true">+</span>
  </button>
  <button type="button" aria-label="Zoom out" disabled={!zoomedIn} onclick={() => by(1 / TABLE_ZOOM.step)}>
    <span aria-hidden="true">−</span>
  </button>
  <button type="button" class="wide" disabled={!zoomedIn} onclick={() => (zoom = WHOLE_TABLE)}>Whole table</button>
</div>

<style>
  .zoom {
    display: flex;
    gap: var(--space-1);
  }

  button {
    min-width: var(--control-height-small);
    min-height: var(--control-height-small);
    padding: 0 var(--space-2);
    border: var(--border-width) solid var(--color-line-strong);
    background: var(--color-ground);
    color: var(--color-text);
    font-family: var(--font-display);
    font-size: var(--text-sm);
    cursor: pointer;
  }

  button:hover:not(:disabled) {
    border-color: var(--color-text);
    background: var(--color-panel-raised);
  }

  button:disabled {
    cursor: not-allowed;
    opacity: var(--opacity-disabled);
  }

  .wide {
    font-size: var(--text-xs);
    letter-spacing: var(--tracking-label);
  }
</style>
