<!--
  The shape that marks whose something on the table is: a square for the first seat, a disc for the
  second. The side's colour only supports it (two players may fly the same side), and whoever uses
  it writes the player's name beside it or in hidden text.
-->
<script lang="ts">
  import type { Tone } from '../lib/table'
  import type { PlayerIndex } from '../lib/types'

  interface Props {
    player: PlayerIndex
    tone?: Tone
  }

  let { player, tone = 'plain' }: Props = $props()
</script>

<span class={['mark', `tone-${tone}`, { round: player === 1 }]} data-mark={player} aria-hidden="true"></span>

<style>
  .mark {
    --tone: var(--color-accent);
    display: inline-block;
    flex: none;
    width: var(--side-mark-size);
    height: var(--side-mark-size);
    background: var(--tone);
  }

  .round {
    border-radius: 50%;
  }

  .tone-empire {
    --tone: var(--color-empire);
  }

  .tone-rebels {
    --tone: var(--color-rebels);
  }

  .tone-republic {
    --tone: var(--color-republic);
  }

  .tone-separatists {
    --tone: var(--color-separatists);
  }
</style>
