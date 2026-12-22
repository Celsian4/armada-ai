<!--
  One die as a small square in its colour. Decoration only: the count and the colour's name are
  always written beside it. Red and blue are filled with their colour; black is a dark tile with a
  pale edge (a dark fill alone would not show on a dark panel). A colour the theme has no look for
  (`DIE_COLOURS`) is a dashed, striped square, so it cannot be taken for one of the three.
-->
<script lang="ts">
  import { DIE_COLOURS } from '../config'

  let { color }: { color: string } = $props()
</script>

<span class={['pip', { unknown: !DIE_COLOURS.includes(color) }]} data-color={color}></span>

<style>
  .pip {
    display: inline-block;
    flex: none;
    width: var(--die-size);
    height: var(--die-size);
    border: var(--border-width) solid var(--color-line-strong);
    border-radius: calc(var(--die-size) / 5);
    background: none;
  }

  .pip[data-color='red'] {
    border-color: var(--color-die-red);
    background: var(--color-die-red);
  }

  .pip[data-color='blue'] {
    border-color: var(--color-die-blue);
    background: var(--color-die-blue);
  }

  .pip[data-color='black'] {
    border-color: var(--color-die-black-edge);
    background: var(--color-die-black);
  }

  .unknown {
    border-style: dashed;
    background: repeating-linear-gradient(
      var(--die-unknown-hatch-angle),
      var(--color-line-strong) 0 var(--border-width),
      transparent var(--border-width) var(--die-unknown-hatch-gap)
    );
  }
</style>
