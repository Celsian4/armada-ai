<!--
  One face-up damage card, as an item of a list of chips. Hovering, focusing or tapping the chip shows the card's
  title and text, and why it does nothing when it does nothing; Escape, moving away or tapping elsewhere closes
  it. Without `card` (the catalog has not said what this card is) it is the plain chip.

  The text is a popover in the browser's top layer, so no scrolling column or cut corner clips it, placed against
  the chip and kept within the window. It is inside the list item, so the pointer can go on to it.
-->
<script lang="ts">
  import { CARD_POPUP, TEXT } from '../config'
  import type { DamageCardInfo } from '../lib/types'

  interface Props {
    /** What the chip says. */
    name: string
    card: DamageCardInfo | null
    /** Whether the switch that takes this card's effect away (`card.switch`) is on in this game. */
    on: boolean
  }

  let { name, card, on }: Props = $props()
  const id = $props.id()

  let open = $state(false)
  let item = $state<HTMLLIElement>()
  let popup = $state<HTMLDivElement>()

  const note = $derived.by(() => {
    if (!card) return null
    if (!card.works) return TEXT.cardNotYet
    return card.switch !== null && !on ? TEXT.damageEffectsOff : null
  })

  const show = () => (open = true)
  const close = () => (open = false)

  /** Under the chip, or above it where there is no room below; never past an edge of the window. */
  function place(): void {
    if (!item || !popup) return
    const chip = item.getBoundingClientRect()
    const { offsetWidth: width, offsetHeight: height } = popup
    const edge = CARD_POPUP.edgePx
    const right = document.documentElement.clientWidth - edge
    const bottom = document.documentElement.clientHeight - edge
    // No gap between the two: the pointer crosses from the chip to the text without leaving.
    const above = chip.bottom + height > bottom && chip.top - height >= edge
    popup.style.left = `${Math.max(edge, Math.min(chip.left, right - width))}px`
    popup.style.top = `${above ? chip.top - height : chip.bottom}px`
  }

  $effect(() => {
    if (!popup) return
    // Made a popover here: where there is no top layer (tests), the attribute alone would keep it hidden.
    if (popup.showPopover) {
      popup.setAttribute('popover', 'manual')
      popup.showPopover()
    }
    place()
    // The chip moves when anything round it scrolls (the side column too, whose scrolling does not bubble).
    window.addEventListener('scroll', place, true)
    window.addEventListener('resize', place)
    return () => {
      window.removeEventListener('scroll', place, true)
      window.removeEventListener('resize', place)
    }
  })

  function keyed(event: KeyboardEvent): void {
    if (!open || event.key !== 'Escape') return
    close()
    event.preventDefault()
  }

  function pressed(event: PointerEvent): void {
    if (open && !item?.contains(event.target as Node)) close()
  }
</script>

<svelte:window onkeydown={keyed} />
<svelte:document onpointerdown={pressed} />

<!-- svelte-ignore a11y_no_noninteractive_element_interactions (hover only repeats what the button inside does) -->
<li bind:this={item} onmouseenter={card ? show : undefined} onmouseleave={close}>
  {#if card}
    <button type="button" class="chip" aria-describedby={open ? id : undefined}
      onfocus={show} onblur={close} onclick={show}>
      {name}
    </button>
    {#if open}
      <!-- svelte-ignore a11y_no_static_element_interactions (a press on the text must not take the chip's focus) -->
      <div bind:this={popup} {id} class="popup" role="tooltip" onmousedown={(event) => event.preventDefault()}>
        <strong>{card.title}</strong>
        <p class="text">{card.text}</p>
        {#if note}<p class="note">{note}</p>{/if}
      </div>
    {/if}
  {:else}
    <span class="chip">{name}</span>
  {/if}
</li>

<style>
  li {
    display: flex;
  }

  .chip {
    padding: 0 var(--space-2);
    border: var(--border-width) solid var(--color-alert);
    background: none;
    color: inherit;
    font: inherit;
    font-size: var(--text-sm);
  }

  /* A card that can be asked about: underlined, so that it does not look like the plain chips. */
  button.chip {
    text-decoration: underline dotted;
    cursor: help;
  }

  .popup {
    position: fixed;
    inset: auto;
    display: grid;
    gap: var(--space-1);
    width: max-content;
    max-width: min(var(--popup-width), calc(100vw - 2 * var(--space-2)));
    margin: 0;
    padding: var(--space-2) var(--space-3);
    border: var(--border-width) solid var(--color-line-strong);
    background: var(--color-panel-raised);
    color: var(--color-text);
    font-size: var(--text-sm);
    text-align: left;
  }

  .text {
    white-space: pre-line; /* a card with two rules writes them on two lines */
  }

  .note {
    color: var(--color-text-muted);
  }
</style>
