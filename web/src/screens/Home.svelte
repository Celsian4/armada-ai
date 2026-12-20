<!--
  The home screen: create a game (rules, fleet points, play area), join one with a passcode, or go
  back into a recent one. What a new game can be set to comes from the server (`api.options()`);
  what the server refuses is shown, in its own words, beside the form that was sent.
-->
<script lang="ts">
  import { INVITE_PARAM, PLAYER_NAME_STORAGE_KEY } from '../config'
  import { api } from '../lib/api'
  import { presetLabel, sentenceOf, tidyPasscode } from '../lib/format'
  import { type RecentGame, loadRecentGames, recentGames, rememberGame } from '../lib/recent'
  import { enter, notice } from '../lib/session'
  import type { NewSettings, Options, Seat } from '../lib/types'
  import { Button, ChoicePills, Panel, TextField } from '../lib/ui'

  /** The value of the "Custom" pill; a preset's value is its points, or its name after `PRESET`. */
  const CUSTOM = 'custom'
  const PRESET = 'preset:'

  function savedName(): string {
    try {
      return localStorage.getItem(PLAYER_NAME_STORAGE_KEY) ?? ''
    } catch {
      return '' // the browser refuses storage
    }
  }

  /** The passcode of an invite link (`/?join=PASSCODE`), if the page was opened from one. */
  function invitedTo(): string {
    return tidyPasscode(new URLSearchParams(location.search).get(INVITE_PARAM) ?? '')
  }

  const invited = invitedTo() !== ''
  let name = $state(savedName())

  // ---- what the server offers ----
  let options = $state<Options | null>(null)
  let optionsError = $state<string | null>(null)

  let ruleset = $state('')
  let pointsChoice = $state(CUSTOM)
  let customPoints = $state<number | null>(null)
  let areaChoice = $state(CUSTOM)
  let customWidth = $state<number | null>(null)
  let customLength = $state<number | null>(null)

  async function askOptions(): Promise<void> {
    optionsError = null
    try {
      const offered = await api.options()
      // Start from the server's defaults. Default points that are not a preset, and the sides of a
      // custom table, start in the "custom" fields.
      const { points, play_area } = offered.defaults
      const area = offered.play_areas.presets.find((preset) => preset.name === play_area)
      ruleset = offered.default_ruleset
      pointsChoice = offered.points.presets.includes(points) ? String(points) : CUSTOM
      customPoints = points
      areaChoice = area ? PRESET + area.name : CUSTOM
      customWidth = area?.width_in ?? offered.play_areas.custom.min_in
      customLength = area?.length_in ?? offered.play_areas.custom.min_in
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
    // An invite link has done its work: a reload must not offer to join again.
    if (invited) history.replaceState(null, '', location.pathname)
    enter(seat)
  }

  let creating = $state(false)
  let createError = $state<string | null>(null)

  function settings(): NewSettings {
    // An empty number field is sent as it is (null): the server says what it must be.
    return {
      ruleset,
      points_limit: (pointsChoice === CUSTOM ? customPoints : Number(pointsChoice)) as number,
      play_area:
        areaChoice === CUSTOM ? [customWidth as number, customLength as number] : areaChoice.slice(PRESET.length),
    }
  }

  async function create(event: SubmitEvent): Promise<void> {
    event.preventDefault()
    createError = null
    notice.set(null)
    creating = true
    try {
      take(await api.createLobby(settings(), name))
    } catch (error) {
      createError = sentenceOf(error)
    } finally {
      creating = false
    }
  }

  let passcode = $state(invitedTo())
  let joining = $state(false)
  let joinError = $state<string | null>(null)

  function passcodeTyped(event: Event & { currentTarget: HTMLInputElement }): void {
    const input = event.currentTarget
    const tidy = tidyPasscode(input.value)
    if (input.value !== tidy) input.value = tidy
    passcode = tidy
  }

  async function join(event: SubmitEvent): Promise<void> {
    event.preventDefault()
    joinError = null
    notice.set(null)
    joining = true
    try {
      take(await api.join(passcode, name))
    } catch (error) {
      joinError = sentenceOf(error)
    } finally {
      joining = false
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

  <div class="name">
    <TextField
      label="Your name"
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
                  />
                </div>
                <p class="muted small">
                  Each side from {options.play_areas.custom.min_in} to {options.play_areas.custom.max_in} inches. Deployment
                  zones and obstacles are fitted to the table.
                </p>
              {/if}
            </div>

            {#if createError}<p class="error" role="alert">{createError}</p>{/if}
            <div><Button variant="primary" type="submit" disabled={creating}>Create game</Button></div>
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
          />
          {#if joinError}<p class="error" role="alert">{joinError}</p>{/if}
          <div><Button variant={invited ? 'primary' : 'secondary'} type="submit" disabled={joining}>Join game</Button></div>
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
    width: var(--text-2xl);
    height: var(--text-2xl);
    fill: none;
    stroke: var(--color-accent);
    stroke-width: var(--focus-ring-width);
    stroke-linejoin: round;
  }

  .lead {
    max-width: var(--content-width-narrow);
    font-size: var(--text-lg);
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
    flex: 3 1 var(--column-main-min);
    min-width: 0;
  }

  .side {
    display: grid;
    flex: 1 1 var(--column-side-min);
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
