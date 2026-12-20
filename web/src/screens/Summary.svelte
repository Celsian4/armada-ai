<!-- Placeholder for the "After the battle" screen: the real one replaces this file. -->
<script lang="ts">
  import type { Connection } from '../lib/connection'
  import StagePlaceholder from './StagePlaceholder.svelte'

  let { connection }: { connection: Connection } = $props()
</script>

<StagePlaceholder {connection} name="After the battle" />
