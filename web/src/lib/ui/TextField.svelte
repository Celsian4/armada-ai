<!--
  A labelled <input>. `value` is what it holds (bind it; a number for `type="number"`, or null
  while that is empty). `width`: `full` (the default) or `short` (a number). `code` spaces the
  characters out, for a passcode. `hideLabel` keeps the label for a screen reader only, where what
  is beside the field already says to the eye what it is for. `hint` is a sentence under the field.
  `errorId` is the id of the element that holds a sentence about what is wrong with this field (the
  form shows the sentence; one sentence can be about several fields): the field is then marked
  invalid and described by it. `element` is the <input> itself (bind it to select its text). Any
  other attribute (type, min, max, maxlength, readonly, autocomplete, oninput...) goes to the
  <input>.
-->
<script lang="ts">
  import type { HTMLInputAttributes } from 'svelte/elements'

  interface Props extends HTMLInputAttributes {
    label: string
    value?: string | number | null
    width?: 'full' | 'short'
    code?: boolean
    hideLabel?: boolean
    hint?: string
    errorId?: string | null
    element?: HTMLInputElement
  }

  let {
    label,
    value = $bindable(),
    width = 'full',
    code = false,
    hideLabel = false,
    hint,
    errorId = null,
    element = $bindable(),
    ...rest
  }: Props = $props()
  const id = $props.id()
  const describedBy = $derived([hint ? `${id}-hint` : null, errorId].filter(Boolean).join(' ') || undefined)
</script>

<div class="field {width}">
  <label class={{ 'visually-hidden': hideLabel }} for="{id}-input">{label}</label>
  <input
    id="{id}-input"
    class={{ code }}
    aria-describedby={describedBy}
    aria-invalid={errorId ? true : undefined}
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

  input[aria-invalid='true'] {
    border-color: var(--color-alert);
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
