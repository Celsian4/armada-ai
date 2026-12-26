<!--
  The lobby: the game's passcode and invite link, its settings, and the two seats. The host can
  give the empty seat to a bot (bot, play style and side as the server offers them) and can remove
  the other player; a guest only watches. The server moves the game on to fleet building as soon as
  both seats are filled, so there is nothing to mark ready here: "ready" is taken once a fleet is built.

  The invite link carries the passcode only. The seat's token is never shown or put in an address.

  A message of the host's is sent once: its control waits for the server's answer (`lib/sender`).
  "Fill with a bot" is replaced by the bot form and back, so focus is moved along with it.
-->
<script lang="ts">
  import { tick } from 'svelte'

  import RemovePlayer from '../components/RemovePlayer.svelte'
  import { COPY_NOTE_MS, INVITE_PARAM, TEXT } from '../config'
  import { api } from '../lib/api'
  import type { Connection } from '../lib/connection'
  import { botLabel, durationText, factionName, playAreaLabel, sentenceOf } from '../lib/format'
  import { sender } from '../lib/sender.svelte'
  import { leave } from '../lib/session'
  import type { LobbySeat, Options } from '../lib/types'
  import { Button, ChoicePills, ConnectionStatus, Panel, TextField, focusFirst } from '../lib/ui'

  let { connection }: { connection: Connection } = $props()
  const { lobby, lastError, status } = $derived(connection)

  // ---- what the server offers (names of rules, tables and sides; bots; what to start from) ----
  let options = $state<Options | null>(null)
  let offerError = $state<string | null>(null)

  async function askOffer(): Promise<void> {
    offerError = null
    try {
      options = await api.options()
    } catch (error) {
      offerError = sentenceOf(error)
    }
  }
  void askOffer()

  // ---- sending ----
  const outbox = sender(() => connection)
  const connected = $derived($status === 'open')
  /** A control that sends can be used: the page is connected and no earlier message awaits its answer. */
  const canSend = $derived(connected && !outbox.pending)

  // ---- the invite link ----
  function inviteLink(passcode: string): string {
    const link = new URL('/', location.href)
    link.searchParams.set(INVITE_PARAM, passcode)
    return link.href
  }

  const link = $derived($lobby ? inviteLink($lobby.passcode) : '')
  let linkField = $state<HTMLInputElement>()
  let copyNote = $state('')
  let copyNoteTimer: ReturnType<typeof setTimeout> | undefined

  /** Say how the copy went, for `COPY_NOTE_MS`. Said anew each time, so a second copy is read out again. */
  async function sayCopy(sentence: string): Promise<void> {
    clearTimeout(copyNoteTimer)
    copyNote = ''
    await tick() // the sentence leaves the page first: a live region reads out only what changes
    copyNote = sentence
    copyNoteTimer = setTimeout(() => (copyNote = ''), COPY_NOTE_MS)
  }
  $effect(() => () => clearTimeout(copyNoteTimer))

  async function copyLink(): Promise<void> {
    try {
      await navigator.clipboard.writeText(link)
      await sayCopy('Invite link copied.')
    } catch {
      // No clipboard here (an old browser, or a page not served over HTTPS): the player copies it.
      linkField?.focus()
      linkField?.select()
      await sayCopy('This browser would not copy the link. It is selected: copy it from the field.')
    }
  }

  // ---- filling the empty seat with a bot ----
  let botFormOpen = $state(false)
  /** Holds "Fill with a bot" or what replaces it, so focus can follow from the one to the other. */
  let botArea = $state<HTMLElement>()

  async function showBotForm(open: boolean): Promise<void> {
    botFormOpen = open
    await tick()
    focusFirst(botArea) // the form's first control, or back on "Fill with a bot"
  }
  let botWanted = $state('')
  let styleWanted = $state('')
  let sideWanted = $state('')

  // Until the host chooses, each choice is the server's default; a choice is always one the server offers.
  const bots = $derived(options?.bots ?? [])
  const bot = $derived(
    bots.find((b) => b.name === botWanted) ?? bots.find((b) => b.name === options?.defaults.bot) ?? bots[0],
  )
  /** The chosen play style: the host's, else the server's default if this bot has it, else the bot's first. */
  const style = $derived(
    bot?.styles.find((s) => s.name === styleWanted) ??
      bot?.styles.find((s) => s.style === options?.defaults.bot_style) ??
      bot?.styles[0],
  )
  /** What `set_bot` takes: the style's name, or the bot's own for a bot without play styles. */
  const botAsked = $derived(style?.name ?? bot?.name ?? '')
  const sides = $derived(($lobby && options?.factions[$lobby.settings.ruleset]) || [])
  const side = $derived(sides.find((s) => s.id === sideWanted)?.id ?? sides[0]?.id ?? '')

  function addBot(event: SubmitEvent, seat: number): void {
    event.preventDefault()
    outbox.send({ type: 'set_bot', seat, bot: botAsked, faction: side })
  }

  /** The game's switches, in the order the rules declare them and called what the rules call them (so
   *  once the server's offer has arrived), each with whether the game runs with it on. */
  const switches = $derived.by(() => {
    if (!$lobby) return []
    const { ruleset, features } = $lobby.settings
    return (options?.features[ruleset] ?? [])
      .filter((feature) => feature.name in features)
      .map((feature) => ({ name: feature.name, title: feature.title, on: features[feature.name] }))
  })

  const seatName = (seat: LobbySeat) => (seat.bot === null ? seat.name : botLabel(seat.bot, options))
