<!--
  One game: shows the screen of the stage the server last announced. Each screen is one file in
  screens/ and gets the live connection as its only prop.
-->
<script lang="ts">
  import type { Component } from 'svelte'

  import type { Connection } from './lib/connection'
  import { type ScreenName, screenFor } from './lib/screen'
  import Connecting from './screens/Connecting.svelte'
  import Ended from './screens/Ended.svelte'
  import Fleets from './screens/Fleets.svelte'
  import Lobby from './screens/Lobby.svelte'
  import Setup from './screens/Setup.svelte'
  import Summary from './screens/Summary.svelte'
  import Table from './screens/Table.svelte'

  const SCREENS: Record<ScreenName, Component<{ connection: Connection }>> = {
    connecting: Connecting,
    lobby: Lobby,
    fleets: Fleets,
    setup: Setup,
    table: Table,
    summary: Summary,
    ended: Ended,
  }

  let { connection }: { connection: Connection } = $props()
  const { lobby, ended } = $derived(connection)
  const Screen = $derived(SCREENS[screenFor($lobby, $ended)])
</script>

<Screen {connection} />
