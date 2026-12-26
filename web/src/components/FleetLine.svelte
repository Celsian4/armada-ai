<!--
  One ship of the fleet being built, as a line of the fleet list: its card's name (numbered when the
  fleet has several of the card), its points, a field for the name its player gives it and a button
  that takes this ship out.

  A name is given when its field is left or Enter is pressed (both are the browser's `change`), not
  at every key: `onname` gets it tidied as the server will tidy it, and only when it is another name
  than the ship has. False from it means that the name could not be sent: the field then shows the
  ship's name again. What is being typed stays while the ship's name does not change, whatever other
  news comes. While the page is not connected, or does not know yet how long a name may be, the field
  is read-only: not disabled, so that it keeps the focus.
-->
<script lang="ts">
  import { tidyShipName } from '../lib/format'
  import { Button, TextField } from '../lib/ui'

  interface Props {
    /** The ship by its card: "CR90 Corvette A 2". */
    ship: string
    /** Null while the cards are not known yet. */
    points: number | null
    /** The name its player gave it; '' when it has none. */
    name: string
    /** The longest name the server keeps; undefined until it has said. */
    maxChars: number | undefined
    connected: boolean
    onname: (name: string) => boolean
    onremove: () => void
  }

  let { ship, points, name, maxChars, connected, onname, onremove }: Props = $props()

  // `typed` goes by `called` and not by `name`, which every news of the fleet reads anew: only another name than
  // before may replace what is typed.
  const called = $derived(name)
  /** What the field holds: the ship's name, until something is typed; a new name of the ship's replaces it. */
  let typed = $derived(called)

  function given(): void {
    const tidied = tidyShipName(typed, maxChars)
    typed = tidied === name || onname(tidied) ? tidied : name
  }
</script>

<li class="line">
  <span class="ship">{ship}</span>
  {#if points !== null}<span class="muted number points">{points} points</span>{/if}
  <div class="name">
    <TextField
      label="Name for {ship}"
      hideLabel
      placeholder="Name (optional)"
      maxlength={maxChars}
      autocomplete="off"
      readonly={!connected || maxChars === undefined}
      bind:value={typed}
      onchange={given}
    />
  </div>
  <Button size="small" disabled={!connected} data-remove onclick={onremove}>
    <span>Remove <span class="visually-hidden">{name || ship} from your fleet</span></span>
  </Button>
</li>

<style>
  /* The ship and its points over its name's field and Remove. */
  .line {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    align-items: center;
    gap: var(--space-1) var(--space-3);
  }

  .ship {
    grid-column: 1;
    overflow-wrap: anywhere;
  }

  .points {
    justify-self: end;
  }

  .name {
    grid-column: 1;
  }
</style>
