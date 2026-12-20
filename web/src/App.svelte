<!--
  The page: the home screen when this browser holds no seat, otherwise the game it is in.
-->
<script lang="ts">
  import Game from './Game.svelte'
  import { connection } from './lib/session'
  import Home from './screens/Home.svelte'
</script>

{#if $connection}
  <!-- A new connection (another game) starts every screen afresh. -->
  {#key $connection}
    <Game connection={$connection} />
  {/key}
{:else}
  <Home />
{/if}
