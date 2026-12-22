<!--
  Going ship by ship: one tab per ship of the game, the reader's own first. The chosen tab's ship
  is shown in the panel beside it (`panelId`) and outlined on the table; choosing a ship on the
  table chooses its tab. A real tab list: one tab stop, the arrow keys (and Home, End) move the
  choice, as the pattern asks, in the order the tabs are on the page.

  Each tab names the ship, its owner (a mark and hidden words: never colour alone) and, in words,
  what state it is in: `notes` (by uid) carries what the screen knows of the moment ("Can
  activate"), and a ship that has activated or was destroyed says so itself.
-->
<script lang="ts">
  import type { TablePlayer } from '../lib/table'
  import type { SceneShip } from '../lib/types'
  import { owned, sentence } from '../lib/wording'
  import SideMark from './SideMark.svelte'

  interface Props {
    /** The ships in the order of the tabs. */
    ships: SceneShip[]
    /** By player index: how a tab names the owner and the owner's colour. */
    players: TablePlayer[]
    /** What a ship's title says after its name (its number among its owner's ships of the same card); '' when nothing. */
    numberOf: (uid: number) => string
    selected: number | null
    onselect: (uid: number) => void
    /** What to say of a ship right now, by uid. */
    notes?: Record<number, string>
    /** The id of the panel the chosen tab controls. */
    panelId: string
    /** The id each ship's tab gets (the panel is labelled by the chosen one). */
    tabId: (uid: number) => string
    /** The reader's player index: their fleet is captioned "Your ships". */
    you?: number | null
  }

  let { ships, players, numberOf, selected, onselect, notes = {}, panelId, tabId, you = null }: Props = $props()

  let list = $state<HTMLElement>()

  function noteOf(ship: SceneShip): string | null {
    if (ship.destroyed) return 'Destroyed'
    return notes[ship.uid] ?? (ship.activated ? 'Activated' : null)
  }

  const tabs = $derived(
    ships.map((ship) => ({ ship, on: ship.uid === selected, note: noteOf(ship), number: numberOf(ship.uid) })),
  )
  /** The tabs by fleet, in the order of the tabs. */
  const groups = $derived.by(() => {
    const owners = [...new Set(ships.map((ship) => ship.owner))]
    return owners.map((owner) => ({
      owner,
      caption: owner === you ? 'Your ships' : sentence(owned(players[owner]?.name ?? `Player ${owner + 1}`, 'ships')),
      tabs: tabs.filter((tab) => tab.ship.owner === owner),
    }))
  })

  /** The tab that takes the Tab key when no ship is chosen: the first on the page. */
  const firstUid = $derived(groups[0]?.tabs[0]?.ship.uid ?? null)

  /** The arrow keys go by the tabs as they are on the page (fleet by fleet), whatever order `ships` came in. */
  function keyed(event: KeyboardEvent): void {
    const all = [...(list?.querySelectorAll<HTMLElement>('[role="tab"]') ?? [])]
    const index = all.indexOf(event.currentTarget as HTMLElement)
    const last = all.length - 1
    if (index < 0) return
    const to =
      event.key === 'ArrowRight' || event.key === 'ArrowDown' ? (index === last ? 0 : index + 1)
      : event.key === 'ArrowLeft' || event.key === 'ArrowUp' ? (index === 0 ? last : index - 1)
      : event.key === 'Home' ? 0
      : event.key === 'End' ? last
      : null
    if (to === null) return
    event.preventDefault()
    onselect(Number(all[to].dataset.uid))
    all[to].focus()
  }
</script>

<div bind:this={list} class="tabs" role="tablist" aria-label="Ships">
  {#each groups as group (group.owner)}
    <!-- A caption per fleet, for the eye: each tab says its owner itself. -->
    <div class="group" role="presentation">
      <span class="label caption" aria-hidden="true">
        <SideMark player={group.owner} tone={players[group.owner]?.tone ?? 'plain'} />{group.caption}
      </span>
      <div class="row" role="presentation">
  {#each group.tabs as { ship, on, note, number } (ship.uid)}
    <button
      type="button"
      role="tab"
      id={tabId(ship.uid)}
      class={['tab', { on, gone: ship.destroyed }]}
      aria-selected={on}
      aria-controls={panelId}
      data-uid={ship.uid}
      tabindex={on || (selected === null && ship.uid === firstUid) ? 0 : -1}
      onclick={() => onselect(ship.uid)}
      onkeydown={keyed}
    >
      <span class="visually-hidden">{players[ship.owner]?.name ?? `Player ${ship.owner + 1}`}:</span>
      <span class="name">{ship.name}</span>
      {#if number}<span class="number">{' '}{number}</span>{/if}
      {#if note}<span class="note">{' '}<span class="visually-hidden">, </span>{note}</span>{/if}
    </button>
  {/each}
      </div>
    </div>
  {/each}
</div>

<style>
  .tabs {
    display: grid;
    gap: var(--space-2);
  }

  .group {
    display: grid;
    gap: var(--space-1);
  }

  .caption {
    display: inline-flex;
    align-items: center;
    gap: var(--space-2);
  }

  .row {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(var(--tab-min), 1fr));
    gap: var(--space-1);
  }

  .tab {
    display: flex;
    align-items: center;
    gap: var(--space-1);
    min-width: 0;
    min-height: var(--control-height-small);
    padding: var(--space-1) var(--space-2);
    border: var(--border-width) solid var(--color-line);
    background: none;
    color: var(--color-text-muted);
    font-family: var(--font-display);
    font-size: var(--text-xs);
    letter-spacing: var(--tracking-label);
    text-align: left;
    cursor: pointer;
  }

  .tab:hover {
    border-color: var(--color-line-strong);
    color: var(--color-text);
  }

  /* The chosen tab: an accent edge, a lighter ground, and `aria-selected`. */
  .tab.on {
    border-color: var(--color-accent);
    background: var(--color-dial);
    color: var(--color-text);
  }

  .name {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .note {
    flex: none;
    margin-left: auto;
    padding-left: var(--space-1);
    color: var(--color-accent);
    white-space: nowrap;
  }

  .gone .name {
    text-decoration: line-through;
  }

  .gone .note {
    color: var(--color-alert);
  }
</style>
