<!--
  The attack being resolved, as a tray of dice: who attacks whom through which hull zones and at
  what range (a squadron is named alone: it has neither), the pool counted by colour, each die as it
  lies, and the damage so far. It is
  `scene.attack` as it is: nothing is worked out here but the words and the drawings (the damage
  is the engine's own `damage`, or its `pool_damage` while the total is not final). Both players
  are sent the same attack, so both see this. Nothing here can be pressed: the attack's decisions
  are answered below it.

  A die's colour is never told by colour alone: each colour has its own shape (red a square,
  blue a diamond, black an octagon with a pale rim; a colour the theme does not know is a dashed
  circle) and its name is written beside it. The face shows one icon per hit, critical and
  accuracy it carries (a dot, a four-pointed star, a ringed cross), and is written out too. A die
  spent as an accuracy says so.
-->
<script lang="ts" module>
  import { COUNTER, SALVO } from '../lib/wording'

  /** Each die colour's shape, inside a box from -10 to 10. */
  const SHAPES: Record<string, { shape: string; path: string }> = {
    red: { shape: 'square', path: 'M-8 -8 H8 V8 H-8 Z' },
    blue: { shape: 'diamond', path: 'M0 -10 L10 0 L0 10 L-10 0 Z' },
    black: { shape: 'octagon', path: 'M-4 -9.5 H4 L9.5 -4 V4 L4 9.5 H-4 L-9.5 4 V-4 Z' },
  }
  const UNKNOWN = { shape: 'circle', path: 'M0 -9 A9 9 0 1 1 -0.01 -9 Z' }
  /** The icons a face can show, centred on 0 0, at most about 3 across. */
  const ICONS: Record<string, string> = {
    hit: 'M0 -2.6 A2.6 2.6 0 1 1 -0.01 -2.6 Z',
    crit: 'M0 -3.4 L0.9 -0.9 L3.4 0 L0.9 0.9 L0 3.4 L-0.9 0.9 L-3.4 0 L-0.9 -0.9 Z',
    accuracy: 'M0 -2.6 A2.6 2.6 0 1 1 -0.01 -2.6 M0 -3.6 V3.6 M-3.6 0 H3.6',
  }
  const ICON_ORDER = ['hit', 'crit', 'accuracy']
  const ICON_STEP = 7
  /** Per kind of attack, what the tray calls it and its verb. */
  const KINDS: Record<string, { title: string; verb: string }> = {
    ship: { title: 'Attack', verb: 'attacks' },
    [SALVO]: { title: 'Salvo attack', verb: 'fires back at' },
    [COUNTER]: { title: 'Counter attack', verb: 'strikes back at' },
  }
</script>

<script lang="ts">
  import type { Attack, PoolDie } from '../lib/types'
  import { type Wording, faceWords, plain, sentence, shipOf } from '../lib/wording'

  interface Props {
    attack: Attack
    wording: Wording
  }

  let { attack, wording }: Props = $props()

  const squadronBy = (uid: number) => wording.scene.squadrons?.find((squadron) => squadron.uid === uid) ?? null
  const defender = $derived(
    wording.scene.ships.find((ship) => ship.uid === attack.defender) ?? squadronBy(attack.defender),
  )
  /** The hull zone after a ship's name; a squadron has none. */
  const zoneWords = (zone: string | null) => (zone === null ? '' : `, ${plain(zone)} hull zone`)
  const kind = $derived(Object.hasOwn(KINDS, attack.kind) ? KINDS[attack.kind] : KINDS.ship)
  /** A squadron's reach is not one of the ruler's ranges, whatever the server calls it. */
  const how = $derived([
    ...(squadronBy(attack.attacker) ? [] : [`at ${plain(attack.range)} range`]),
    ...(attack.kind === 'snipe' ? ['from farther away (snipe)'] : []),
    ...(attack.obstructed ? ['obstructed'] : []),
  ])
  const tokenName = (index: number) => plain(defender?.tokens[index]?.[0] ?? `token ${index + 1}`)
  const locked = $derived(attack.locked_tokens.map(tokenName))
  const spentTokens = $derived(attack.spent_types.map(plain))
  const final = $derived(attack.damage !== null)

  /** The pool counted by colour, in the order the colours first come: "2 red, 1 blue". */
  const counts = $derived.by(() => {
    const by = new Map<string, number>()
    for (const die of attack.pool) by.set(die.color, (by.get(die.color) ?? 0) + 1)
    return [...by].map(([colour, count]) => `${count} ${colour}`)
  })
  const spentDice = $derived(attack.pool.filter((die) => die.spent).length)

  /** The faces in words, one line per colour: "Red: hit + hit, accuracy (spent)". */
  const faces = $derived.by(() => {
    const by = new Map<string, string[]>()
    for (const die of attack.pool)
      by.set(die.color, [...(by.get(die.color) ?? []), `${faceWords(die.face)}${die.spent ? ' (spent)' : ''}${die.locked ? ' (locked)' : ''}`])
    return [...by].map(([colour, all]) => ({ colour, words: all.join(', ') }))
  })

  const shapeOf = (die: PoolDie) => SHAPES[die.color] ?? UNKNOWN
  /** One icon per hit, crit and accuracy of the face, in a row across the die. */
  function iconsOf(die: PoolDie): { icon: string; x: number }[] {
    const all = ICON_ORDER.flatMap((icon) => Array.from({ length: die.icons[icon] ?? 0 }, () => icon))
    return all.map((icon, place) => ({ icon, x: (place - (all.length - 1) / 2) * ICON_STEP }))
  }