</script>

<div class="lobby">
  <header class="top">
    <h1>Game lobby</h1>
    <ConnectionStatus {status} />
  </header>

  {#if $lobby}
    <Panel>
      <div class="invite">
        <div>
          <p class="muted small" id="passcode-caption">Passcode for your friend</p>
          <p class="passcode number" aria-describedby="passcode-caption">{$lobby.passcode}</p>
        </div>
        <div class="link">
          <TextField label="Invite link" value={link} readonly bind:element={linkField} />
          <div class="copy">
            <Button onclick={copyLink}>Copy invite link</Button>
            <p class="small" role="status" aria-label="Copying the link">{copyNote}</p>
          </div>
        </div>
      </div>

      <dl class="settings">
        <div>
          <dt class="muted small">Rules</dt>
          <dd>{options?.rulesets.find((r) => r.id === $lobby.settings.ruleset)?.title ?? $lobby.settings.ruleset}</dd>
        </div>
        <div>
          <dt class="muted small">Fleet points</dt>
          <dd class="number">{$lobby.settings.points_limit}</dd>
        </div>
        <div>
          <dt class="muted small">Play area</dt>
          <dd>{playAreaLabel($lobby.settings.play_area, options)}</dd>
        </div>
        <div>
          <dt class="muted small">Move timer</dt>
          <dd>{$lobby.settings.move_seconds === null ? TEXT.noMoveTimer : durationText($lobby.settings.move_seconds)}</dd>
        </div>
      </dl>

      {#if switches.length}
        <section class="switches" aria-labelledby="rules-options">
          <h2 class="muted small" id="rules-options">Rules options</h2>
          <dl class="settings">
            {#each switches as feature (feature.name)}
              <div>
                <dt class="muted small">{feature.title}</dt>
                <dd>{feature.on ? TEXT.switchOn : TEXT.switchOff}</dd>
              </div>
            {/each}
          </dl>
        </section>
      {/if}
    </Panel>

    <ul class="seats" aria-label="Seats">
      {#each $lobby.seats as seat, index (index)}
        <li class={['seat', { open: !seat.taken, yours: seat.is_you }]}>
          <p class="who">
            <span class="muted small">Seat {index + 1}</span>
            {#if seat.host}<span class="tag">Host</span>{/if}
            {#if seat.is_you}<span class="tag">You</span>{/if}
          </p>

          {#if seat.taken}
            <p class="name">{seatName(seat)}</p>
            <p class="muted small">
              {#if seat.faction}
                <span>{factionName(seat.faction, $lobby.settings.ruleset, options)}</span>, <span>{seat.ready ? 'ready' : 'not ready'}</span>
              {:else}
                No fleet yet
              {/if}
            </p>
            {#if $lobby.is_host && !seat.is_you}
              <div><RemovePlayer seat={index} name={seatName(seat)} disabled={!canSend} send={outbox.send} /></div>
            {/if}
          {:else}
            <p class="name muted">Waiting for a friend to join</p>
            {#if $lobby.is_host}
              <div class="fill" tabindex="-1" bind:this={botArea}>
                {#if options && !bots.length}
                  <p class="muted small">No bots are available on this game server.</p>
                {:else if !botFormOpen}
                  <div><Button size="small" onclick={() => showBotForm(true)}>Fill with a bot</Button></div>
                {:else if options && bot}
                  <form class="bot" aria-label="Fill this seat with a bot" onsubmit={(event) => addBot(event, index)}>
                    <ChoicePills
                      legend="Bot"
                      name="bot"
                      choices={bots.map((b) => ({ value: b.name, label: b.label }))}
                      bind:value={() => bot.name, (chosen) => (botWanted = chosen)}
                    />
                    {#if bot.styles.length}
                      <ChoicePills
                        legend="Play style"
                        name="bot-style"
                        choices={bot.styles.map((s) => ({ value: s.name, label: s.label }))}
                        bind:value={() => botAsked, (chosen) => (styleWanted = chosen)}
                      />
                    {/if}
                    <ChoicePills
                      legend="Side"
                      name="bot-side"
                      choices={sides.map((s) => ({ value: s.id, label: s.name }))}
                      bind:value={() => side, (chosen) => (sideWanted = chosen)}
                    />
                    <div class="actions">
                      <Button variant="primary" type="submit" disabled={!canSend}>Add bot</Button>
                      <Button variant="quiet" onclick={() => showBotForm(false)}>Cancel</Button>
                    </div>
                  </form>
                {:else if offerError}
                  <p class="error small" role="alert">{offerError}</p>
                  <div><Button size="small" onclick={askOffer}>Try again</Button></div>
                {:else}
                  <p class="muted small">Asking the game server which bots can play…</p>
                {/if}
              </div>
            {/if}
          {/if}
        </li>
      {/each}
    </ul>

    {#if $lastError}
      <p class="error" role="alert">{$lastError}</p>
    {:else if outbox.notSent}
      <p class="error" role="alert">{TEXT.notSent}</p>
    {/if}

    <p class="muted">Fleet building starts as soon as both seats are filled.</p>
  {/if}

  <div><Button onclick={leave}>Leave game</Button></div>
</div>

<style>
  .lobby {
    display: grid;
    gap: var(--space-5);
    max-width: var(--content-width);
    margin: 0 auto;
    padding: var(--space-6) var(--space-4) var(--space-7);
  }

  .top {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    justify-content: space-between;
    gap: var(--space-3);
  }

  .invite {
    display: flex;
    flex-wrap: wrap;
    align-items: flex-start;
    gap: var(--space-5) var(--space-7);
  }

  .passcode {
    color: var(--color-accent);
    font-size: var(--text-2xl);
    font-weight: var(--weight-display-strong);
    line-height: var(--leading-tight);
    letter-spacing: var(--tracking-code);
  }

  .link {
    display: grid;
    flex: 1 1 var(--column-side-min);
    gap: var(--space-3);
    min-width: 0;
  }

  .copy {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-3);
  }

  .settings {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-4) var(--space-7);
    margin: var(--space-5) 0 0;
    padding-top: var(--space-4);
    border-top: var(--border-width) solid var(--color-line);
  }

  .switches {
    margin-top: var(--space-4);
  }

  .switches h2 {
    margin: 0;
    font-size: var(--text-sm);
    font-weight: normal;
  }

  .switches .settings {
    margin-top: var(--space-2);
    padding-top: 0;
    border-top: 0;
  }

  dd {
    margin: 0;
  }

  .seats {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(var(--column-side-min), 100%), 1fr));
    align-items: start;
    gap: var(--space-4);
    margin: 0;
    padding: 0;
    list-style: none;
  }

  .seat {
    display: grid;
    gap: var(--space-2);
    min-width: 0;
    padding: var(--space-4);
    border: var(--border-width) solid var(--color-line-strong);
    background: var(--color-panel);
  }

  .seat.open {
    border-style: dashed;
    background: none;
  }

  .seat.yours {
    border-color: var(--color-accent);
  }

  .who {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-2);
  }

  .tag {
    padding: 0 var(--space-2);
    border: var(--border-width) solid var(--color-line-strong);
    font-family: var(--font-display);
    font-size: var(--text-xs);
  }

  .name {
    font-family: var(--font-display);
    font-size: var(--text-lg);
    font-weight: var(--weight-display-strong);
    overflow-wrap: anywhere;
  }

  .fill {
    display: grid;
    gap: var(--space-2);
  }

  .bot {
    display: grid;
    gap: var(--space-4);
    margin-top: var(--space-2);
  }

  .actions {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-3);
  }

  .small {
    font-size: var(--text-sm);
  }

  .error {
    color: var(--color-alert);
  }
</style>
