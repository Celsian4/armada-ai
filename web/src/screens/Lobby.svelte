<!--
  The lobby: the game's passcode and invite link, its settings, and the two seats. The host can
  give the empty seat to a bot (bot, play style and side as the server offers them) and can remove
  the other player; a guest only watches. The server moves the game on to fleet building as soon as
  both seats are filled, so there is nothing to mark ready here: "ready" is taken once a fleet is built.

  The invite link carries the passcode only. The seat's token is never shown or put in an address.
-->
<script lang="ts">
  import { INVITE_PARAM, TEXT } from '../config'
  import { api } from '../lib/api'
  import type { Connection } from '../lib/connection'
  import { botLabel, playAreaLabel, sentenceOf, titled } from '../lib/format'
  import { leave } from '../lib/session'
  import type { Catalog, ClientMessage, LobbySeat, Options } from '../lib/types'
  import { Button, ChoicePills, ConnectionStatus, Panel, TextField } from '../lib/ui'

  let { connection }: { connection: Connection } = $props()
  const { lobby, lastError, status } = $derived(connection)

  // ---- what the server offers (names of rules and tables, bots, sides) ----
  let offered = $state<{ options: Options; catalog: Catalog } | null>(null)
  let offerError = $state<string | null>(null)

  async function askOffer(): Promise<void> {
    offerError = null
    try {
      const [options, catalog] = await Promise.all([api.options(), api.catalog()])
      offered = { options, catalog }
    } catch (error) {
      offerError = sentenceOf(error)
    }
  }
  void askOffer()

  const options = $derived(offered?.options ?? null)

  // ---- sending ----
  let notSent = $state(false)
  const connected = $derived($status === 'open')

  function send(message: ClientMessage): void {
    connection.clearError()
    notSent = !connection.send(message)
  }

  // ---- the invite link ----
  function inviteLink(passcode: string): string {
    const link = new URL('/', location.href)
    link.searchParams.set(INVITE_PARAM, passcode)
    return link.href
  }

  const link = $derived($lobby ? inviteLink($lobby.passcode) : '')
  let linkField = $state<HTMLInputElement>()
  let copyNote = $state('')

  async function copyLink(): Promise<void> {
    try {
      await navigator.clipboard.writeText(link)
      copyNote = 'Invite link copied.'
    } catch {
      // No clipboard here (an old browser, or a page not served over HTTPS): the player copies it.
      linkField?.focus()
      linkField?.select()
      copyNote = 'This browser would not copy the link. It is selected: copy it from the field.'
    }
  }

  // ---- filling the empty seat with a bot ----
  let botFormOpen = $state(false)
  let botWanted = $state('')
  let styleWanted = $state('')
  let sideWanted = $state('')

  // Each choice falls back to the first the server offers, so a choice is always one of them.
  const bots = $derived(options?.bots ?? [])
  const bot = $derived(bots.find((b) => b.name === botWanted) ?? bots[0])
  /** What `set_bot` takes: one of the bot's styles, or the bot's own name for its usual style. */
  const botAsked = $derived(bot?.styles.find((s) => s.name === styleWanted)?.name ?? bot?.name ?? '')
  const sides = $derived(($lobby && offered?.catalog.fleet_rules[$lobby.settings.ruleset]?.factions) || [])
  const side = $derived(sides.includes(sideWanted) ? sideWanted : (sides[0] ?? ''))

  function addBot(event: SubmitEvent, seat: number): void {
    event.preventDefault()
    send({ type: 'set_bot', seat, bot: botAsked, faction: side })
  }

  const seatName = (seat: LobbySeat) => (seat.bot === null ? seat.name : botLabel(seat.bot, options))
</script>

<main class="lobby">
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
      </dl>
    </Panel>

    <ul class="seats" aria-label="Seats">
      {#each $lobby.seats as seat, index (index)}
        <li class={['seat', { open: !seat.taken, yours: seat.is_you }]}>
          <p class="who">
            <span class="muted small">Seat {index + 1}</span>
            {#if index === 0}<span class="tag">Host</span>{/if}
            {#if seat.is_you}<span class="tag">You</span>{/if}
          </p>

          {#if seat.taken}
            <p class="name">{seatName(seat)}</p>
            <p class="muted small">
              {#if seat.faction}
                <span>{seat.faction}</span>, <span>{seat.ready ? 'ready' : 'not ready'}</span>
              {:else}
                No fleet yet
              {/if}
            </p>
            {#if $lobby.is_host && !seat.is_you}
              <div>
                <Button size="small" disabled={!connected} onclick={() => send({ type: 'remove_player', seat: index })}>
                  Remove {seatName(seat)}
                </Button>
              </div>
            {/if}
          {:else}
            <p class="name muted">Waiting for a friend to join</p>
            {#if $lobby.is_host}
              {#if !botFormOpen}
                <div><Button size="small" onclick={() => (botFormOpen = true)}>Fill with a bot</Button></div>
              {:else if offered && bot}
                <form class="bot" aria-label="Fill this seat with a bot" onsubmit={(event) => addBot(event, index)}>
                  <ChoicePills
                    legend="Bot"
                    name="bot"
                    choices={bots.map((b) => ({ value: b.name, label: titled(b.name) }))}
                    bind:value={() => bot.name, (chosen) => (botWanted = chosen)}
                  />
                  {#if bot.styles.length}
                    <ChoicePills
                      legend="Play style"
                      name="bot-style"
                      choices={[{ value: bot.name, label: 'Usual' }, ...bot.styles.map((s) => ({ value: s.name, label: s.label }))]}
                      bind:value={() => botAsked, (chosen) => (styleWanted = chosen)}
                    />
                  {/if}
                  <ChoicePills
                    legend="Side"
                    name="bot-side"
                    choices={sides.map((s) => ({ value: s, label: s }))}
                    bind:value={() => side, (chosen) => (sideWanted = chosen)}
                  />
                  <div class="actions">
                    <Button variant="primary" type="submit" disabled={!connected}>Add bot</Button>
                    <Button variant="quiet" onclick={() => (botFormOpen = false)}>Cancel</Button>
                  </div>
                </form>
              {:else if offerError}
                <p class="error small">{offerError}</p>
                <div><Button size="small" onclick={askOffer}>Try again</Button></div>
              {:else}
                <p class="muted small">Asking the game server which bots can play…</p>
              {/if}
            {/if}
          {/if}
        </li>
      {/each}
    </ul>

    {#if $lastError}
      <p class="error" role="alert">{$lastError}</p>
    {:else if notSent}
      <p class="error" role="alert">{TEXT.notSent}</p>
    {/if}

    <p class="muted">Fleet building starts as soon as both seats are filled.</p>
  {/if}

  <div><Button onclick={leave}>Leave game</Button></div>
</main>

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
