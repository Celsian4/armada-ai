<!-- Shown between taking a seat and the server's first message about the game. -->
<script lang="ts">
  import type { Connection } from '../lib/connection'
  import StagePlaceholder from './StagePlaceholder.svelte'

  let { connection }: { connection: Connection } = $props()
</script>

<StagePlaceholder {connection} name="Connecting to the game" />
