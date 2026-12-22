/**
 * Whether a media query matches, kept up to date as the window changes: for a layout whose width
 * is a value of config.ts (a media query in a style cannot read a script's constant or a custom
 * property, so the style keys on a class the screen sets from this instead).
 *
 * Call it while a screen is set up; `matches` is reactive. Without `matchMedia` (tests that do not
 * stub it) it never matches.
 */
export function mediaQuery(query: string): { readonly matches: boolean } {
  const list = typeof matchMedia === 'function' ? matchMedia(query) : null
  let matches = $state(list?.matches ?? false)
  $effect(() => {
    if (!list?.addEventListener) return
    const changed = () => (matches = list.matches)
    list.addEventListener('change', changed)
    return () => list.removeEventListener('change', changed)
  })
  return {
    get matches() {
      return matches
    },
  }
}
