<!--
  The replay of the finished game: the table as it stood after every answer, read-only, with a
  timeline to step along it.

  The steps come from the server in one answer (`POST /api/replay`: one step for the start of the
  game and one after each answer). Until they arrive the screen says it is loading; a refusal is
  shown in the server's own sentence, with a way to ask again. The answer is kept by the summary
  (`replay`, bindable), so watching again does not ask again.

  Whose side. Each step comes as the reader saw it then (`scene`: the other side's dials, face-down
  cards and hidden decisions stay hidden) and as it truly was (`open`). The reader's side is shown
  first; "Show both sides' hidden information" switches to the true one, with a list of every
  ship's set dials and face-down damage cards under the table.

  Moving along: "Previous" and "Next", a slider over all steps, a button per round that goes to the
  round's first step, and "Play", which steps by itself at the chosen speed until "Pause" or the
  end. With focus anywhere in the replay, the keys of `REPLAY.keys` do the same (the slider and the
  buttons keep their own keys). "Play" is offered also to a device that asks for less motion:
  stepping on a timer moves nothing on the screen, and the site's motion rules already drop the
  transitions.

  Under the table: what the step was. The decision that was answered and the option chosen (in the
  table's own wording), or the dice, and the battle log's lines of that step (`step.log`: the lines
  the live table gave the reader for the same step, in the same words).

  The table is the game table's `PlayArea`, turned the reader's way, with its zoom; the ship or squadron the
  step's decision was about is outlined. Where the step sent a squadron to a spot, suggested or free, its
  way there is drawn: the base it left, and a line to where it stands now.

  Face-up damage cards are public: each ship holding one at this step is listed under the step with its cards,
  which say what they do (`DamageCard`). When a step takes the card with the focus away, the focus goes to "Play".
-->
<script lang="ts">
  import { onDestroy, tick } from 'svelte'
  import { get } from 'svelte/store'

  import DamageCard from '../components/DamageCard.svelte'
  import PhaseTracker from '../components/PhaseTracker.svelte'
  import PlayArea from '../components/PlayArea.svelte'
  import SideMark from '../components/SideMark.svelte'
  import { REPLAY, TEXT } from '../config'
  import { api } from '../lib/api'
  import { artFor } from '../lib/art'
  import { commandLabel } from '../lib/commands'
  import { sentenceOf, switchedOff } from '../lib/format'
  import { seat } from '../lib/session'
  import type { TablePlayer } from '../lib/table'
  import type { Catalog, FeatureOption, OpenReplayScene, Point, Replay, ReplayScene, Settings } from '../lib/types'
  import { Button } from '../lib/ui'
  import {
    type Speaker,
    decisionTitle,
    logSentence,
    optionLabel,
    ownedBy,
    plain,
    playerName,
    sentence,
    shipTitle,
  } from '../lib/wording'

  interface Props {
    /** The players as the table names them (the reader is "You"), by seat. */
    players: TablePlayer[]
    who: Speaker
    /** Back to the summary. */
    onclose: () => void
    /** The game's settings (the lobby's): which rules' damage cards these are, and which switches were on. */
    settings?: Settings
    /** The rules' switches, for their names (the server's options). */
    switches?: FeatureOption[]
    /**
     * The server's answer once it has come (bindable): given, it is shown without asking again. The
     * summary keeps it for as long as it is shown, so watching again does not fetch it again.
     */
    replay?: Replay | null
  }

  let { players, who, onclose, settings, switches = [], replay = $bindable(null) }: Props = $props()
  const uid = $props.id()

  // ---- the steps ----
  // `replay` is the server's answer, as it came: megabytes of positions that never change (the summary keeps it raw).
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
  if (!replay) load()

  let catalog = $state.raw<Catalog | null>(null)
  void api.catalog().then((answer) => (catalog = answer), () => undefined) // a damage card is then only its name
  const cards = $derived(catalog?.damage_cards[settings?.ruleset ?? ''])

  /** Both sides' hidden information is shown: each step's `open` scene in place of the reader's own. */
  let open = $state(false)
  const steps = $derived(replay?.steps ?? [])
  const last = $derived(Math.max(0, steps.length - 1))
  let index = $state(0)
  /** A step as it is shown: the reader's side, or the true one. */
  const shown = (at: number): ReplayScene | null => (steps[at] ? (open ? steps[at].open : steps[at].scene) : null)
  const step = $derived(steps[index] ?? null)
  const scene = $derived(shown(index))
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
  let speed = $state<string>(REPLAY.defaultSpeed)
  let playing = $state(false)
  let timer: ReturnType<typeof setInterval> | null = null

  function pause(): void {
    playing = false
    if (timer !== null) clearInterval(timer)
    timer = null
  }

  function play(): void {
    if (steps.length < 2) return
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

  let root = $state<HTMLElement>()

  // A step can take away the card that has the focus, which would then be nowhere, and the keys above dead.
  $effect.pre(() => {
    void scene // before each change of what is shown
    const held = document.activeElement
    if (!root?.contains(held)) return
    void tick().then(() => {
      if (!held?.isConnected) root?.querySelector<HTMLElement>('[data-play]')?.focus()
    })
  })

  // ---- what the step was ----
  /** The decision this step answered, the scene it was asked in, and the option chosen (none for a free spot). */
  const answered = $derived.by(() => {
    const before = index > 0 ? shown(index - 1) : null
    const asked = before?.pending
    if (!before || asked?.type !== 'decision') return null
    return { before, asked, option: asked.options?.find((one) => one.index === step?.answer) ?? null }
  })

  /** The ship or squadron the answered decision was about: outlined on the table. */
  const about = $derived.by((): number | null => {
    if (!answered) return null
    const { asked, option } = answered
    const named = asked.context.find(([key]) => key === 'squadron')?.[1]
    return asked.ship ?? (option?.kind === 'squadron' ? option.squadron : typeof named === 'number' ? named : null)
  })

  /** The spot this step sent a squadron to, and the base it left; null for any other step. */
  const sentTo = $derived.by((): { from: Point; to: Point; radius: number; stayed: boolean } | null => {
    const option = answered?.option
    const to: Point | null = step?.spot ?? (option?.kind === 'spot' ? [option.x, option.y] : null)
    const squadron = answered?.before.squadrons.find((one) => one.uid === answered.asked.spot?.squadron)
    if (!to || !squadron) return null
    const from = squadron.centre
    return { from, to, radius: squadron.radius, stayed: from[0] === to[0] && from[1] === to[1] }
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
    if (!step || !scene) return []
    const lines: string[] = []
    const before = index > 0 ? shown(index - 1) : null
    const asked = before?.pending ?? null
    if (!before) lines.push('The game begins.')
    else if (asked?.type === 'decision') {
      const wording = { scene: before, who }
      const option = answered?.option ?? null
      const free = step.spot ? (sentTo?.stayed ? 'Stay where it is' : 'A free spot') : null
      const title = decisionTitle(asked, wording)
      const name = sentence(playerName(who, asked.player))
      lines.push(`${name}: ${joined(title, option ? optionLabel(asked, option, wording) : (free ?? 'answered'))}`)
    } else if (asked?.type === 'chance') lines.push(CHANCE[asked.kind] ?? `${sentence(plain(asked.kind))}.`)
    for (const entry of step.log ?? []) lines.push(logSentence(entry, { scene, who }))
    if (scene.game_over) lines.push('The game is over.')
    return lines
  })

  /** With both sides shown: each ship's set dials and face-down damage cards, which the table does not draw. */
  const secrets = $derived.by((): string[] => {
    const truth: OpenReplayScene | null = open && step ? step.open : null
    if (!truth) return []
    return truth.ships.flatMap((ship) => {
      const parts = [
        ...(ship.dials.length ? [`dials ${ship.dials.map(commandLabel).join(', ')}`] : []),
        ...(ship.facedown.length ? [`face-down damage ${ship.facedown.map(plain).join(', ')}`] : []),
      ]
      return parts.length ? [`${sentence(ownedBy(who, ship.owner, shipTitle(truth, ship.uid)))}: ${parts.join('; ')}.`] : []
    })
  })

  const onTable = $derived((scene?.ships ?? []).filter((ship) => !ship.destroyed))
  const damaged = $derived(onTable.filter((ship) => ship.faceup.length > 0))
</script>

<!-- svelte-ignore a11y_no_static_element_interactions (keys that repeat what the buttons and the slider inside do, while focus is anywhere in the replay) -->
<div class="replay" bind:this={root} onkeydown={keyed}>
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
        squadrons={scene.squadrons.filter((one) => !one.destroyed)}
        {players}
        cards={catalog?.cards}
        label="Play area at this step of the replay. Plus and minus zoom; the arrow keys move a zoomed view."
        zoomable
        selected={about}
        nameAlways={(ship) => !artFor(ship)}
      >
        {#snippet overlays()}
          {#if sentTo && !sentTo.stayed}
            {const { from, to, radius } = $derived(sentTo)}
            <g class="sent" data-sent-to={step.spot ? 'free' : 'suggested'}>
              <circle cx={from[0]} cy={from[1]} r={radius} />
              <line x1={from[0]} y1={from[1]} x2={to[0]} y2={to[1]} />
            </g>
          {/if}
        {/snippet}
      </PlayArea>
    </section>

    <section class="timeline" aria-label="Timeline">
      <div class="controls">
        <Button size="small" disabled={index <= 0} onclick={() => byHand(index - 1)}>Previous</Button>
        <Button size="small" variant="primary" data-play onclick={playing ? pause : play}>{playing ? 'Pause' : 'Play'}</Button>
        <Button size="small" disabled={index >= last} onclick={() => byHand(index + 1)}>Next</Button>
        <span class="where" data-step>Step <span class="number">{index + 1}</span> of <span class="number">{steps.length}</span></span>
        <label class="hidden-toggle">
          <input type="checkbox" bind:checked={open} />
          <span>{TEXT.replayShowHidden}</span>
        </label>
        <label class="speed">
          <span class="label">Speed</span>
          <select value={speed} onchange={(event) => setSpeed(event.currentTarget.value)}>
            {#each REPLAY.speeds as one (one.name)}<option value={one.name}>{one.name}</option>{/each}
          </select>
        </label>
      </div>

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
      {#if damaged.length}
        <section class="damage" aria-label={TEXT.replayFaceup}>
          <span class="label">{TEXT.replayFaceup}</span>
          {#each damaged as ship (ship.uid)}
            <div class="damaged">
              <span id="{uid}-damage-{ship.uid}">{sentence(ownedBy(who, ship.owner, shipTitle(scene, ship.uid)))}</span>
              <ul aria-labelledby="{uid}-damage-{ship.uid}">
                {#each ship.faceup as card, at (at)}
                  {const info = $derived(cards?.[card] ?? null)}
                  {const off = $derived(switchedOff(info, settings?.features ?? {}, switches))}
                  <DamageCard name={sentence(plain(card))} card={info} {off} />
                {/each}
              </ul>
            </div>
          {/each}
        </section>
      {/if}
      {#if open}
        <section class="secrets" aria-label="Hidden information at this step" data-hidden>
          {#if secrets.length}
            <ul>{#each secrets as line, at (at)}<li>{line}</li>{/each}</ul>
          {:else}
            <p class="muted small">{TEXT.replayNothingHidden}</p>
          {/if}
        </section>
      {/if}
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

  /* The way a squadron was sent, in the maneuver colour, as a ship's last move on the table. */
  .sent {
    fill: none;
    stroke: var(--color-maneuver);
    stroke-width: var(--table-line-width-strong);
    stroke-dasharray: var(--table-dash-dot);
    stroke-linecap: round;
    pointer-events: none;
  }

  .sent > * {
    vector-effect: non-scaling-stroke;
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

  .hidden-toggle {
    display: inline-flex;
    align-items: center;
    gap: var(--space-2);
    font-size: var(--text-sm);
    accent-color: var(--color-accent);
  }

  .damage {
    display: grid;
    gap: var(--space-1);
    font-size: var(--text-sm);
  }

  .damaged {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-1) var(--space-2);
  }

  .damaged ul {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-1);
    margin: 0;
    padding: 0;
    list-style: none;
  }

  .secrets ul {
    display: grid;
    gap: var(--space-1);
    margin: 0;
    padding-left: var(--space-4);
    font-size: var(--text-sm);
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
