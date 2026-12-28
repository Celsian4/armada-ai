<!--
  After the battle: who won and by how much, four figures (damage dealt, dice luck, ships lost,
  damage stopped by defense tokens; in a game with squadrons also those lost and the points for them), the
  score round by round and the damage each ship dealt, then
  what to do next: watch the replay, play again, or leave.

  Every number is the server's `summary` message (armada/web/stats.py says what each one means);
  the page only adds them up for display. Players are called by their seat's name, the reader
  "You"; ships are named as on the game table (numbered when a fleet has several of one card).

  A finished game whose rules have changed since has a summary but no game to show: the replay is
  then not offered, and a line says why.

  The replay is a view of this screen (`Replay.svelte`), not a stage of the game: "Watch the
  replay" swaps the summary for it, and "Back to the summary" swaps back. It is fetched the first
  time and kept while this screen is shown.
-->
<script lang="ts">
  import { tick } from 'svelte'

  import ChartKey from '../components/ChartKey.svelte'
  import DamageBars, { type DamageGroup } from '../components/DamageBars.svelte'
  import ScoreChart, { type ScoreSeries } from '../components/ScoreChart.svelte'
  import { SIDE_TONES, TEXT } from '../config'
  import { api } from '../lib/api'
  import { figure, seriesLooks } from '../lib/chart'
  import type { Connection } from '../lib/connection'
  import { botLabel } from '../lib/format'
  import { sender } from '../lib/sender.svelte'
  import { leave } from '../lib/session'
  import type { TablePlayer, Tone } from '../lib/table'
  import type { LobbySeat, Options, Replay as ReplayAnswer, UnitDamage } from '../lib/types'
  import { Button, ConnectionStatus, focusHeading } from '../lib/ui'
  import { type Speaker, possessive, sentence, shipTitle } from '../lib/wording'
  import Replay from './Replay.svelte'

  let { connection }: { connection: Connection } = $props()
  const { lobby, game, summary, lastError, status } = $derived(connection)

  let options = $state<Options | null>(null)
  void api.options().then((answer) => (options = answer), () => undefined) // a bot is then called by its id

  const sum = (values: number[]) => values.reduce((total, value) => total + value, 0)

  // ---- who is who ----
  const seats = $derived($lobby?.seats ?? [])
  const stats = $derived($summary)
  const count = $derived(Math.max(stats?.scores.length ?? 0, seats.length))
  const found = $derived(seats.findIndex((seat) => seat.is_you))
  const you = $derived(found >= 0 ? found : null)
  const seatName = (seat: LobbySeat | undefined, index: number) =>
    !seat ? `Player ${index + 1}` : seat.bot === null ? seat.name || `Player ${index + 1}` : botLabel(seat.bot, options)
  /** Each player's own name, the reader's included (the headline names the winner by it). */
  const names = $derived(Array.from({ length: count }, (_, index) => seatName(seats[index], index)))
  /** Each player as the figures call them: the reader is "You". */
  const who = $derived<Speaker>({ you, names: names.map((name, index) => (index === you ? 'You' : name)) })
  const tones = $derived(Array.from({ length: count }, (_, index): Tone => SIDE_TONES[seats[index]?.faction ?? ''] ?? 'plain'))
  const looks = $derived(seriesLooks(tones))
  const players = $derived(
    who.names.map((name, index): TablePlayer => ({ name, tone: tones[index], edge: index === you ? 'Your edge' : `${name}'s edge` })),
  )
  /**
   * Whether anyone had squadrons in this game, for the words and figures about them. Where the game can no longer be
   * shown, by what it says of them: a summary from before there were any says nothing.
   */
  const withSquadrons = $derived(
    $game
      ? $game.scene.squadrons.length > 0
      : sum([...(stats?.squadrons_lost ?? []), ...(stats?.points_from_squadrons ?? [])]) > 0,
  )
  /** "Your ships", "Grace's ships"; with squadrons, "your fleet". */
  const shipsOf = (player: number) => `${possessive(who, player)} ${withSquadrons ? 'fleet' : 'ships'}`

  // ---- the result ----
  const result = $derived.by(() => {
    if (!stats) return null
    const winner = stats.winner
    const tag = (player: number) => `${names[player] ?? `Player ${player + 1}`}${player === you ? ' (you)' : ''}`
    const others = names.map((_, index) => index).filter((index) => index !== winner)
    const gap = Math.max(...stats.scores) - Math.min(...stats.scores)
    const how =
      gap === 0
        ? 'on the tie-break: the scores are level'
        : stats.margin === gap
          ? `by ${stats.margin} ${stats.margin === 1 ? 'point' : 'points'}`
          : `with a margin of victory of ${stats.margin}`
    return {
      headline: you === null ? `${names[winner]} won` : winner === you ? 'You won' : 'You lost',
      verdict: `${tag(winner)} beat ${others.map(tag).join(' and ')} ${how}.`,
    }
  })

  // ---- ships, named as on the table ----
  const scene = $derived($game?.scene ?? null)
  const titleOf = (unit: UnitDamage) => (scene ? shipTitle(scene, unit.uid) : unit.name)
  const lost = $derived(
    (stats?.ships_lost ?? []).map((ship) => {
      const unit = stats?.damage_by_unit.find((one) => one.uid === ship.uid)
      return { ...ship, title: unit ? titleOf(unit) : ship.name }
    }),
  )

  // ---- the figures ----
  const each = <T,>(of: (player: number) => T) => names.map((_, player) => of(player))
  const dealt = $derived(each((player) => sum((stats?.damage_by_unit ?? []).filter((unit) => unit.player === player).map((unit) => unit.damage))))
  const other = $derived(each((player) => stats?.other_damage[player] ?? 0))
  /** What each fleet took: what the other players' ships dealt, and what no ship's attack did. */
  const taken = $derived(each((player) => sum(dealt.filter((_, dealer) => dealer !== player)) + other[player]))
  const lostCount = $derived(each((player) => lost.filter((ship) => ship.player === player).length))
  const luck = $derived(
    each((player) => {
      const dice = stats?.dice.find((one) => one.player === player)
      const actual = dice?.actual ?? 0
      const expected = dice?.expected ?? 0
      const off = actual - expected
      const shown = figure(Math.abs(off))
      return {
        // What is shown decides the word, so "0 over" is never written.
        short: expected === 0 && actual === 0 ? 'No dice' : shown === '0' ? 'Average' : `${shown} ${off > 0 ? 'over' : 'under'}`,
        detail:
          expected === 0 && actual === 0
            ? `${sentence(who.names[player])} rolled no attack dice.`
            : `${sentence(who.names[player])}: ${actual} damage rolled, ${figure(expected)} on average.`,
      }
    }),
  )

  // ---- the charts ----
  const series = $derived(
    each((player): ScoreSeries => ({ name: who.names[player], points: stats?.points_by_round[player] ?? [], look: looks[player] })),
  )
  const groups = $derived.by((): DamageGroup[] => {
    if (!stats) return []
    const fleets = each((player): DamageGroup => ({
      heading: sentence(shipsOf(player)),
      totalWord: 'dealt',
      look: looks[player],
      rows: stats.damage_by_unit
        .filter((unit) => unit.player === player)
        .map((unit) => ({
          name: titleOf(unit),
          value: unit.damage,
          said: `${sentence(possessive(who, player))} ${titleOf(unit)} dealt ${unit.damage} damage.`,
        })),
    }))
    if (sum(other) === 0) return fleets
    const elsewhere: DamageGroup = {
      heading: 'Obstacles and collisions',
      totalWord: 'taken',
      look: null,
      rows: each((player) => ({
        name: `To ${shipsOf(player)}`,
        value: other[player],
        said: `Obstacles and collisions did ${other[player]} damage to ${shipsOf(player)}.`,
      })),
    }
    return [...fleets, elsewhere]
  })
  const closing = $derived(`In all, ${each((player) => `${shipsOf(player)} took ${taken[player]} damage`).join(' and ')}.`)

  // ---- what next ----
  const outbox = sender(() => connection)
  const connected = $derived($status === 'open')
  let watching = $state(false)
  const switches = $derived(options?.features[$lobby?.settings.ruleset ?? ''])
  /** The replay once fetched, kept for as long as this screen is shown: watching again does not ask again. */
  let replay = $state.raw<ReplayAnswer | null>(null)
  let root = $state<HTMLElement>()

  async function watch(on: boolean): Promise<void> {
    watching = on
    await tick()
    // The view under the reader changed: focus goes to its heading, or back to the button that opened the replay.
    if (on) focusHeading(root)
    else root?.querySelector<HTMLElement>('[data-watch]')?.focus()
  }
