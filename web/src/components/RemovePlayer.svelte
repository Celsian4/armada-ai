<!--
  The host's "Remove <name>" for the other seat (a player who left, or a bot). The server empties
  the seat and the game waits in the lobby for someone to fill it again. Shown by the lobby and
  the fleets screen; whoever shows it decides that the viewer is the host and the seat is not theirs,
  and disables it while it cannot be sent (not connected, or an earlier message still awaits its
  answer: `send` of `lib/sender` sends nothing then).
-->
<script lang="ts">
  import type { ClientMessage } from '../lib/types'
  import { Button } from '../lib/ui'

  interface Props {
    /** The seat to empty. */
    seat: number
    name: string
    disabled?: boolean
    send: (message: ClientMessage) => unknown
  }

  let { seat, name, disabled = false, send }: Props = $props()
</script>

<Button size="small" {disabled} onclick={() => send({ type: 'remove_player', seat })}>Remove {name}</Button>
