import { fireEvent, render } from '@testing-library/svelte'
import { createRawSnippet } from 'svelte'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { gameCourse, gameDecision, setup as setupMessage } from '../lib/fixtures'
import { centreOf, poseOf, svgTransform, tableView, toPercent } from '../lib/table'
import type { Point } from '../lib/types'
import PlayArea from './PlayArea.svelte'

const SETUP = setupMessage.setup
const SCENE = gameDecision.view.scene

/** The screen matrix a laid-out SVG would have: half size, its corner at (40, 100) of the window. */
const SCREEN = { a: 0.5, b: 0, c: 0, d: 0.5, e: 40, f: 100 }
function layOut(): void {
  Object.defineProperty(SVGElement.prototype, 'getScreenCTM', { configurable: true, value: () => SCREEN })
}
afterEach(() => {
  delete (SVGElement.prototype as { getScreenCTM?: unknown }).getScreenCTM
})

const svgOf = (container: Element) => container.querySelector('svg')!
const all = (container: Element, selector: string) => [...container.querySelectorAll(selector)]

describe('PlayArea', () => {
  it('test_play_area_scales_to_table: the viewBox is the server\'s play area in millimetres', () => {
    const { container } = render(PlayArea, { area: SETUP.play_area })
    expect(svgOf(container).getAttribute('viewBox')).toBe(`0 0 ${SETUP.play_area.width_mm} ${SETUP.play_area.depth_mm}`)
  })

  it('takes the game scene\'s play area as it is', () => {
    const { container } = render(PlayArea, { area: SCENE.play_area, ships: SCENE.ships, obstacles: SCENE.obstacles })
    expect(svgOf(container).getAttribute('viewBox')).toBe(`0 0 ${SCENE.play_area.width} ${SCENE.play_area.depth}`)
    expect(all(container, '[data-ship]')).toHaveLength(SCENE.ships.length)
  })

  it('keeps the shape of the table on the page', () => {
    const wide = { width_mm: 1828.8, depth_mm: 914.4 }
    const { container } = render(PlayArea, { area: wide })
    const root = container.querySelector<HTMLElement>('.play-area')!
    expect(root.style.getPropertyValue('--table-width')).toBe(String(wide.width_mm))
    expect(root.style.getPropertyValue('--table-depth')).toBe(String(wide.depth_mm))
  })

  it('draws one element per obstacle and one per placed ship', () => {
    const { container } = render(PlayArea, { area: SETUP.play_area, obstacles: SETUP.obstacles, ships: SETUP.ships })
    expect(all(container, '[data-obstacle]').map((el) => el.getAttribute('data-obstacle'))).toEqual(
      SETUP.obstacles.map((obstacle) => obstacle.name),
    )
    // A round obstacle is a circle of the server's radius; a field of several pieces is still one obstacle.
    const station = container.querySelector('[data-obstacle="station"] circle')!
    expect(Number(station.getAttribute('r'))).toBe(SETUP.obstacles[0].circle![1])
    const debris = SETUP.obstacles.find((obstacle) => obstacle.pieces.length > 1)!
    expect(all(container, `[data-obstacle="${debris.name}"] polygon`)).toHaveLength(debris.pieces.length)
    expect(all(container, '[data-ship]')).toHaveLength(SETUP.ships.length)
  })

  it('draws a ship\'s base exactly as the server sent it, in table coordinates', () => {
    const { container } = render(PlayArea, { area: SETUP.play_area, ships: SETUP.ships })
    const base = container.querySelector('[data-ship] polygon.base')!
    expect(base.getAttribute('points')).toBe(SETUP.ships[0].base.map(([x, y]) => `${x},${y}`).join(' '))
    // Everything in table coordinates sits in the one group that carries the view.
    const table = container.querySelector('g[data-table]')!
    expect(table.contains(base)).toBe(true)
    expect(table.getAttribute('transform')).toBe(svgTransform(tableView(SETUP.play_area, null)))
  })

  it('draws hull zone lines from the shapes the payload carries: the setup message and the game scene both do', () => {
    const inSetup = render(PlayArea, { area: SETUP.play_area, ships: SETUP.ships })
    expect(all(inSetup.container, '[data-hull-zone]')).toHaveLength(SETUP.ships.length * SETUP.ships[0].zones.length)
    inSetup.unmount()

    const inGame = render(PlayArea, { area: SCENE.play_area, ships: SCENE.ships })
    const first = inGame.container.querySelector('[data-ship]')!
    expect(all(first, '[data-hull-zone]').map((el) => el.getAttribute('data-hull-zone'))).toEqual(
      SCENE.ships[0].zones.map(([zone]) => zone),
    )
  })

  it('turns the view half round for the second seat with one transform, not other coordinates', () => {
    const first = render(PlayArea, { area: SETUP.play_area, ships: SETUP.ships, viewer: 0 })
    const points = first.container.querySelector('[data-ship] polygon.base')!.getAttribute('points')
    const firstTransform = first.container.querySelector('g[data-table]')!.getAttribute('transform')
    first.unmount()

    const second = render(PlayArea, { area: SETUP.play_area, ships: SETUP.ships, viewer: 1 })
    expect(second.container.querySelector('[data-ship] polygon.base')!.getAttribute('points')).toBe(points)
    const transform = second.container.querySelector('g[data-table]')!.getAttribute('transform')
    expect(transform).toBe(svgTransform(tableView(SETUP.play_area, 1)))
    expect(transform).not.toBe(firstTransform)
  })

  it('names each ship in HTML over the table, placed by the same geometry', () => {
    for (const viewer of [0, 1]) {
      const { container, unmount } = render(PlayArea, { area: SETUP.play_area, ships: SETUP.ships, viewer })
      expect(container.querySelector('svg text')).toBeNull()
      const label = container.querySelector<HTMLElement>('[data-ship-label]')!
      expect(label.textContent).toContain(SETUP.ships[0].name)
      const pose = poseOf(SETUP.ships[0])
      // (jsdom keeps fewer digits of a style than the browser: compare the lengths, not the text.)
      expect(parseFloat(label.style.left)).toBeCloseTo(parseFloat(toPercent(tableView(SETUP.play_area, viewer), [pose.x, pose.y]).left), 3)
      expect(label.style.left.endsWith('%')).toBe(true)
      unmount()
    }
  })

  it('writes a ship\'s name in sight while the pointer is on it, and always for a ship nobody has drawn', async () => {
    const drawn = SETUP.ships[0]
    const unknown = { ...drawn, card_id: 'a-ship-without-art', name: 'Mystery Cruiser' }
    const { container } = render(PlayArea, { area: SETUP.play_area, ships: [drawn, unknown] })
    const [first, second] = all(container, '[data-ship-label]')
    expect([first.classList.contains('named'), second.classList.contains('named')]).toEqual([false, true])
    expect(first.textContent).toContain(drawn.name) // out of sight, still in the page

    const token = container.querySelector('[data-ship]')!
    await fireEvent.pointerEnter(token)
    expect(first.classList.contains('named')).toBe(true)
    await fireEvent.pointerLeave(token)
    expect(first.classList.contains('named')).toBe(false)
    // A ship without a drawing is its base with a mark at the front.
    expect(all(container, '[data-ship]')[1].querySelector('.art')).toBeNull()
    expect(all(container, '[data-ship]')[1].querySelector('.bow')).not.toBeNull()
    expect(all(container, '[data-ship]')[0].querySelector('.art')).not.toBeNull()
  })

  it('marks whose ship it is with a shape and words as well as a colour', () => {
    const players = [
      { name: 'Ada', tone: 'empire' as const },
      { name: 'Grace', tone: 'rebels' as const },
    ]
    const { container } = render(PlayArea, { area: SCENE.play_area, ships: SCENE.ships, players })
    const labels = all(container, '[data-ship-label]')
    SCENE.ships.forEach((ship, i) => {
      expect(labels[i].querySelector(`[data-mark="${ship.owner}"]`)).not.toBeNull()
      expect(labels[i].textContent).toContain(players[ship.owner].name)
    })
    expect(new Set(SCENE.ships.map((ship) => ship.owner)).size).toBe(2)
  })

  it('test_zone_highlight_on_my_turn_only (the table\'s part): deployment lines always, a highlight only when asked', () => {
    const plain = render(PlayArea, { area: SETUP.play_area, zones: SETUP.zones })
    expect(all(plain.container, '[data-zone]')).toHaveLength(SETUP.zones.length)
    expect(all(plain.container, '[data-zone-highlight]')).toHaveLength(0)
    plain.unmount()

    const lit = render(PlayArea, { area: SETUP.play_area, zones: SETUP.zones, highlightZone: 1 })
    expect(all(lit.container, '[data-zone-highlight]').map((el) => el.getAttribute('data-zone-highlight'))).toEqual(['1'])
  })

  it('draws a grid from the config, in the table\'s own millimetres', async () => {
    const { TABLE_GRID, MM_PER_INCH, INCHES_PER_FOOT } = await import('../config')
    const step = (MM_PER_INCH * INCHES_PER_FOOT) / TABLE_GRID.linesPerFoot
    const { container } = render(PlayArea, { area: { width_mm: step * 4, depth_mm: step * 3 } })
    expect(all(container, '.grid line')).toHaveLength(3 + 2)
    const across = all(container, '.grid line').map((line) => Number(line.getAttribute('x1')))
    expect(across).toContain(step)
  })

  it('renders overlays inside the table\'s own coordinates and HTML over it', () => {
    const overlays = createRawSnippet(() => ({ render: () => '<circle data-test-overlay="1" r="5"></circle>' }))
    const over = createRawSnippet(() => ({ render: () => '<span data-test-over="1">7</span>' }))
    const { container } = render(PlayArea, { area: SETUP.play_area, overlays, over })
    expect(container.querySelector('g[data-table] [data-test-overlay]')).not.toBeNull()
    expect(container.querySelector('svg [data-test-over]')).toBeNull()
    expect(container.querySelector('.play-area [data-test-over]')).not.toBeNull()
  })

  it('reports where the pointer is in table coordinates, for either seat', async () => {
    layOut()
    const W = SETUP.play_area.width_mm
    const D = SETUP.play_area.depth_mm
    for (const viewer of [0, 1]) {
      const onhover = vi.fn<(point: Point) => void>()
      const onpoint = vi.fn<(point: Point) => void>()
      const { container, unmount } = render(PlayArea, { area: SETUP.play_area, viewer, interactive: true, onhover, onpoint })
      const root = container.querySelector('.play-area')!
      // 150 px right and 100 px down of the SVG's corner, at half size: 300 mm right, 200 mm down.
      const at = { clientX: SCREEN.e + 150, clientY: SCREEN.f + 100 }
      await fireEvent.pointerMove(root, at)
      await fireEvent.click(root, at)
      const want = viewer === 0 ? [300, D - 200] : [W - 300, 200]
      for (const heard of [onhover, onpoint]) {
        expect(heard).toHaveBeenCalledTimes(1)
        const [x, y] = heard.mock.calls[0][0]
        expect(x).toBeCloseTo(want[0], 6)
        expect(y).toBeCloseTo(want[1], 6)
      }
      unmount()
    }
  })

  it('takes focus and keys only when it is interactive', async () => {
    const onkeydown = vi.fn()
    const still = render(PlayArea, { area: SETUP.play_area, label: 'Play area' })
    expect(still.container.querySelector('.play-area')!.hasAttribute('tabindex')).toBe(false)
    still.unmount()

    const live = render(PlayArea, { area: SETUP.play_area, label: 'Play area', interactive: true, onkeydown })
    const root = live.getByRole('application', { name: 'Play area' })
    expect(root.getAttribute('tabindex')).toBe('0')
    await fireEvent.keyDown(root, { key: 'q' })
    expect(onkeydown).toHaveBeenCalledTimes(1)
  })

  it('draws the game\'s ships for the player who looks at them', () => {
    const view = gameCourse.view
    const { container } = render(PlayArea, { area: view.scene.play_area, ships: view.scene.ships, viewer: view.you })
    expect(container.querySelector('g[data-table]')!.getAttribute('transform')).toBe(
      svgTransform(tableView(view.scene.play_area, view.you)),
    )
    // An obstacle's label sits at the middle of the obstacle.
    const withRocks = render(PlayArea, { area: SETUP.play_area, obstacles: SETUP.obstacles })
    const label = withRocks.container.querySelector<HTMLElement>('[data-obstacle-label]')!
    const middle = SETUP.obstacles[0].circle![0]
    expect(parseFloat(label.style.top)).toBeCloseTo(parseFloat(toPercent(tableView(SETUP.play_area, null), middle).top), 3)
    expect(centreOf([middle])).toEqual(middle)
  })
})
