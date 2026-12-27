/**
 * What each player has left on the move timer right now, counted down from the server's last message.
 *
 * `countdown(() => received)`, called while a screen is set up, gives `left` (reactive: seconds by player, null
 * for a bot; null without a move timer). It changes when the running clock shows another second, and nothing
 * ticks while no clock runs, at zero, or once the screen is gone.
 */
import { type ReceivedClock, clockAt, untilNextSecond } from './clock'

export function countdown(received: () => ReceivedClock | null): { readonly left: (number | null)[] | null } {
  /** When the clocks were last looked at. A message that has just come is newer: its clocks are then as it says. */
  let now = $state(0)
  const left = $derived.by(() => {
    const last = received()
    return last && clockAt(last.clock, last.receivedAt, now)
  })

  $effect(() => {
    const last = received()
    if (!last) return
    let timer: ReturnType<typeof setTimeout> | undefined
    const look = () => {
      const time = performance.now()
      now = time
      const wait = untilNextSecond(last.clock, last.receivedAt, time)
      if (wait !== null) timer = setTimeout(look, wait)
    }
    look()
    return () => clearTimeout(timer)
  })

  return {
    get left() {
      return left
    },
  }
}
