<!--
  A panel with cut corners and a thin edge: the container every screen builds from.
  `title` adds a caption; `tone` colours the edge for a side or an alert (the content must still
  name the side: colour is never the only cue). `as` picks the element (section, aside, div...).
-->
<script lang="ts">
  import type { Snippet } from 'svelte'

  import type { Tone as SideTone } from '../table'

  type Tone = SideTone | 'accent' | 'alert'

  interface Props {
    title?: string
    tone?: Tone
    as?: string
    children: Snippet
  }

  let { title, tone = 'plain', as = 'section', children }: Props = $props()
</script>

<svelte:element this={as} class="panel chamfer tone-{tone}">
  <div class="body chamfer">
    {#if title}<h2 class="label title">{title}</h2>{/if}
    {@render children()}
  </div>
</svelte:element>

<style>
  /* The outer layer shows through as the edge, so the cut corners get an edge too. */
  .panel {
    --edge: var(--color-line);
    display: block;
    padding: var(--border-width);
    background: var(--edge);
  }

  .tone-accent {
    --edge: var(--color-accent);
  }

  .tone-empire {
    --edge: var(--color-empire);
  }

  .tone-rebels {
    --edge: var(--color-rebels);
  }

  .tone-republic {
    --edge: var(--color-republic);
  }

  .tone-separatists {
    --edge: var(--color-separatists);
  }

  .tone-alert {
    --edge: var(--color-alert);
  }

  .body {
    height: 100%;
    padding: var(--space-5);
    background: var(--color-panel);
  }

  .title {
    margin-bottom: var(--space-3);
  }
</style>