</script>

<div class={['after', { watching }]} bind:this={root}>
  {#if watching && scene}
    <Replay {players} {who} settings={$lobby?.settings} {switches} bind:replay onclose={() => watch(false)} />
  {:else}
    <header class="top">
      <div class="result">
        <p class="meta">
          <span class="label">Game</span> <span class="number">{$lobby?.passcode ?? ''}</span>
          {#if stats}<span class="muted"> · {stats.rounds} {stats.rounds === 1 ? 'round' : 'rounds'} played</span>{/if}
        </p>
        <h1 class="label">After the battle</h1>
        {#if result}
          <p class="headline" data-headline>{result.headline}</p>
          <p class="verdict">{result.verdict}</p>
        {:else}
          <p class="verdict" role="status">The result is being worked out…</p>
        {/if}
      </div>
      {#if stats}
        <dl class="scores" aria-label="Final score">
          {#each stats.scores as score, player (player)}
            <div>
              <dt><ChartKey look={looks[player]} />{names[player]}</dt>
              <dd class="number">{score}</dd>
              {#if seats[player]?.faction}<dd class="side muted">{seats[player].faction}</dd>{/if}
            </div>
          {/each}
        </dl>
      {/if}
    </header>

    {#if stats}
      <section class="tiles" aria-label="The battle in figures">
        {@render tile(withSquadrons ? 'Damage dealt in attacks' : 'Damage dealt by ships',
          each((player) => String(dealt[player])),
          sum(other) > 0 ? ['Damage from obstacles and collisions is counted in the chart below.'] : [])}
        {@render tile('Dice luck', each((player) => luck[player].short), [...each((player) => luck[player].detail), TEXT.diceLuck])}
        {@render tile('Ships lost', each((player) => String(lostCount[player])),
          lost.map((ship) => `Round ${ship.round}: ${possessive(who, ship.player)} ${ship.title}.`))}
        {#if withSquadrons}
          {@render tile('Squadrons lost', each((player) => String(stats.squadrons_lost?.[player] ?? 0)), [])}
          {@render tile('Points from squadrons', each((player) => String(stats.points_from_squadrons?.[player] ?? 0)),
            ['Part of the score: what each side scored for the enemy squadrons it destroyed.'])}
        {/if}
        {@render tile('Damage stopped by defense tokens', each((player) => String(stats.damage_stopped[player] ?? 0)), [])}
      </section>

      <div class="charts">
        <div class="panel wide">
          <ScoreChart
            title="Score, round by round"
            note="Points for destroyed enemy ships{withSquadrons ? ' and squadrons' : ''}, added up over the rounds."
            {series}
          />
        </div>
        <div class="panel">
          <DamageBars
            title="Damage dealt by each ship{withSquadrons ? ' and squadron' : ''}"
            note={withSquadrons
              ? "Shields and squadrons' hull points removed, and damage cards dealt, by each one's attacks."
              : "Shields removed and damage cards dealt by each ship's attacks."}
            {groups}
            {closing}
          />
        </div>
      </div>
    {/if}

    <footer class="next">
      {#if $lastError}<p class="refusal" role="alert">{$lastError}</p>{/if}
      {#if outbox.notSent}<p class="refusal" role="alert">{TEXT.notSent}</p>{/if}
      <div class="buttons">
        {#if scene}
          <Button variant="primary" data-watch onclick={() => watch(true)}>Watch the replay</Button>
        {/if}
        <Button disabled={!connected || outbox.pending} onclick={() => outbox.send({ type: 'rematch' })}>Rematch</Button>
        <Button variant="quiet" onclick={leave}>Leave game</Button>
      </div>
      {#if stats && !scene}<p class="muted small" data-no-replay>{TEXT.noReplay}</p>{/if}
      <p class="muted small">{TEXT.rematch}</p>
      <ConnectionStatus {status} />
    </footer>
  {/if}
</div>

{#snippet tile(label: string, values: string[], lines: string[])}
  <div class="tile" data-tile={label}>
    <h2 class="label">{label}</h2>
    <dl class="pair">
      {#each values as value, player (player)}
        <div>
          <dd class="number">{value}</dd>
          <dt><ChartKey look={looks[player]} />{who.names[player]}</dt>
        </div>
      {/each}
    </dl>
    {#each lines as line, index (index)}<p class="muted small">{line}</p>{/each}
  </div>
{/snippet}

<style>
  .after {
    display: grid;
    gap: var(--space-5);
    max-width: var(--content-width);
    margin: 0 auto;
    padding: var(--space-6) var(--space-4);
  }

  /* The replay is a table screen: it takes the window's width and height. */
  .after.watching {
    max-width: none;
    padding: 0 var(--space-4) var(--space-3);
  }

  .top {
    display: flex;
    flex-wrap: wrap;
    align-items: end;
    justify-content: space-between;
    gap: var(--space-4) var(--space-6);
  }

  .result {
    display: grid;
    gap: var(--space-1);
    min-width: 0;
  }

  .headline {
    font-family: var(--font-display);
    font-size: var(--text-2xl);
    font-weight: var(--weight-display-strong);
    line-height: var(--leading-tight);
  }

  .verdict {
    font-size: var(--text-lg);
    color: var(--color-text-muted);
  }

  .scores {
    display: flex;
    gap: var(--space-6);
    margin: 0;
  }

  .scores div {
    display: grid;
    justify-items: end;
  }

  .scores dt,
  .pair dt {
    display: inline-flex;
    align-items: center;
    gap: var(--space-2);
    font-size: var(--text-sm);
  }

  .scores dd {
    margin: 0;
  }

  .scores .side {
    font-size: var(--text-sm);
  }

  .scores .number {
    font-size: var(--text-2xl);
    font-weight: var(--weight-display-strong);
    line-height: var(--leading-tight);
    font-variant-numeric: normal;
  }

  .tiles {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(var(--tile-min), 1fr));
    gap: var(--space-3);
  }

  .tile,
  .panel {
    padding: var(--space-4);
    border: var(--border-width) solid var(--color-line);
    background: var(--color-panel);
  }

  .tile {
    display: grid;
    align-content: start;
    gap: var(--space-2);
  }

  /* Each player's figure with their name under it, side by side. */
  .pair {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-2) var(--space-5);
    margin: 0;
  }

  .pair div {
    display: grid;
  }

  .pair dd {
    margin: 0;
    font-size: var(--text-xl);
    font-weight: var(--weight-display-strong);
    line-height: var(--leading-tight);
    /* A figure standing alone: its digits keep their own widths. */
    font-variant-numeric: normal;
  }

  .pair dt {
    color: var(--color-text-muted);
  }

  .small {
    font-size: var(--text-sm);
  }

  .charts {
    display: flex;
    flex-wrap: wrap;
    align-items: start;
    gap: var(--space-4);
  }

  .panel {
    flex: var(--column-side-grow) 1 var(--column-side-min);
    min-width: 0;
  }

  .panel.wide {
    flex: var(--column-main-grow) 1 var(--column-main-min);
  }

  .next {
    display: grid;
    gap: var(--space-2);
  }

  .buttons {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-3);
  }

  .refusal {
    color: var(--color-alert);
  }
</style>
