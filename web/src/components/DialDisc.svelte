<!--
  One command dial as it lies by a ship: a round disc, face up with its command's icon, or face
  down (`command` null) with only the back's rings. A face-down dial holds nothing of its command:
  the page does not know it. Decoration: whoever uses it says in words what it is.
-->
<script lang="ts">
  import { DIAL_BACK_ICON, DISC_ART, commandFace } from '../lib/commands'

  interface Props {
    /** The command's identifier; null for a dial lying face down. */
    command: string | null
    /** Marked out: the dial just revealed, or the one being set. */
    lit?: boolean
  }

  let { command, lit = false }: Props = $props()
  const icon = $derived(command === null ? DIAL_BACK_ICON : commandFace(command).icon)
</script>

<svg
  class={['disc', { down: command === null, lit }]}
  viewBox="{-DISC_ART.box} {-DISC_ART.box} {2 * DISC_ART.box} {2 * DISC_ART.box}"
  aria-hidden="true"
  focusable="false"
>
  <circle class="body" r={DISC_ART.body} />
  <circle class="grip" r={DISC_ART.grip} />
  <path class="icon" d={icon} />
</svg>

<style>
  .disc {
    display: block;
    flex: none;
    width: var(--dial-size-stack);
    height: var(--dial-size-stack);
  }

  .body {
    fill: var(--color-dial);
    stroke: var(--color-line-strong);
    stroke-width: var(--dial-disc-line);
    vector-effect: non-scaling-stroke;
  }

  /* The milled edge of a dial. */
  .grip {
    fill: none;
    stroke: var(--color-line-strong);
    stroke-width: var(--dial-disc-grip-width);
    stroke-dasharray: var(--dial-disc-grip-dash);
  }

  .icon {
    fill: none;
    stroke: var(--color-text);
    stroke-width: var(--dial-icon-width);
    stroke-linecap: round;
    stroke-linejoin: round;
  }

  .down .body {
    fill: var(--color-dial-back);
  }

  .down .icon {
    stroke: var(--color-line-strong);
    stroke-width: var(--dial-line-width);
  }

  .lit .body {
    stroke: var(--color-accent);
    stroke-width: var(--dial-disc-line-lit);
  }
</style>
