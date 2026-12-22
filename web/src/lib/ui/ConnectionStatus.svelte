<!--
  The state of the live connection, in words with a mark beside them (the mark's shape and the
  words differ, not only the colour). Announced politely to screen readers when it changes.
-->
<script lang="ts">
  import type { Readable } from 'svelte/store'

  import { TEXT } from '../../config'
  import type { ConnectionStatus } from '../types'

  interface Props {
    status: Readable<ConnectionStatus>
  }

  let { status }: Props = $props()
</script>

<span class="status label {$status}" role="status">
  <span class="mark" aria-hidden="true"></span>
  {TEXT.status[$status]}
</span>

<style>
  .status {
    display: inline-flex;
    align-items: center;
    gap: var(--space-2);
  }

  .mark {
    width: var(--status-mark-size);
    height: var(--status-mark-size);
    border: var(--border-width) solid currentColor;
  }

  /* Open: a filled square. Connecting: a hollow square. Closed: a hollow diamond. */
  .open {
    color: var(--color-accent);
  }

  .open .mark {
    background: currentColor;
  }

  .closed {
    color: var(--color-alert);
  }

  .closed .mark {
    transform: rotate(var(--status-mark-closed-turn));
  }
</style>
