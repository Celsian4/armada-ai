/**
 * Where keyboard focus goes when the page changes under the player.
 *
 * When a screen is replaced by another, the control that had focus is gone and the browser drops
 * focus to <body>: a keyboard or screen reader user is left at the top of the page with no word of
 * what happened. `App.svelte` calls `focusHeading` on every change of screen, so a screen needs
 * nothing but its one <h1>. Within a screen, use `focusFirst` when a control is replaced by others
 * (a button that opens a form in its place, and back).
 */

/** What can take focus inside a region, in the order tried: the chosen one of a group of choices first. */
const CONTROLS = [
  'input:checked:not(:disabled)',
  'input:not(:disabled), select:not(:disabled), textarea:not(:disabled), button:not(:disabled), a[href]',
]

/**
 * Move focus to the main heading (<h1>) inside `root`. The heading is made focusable from script
 * only (`tabindex="-1"`: not a tab stop). False when there is no heading.
 */
export function focusHeading(root: ParentNode | null | undefined): boolean {
  const heading = root?.querySelector<HTMLElement>('h1')
  if (!heading) return false
  if (!heading.hasAttribute('tabindex')) heading.tabIndex = -1
  heading.focus()
  return true
}

/**
 * Move focus to the first control inside `root` (of a group of radio buttons, the chosen one), or
 * to `root` itself when it has no control and can take focus (`tabindex="-1"`).
 */
export function focusFirst(root: HTMLElement | null | undefined): void {
  if (!root) return
  const control = CONTROLS.map((kind) => root.querySelector<HTMLElement>(kind)).find((found) => found)
  ;(control ?? root).focus()
}
