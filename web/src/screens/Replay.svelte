<!--
  The replay of the finished game: the table as it stood after every answer, read-only, with a
  timeline to step along it.

  The steps come from the server in one answer (`POST /api/replay`: one step for the start of the
  game and one after each answer, both sides' hidden information included, since the game is over).
  Until they arrive the screen says it is loading; a refusal is shown in the server's own sentence,
  with a way to ask again.

  Moving along: "Previous" and "Next", a slider over all steps, a button per round that goes to the
  round's first step, and "Play", which steps by itself at the chosen speed until "Pause" or the
  end. With focus anywhere in the replay, the keys of `REPLAY.keys` do the same (the slider and the
  buttons keep their own keys). A device that asks for less motion gets no "Play": the replay is
  stepped through by hand.

  Under the table: what the step was. The decision that was answered and the option chosen (in the
  table's own wording), or the dice, and the battle log's lines of that step (`step.log`: the lines
  the live table gave the reader for the same step, in the same words).

  The table is the game table's `PlayArea`, turned the reader's way, with its zoom; the ship the
  step's decision was about is outlined.
-->
<script lang="ts">
  import { onDestroy } from 'svelte'
  import { get } from 'svelte/store'

  import PhaseTracker from '../components/PhaseTracker.svelte'
  import PlayArea from '../components/PlayArea.svelte'
  import SideMark from '../components/SideMark.svelte'
  import { REDUCED_MOTION_QUERY, REPLAY, TEXT } from '../config'
  import { api } from '../lib/api'
  import { artFor } from '../lib/art'
  import { sentenceOf } from '../lib/format'
  import { seat } from '../lib/session'
  import type { TablePlayer } from '../lib/table'
  import type { Replay, ReplayStep } from '../lib/types'
  import { Button } from '../lib/ui'
  import { type Speaker, decisionTitle, logSentence, optionLabel, plain, playerName, sentence } from '../lib/wording'

  interface Props {
    /** The players as the table names them (the reader is "You"), by seat. */
    players: TablePlayer[]
    who: Speaker
    /** Back to the summary. */
    onclose: () => void
  }

  let { players, who, onclose }: Props = $props()
  const uid = $props.id()

  // ---- the steps ----
  /** The server's answer, as it came: megabytes of positions that never change, so not made reactive in depth. */
  let replay = $state.raw<Replay | null>(null)
  let problem = $state<string | null>(null)

  function load(): void {
    const held = get(seat)
    problem = null
    if (!held) {
      problem = TEXT.seatGone
      return
    }
    api.replay(held.passcode, held.token).then(
      (answer) => (replay = answer),
      (error: unknown) => (problem = sentenceOf(error)),
    )
  }
  load()

  const steps = $derived(replay?.steps ?? [])
  const last = $derived(Math.max(0, steps.length - 1))
  let index = $state(0)
  const step = $derived<ReplayStep | null>(steps[index] ?? null)
  const scene = $derived(step?.scene ?? null)
  /** The first step of each round, for the round buttons under the slider. */
  const rounds = $derived(
    steps.reduce<{ round: number; index: number }[]>((found, one, at) => {
      if (found.at(-1)?.round !== one.scene.round) found.push({ round: one.scene.round, index: at })
      return found
    }, []),
  )

  function go(to: number): void {
    index = Math.min(Math.max(to, 0), last)
  }

  // ---- playing by itself ----
  const still = typeof matchMedia === 'function' && matchMedia(REDUCED_MOTION_QUERY).matches
  let speed = $state<string>(REPLAY.defaultSpeed)
  let playing = $state(false)
  let timer: ReturnType<typeof setInterval> | null = null

  function pause(): void {
    playing = false
    if (timer !== null) clearInterval(timer)
    timer = null
  }

  function play(): void {
    if (still || steps.length < 2) return
    pause()
    if (index >= last) index = 0 // from the end, it starts over
    playing = true
    const stepMs = (REPLAY.speeds.find((one) => one.name === speed) ?? REPLAY.speeds[0]).stepMs
    timer = setInterval(() => {
      index = Math.min(index + 1, last)
      if (index >= last) pause()
    }, stepMs)
  }

  function setSpeed(name: string): void {
    speed = name
    if (playing) play() // at the new pace from here
  }

  /** A step by hand stops the playing: the reader has taken over. */
  function byHand(to: number): void {
    pause()
    go(to)
  }

  onDestroy(pause)

  // ---- keys ----
  function keyed(event: KeyboardEvent): void {
    if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey || !step) return
    const on = event.target instanceof HTMLElement ? event.target : null
    // A slider, a list of choices and a button have these keys for themselves.
    const ownsArrows = on?.matches('input, select') ?? false
    const ownsSpace = on?.matches('input, select, button') ?? false
    const has = (keys: readonly string[]) => keys.includes(event.key)
    const { keys } = REPLAY
    if (has(keys.toggle) && !(event.key === ' ' && ownsSpace)) (playing ? pause : play)()
    else if (ownsArrows) return
    else if (has(keys.previous)) byHand(index - 1)
    else if (has(keys.next)) byHand(index + 1)
    else if (has(keys.first)) byHand(0)
    else if (has(keys.last)) byHand(last)
    else return
    event.preventDefault()
  }

  // ---- what the step was ----
  /** The ship the answered decision was about: outlined on the table. */
  const about = $derived.by(() => {
    const asked = index > 0 ? steps[index - 1]?.scene.pending : null
    return asked?.type === 'decision' ? asked.ship : null
  })

  /** A title and an answer as one sentence: "Activate a ship: your CR90 Corvette A." */
  function joined(title: string, label: string): string {
    const gap = /[?!]$/.test(title) ? ' ' : ': '
    return `${title}${gap}${label}${/[.?!]$/.test(label) ? '' : '.'}`
  }

  const CHANCE: Record<string, string> = {
    roll: 'The attack dice were rolled.',
    roll_die: 'A die was rolled.',
    reshuffle: 'The damage deck was reshuffled.',
  }

  const told = $derived.by((): string[] => {
    if (!step) return []
    const lines: string[] = []
    const before = index > 0 ? steps[index - 1].scene : null
    const asked = before?.pending ?? null
    if (!before) lines.push('The game begins.')
    else if (asked?.type === 'decision') {
      const wording = { scene: before, who }
      const option = asked.options?.find((one) => one.index === step.answer)
      const title = decisionTitle(asked, wording)
      const name = sentence(playerName(who, asked.player))
      lines.push(`${name}: ${option ? joined(title, optionLabel(asked, option, wording)) : joined(title, 'answered')}`)
    } else if (asked?.type === 'chance') lines.push(CHANCE[asked.kind] ?? `${sentence(plain(asked.kind))}.`)
    for (const entry of step.log ?? []) lines.push(logSentence(entry, { scene: step.scene, who }))
    if (step.scene.game_over) lines.push('The game is over.')
    return lines
  })

  const onTable = $derived((scene?.ships ?? []).filter((ship) => !ship.destroyed))
</script>

<!-- svelte-ignore a11y_no_static_element_interactions (keys that repeat what the buttons and the slider inside do, while focus is anywhere in the replay) -->
<div class="replay" onkeydown={keyed}>
  <header class="top">
    <div class="title">
      <h1 class="label">Replay</h1>
      <p class="round" data-round>Round <span class="number">{scene?.round ?? '–'}</span></p>
    </div>
    {#if scene}
      <PhaseTracker phases={scene.rules.phases} phase={scene.phase} over={scene.game_over} />
      <span class="gap"></span>
      <span class="score">
        <span class="muted">Score</span>
        {#each scene.players as player, at (player.index)}
          {#if at}<span class="muted" aria-hidden="true">–</span>{/if}
          <span class="one">
            <SideMark player={player.index} tone={players[player.index]?.tone ?? 'plain'} />
            <span class="visually-hidden">{players[player.index]?.name}: </span><span class="number">{player.score}</span>
          </span>
        {/each}
      </span>
    {:else}
      <span class="gap"></span>
    {/if}
    <Button size="small" onclick={onclose}>Back to the summary</Button>
  </header>

  {#if problem}
    <div class="notice">
      <p class="refusal" role="alert">{problem}</p>
      <div><Button onclick={load}>Try again</Button></div>
    </div>
  {:else if !replay || !scene || !step}
    <p class="notice muted" role="status">Loading the replay…</p>
  {:else}
    <section class="board" aria-label="Table">
      <PlayArea
        area={scene.play_area}
        viewer={replay.you}
        obstacles={scene.obstacles}
        ships={onTable}
        {players}
        label="Play area at this step of the replay. Plus and minus zoom; the arrow keys move a zoomed view."
        zoomable
        selected={about}
        nameAlways={(ship) => !artFor({ id: ship.card_id })}
      />
    </section>

    <section class="timeline" aria-label="Timeline">
      <div class="controls">
        <Button size="small" disabled={index <= 0} onclick={() => byHand(index - 1)}>Previous</Button>
        {#if !still}
          <Button size="small" variant="primary" data-play onclick={playing ? pause : play}>{playing ? 'Pause' : 'Play'}</Button>
        {/if}
        <Button size="small" disabled={index >= last} onclick={() => byHand(index + 1)}>Next</Button>
        <span class="where" data-step>Step <span class="number">{index + 1}</span> of <span class="number">{steps.length}</span></span>
        {#if !still}
          <label class="speed">
            <span class="label">Speed</span>
            <select value={speed} onchange={(event) => setSpeed(event.currentTarget.value)}>
              {#each REPLAY.speeds as one (one.name)}<option value={one.name}>{one.name}</option>{/each}
            </select>
          </label>
        {/if}
      </div>
      {#if still}<p class="muted small">{TEXT.replayNoAutoPlay}</p>{/if}

      <div class="track">
        <label class="visually-hidden" for="{uid}-slider">Step of the replay</label>
        <input
          id="{uid}-slider"
          type="range"
          min="0"
          max={last}
          step="1"
          value={index}
          aria-valuetext="Step {index + 1} of {steps.length}, round {scene.round}"
          oninput={(event) => byHand(Number(event.currentTarget.value))}
        />
        <!-- Each round starts where its button stands along the slider. -->
        <ol class="rounds" aria-label="Rounds">
          {#each rounds as mark (mark.round)}
            <li style:left="{last > 0 ? (100 * mark.index) / last : 0}%">
              <button
                type="button"
                aria-label="Go to round {mark.round}"
                aria-current={mark.round === scene.round ? 'step' : undefined}
                onclick={() => byHand(mark.index)}
              >
                R{mark.round}
              </button>
            </li>
          {/each}
        </ol>
      </div>

      <!-- While it plays by itself a screen reader is not told every step; stepping by hand, it is. -->
      <div class="told" aria-live={playing ? 'off' : 'polite'} data-told>
        {#each told as line, at (at)}<p>{line}</p>{/each}
      </div>
    </section>
  {/if}
</div>

<style>
  .replay {
    --row-gap: var(--space-3);
    /* What the window's height leaves for the table, under the top row and above the timeline. */
    --play-area-max-height: max(var(--table-min-height), calc(100dvh - var(--table-header) - var(--replay-chrome)));
    display: grid;
    gap: var(--row-gap);
  }

  .top {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-2) var(--space-4);
    min-height: var(--table-header);
    border-bottom: var(--border-width) solid var(--color-line);
  }

  .title {
    white-space: nowrap;
  }

  .round {
    font-family: var(--font-display);
    font-size: var(--text-lg);
    font-weight: var(--weight-display-strong);
    line-height: var(--leading-tight);
  }

  .gap {
    flex: 1;
  }

  .score,
  .one {
    display: inline-flex;
    align-items: center;
    gap: var(--space-2);
    font-size: var(--text-sm);
    white-space: nowrap;
  }

  .notice {
    display: grid;
    gap: var(--space-3);
    padding: var(--space-6) 0;
  }

  .refusal {
    color: var(--color-alert);
  }

  .board {
    display: grid;
    justify-items: center;
    min-width: 0;
  }

  .timeline {
    display: grid;
    gap: var(--space-2);
    width: 100%;
    max-width: var(--content-width);
    margin: 0 auto;
  }

  .controls {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-2) var(--space-3);
  }

  .where {
    font-size: var(--text-sm);
    color: var(--color-text-muted);
  }

  .speed {
    display: inline-flex;
    align-items: center;
    gap: var(--space-2);
    margin-left: auto;
  }

  select {
    min-height: var(--control-height-small);
    padding: 0 var(--space-2);
    border: var(--border-width) solid var(--color-line-strong);
    background: var(--color-ground);
    color: var(--color-text);
    font: inherit;
    font-size: var(--text-sm);
  }

  .track {
    display: grid;
    gap: var(--space-1);
  }

  input[type='range'] {
    width: 100%;
    margin: 0;
    accent-color: var(--color-accent);
  }

  /* The round buttons stand along the slider, each where its round begins. */
  .rounds {
    position: relative;
    height: var(--control-height-small);
    margin: 0;
    padding: 0;
    list-style: none;
  }

  .rounds li {
    position: absolute;
    top: 0;
  }

  .rounds button {
    min-width: var(--control-height-small);
    min-height: var(--control-height-small);
    padding: 0 var(--space-1);
    border: 0;
    border-left: var(--border-width) solid var(--color-line-strong);
    background: none;
    color: var(--color-text-muted);
    font-family: var(--font-display);
    font-size: var(--text-xs);
    text-align: left;
    cursor: pointer;
  }

  .rounds button:hover,
  .rounds button[aria-current] {
    color: var(--color-text);
  }

  .rounds button[aria-current] {
    border-left-color: var(--color-accent);
    font-weight: var(--weight-display-strong);
  }

  .told {
    display: grid;
    gap: var(--space-1);
    min-height: calc(3 * var(--leading-body) * var(--text-sm));
    font-size: var(--text-sm);
  }

  .small {
    font-size: var(--text-sm);
  }
</style>
