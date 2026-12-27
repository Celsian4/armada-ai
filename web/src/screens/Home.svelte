<!--
  The home screen: create a game (rules, fleet points, play area, move timer), join one with a passcode, or go
  back into a recent one. What a new game can be set to comes from the server (`api.options()`);
  what the server refuses is shown, in its own words, beside the form that was sent, and the field
  the sentence is about (when it says which) is marked and tied to it. Only one of the two forms is
  asked at a time.

  Opened from an invite link (`/?join=PASSCODE`) the join form comes first, filled in. If this
  browser still holds a seat in another game (`setAside`), a line offers the way back to it.
-->
<script lang="ts">
  import { FIELD_OF_ERROR, PLAYER_NAME_STORAGE_KEY } from '../config'
  import { api } from '../lib/api'
  import { durationText, minutesOf, presetLabel, secondsOf, sentenceOf, tidyPasscode } from '../lib/format'
  import { type RecentGame, loadRecentGames, recentGames, rememberGame } from '../lib/recent'
  import { enter, forgetInvite, invitedTo, notice, resumeSetAside, setAside } from '../lib/session'
  import type { FeatureOption, NewSettings, Options, Seat } from '../lib/types'
  import { Button, ChoicePills, Panel, TextField } from '../lib/ui'

  /** The value of the "Custom" pill; a preset's value is its points or seconds, or its name after `PRESET`. */
  const CUSTOM = 'custom'
  const PRESET = 'preset:'
  const NO_TIMER = 'off'

  function savedName(): string {
    try {
      return localStorage.getItem(PLAYER_NAME_STORAGE_KEY) ?? ''
    } catch {
      return '' // the browser refuses storage
    }
  }

  const invited = invitedTo() !== ''
  let name = $state(savedName())
  const uid = $props.id()

  /** The field a refusal is about, when its sentence says so; null when it is about the whole form. */
  type Field = keyof typeof FIELD_OF_ERROR
  function fieldOf(sentence: string | null, among: readonly Field[]): Field | null {
    return among.find((field) => sentence !== null && FIELD_OF_ERROR[field].test(sentence)) ?? null
  }

  // ---- what the server offers ----
  let options = $state<Options | null>(null)
  let optionsError = $state<string | null>(null)

  let ruleset = $state('')
  let pointsChoice = $state(CUSTOM)
  let customPoints = $state<number | null>(null)
  let areaChoice = $state(CUSTOM)
  let customWidth = $state<number | null>(null)
  let customLength = $state<number | null>(null)
  let timerChoice = $state(NO_TIMER)
  let customMinutes = $state<number | null>(null)
  /** By ruleset id, each of its switches as chosen: changing the rules keeps each one's own choices. */
  let switches = $state<Record<string, Record<string, boolean>>>({})
  const offeredSwitches = $derived<FeatureOption[]>(options?.features[ruleset] ?? [])
  /** The id of a switch's help text; by its place, since a name from the rules' data need not suit an id. */
  const switchHelpId = (index: number) => `${uid}-switch-${index}-help`

  async function askOptions(): Promise<void> {
    optionsError = null
    try {
      const offered = await api.options()
      // Start from the server's defaults. Default points and a default move timer that are not a preset,
      // and the sides of a custom table, start in the "custom" fields.
      const { points, play_area } = offered.defaults
      const timer = offered.move_timer
      const area = offered.play_areas.presets.find((preset) => preset.name === play_area)
      ruleset = offered.default_ruleset
      pointsChoice = offered.points.presets.includes(points) ? String(points) : CUSTOM
      customPoints = points
      areaChoice = area ? PRESET + area.name : CUSTOM
      customWidth = area?.width_in ?? offered.play_areas.custom.min_in
      customLength = area?.length_in ?? offered.play_areas.custom.min_in
      timerChoice = !timer.default ? NO_TIMER : timer.presets.includes(timer.default) ? String(timer.default) : CUSTOM
      customMinutes = minutesOf(timer.default || timer.min)
      switches = Object.fromEntries(
        Object.entries(offered.features).map(([id, features]) => [
          id,
          Object.fromEntries(features.map((feature) => [feature.name, feature.default])),
        ]),
      )
      options = offered
    } catch (error) {
      optionsError = sentenceOf(error)
    }
  }

  loadRecentGames()
  void askOptions()

  // ---- taking a seat ----
  function take(seat: Seat): void {
    const used = name.trim()
    try {
      localStorage.setItem(PLAYER_NAME_STORAGE_KEY, used)
    } catch {
      // The browser refuses storage: the name is typed again next time.
    }
    rememberGame(seat, used)
    forgetInvite() // an invite link has done its work: a reload must not offer to join again
    enter(seat)
  }

  /** True while either form is being asked: neither can be sent until the server has answered. */
  let busy = $state(false)
  let createError = $state<string | null>(null)
  let joinError = $state<string | null>(null)
  const createErrorId = `${uid}-create-error`
  const joinErrorId = `${uid}-join-error`
  const createAbout = $derived(fieldOf(createError, ['name', 'points', 'size', 'timer']))
  const joinAbout = $derived(fieldOf(joinError, ['name', 'passcode']))
  /** The id of the sentence that says what is wrong with the name, whichever form it stands in. */
  const nameErrorId = $derived(createAbout === 'name' ? createErrorId : joinAbout === 'name' ? joinErrorId : null)

  /** The move timer in seconds, null for off. */
  function moveSeconds(): number | null {
    if (timerChoice !== CUSTOM) return timerChoice === NO_TIMER ? null : Number(timerChoice)
    // No time in the custom field is a mistake, but null and 0 would be "off" to the server: '' it refuses, in its words.
    return secondsOf(customMinutes ?? 0) || ('' as unknown as number)
  }

  function settings(): NewSettings {
    // An empty number field is sent as it is (null): the server says what it must be.
    return {
      ruleset,
      points_limit: (pointsChoice === CUSTOM ? customPoints : Number(pointsChoice)) as number,
      play_area:
        areaChoice === CUSTOM ? [customWidth as number, customLength as number] : areaChoice.slice(PRESET.length),
      features: { ...switches[ruleset] },
      move_seconds: moveSeconds(),
    }
  }

  async function create(event: SubmitEvent): Promise<void> {
    event.preventDefault()
    if (busy) return
    createError = null
    notice.set(null)
    busy = true
    try {
      take(await api.createLobby(settings(), name))
    } catch (error) {
      createError = sentenceOf(error)
    } finally {
      busy = false
    }
  }

  let passcode = $state(invitedTo())

  /**
   * Show the passcode as the server spells one (upper case, no blanks, no longer than its passcodes)
   * while it is typed. The caret stays where the player is typing: writing a new value into an input
   * sends it to the end, so it is put back after what was typed before it.
   */
  function passcodeTyped(event: Event & { currentTarget: HTMLInputElement }): void {
    const input = event.currentTarget
    const tidy = tidyPasscode(input.value).slice(0, options?.passcode_length)
    if (input.value !== tidy) {
      const caret = Math.min(tidyPasscode(input.value.slice(0, input.selectionStart ?? input.value.length)).length, tidy.length)
      input.value = tidy
      input.setSelectionRange(caret, caret)
    }
    passcode = tidy
  }

  async function join(event: SubmitEvent): Promise<void> {
    event.preventDefault()
    if (busy) return
    joinError = null
    notice.set(null)
    busy = true
    try {
      take(await api.join(passcode, name))
    } catch (error) {
      joinError = sentenceOf(error)
    } finally {
      busy = false
    }
  }

  function comeBack(game: RecentGame): void {
    rememberGame(game, game.name) // moves it to the top of the list
    enter(game)
  }

  const day = (when: number) => new Date(when).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })
