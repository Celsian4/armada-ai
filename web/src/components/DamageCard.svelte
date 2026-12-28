<!--
  One face-up damage card, as an item of a list of chips. Hovering, focusing or tapping the chip shows the card's
  title and text, and why it does nothing when it does nothing; Escape, moving away or tapping elsewhere closes
  it. Without `card` (the catalog has not said what this card is) it is the plain chip.

  One card of the page shows its text at a time: the one the pointer came to last, else the one with the focus
  (or tapped), which so shows again when the pointer leaves the other.

  The text is a popover in the browser's top layer, so no scrolling column or cut corner clips it, placed against
  the chip, following it, and kept within the window (it scrolls in a window too low for it). It is inside the list
  item, so the pointer can go on to it.
-->
<script module lang="ts">
  /** The card the pointer is on and the card that has the focus or was tapped, by their ids. */
  const reading = $state<{ hovered: string | null; focused: string | null }>({ hovered: null, focused: null })
</script>

<script lang="ts">
  import { onDestroy } from 'svelte'

  import { CARD_POPUP, TEXT } from '../config'
  import type { DamageCardInfo } from '../lib/types'

  interface Props {
    /** What the chip says. */
    name: string
    card: DamageCardInfo | null
    /** The switches this card's effect needs that are off in this game, by title (lib/format.ts `switchedOff`). */
    off?: string[]
  }

  let { name, card, off = [] }: Props = $props()
  const id = $props.id()
  const SCROLL: Record<string, number> = { ArrowDown: CARD_POPUP.scrollPx, ArrowUp: -CARD_POPUP.scrollPx }

  const open = $derived((reading.hovered ?? reading.focused) === id)
  let item = $state<HTMLLIElement>()
  let button = $state<HTMLButtonElement>()
  let popup = $state<HTMLDivElement>()

  const note = $derived.by(() => {
    if (!card) return null
    if (!card.works) return TEXT.cardNotYet
    return off.length ? TEXT.cardSwitchedOff(off) : null
  })

  function hover(): void {
    reading.hovered = id
  }

  function unhover(): void {
    if (reading.hovered === id) reading.hovered = null
  }

  /** The focus or a tap came to the chip: from here on it shows, wherever the pointer rests. */
  function focus(): void {
    reading.focused = id
    reading.hovered = null
  }

  function blur(): void {
    if (reading.focused === id) reading.focused = null
  }

  function close(): void {
    reading.hovered = reading.focused = null
  }

  onDestroy(() => {
    unhover()
    blur()
  })

  /**
   * Under the chip, or above it where there is no room below, or beside it where there is none above either; over
   * it only where no side has room. Never past an edge of the window, and never higher than the window.
   */
  function place(): void {
    if (!item || !popup) return
    const chip = item.getBoundingClientRect()
    const edge = CARD_POPUP.edgePx
    const right = document.documentElement.clientWidth - edge
    const bottom = document.documentElement.clientHeight - edge
    popup.style.maxHeight = `${bottom - edge}px`
    const { offsetWidth: width, offsetHeight: height } = popup
    // No gap between the two: the pointer crosses from the chip to the text without leaving.
    let left = chip.left
    let top = chip.bottom
    if (chip.bottom + height > bottom) {
      top = chip.top - height
      if (top < edge) {
        top = chip.top
        if (chip.right + width <= right) left = chip.right
        else if (chip.left - width >= edge) left = chip.left - width
      }
    }
    popup.style.left = `${Math.max(edge, Math.min(left, right - width))}px`
    popup.style.top = `${Math.max(edge, Math.min(top, bottom - height))}px`
  }

  $effect(() => {
    if (!popup) return
    // Made a popover here: where there is no top layer (tests), the attribute alone would keep it hidden.
    if (popup.showPopover) {
      popup.setAttribute('popover', 'manual')
      popup.showPopover()
    }
    // The chip moves with every scroll, resize and change above it, and no one event tells of them all: while the
    // text is open it is placed again for every frame.
    let frame = 0
    const follow = () => {
      place()
      frame = requestAnimationFrame(follow)
    }
    follow()
    return () => cancelAnimationFrame(frame)
  })

  function keyed(event: KeyboardEvent): void {
    if (!open) return
    if (event.key === 'Escape') close()
    // The text is no stop of its own for the keyboard: where it scrolls, the chip's arrow keys scroll it.
    else if (event.target === button && popup && popup.scrollHeight > popup.clientHeight && event.key in SCROLL)
      popup.scrollTop += SCROLL[event.key]
    else return
    event.preventDefault()
  }

  function pressed(event: PointerEvent): void {
    if (open && !item?.contains(event.target as Node)) close()
  }
</script>

<svelte:window onkeydown={keyed} />
<svelte:document onpointerdown={pressed} />

<!-- svelte-ignore a11y_no_noninteractive_element_interactions (hover only repeats what the button inside does) -->
<li bind:this={item} onmouseenter={card ? hover : undefined} onmouseleave={unhover}>
  {#if card}
    <button bind:this={button} type="button" class="chip" aria-describedby={open ? id : undefined}
      onfocus={focus} onblur={blur} onclick={focus}>
      {name}
    </button>
    {#if open}
      <!-- svelte-ignore a11y_no_static_element_interactions (a press on the text must not take the chip's focus) -->
      <div bind:this={popup} {id} class="popup" role="tooltip" tabindex="-1"
        onmousedown={(event) => event.preventDefault()}>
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
    min-height: var(--control-height-small);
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
    overflow-y: auto; /* its max-height is the window's, set where it is placed */
    overscroll-behavior: contain;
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
