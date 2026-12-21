<!--
  TASK 17 REPLACES THIS FILE with the dice tray (and its place in screens/Table.svelte).

  The attack being resolved, to read only: who attacks whom and through which hull zones, at what
  range, the dice as they lie, and the damage so far. It is `scene.attack` as it is: nothing is
  worked out here but the words (the damage is the engine's own `damage`, or its `pool_damage`
  while the total is not final). Both players are sent the same attack, so both see this.

  Each die is a pip in its colour with its colour and face in words beside it; a die spent as an
  accuracy says so. Nothing here can be pressed: the attack's decisions are answered below it.
-->
<script lang="ts">
  import type { Attack } from '../lib/types'
  import { type Wording, faceWords, plain, sentence, shipOf } from '../lib/wording'
  import DiePip from './DiePip.svelte'

  interface Props {
    attack: Attack
    wording: Wording
  }

  let { attack, wording }: Props = $props()

  const defender = $derived(wording.scene.ships.find((ship) => ship.uid === attack.defender) ?? null)
  const tokenName = (index: number) => plain(defender?.tokens[index]?.[0] ?? `token ${index + 1}`)
  const locked = $derived(attack.locked_tokens.map(tokenName))
  const spent = $derived(attack.spent_types.map(plain))
  const final = $derived(attack.damage !== null)
</script>

<section class="attack chamfer" aria-label="Attack being resolved" data-attack>
  <h2 class="label">Attack</h2>
  <p class="who">
    <span data-attacker={attack.attacker}>{sentence(shipOf(wording, attack.attacker))}, {plain(attack.attacking_zone)} hull zone</span>
    <span class="muted">attacks</span>
    <span data-defender={attack.defender}>{shipOf(wording, attack.defender)}, {plain(attack.defending_zone)} hull zone</span>
  </p>
  <p class="small muted">At {plain(attack.range)} range{attack.obstructed ? ', obstructed' : ''}.</p>

  {#if attack.pool.length}
    <ul class="dice" aria-label="Attack dice">
      {#each attack.pool as die, index (index)}
        <li class={{ spent: die.spent }} data-pool-die={index}>
          <DiePip color={die.color} />
          <span>{sentence(die.color)}: {faceWords(die.face)}{#if die.spent}<span class="muted">{' '}(spent)</span>{/if}{#if die.locked}<span class="muted">{' '}(locked)</span>{/if}</span>
        </li>
      {/each}
    </ul>
  {:else}
    <p class="small muted">The dice have not been rolled yet.</p>
  {/if}

  <p class="damage" data-attack-damage={attack.damage ?? attack.pool_damage}>
    <span class="muted">{final ? 'Damage' : 'Damage so far'}</span>
    <span class="number total">{attack.damage ?? attack.pool_damage}</span>
    {#if !final}<span class="small muted">before defense tokens and the critical effect</span>{/if}
  </p>
  {#if locked.length}<p class="small">Defense tokens locked by accuracy: {locked.join(', ')}.</p>{/if}
  {#if spent.length}<p class="small">Defense tokens spent: {spent.join(', ')}.</p>{/if}
  {#if attack.critical}<p class="small">Critical effect: {plain(attack.critical)}.</p>{/if}
</section>

<style>
  .attack {
    display: grid;
    gap: var(--space-1);
    padding: var(--space-3) var(--space-4);
    background: var(--color-panel);
  }

  .who {
    font-family: var(--font-display);
    font-size: var(--text-sm);
  }

  .dice {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-1) var(--space-3);
    margin: 0;
    padding: 0;
    list-style: none;
    font-size: var(--text-sm);
  }

  .dice li {
    display: inline-flex;
    align-items: center;
    gap: var(--space-1);
    white-space: nowrap;
  }

  /* A die spent as an accuracy no longer counts: said in words; the faint look only supports it. */
  .dice .spent {
    opacity: var(--opacity-disabled);
  }

  .damage {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    gap: var(--space-2);
    font-size: var(--text-sm);
  }

  .total {
    color: var(--color-accent);
    font-size: var(--text-lg);
    font-weight: var(--weight-display-strong);
  }

  .small {
    font-size: var(--text-sm);
  }
</style>