</script>

<div class="home">
  <header class="top">
    <svg class="mark" viewBox="0 0 32 32" aria-hidden="true"><path d="M16 3 L29 27 L16 21 L3 27 Z" /></svg>
    <h1>Armada</h1>
  </header>

  <p class="lead muted">
    Create a game, choose the rules, and send a friend the passcode. An empty seat can be filled by a bot.
  </p>

  {#if $notice}
    <Panel tone="alert">
      <p role="alert">{$notice}</p>
    </Panel>
  {/if}

  {#if $setAside}
    <p class="aside">
      <span>You are still in game <span class="number code">{$setAside.passcode}</span>.</span>
      <Button size="small" onclick={resumeSetAside}>Return to it</Button>
    </p>
  {/if}

  <div class="name">
    <TextField
      label="Your name"
      errorId={nameErrorId}
      bind:value={name}
      maxlength={options?.name_max_chars}
      autocomplete="nickname"
      hint="The other player sees this name."
    />
  </div>

  <div class={['columns', { invited }]}>
    <div class="main">
      <Panel>
        <h2 id="new-game">New game</h2>
        {#if options}
          <form class="rows" aria-labelledby="new-game" novalidate onsubmit={create}>
            <ChoicePills
              legend="Rules"
              name="ruleset"
              choices={options.rulesets.map((r) => ({ value: r.id, label: r.title }))}
              bind:value={ruleset}
            />

            {#if offeredSwitches.length}
              <fieldset class="switches">
                <legend class="muted small">Rules options</legend>
                {#each offeredSwitches as feature, index (feature.name)}
                  <div class="switch">
                    <label>
                      <input
                        type="checkbox"
                        aria-describedby={switchHelpId(index)}
                        bind:checked={switches[ruleset][feature.name]}
                      />
                      {feature.title}
                    </label>
                    <p class="muted small" id={switchHelpId(index)}>{feature.description}</p>
                  </div>
                {/each}
              </fieldset>
            {/if}

            <div class="rows tight">
              <ChoicePills
                legend="Fleet points"
                name="points"
                choices={[
                  ...options.points.presets.map((p) => ({ value: String(p), label: String(p) })),
                  { value: CUSTOM, label: 'Custom' },
                ]}
                bind:value={pointsChoice}
              />
              {#if pointsChoice === CUSTOM}
                <TextField
                  label="Points for each fleet"
                  type="number"
                  inputmode="numeric"
                  width="short"
                  min={options.points.min}
                  max={options.points.max}
                  bind:value={customPoints}
                  errorId={createAbout === 'points' ? createErrorId : null}
                  hint="From {options.points.min} to {options.points.max}."
                />
              {/if}
            </div>

            <div class="rows tight">
              <ChoicePills
                legend="Play area"
                name="play-area"
                choices={[
                  ...options.play_areas.presets.map((area) => ({
                    value: PRESET + area.name,
                    label: presetLabel(area),
                  })),
                  { value: CUSTOM, label: 'Custom size' },
                ]}
                bind:value={areaChoice}
              />
              {#if areaChoice === CUSTOM}
                <div class="size">
                  <TextField
                    label="Width (inches)"
                    type="number"
                    inputmode="decimal"
                    width="short"
                    step="any"
                    min={options.play_areas.custom.min_in}
                    max={options.play_areas.custom.max_in}
                    bind:value={customWidth}
                    errorId={createAbout === 'size' ? createErrorId : null}
                  />
                  <span class="times muted" aria-hidden="true">×</span>
                  <TextField
                    label="Length (inches)"
                    type="number"
                    inputmode="decimal"
                    width="short"
                    step="any"
                    min={options.play_areas.custom.min_in}
                    max={options.play_areas.custom.max_in}
                    bind:value={customLength}
                    errorId={createAbout === 'size' ? createErrorId : null}
                  />
                </div>
                <p class="muted small">
                  Each side from {options.play_areas.custom.min_in} to {options.play_areas.custom.max_in} inches. Deployment
                  zones and obstacles are fitted to the table.
                </p>
              {/if}
            </div>

            <div class="rows tight">
              <ChoicePills
                legend="Move timer"
                name="move-timer"
                choices={[
                  { value: NO_TIMER, label: 'Off' },
                  ...options.move_timer.presets.map((seconds) => ({
                    value: String(seconds),
                    label: durationText(seconds, true),
                  })),
                  { value: CUSTOM, label: 'Custom' },
                ]}
                bind:value={timerChoice}
              />
              {#if timerChoice === CUSTOM}
                <TextField
                  label="Minutes for each turn"
                  type="number"
                  inputmode="decimal"
                  width="short"
                  step="any"
                  min={minutesOf(options.move_timer.min)}
                  max={minutesOf(options.move_timer.max)}
                  bind:value={customMinutes}
                  errorId={createAbout === 'timer' ? createErrorId : null}
                  hint="From {minutesOf(options.move_timer.min)} to {minutesOf(options.move_timer.max)}."
                />
              {/if}
              {#if timerChoice !== NO_TIMER}
                <p class="muted small">
                  Each player's time for a turn. When it runs out, the game moves for them and does as little as the rules
                  allow.
                </p>
              {/if}
            </div>

            {#if createError}<p class="error" role="alert" id={createErrorId}>{createError}</p>{/if}
            <div><Button variant="primary" type="submit" disabled={busy}>Create game</Button></div>
          </form>
        {:else if optionsError}
          <div class="rows">
            <p class="error" role="alert">{optionsError}</p>
            <div><Button onclick={askOptions}>Try again</Button></div>
          </div>
        {:else}
          <p class="muted">Asking the game server what a game can be…</p>
        {/if}
      </Panel>
    </div>

    <aside class="side">
      <Panel tone={invited ? 'accent' : 'plain'}>
        <h2 id="join-game">Join a game</h2>
        <form class="rows" aria-labelledby="join-game" novalidate onsubmit={join}>
          <TextField
            label="Passcode"
            code
            value={passcode}
            oninput={passcodeTyped}
            autocomplete="off"
            autocapitalize="characters"
            spellcheck={false}
            hint="The host of the game has it."
            errorId={joinAbout === 'passcode' ? joinErrorId : null}
          />
          {#if joinError}<p class="error" role="alert" id={joinErrorId}>{joinError}</p>{/if}
          <div><Button variant={invited ? 'primary' : 'secondary'} type="submit" disabled={busy}>Join game</Button></div>
        </form>
      </Panel>

      <section class="recent">
        <h2 id="recent-games">Recent games</h2>
        {#if $recentGames.length}
          <ul aria-labelledby="recent-games">
            {#each $recentGames as game (game.passcode)}
              <li>
                <span class="what">
                  <span class="number code">{game.passcode}</span>
                  <span class="muted small">
                    {#if game.name}as {game.name},{/if}
                    <time datetime={new Date(game.when).toISOString()}>{day(game.when)}</time>
                  </span>
                </span>
                <Button size="small" aria-label="Return to game {game.passcode}" onclick={() => comeBack(game)}>
                  Return
                </Button>
              </li>
            {/each}
          </ul>
        {:else}
          <p class="muted small">Games you create or join from this browser are listed here, so you can get back to them.</p>
        {/if}
      </section>
    </aside>
  </div>
</div>

<style>
  .home {
    display: grid;
    gap: var(--space-5);
    max-width: var(--content-width);
    margin: 0 auto;
    padding: var(--space-6) var(--space-4) var(--space-7);
  }

  .top {
    display: flex;
    align-items: center;
    gap: var(--space-3);
  }

  .mark {
    width: var(--logo-size);
    height: var(--logo-size);
    fill: none;
    stroke: var(--color-accent);
    stroke-width: var(--logo-stroke-width);
    stroke-linejoin: round;
  }

  .lead {
    max-width: var(--content-width-narrow);
    font-size: var(--text-lg);
  }

  .aside {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-2) var(--space-3);
  }

  .name {
    max-width: var(--column-side-min);
  }

  /* Two columns that become one when the main one would get too narrow. */
  .columns {
    display: flex;
    flex-wrap: wrap;
    align-items: flex-start;
    gap: var(--space-5);
  }

  .main {
    flex: var(--column-main-grow) 1 var(--column-main-min);
    min-width: 0;
  }

  .side {
    display: grid;
    flex: var(--column-side-grow) 1 var(--column-side-min);
    gap: var(--space-5);
    min-width: 0;
  }

  /* Opened from an invite link: joining comes first. */
  .invited .side {
    order: -1;
  }

  h2 {
    margin-bottom: var(--space-4);
    font-size: var(--text-lg);
  }

  .rows {
    display: grid;
    gap: var(--space-5);
  }

  .rows.tight {
    gap: var(--space-3);
  }

  .switches {
    display: grid;
    gap: var(--space-3);
    min-width: 0;
    margin: 0;
    padding: 0;
    border: 0;
  }

  .switches legend {
    margin-bottom: var(--space-2);
    padding: 0;
  }

  .switch label {
    display: inline-flex;
    align-items: center;
    gap: var(--space-2);
    min-height: var(--control-height-small);
    cursor: pointer;
  }

  .switch input {
    accent-color: var(--color-accent);
  }

  .switch p {
    margin: 0;
  }

  .size {
    display: flex;
    flex-wrap: wrap;
    align-items: flex-end;
    gap: var(--space-3);
  }

  .times {
    display: flex;
    align-items: center;
    min-height: var(--control-height);
  }

  .small {
    font-size: var(--text-sm);
  }

  .error {
    color: var(--color-alert);
  }

  .recent h2 {
    margin-bottom: var(--space-2);
    color: var(--color-text-muted);
    font-size: var(--text-md);
  }

  ul {
    margin: 0;
    padding: 0;
    list-style: none;
  }

  li {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-2) var(--space-3);
    padding: var(--space-3) 0;
    border-top: var(--border-width) solid var(--color-line);
  }

  .what {
    display: grid;
  }

  .code {
    letter-spacing: var(--tracking-code);
  }
</style>