</script>

<section class="tray chamfer" aria-label="Attack being resolved" data-attack>
  <h2 class="label">{kind.title}</h2>
  <p class="who">
    <span data-attacker={attack.attacker}
      >{sentence(shipOf(wording, attack.attacker))}{zoneWords(attack.attacking_zone)}</span
    >
    <span class="muted">{kind.verb}</span>
    <span data-defender={attack.defender}>{shipOf(wording, attack.defender)}{zoneWords(attack.defending_zone)}</span>
  </p>
  {#if how.length}<p class="small muted">{sentence(how.join(', '))}.</p>{/if}

  {#if attack.pool.length}
    <p class="small" data-testid="dice-count">
      {attack.pool.length} {attack.pool.length === 1 ? 'die' : 'dice'}: {counts.join(', ')}{#if spentDice}; {spentDice} spent{/if}
    </p>
    <ul class="dice" aria-label="Attack dice">
      {#each attack.pool as die, index (index)}
        <li class={{ spent: die.spent }} data-pool-die={index}>
          <svg
            class="die"
            viewBox="-11 -11 22 22"
            aria-hidden="true"
            focusable="false"
            data-die
            data-color={die.color}
            data-shape={shapeOf(die).shape}
          >
            <path class="body" d={shapeOf(die).path} />
            {#each iconsOf(die) as { icon, x }, place (place)}
              <path class="icon icon-{icon}" data-icon={icon} transform="translate({x} 0)" d={ICONS[icon]} />
            {/each}
          </svg>
          <!-- Each die in words for a screen reader; in sight the words come once per colour, under the dice. -->
          <span class="visually-hidden">{sentence(die.color)}: {faceWords(die.face)}{die.spent ? ' (spent)' : ''}{die.locked ? ' (locked)' : ''}</span>
        </li>
      {/each}
    </ul>
    <p class="faces small" aria-hidden="true" data-faces>
      {#each faces as { colour, words } (colour)}<span><strong>{sentence(colour)}:</strong> {words}</span>{/each}
    </p>
  {:else if attack.spent_types.length}
    <!-- Tokens are spent after the roll, so an empty pool here was cancelled, not unrolled. -->
    <p class="small muted">No dice left.</p>
  {:else}
    <p class="small muted">The dice have not been rolled yet.</p>
  {/if}

  <p class="damage" data-attack-damage={attack.damage ?? attack.pool_damage}>
    <span class="muted">{final ? 'Damage' : 'Damage so far'}</span>
    <span class="number total">{attack.damage ?? attack.pool_damage}</span>
    {#if !final}<span class="small muted">before defense tokens and the critical effect</span>{/if}
  </p>
  {#if locked.length}<p class="small">Defense tokens locked by accuracy: {locked.join(', ')}.</p>{/if}
  {#if spentTokens.length}<p class="small">Defense tokens spent: {spentTokens.join(', ')}.</p>{/if}
  {#if attack.critical}<p class="small">Critical effect: {plain(attack.critical)}.</p>{/if}
</section>

<style>
  .tray {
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
    gap: var(--space-2);
    margin: 0;
    padding: 0;
    list-style: none;
    font-size: var(--text-sm);
  }

  .dice li {
    display: inline-flex;
  }

  .faces {
    display: flex;
    flex-wrap: wrap;
    gap: 0 var(--space-3);
  }

  .die {
    flex: none;
    width: var(--die-face-size);
    height: var(--die-face-size);
  }

  .body {
    stroke: var(--color-line-strong);
    stroke-width: var(--die-line);
    stroke-dasharray: var(--die-unknown-dash);
    fill: none;
  }

  [data-color='red'] .body {
    fill: var(--color-die-red);
    stroke: var(--color-die-red);
    stroke-dasharray: none;
  }

  [data-color='blue'] .body {
    fill: var(--color-die-blue);
    stroke: var(--color-die-blue);
    stroke-dasharray: none;
  }

  [data-color='black'] .body {
    fill: var(--color-die-black);
    stroke: var(--color-die-black-edge);
    stroke-dasharray: none;
  }

  .icon {
    fill: var(--color-text);
    stroke: none;
  }

  .icon-accuracy {
    fill: none;
    stroke: var(--color-text);
    stroke-width: var(--die-icon-line);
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
