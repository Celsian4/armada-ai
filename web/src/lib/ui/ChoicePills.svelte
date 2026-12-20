<!--
  One choice out of a few, as a row of pills: a <fieldset> with a <legend> and real radio inputs,
  so the arrow keys move the choice and a screen reader says "legend, choice, 2 of 3". `value` is
  the chosen choice's value (bind it). `name` must be unlike any other group's on the page.

  The chosen pill has a filled mark as well as its edge colour. The radio itself is hidden from
  sight only; its focus ring is drawn around the pill, on a layer that is not clipped.
-->
<script lang="ts">
  export interface Choice {
    value: string
    label: string
  }

  interface Props {
    legend: string
    name: string
    choices: Choice[]
    value: string
    disabled?: boolean
  }

  let { legend, name, choices, value = $bindable(), disabled = false }: Props = $props()
</script>

<fieldset class="choices" {disabled}>
  <legend>{legend}</legend>
  <div class="row">
    {#each choices as choice (choice.value)}
      <label class="choice">
        <input type="radio" class="visually-hidden" {name} value={choice.value} bind:group={value} />
        <span class="ring">
          <span class="edge chamfer">
            <span class="face chamfer"><span class="mark" aria-hidden="true"></span>{choice.label}</span>
          </span>
        </span>
      </label>
    {/each}
  </div>
</fieldset>

<style>
  .choices {
    min-width: 0;
    margin: 0;
    padding: 0;
    border: 0;
  }

  legend {
    margin-bottom: var(--space-2);
    padding: 0;
    color: var(--color-text-muted);
    font-size: var(--text-sm);
  }

  .row {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-2);
  }

  .choice {
    position: relative;
    display: inline-flex;
    cursor: pointer;
  }

  .ring {
    display: flex;
    flex: 1;
  }

  .edge {
    --chamfer: var(--chamfer-size-small);
    --edge: var(--color-line-strong);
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
    gap: var(--space-2);
    min-height: calc(var(--control-height) - 2 * var(--border-width));
    padding: 0 var(--space-4);
    background: var(--color-ground);
    color: var(--color-text-muted);
    transition:
      background-color var(--motion-duration) var(--ease-out),
      color var(--motion-duration) var(--ease-out);
  }

  .mark {
    width: var(--mark-size);
    height: var(--mark-size);
    border: var(--border-width) solid currentColor;
  }

  .choice:hover .face {
    color: var(--color-text);
  }

  input:checked + .ring .edge {
    --edge: var(--color-accent);
  }

  input:checked + .ring .face {
    background: var(--color-panel-raised);
    color: var(--color-text);
  }

  input:checked + .ring .mark {
    border-color: var(--color-accent);
    background: var(--color-accent);
  }

  input:focus-visible + .ring {
    outline: var(--focus-ring-width) solid var(--focus-ring-color);
    outline-offset: var(--focus-ring-offset);
  }

  .choices:disabled .choice {
    cursor: not-allowed;
    opacity: var(--opacity-disabled);
  }
</style>
