<!--
  One die as a small square in its colour. Decoration only: the count and the colour's name are
  always written beside it. A colour the theme does not know is drawn as an empty square.
-->
<script lang="ts">
  let { color }: { color: string } = $props()
</script>

<span class="pip" data-color={color}></span>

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
    background: var(--color-die-black);
  }
</style>
