<!--
  Placeholder for the home screen (create a game, join with a passcode): the real one replaces
  this file. For now it shows that the page reaches the server.
-->
<script lang="ts">
  import { api } from '../lib/api'
  import { notice } from '../lib/session'
  import type { Options } from '../lib/types'
  import { Button, Panel } from '../lib/ui'

  let asked = $state(api.options())

  function rulesTitle(options: Options): string {
    return options.rulesets.find((r) => r.id === options.default_ruleset)?.title ?? options.default_ruleset
  }
</script>

<main class="home">
  <header>
    <p class="label">Fleet command</p>
    <h1>Armada</h1>
  </header>

  {#if $notice}
    <Panel tone="alert" title="Notice">
      <p role="alert">{$notice}</p>
    </Panel>
  {/if}

  <Panel title="Game server">
    {#await asked}
      <p class="muted">Asking the game server…</p>
    {:then options}
      <dl>
        <div><dt class="label">Rules</dt><dd>{rulesTitle(options)}</dd></div>
        <div><dt class="label">Fleet points</dt><dd class="number">{options.points.presets.join(' / ')}</dd></div>
        <div><dt class="label">Bots</dt><dd>{options.bots.map((bot) => bot.name).join(', ')}</dd></div>
      </dl>
    {:catch error}
      <div class="rows">
        <p class="error" role="alert">{error instanceof Error ? error.message : String(error)}</p>
        <div><Button variant="primary" onclick={() => (asked = api.options())}>Try again</Button></div>
      </div>
    {/await}
  </Panel>

  <p class="muted">Creating and joining games is still being built.</p>
</main>

<style>
  .home {
    display: grid;
    gap: var(--space-5);
    max-width: var(--content-width-narrow);
    margin: 0 auto;
    padding: var(--space-7) var(--space-4);
  }

  dl,
  dd {
    margin: 0;
  }

  dl,
  .rows {
    display: grid;
    gap: var(--space-3);
  }

  .error {
    color: var(--color-alert);
  }
</style>
