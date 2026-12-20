<!--
  A labelled <input>. `value` is what it holds (bind it; a number for `type="number"`, or null
  while that is empty). `width`: `full` (the default) or `short` (a number). `code` spaces the
  characters out, for a passcode. `hint` is a sentence under the field. `element` is the <input>
  itself (bind it to select its text). Any other attribute (type, min, max, maxlength, readonly,
  autocomplete, oninput...) goes to the <input>.
-->
<script lang="ts">
  import type { HTMLInputAttributes } from 'svelte/elements'

  interface Props extends HTMLInputAttributes {
    label: string
    value?: string | number | null
    width?: 'full' | 'short'
    code?: boolean
    hint?: string
    element?: HTMLInputElement
  }

  let {
    label,
    value = $bindable(),
    width = 'full',
    code = false,
    hint,
    element = $bindable(),
    ...rest
  }: Props = $props()
  const id = $props.id()
</script>

<div class="field {width}">
  <label for="{id}-input">{label}</label>
  <input
    id="{id}-input"
    class={{ code }}
    aria-describedby={hint ? `${id}-hint` : undefined}
    bind:value
    bind:this={element}
    {...rest}
  />
  {#if hint}<p class="hint" id="{id}-hint">{hint}</p>{/if}
</div>

<style>
  .field {
    display: grid;
    gap: var(--space-1);
    min-width: 0;
  }

  .short {
    width: var(--field-width-short);
  }

  label,
  .hint {
    color: var(--color-text-muted);
    font-size: var(--text-sm);
  }

  input {
    width: 100%;
    min-height: var(--control-height);
    padding: 0 var(--space-3);
    border: var(--border-width) solid var(--color-line-strong);
    border-radius: 0;
    background: var(--color-ground);
    font-family: var(--font-display);
    font-size: var(--text-md);
    transition: border-color var(--motion-duration) var(--ease-out);
  }

  input:hover {
    border-color: var(--color-text);
  }

  input::placeholder {
    color: var(--color-text-muted);
    opacity: 1;
  }

  input:read-only {
    color: var(--color-text-muted);
  }

  .code {
    font-size: var(--text-lg);
    letter-spacing: var(--tracking-code);
  }
</style>
