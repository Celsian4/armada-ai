<!--
  Placeholder for the screen of a game that was ended (by an update to the game, or the host
  removed this player): shows the server's sentence. The real one replaces this file.
-->
<script lang="ts">
  import type { Connection } from '../lib/connection'
  import StagePlaceholder from './StagePlaceholder.svelte'

  let { connection }: { connection: Connection } = $props()
  const ended = $derived(connection.ended)
</script>

<StagePlaceholder {connection} name="Game ended" message={$ended} />
