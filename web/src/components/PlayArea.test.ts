import { fireEvent, render, screen } from '@testing-library/svelte'
import { createRawSnippet } from 'svelte'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { TABLE_KEYS, TABLE_WHEEL, TABLE_ZOOM, TOUCH_TARGET_PX } from '../config'

import { gameCourse, gameDecision, gameSquadronMove, setup as setupMessage, setupSquadrons } from '../lib/fixtures'
import { baseAt, centreOf, clientToTable, placedSquadrons, poseOf, svgTransform, tableView, toPercent } from '../lib/table'
import type { Point } from '../lib/types'
import PlayArea from './PlayArea.svelte'

const SETUP = setupMessage.setup
const SCENE = gameDecision.view.scene
/** The size of a base the server really has: the next ship's of the setup fixture. */
const NEXT_BASE = SETUP.next!.base_mm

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
    const wide = { width_mm: SETUP.play_area.width_mm * 2, depth_mm: SETUP.play_area.depth_mm }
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

  const labelsOf = (container: Element) => all(container, '[data-ship-label]')
  const named = (label: Element) => label.classList.contains('named')

  it('writes a ship\'s name in sight while the pointer is on it, and always for the ships the screen says', async () => {
    const drawn = SETUP.ships[0]
    const unknown = { ...drawn, card_id: 'a-ship-without-art', art: 'a-ship-without-art', name: 'Mystery Cruiser' }
    const nameAlways = (ship: { card_id: string }) => ship.card_id === unknown.card_id
    const { container } = render(PlayArea, { area: SETUP.play_area, ships: [drawn, unknown], nameAlways })
    const [first, second] = labelsOf(container)
    expect([named(first), named(second)]).toEqual([false, true])
    expect(first.textContent).toContain(drawn.name) // out of sight, still in the page
    expect(first.querySelector('.name')!.classList.contains('visually-hidden')).toBe(true) // by the page's one class for that
    expect(second.querySelector('.name')!.classList.contains('visually-hidden')).toBe(false)

    const token = container.querySelector('[data-ship]')!
    await fireEvent.pointerEnter(token)
    expect(named(first)).toBe(true)
    await fireEvent.pointerLeave(token)
    expect(named(first)).toBe(false)
    // A ship without a drawing is its base with a mark at the front.
    expect(all(container, '[data-ship]')[1].querySelector('.art')).toBeNull()
    expect(all(container, '[data-ship]')[1].querySelector('.bow')).not.toBeNull()
    expect(all(container, '[data-ship]')[0].querySelector('.art')).not.toBeNull()
  })

  it('does not decide by itself which ships are always named: it knows nothing of who has a drawing', () => {
    const unknown = { ...SETUP.ships[0], card_id: 'a-ship-without-art', art: 'a-ship-without-art', name: 'Mystery Cruiser' }
    const { container } = render(PlayArea, { area: SETUP.play_area, ships: [unknown] })
    expect(named(labelsOf(container)[0])).toBe(false)
  })

  it('names every ship in sight when asked to, with no pointer at all', () => {
    const { container } = render(PlayArea, { area: SCENE.play_area, ships: SCENE.ships, names: 'always' })
    expect(labelsOf(container).map(named)).toEqual(SCENE.ships.map(() => true))
    expect(container.querySelector('[data-ship-label] .name.visually-hidden')).toBeNull()
  })

  it('names only the chosen ship in the "selected" mode: the pointer passing over a ship shows nothing', async () => {
    const chosen = SCENE.ships[1]
    const { container } = render(PlayArea, { area: SCENE.play_area, ships: SCENE.ships, names: 'selected', selected: chosen.uid })
    await fireEvent.pointerEnter(container.querySelector('[data-ship]')!)
    expect(labelsOf(container).map(named)).toEqual(SCENE.ships.map((ship) => ship === chosen))
  })

  it('puts a ship\'s label on the side away from the nearest edge of the table, as the viewer sees it', () => {
    const W = SETUP.play_area.width_mm
    const D = SETUP.play_area.depth_mm
    const model = SETUP.ships[0]
    const size = { width: NEXT_BASE.width_mm, length: NEXT_BASE.length_mm }
    const shipAt = (x: number, y: number) => {
      const pose = { x, y, headingDeg: model.heading_deg }
      return { ...model, x, y, base: baseAt(pose, size.width, size.length) }
    }
    // Low and left, low and right, high in the middle (in the table's own y, which is up for the first seat).
    const ships = [shipAt(W * 0.1, D * 0.1), shipAt(W * 0.9, D * 0.1), shipAt(W * 0.5, D * 0.9)]
    const sides = (container: Element) =>
      labelsOf(container).map((label) => `${label.getAttribute('data-label-side')} ${label.getAttribute('data-label-align')}`)

    const first = render(PlayArea, { area: SETUP.play_area, ships, viewer: 0 })
    expect(sides(first.container)).toEqual(['above start', 'above end', 'below centre'])
    // Over the base, not through it: the label of a ship near the bottom starts at the top of its base.
    const low = labelsOf(first.container)[0] as HTMLElement
    const top = Math.max(...ships[0].base.map(([, y]) => y))
    expect(parseFloat(low.style.top)).toBeCloseTo(parseFloat(toPercent(tableView(SETUP.play_area, 0), [0, top]).top), 3)
    first.unmount()

    // The second seat sees the same table turned half round: every side is the other one.
    const second = render(PlayArea, { area: SETUP.play_area, ships, viewer: 1 })
    expect(sides(second.container)).toEqual(['below end', 'below start', 'above centre'])
  })

  it('writes whose edge is whose in the table\'s margin, not over the table where ships are', () => {
    const players = [
      { name: 'You', tone: 'empire' as const, edge: 'Your edge' },
      { name: 'Grace', tone: 'rebels' as const, edge: "Grace's edge" },
    ]
    for (const viewer of [0, 1]) {
      const { container, unmount } = render(PlayArea, { area: SETUP.play_area, players, viewer })
      const frame = container.querySelector('.play-area')!
      const chips = all(container, '[data-edge]')
      expect(chips.map((chip) => chip.textContent!.trim())).toEqual(viewer === 0 ? ["Grace's edge", 'Your edge'] : ['Your edge', "Grace's edge"])
      for (const chip of chips) expect(frame.contains(chip)).toBe(false)
      // The far edge's name is before the table in the page and the viewer's own after it.
      const [far, near] = chips
      expect(near.getAttribute('data-edge')).toBe(String(viewer))
      expect(far.compareDocumentPosition(frame) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
      expect(near.compareDocumentPosition(frame) & Node.DOCUMENT_POSITION_PRECEDING).toBeTruthy()
      unmount()
    }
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

  it('a table that is not interactive ignores keys and the pointer', async () => {
    layOut()
    const [onkeydown, onhover, onpoint] = [vi.fn(), vi.fn(), vi.fn()]
    const { container } = render(PlayArea, { area: SETUP.play_area, label: 'Play area', onkeydown, onhover, onpoint })
    const root = container.querySelector('.play-area')!
    expect(root.hasAttribute('tabindex')).toBe(false)
    expect(root.getAttribute('role')).toBe('group')
    await fireEvent.keyDown(root, { key: 'q' })
    await fireEvent.pointerMove(root, { clientX: SCREEN.e + 150, clientY: SCREEN.f + 100 })
    await fireEvent.click(root, { clientX: SCREEN.e + 150, clientY: SCREEN.f + 100 })
    for (const heard of [onkeydown, onhover, onpoint]) expect(heard).not.toHaveBeenCalled()
  })

  it('`interactive` is the three at once: the pointer reported, a tab stop with keys, and the application role', async () => {
    layOut()
    const [onkeydown, onpoint] = [vi.fn(), vi.fn()]
    const live = render(PlayArea, { area: SETUP.play_area, label: 'Play area', interactive: true, onkeydown, onpoint })
    const root = live.getByRole('application', { name: 'Play area' })
    expect(root.getAttribute('tabindex')).toBe('0')
    await fireEvent.keyDown(root, { key: 'q' })
    await fireEvent.click(root, { clientX: SCREEN.e + 150, clientY: SCREEN.f + 100 })
    expect(onkeydown).toHaveBeenCalledTimes(1)
    expect(onpoint).toHaveBeenCalledTimes(1)
  })

  it('takes the pointer, the focus and the role each by itself', async () => {
    layOut()
    const at = { clientX: SCREEN.e + 150, clientY: SCREEN.f + 100 }
    const cases = [
      { props: { pointer: true }, role: 'group', tab: false, keys: 0, points: 1 },
      { props: { focusable: true }, role: 'group', tab: true, keys: 1, points: 0 },
      { props: { application: true }, role: 'application', tab: false, keys: 0, points: 0 },
      // Each of them wins over `interactive`: a setup table whose turn it is not keeps its focus and role.
      { props: { interactive: true, pointer: false }, role: 'application', tab: true, keys: 1, points: 0 },
      { props: { interactive: false, focusable: true, application: true }, role: 'application', tab: true, keys: 1, points: 0 },
    ]
    for (const { props, role, tab, keys, points } of cases) {
      const [onkeydown, onpoint, onhover] = [vi.fn(), vi.fn(), vi.fn()]
      const { container, unmount } = render(PlayArea, { area: SETUP.play_area, onkeydown, onpoint, onhover, ...props })
      const root = container.querySelector('.play-area')!
      expect(root.getAttribute('role')).toBe(role)
      expect(root.getAttribute('tabindex')).toBe(tab ? '0' : null)
      await fireEvent.keyDown(root, { key: 'q' })
      await fireEvent.pointerMove(root, at)
      await fireEvent.click(root, at)
      expect(onkeydown).toHaveBeenCalledTimes(keys)
      expect(onpoint).toHaveBeenCalledTimes(points)
      expect(onhover).toHaveBeenCalledTimes(points)
      unmount()
    }
  })

  it('hears only the keys pressed on the table itself, not those of a control laid over it', async () => {
    const onkeydown = vi.fn()
    const over = createRawSnippet(() => ({ render: () => '<button data-inner>Inside</button>' }))
    const { container } = render(PlayArea, { area: SCENE.play_area, interactive: true, zoomable: true, onkeydown, over })
    await fireEvent.keyDown(container.querySelector('[data-inner]')!, { key: 'Enter' })
    await fireEvent.keyDown(container.querySelector('[data-inner]')!, { key: TABLE_KEYS.zoomIn[0] })
    expect(onkeydown).not.toHaveBeenCalled()
    expect(Number(container.querySelector('[data-zoom]')!.getAttribute('data-zoom'))).toBe(TABLE_ZOOM.min) // nor does the view move
    await fireEvent.keyDown(container.querySelector('.play-area')!, { key: 'Enter' })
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

  it('writes a game ship\'s number beside its name, where a long name cut short cannot hide it', () => {
    const { container } = render(PlayArea, { area: SCENE.play_area, ships: SCENE.ships, names: 'always' })
    const labels = all(container, '[data-ship-label]')
    SCENE.ships.forEach((ship, index) => {
      expect(labels[index].textContent!.replace(/\s+/g, ' ').trim()).toBe(ship.title)
      expect(labels[index].querySelector('.name')!.textContent).toBe(ship.name)
      expect(labels[index].querySelector('[data-ship-number]')!.textContent!.trim()).toBe(ship.title.slice(ship.name.length).trim())
    })
    // A setup ship has no class title: its card's name alone.
    const setup = render(PlayArea, { area: SETUP.play_area, ships: SETUP.ships, names: 'always' })
    expect(setup.container.querySelector('[data-ship-number]')).toBeNull()
  })

  it('writes a named ship\'s name, as text and with no number, in the game and in setup', () => {
    const names = ['Tantive IV', SCENE.ships[0].class_title, '<b>x</b> 🚀']
    for (const given_name of names) {
      for (const ship of [{ ...SCENE.ships[0], given_name, title: given_name }, { ...SETUP.ships[0], given_name }]) {
        const { container } = render(PlayArea, { area: SCENE.play_area, ships: [ship], names: 'always' })
        const label = container.querySelector('[data-ship-label]')!
        expect(label.querySelector('.name')!.textContent).toBe(given_name)
        expect(label.querySelector('[data-ship-number]')).toBeNull()
        expect(label.querySelector('b')).toBeNull()
      }
    }
  })

  // ---- looking closer, and choosing a ship (the game table's use) ----
  const sheetOf = (container: Element) => container.querySelector<HTMLElement>('[data-sheet]')!
  const scaleOf = (container: Element) => Number(container.querySelector('[data-zoom]')!.getAttribute('data-zoom'))
  /** The play area's box on the screen, as a laid-out page would have it. */
  function boxed(root: Element, box = { left: 40, top: 100, width: 800, height: 400 }): void {
    root.getBoundingClientRect = () => ({ ...box, right: box.left + box.width, bottom: box.top + box.height, x: box.left, y: box.top, toJSON: () => box })
  }

  describe('zoom', () => {
    it('is off unless asked for: no buttons, no tab stop, the sheet is the play area', () => {
      const { container } = render(PlayArea, { area: SCENE.play_area })
      expect(screen.queryByRole('button', { name: 'Zoom in' })).toBeNull()
      expect(container.querySelector('.play-area')!.hasAttribute('tabindex')).toBe(false)
      expect(sheetOf(container).style.width).toBe('100%')
    })

    it('zooms by the config\'s step with the buttons, within the config\'s bounds, and back to the whole table', async () => {
      const { container } = render(PlayArea, { area: SCENE.play_area, zoomable: true })
      const zoomIn = screen.getByRole<HTMLButtonElement>('button', { name: 'Zoom in' })
      const zoomOut = screen.getByRole<HTMLButtonElement>('button', { name: 'Zoom out' })
      expect(scaleOf(container)).toBe(TABLE_ZOOM.min)
      expect(zoomOut.disabled).toBe(true)
      await fireEvent.click(zoomIn)
      expect(scaleOf(container)).toBeCloseTo(TABLE_ZOOM.min * TABLE_ZOOM.step)
      expect(parseFloat(sheetOf(container).style.width)).toBeCloseTo(TABLE_ZOOM.step * 100)
      for (let presses = 0; presses < 40; presses++) await fireEvent.click(zoomIn)
      expect(scaleOf(container)).toBe(TABLE_ZOOM.max)
      expect(zoomIn.disabled).toBe(true)
      await fireEvent.click(screen.getByRole('button', { name: 'Whole table' }))
      expect(scaleOf(container)).toBe(TABLE_ZOOM.min)
      expect(sheetOf(container).style.left).toBe('0%')
    })

    it('zooms with the wheel about the pointer, and does not scroll the page meanwhile', async () => {
      const { container } = render(PlayArea, { area: SCENE.play_area, zoomable: true })
      const root = container.querySelector('.play-area')!
      boxed(root)
      // A quarter in from the left, three quarters down.
      const wheel = new WheelEvent('wheel', { deltaY: -100, clientX: 40 + 200, clientY: 100 + 300, bubbles: true, cancelable: true })
      root.dispatchEvent(wheel)
      await Promise.resolve()
      expect(wheel.defaultPrevented).toBe(true)
      expect(scaleOf(container)).toBeCloseTo(TABLE_WHEEL.perNotch)
      // What was under the pointer still is: the sheet's corner moved by (wheel - 1) of the pointer's offset.
      const sheet = sheetOf(container)
      expect(parseFloat(sheet.style.left)).toBeCloseTo(-(TABLE_WHEEL.perNotch - 1) * 25)
      expect(parseFloat(sheet.style.top)).toBeCloseTo(-(TABLE_WHEEL.perNotch - 1) * 75)
    })

    const turnWheel = (root: Element, init: WheelEventInit) => {
      const wheel = new WheelEvent('wheel', { clientX: 440, clientY: 300, bubbles: true, cancelable: true, ...init })
      root.dispatchEvent(wheel)
      return wheel
    }

    it('zooms in proportion to the wheel\'s turn: a trackpad\'s small deltas zoom a little', async () => {
      const { container } = render(PlayArea, { area: SCENE.play_area, zoomable: true })
      const root = container.querySelector('.play-area')!
      boxed(root)
      expect(turnWheel(root, { deltaY: -4 }).defaultPrevented).toBe(true)
      await Promise.resolve()
      expect(scaleOf(container)).toBeCloseTo(TABLE_WHEEL.perNotch ** (4 / TABLE_WHEEL.notchPx))
      expect(scaleOf(container)).toBeLessThan(1.01)
    })

    it('leaves the wheel to the page when the zoom cannot change that way', async () => {
      const { container } = render(PlayArea, { area: SCENE.play_area, zoomable: true })
      const root = container.querySelector('.play-area')!
      boxed(root)
      // The whole table is in sight: further out there is nothing, so the page scrolls.
      expect(turnWheel(root, { deltaY: 100 }).defaultPrevented).toBe(false)
      expect(scaleOf(container)).toBe(TABLE_ZOOM.min)
      for (let notch = 0; notch < 40; notch++) turnWheel(root, { deltaY: -100 })
      await Promise.resolve()
      expect(scaleOf(container)).toBe(TABLE_ZOOM.max)
      expect(turnWheel(root, { deltaY: -100 }).defaultPrevented).toBe(false)
      expect(turnWheel(root, { deltaY: 100 }).defaultPrevented).toBe(true)
    })

    it('where the page scrolls (`wheel="modifier"`), the wheel is the page\'s unless Ctrl or Cmd is held', async () => {
      const { container } = render(PlayArea, { area: SCENE.play_area, zoomable: true, wheel: 'modifier' })
      const root = container.querySelector('.play-area')!
      boxed(root)
      expect(turnWheel(root, { deltaY: -100 }).defaultPrevented).toBe(false)
      await Promise.resolve()
      expect(scaleOf(container)).toBe(TABLE_ZOOM.min)
      expect(turnWheel(root, { deltaY: -100, ctrlKey: true }).defaultPrevented).toBe(true)
      await Promise.resolve()
      expect(scaleOf(container)).toBeCloseTo(TABLE_WHEEL.perNotch)
      expect(turnWheel(root, { deltaY: -100, metaKey: true }).defaultPrevented).toBe(true)
      // With the key held the browser never gets it (it would zoom the page), also at the end of the zoom.
      for (let notch = 0; notch < 40; notch++) turnWheel(root, { deltaY: 100, ctrlKey: true })
      expect(turnWheel(root, { deltaY: 100, ctrlKey: true }).defaultPrevented).toBe(true)
    })

    it('a drag that ends outside the table does not swallow the next click', async () => {
      const { container } = render(PlayArea, { area: SCENE.play_area, zoomable: true })
      const root = container.querySelector('.play-area')!
      boxed(root)
      const zoomIn = screen.getByRole('button', { name: 'Zoom in' })
      await fireEvent.click(zoomIn)
      const far = TABLE_ZOOM.dragPx * 4
      await fireEvent.pointerDown(root, { pointerId: 1, clientX: 400, clientY: 300 })
      await fireEvent.pointerMove(root, { pointerId: 1, clientX: 400 - far, clientY: 300 })
      // The pointer goes off the frame and is let go there: no click follows on the table.
      await fireEvent.pointerLeave(root, { pointerId: 1, clientX: 0, clientY: 0 })
      await new Promise((resolve) => setTimeout(resolve))
      const before = scaleOf(container)
      await fireEvent.click(zoomIn)
      expect(scaleOf(container)).toBeCloseTo(before * TABLE_ZOOM.step)
    })

    it('holds the pointer once a drag has begun, so the drag ends properly wherever the pointer goes', async () => {
      const { container } = render(PlayArea, { area: SCENE.play_area, zoomable: true })
      const root = container.querySelector<HTMLElement>('.play-area')!
      boxed(root)
      const held = new Set<number>()
      root.setPointerCapture = (id) => void held.add(id)
      root.hasPointerCapture = (id) => held.has(id)
      root.releasePointerCapture = (id) => void held.delete(id)
      await fireEvent.click(screen.getByRole('button', { name: 'Zoom in' }))
      await fireEvent.pointerDown(root, { pointerId: 7, clientX: 400, clientY: 300 })
      expect(held.has(7)).toBe(false) // a press alone is still a click on whatever is under it
      await fireEvent.pointerMove(root, { pointerId: 7, clientX: 400 - TABLE_ZOOM.dragPx * 4, clientY: 300 })
      expect(held.has(7)).toBe(true)
      await fireEvent.pointerUp(root, { pointerId: 7, clientX: -50, clientY: -50 })
      expect(held.has(7)).toBe(false)
    })

    it('zooms and pans with the keys while the table has focus', async () => {
      const { container } = render(PlayArea, { area: SCENE.play_area, zoomable: true, label: 'Play area' })
      const root = screen.getByRole('group', { name: 'Play area' })
      expect(root.getAttribute('tabindex')).toBe('0')
      await fireEvent.keyDown(root, { key: TABLE_KEYS.zoomIn[0] })
      await fireEvent.keyDown(root, { key: TABLE_KEYS.zoomIn[0] })
      const zoomed = TABLE_ZOOM.step ** 2
      expect(scaleOf(container)).toBeCloseTo(zoomed)
      const before = parseFloat(sheetOf(container).style.left)
      await fireEvent.keyDown(root, { key: TABLE_KEYS.right })
      // One press shows what is `pan` of the window further right (as far as the table goes).
      const room = (zoomed - 1) * 100
      expect(parseFloat(sheetOf(container).style.left)).toBeCloseTo(Math.max(before - TABLE_ZOOM.pan * 100, -room))
      await fireEvent.keyDown(root, { key: TABLE_KEYS.reset[0] })
      expect(scaleOf(container)).toBe(TABLE_ZOOM.min)
    })

    it('drags the view when zoomed in, and the click that ends a drag is not a click on the table', async () => {
      const onpoint = vi.fn()
      layOut()
      const { container } = render(PlayArea, { area: SCENE.play_area, zoomable: true, interactive: true, onpoint })
      const root = container.querySelector('.play-area')!
      boxed(root)
      await fireEvent.click(screen.getByRole('button', { name: 'Zoom in' }))
      expect(onpoint).not.toHaveBeenCalled() // a press on a zoom button is not a click on the table
      const left = () => parseFloat(sheetOf(container).style.left)
      const start = left()
      const far = TABLE_ZOOM.dragPx * 4
      await fireEvent.pointerDown(root, { pointerId: 1, clientX: 400, clientY: 300 })
      await fireEvent.pointerMove(root, { pointerId: 1, clientX: 400 - far, clientY: 300 })
      await fireEvent.pointerUp(root, { pointerId: 1, clientX: 400 - far, clientY: 300 })
      expect(left()).toBeCloseTo(start - (far / 800) * 100)
      await fireEvent.click(root, { clientX: 400 - far, clientY: 300 })
      expect(onpoint).not.toHaveBeenCalled()
      // A press that does not move is a click as before.
      await fireEvent.pointerDown(root, { pointerId: 1, clientX: 300, clientY: 300 })
      await fireEvent.pointerUp(root, { pointerId: 1, clientX: 300, clientY: 300 })
      await fireEvent.click(root, { clientX: 300, clientY: 300 })
      expect(onpoint).toHaveBeenCalledTimes(1)
    })

    it('pinches: two fingers moving apart zoom in by as much as they spread', async () => {
      const { container } = render(PlayArea, { area: SCENE.play_area, zoomable: true })
      const root = container.querySelector('.play-area')!
      boxed(root)
      await fireEvent.pointerDown(root, { pointerId: 1, pointerType: 'touch', clientX: 400, clientY: 300 })
      await fireEvent.pointerDown(root, { pointerId: 2, pointerType: 'touch', clientX: 500, clientY: 300 })
      await fireEvent.pointerMove(root, { pointerId: 2, pointerType: 'touch', clientX: 600, clientY: 300 })
      expect(scaleOf(container)).toBeCloseTo(2)
    })

    it('zoom keeps the pointer-to-table conversion right: the browser\'s own matrix of the zoomed SVG is all it uses', async () => {
      // Zoomed in, a laid-out SVG is larger and shifted, and its screen matrix says so. Whatever it says is used as it is.
      const W = SCENE.play_area.width
      const D = SCENE.play_area.depth
      const onpoint = vi.fn<(point: Point) => void>()
      const { container } = render(PlayArea, { area: SCENE.play_area, viewer: 1, zoomable: true, interactive: true, onpoint })
      const root = container.querySelector('.play-area')!
      await fireEvent.keyDown(root, { key: TABLE_KEYS.zoomIn[0] })
      const zoomedMatrix = { a: 0.5 * TABLE_ZOOM.step, b: 0, c: 0, d: 0.5 * TABLE_ZOOM.step, e: 40 - 90, f: 100 - 60 }
      Object.defineProperty(SVGElement.prototype, 'getScreenCTM', { configurable: true, value: () => zoomedMatrix })
      await fireEvent.click(root, { clientX: zoomedMatrix.e + 300 * zoomedMatrix.a, clientY: zoomedMatrix.f + 200 * zoomedMatrix.d })
      const [x, y] = onpoint.mock.calls[0][0]
      expect(x).toBeCloseTo(W - 300, 6) // the second seat's view: turned half round, as at any zoom
      expect(y).toBeCloseTo(200, 6)
      expect(D).toBeGreaterThan(200)
      // The SVG and the words over it are one sheet, so labels placed by percentages stay on their ships.
      const sheet = sheetOf(container)
      expect(sheet.contains(container.querySelector('svg'))).toBe(true)
      expect(sheet.contains(container.querySelector('[data-ship-label]') ?? container.querySelector('.over'))).toBe(true)
    })

    it('leaves a setup screen\'s own keys alone', async () => {
      const onkeydown = vi.fn()
      render(PlayArea, { area: SETUP.play_area, label: 'Play area', zoomable: true, interactive: true, onkeydown })
      const root = screen.getByRole('application', { name: 'Play area' })
      await fireEvent.keyDown(root, { key: TABLE_KEYS.zoomIn[0] })
      await fireEvent.keyDown(root, { key: TABLE_KEYS.left })
      expect(onkeydown).toHaveBeenCalledTimes(1) // the arrow is the screen's; the plus was the table's
      screen.getByRole('button', { name: 'Zoom in' }).focus()
      await fireEvent.keyDown(screen.getByRole('button', { name: 'Zoom in' }), { key: 'Enter' })
      expect(onkeydown).toHaveBeenCalledTimes(1) // Enter on a zoom button is not Enter on the table
    })
  })

  describe('choosing a ship', () => {
    it('reports a click on a ship and outlines and names the chosen one', async () => {
      const onship = vi.fn()
      const chosen = SCENE.ships[1]
      const { container } = render(PlayArea, { area: SCENE.play_area, ships: SCENE.ships, selected: chosen.uid, onship })
      const tokens = all(container, '[data-ship]')
      expect(tokens[1].querySelector('[data-selected]')!.getAttribute('points')).toBe(chosen.base.map(([x, y]) => `${x},${y}`).join(' '))
      expect(all(container, '[data-selected]')).toHaveLength(1)
      expect(all(container, '[data-ship-label]')[1].classList.contains('named')).toBe(true)
      await fireEvent.click(tokens[3])
      // Where on the table: jsdom lays nothing out, so the page cannot tell (null).
      expect(onship).toHaveBeenCalledExactlyOnceWith(SCENE.ships[3], SCENE.ships[3].uid, null, expect.any(Event))
    })

    it('a click on a ship is the ship\'s: it is not also a click on the table under it', async () => {
      layOut()
      const [onship, onpoint] = [vi.fn(), vi.fn()]
      const { container } = render(PlayArea, { area: SCENE.play_area, ships: SCENE.ships, interactive: true, onship, onpoint })
      await fireEvent.click(all(container, '[data-ship]')[0], { clientX: SCREEN.e + 10, clientY: SCREEN.f + 10 })
      expect(onship).toHaveBeenCalledTimes(1)
      expect(onpoint).not.toHaveBeenCalled()
    })

    it('has nothing chosen and nothing to click unless asked', async () => {
      const { container } = render(PlayArea, { area: SCENE.play_area, ships: SCENE.ships })
      expect(all(container, '[data-selected]')).toHaveLength(0)
      expect(container.querySelector('.can-pick')).toBeNull()
      await fireEvent.click(all(container, '[data-ship]')[0]) // nothing happens, nothing throws
    })

    it('showSpot brings a spot of the table to the middle, closer than the whole table', async () => {
      const { container, component } = render(PlayArea, { area: SCENE.play_area, viewer: 0, zoomable: true })
      const W = SCENE.play_area.width
      const D = SCENE.play_area.depth
      ;(component as unknown as { showSpot: (point: Point) => void }).showSpot([W / 2, D / 2])
      await Promise.resolve()
      await new Promise((done) => setTimeout(done))
      expect(scaleOf(container)).toBe(TABLE_ZOOM.find)
      // The middle of the table in the middle of the window: the sheet sticks out equally on both sides.
      expect(parseFloat(sheetOf(container).style.left)).toBeCloseTo(-(TABLE_ZOOM.find - 1) * 50)
      expect(parseFloat(sheetOf(container).style.top)).toBeCloseTo(-(TABLE_ZOOM.find - 1) * 50)
    })
  })
})

describe('squadrons on the table', () => {
  const GAME = gameSquadronMove.view.scene
  const PLACED = setupSquadrons.setup
  const AREA = PLACED.play_area
  const squadrons = placedSquadrons(PLACED)
  const tokens = (container: Element) => all(container, '[data-squadron]')
  const label = (container: Element, uid: number) => container.querySelector(`[data-squadron-label="${uid}"]`)!
  const text = (element: Element) => element.textContent!.replace(/\s+/g, ' ').trim()

  it('draws the scene\'s squadrons as sent, above ships and obstacles and below overlays', () => {
    const overlays = createRawSnippet(() => ({ render: () => '<g data-over></g>' }))
    const { container } = render(PlayArea, {
      area: GAME.play_area, ships: GAME.ships, obstacles: GAME.obstacles, squadrons: GAME.squadrons, overlays,
    })
    expect(tokens(container).map((token) => Number(token.getAttribute('data-squadron')))).toEqual(GAME.squadrons.map(({ uid }) => uid))
    const order = all(container, '[data-obstacle], [data-ship], [data-squadron], [data-over]').map((one) =>
      ['obstacle', 'ship', 'squadron', 'over'].find((kind) => one.hasAttribute(`data-${kind}`)))
    expect([...new Set(order)]).toEqual(['obstacle', 'ship', 'squadron', 'over'])
    expect(order).toEqual([...order].sort((a, b) => ['obstacle', 'ship', 'squadron', 'over'].indexOf(a!) - ['obstacle', 'ship', 'squadron', 'over'].indexOf(b!)))
    const [first] = GAME.squadrons
    expect(text(tokens(container)[0].querySelector('[data-hull]')!)).toBe(String(first.hull))
  })

  it('keeps a mark without a name on its base, a ship\'s too, so that none covers a squadron beside it', () => {
    const onRim = (container: Element) => all(container, '[data-ship-label]').map((one) => one.classList.contains('on-rim'))
    const alone = render(PlayArea, { area: GAME.play_area, ships: GAME.ships, names: 'hover' })
    expect(onRim(alone.container)).not.toContain(true)
    const both = render(PlayArea, { area: GAME.play_area, ships: GAME.ships, squadrons: GAME.squadrons, names: 'hover' })
    expect(onRim(both.container)).not.toContain(false)
    const named = render(PlayArea, { area: GAME.play_area, ships: GAME.ships, squadrons: GAME.squadrons, names: 'always' })
    expect(onRim(named.container)).not.toContain(true)
    expect(all(both.container, '[data-squadron-label]').every((one) => one.classList.contains('on-rim'))).toBe(true)
  })

  it('gives what makes the touch area to that area alone, so that ships and squadrons are hit on their whole body', async () => {
    const { container } = render(PlayArea, {
      area: GAME.play_area, ships: GAME.ships, squadrons: GAME.squadrons, onship: vi.fn(), onsquadron: vi.fn(),
    })
    for (const piece of all(container, '[data-ship], [data-squadron]')) {
      for (const one of [piece, ...piece.querySelectorAll('*')]) {
        expect(one.classList.contains('touch')).toBe(false)
        expect(one.getAttribute('pointer-events') ?? (one as SVGElement).style.pointerEvents).toBe('')
      }
    }
    // jsdom applies no component's rules: read them.
    const files = import.meta.glob('./PlayArea.svelte', { query: '?raw', import: 'default', eager: true })
    const css = String(files['./PlayArea.svelte']).split('<style>')[1].replaceAll(/\/\*[^]*?\*\//g, '')
    const rules = [...css.matchAll(/([^{}]+)\{([^{}]*)\}/g)].map(([, selector, body]) => ({
      selectors: selector.split(',').map((one) => one.trim()),
      declared: [...body.matchAll(/([\w-]+)\s*:/g)].map(([, property]) => property),
    }))
    const pieces = rules.filter(({ selectors }) => selectors.some((one) => /\[data-(ship|squadron)\]/.test(one)))
    expect(pieces.map(({ declared }) => declared)).toEqual([['cursor']])
    const areas = rules.filter(({ selectors, declared }) => selectors.includes('.touch') && declared.includes('pointer-events'))
    expect(areas.map(({ selectors }) => selectors)).toEqual([['.touch']])
  })

  it('never cuts the number of a squadron short, which tells it from the others of its card', () => {
    const one = { ...GAME.squadrons[0], title: `${GAME.squadrons[0].name} 2` }
    const { container } = render(PlayArea, { area: GAME.play_area, squadrons: [one], selected: one.uid })
    expect(text(label(container, one.uid).querySelector('.name')!)).toBe(one.name)
    expect(text(label(container, one.uid).querySelector('[data-ship-number]')!)).toBe('2')
  })

  it('tells a screen reader whose each is, its hull and whether it has activated; its name is in sight when pointed at or chosen', async () => {
    const [first, second] = GAME.squadrons.map((squadron, index) => ({ ...squadron, activated: index === 0 }))
    const players = [{ name: 'You', tone: 'empire' as const }, { name: 'Grace', tone: 'rebels' as const }]
    const { container } = render(PlayArea, { area: GAME.play_area, squadrons: [first, second], players, selected: second.uid })
    expect(text(label(container, first.uid))).toBe(
      `${players[first.owner].name}: ${first.title} , hull ${first.hull} of ${first.max_hull}, activated`,
    )
    expect(text(label(container, second.uid))).not.toContain('activated')
    const named = (uid: number) => label(container, uid).classList.contains('named')
    expect([named(first.uid), named(second.uid)]).toEqual([false, true])
    expect(container.querySelectorAll('circle[data-selected]')).toHaveLength(1)
    await fireEvent.pointerEnter(tokens(container)[0])
    expect(named(first.uid)).toBe(true)
  })

  it('takes setup\'s squadrons with the one radius the message gives, and keys that no ship has', () => {
    const { container } = render(PlayArea, { area: AREA, squadrons, ships: PLACED.ships })
    expect(tokens(container)).toHaveLength(PLACED.squadrons.length)
    for (const base of all(container, '[data-squadron] circle.base')) expect(Number(base.getAttribute('r'))).toBe(PLACED.squadron_radius_mm)
    expect(new Set(squadrons.map(({ uid }) => uid)).size).toBe(squadrons.length)
    for (const { uid } of squadrons) expect(PLACED.ships[uid]).toBeUndefined()
    expect(container.querySelector('[data-hull]')).toBeNull()
    // One more of the first player's comes before the second player's in the message: nobody's key changes.
    const [mine] = PLACED.squadrons
    const theirs = { ...mine, owner: 1 }
    const before = placedSquadrons({ ...PLACED, squadrons: [mine, theirs] })
    const after = placedSquadrons({ ...PLACED, squadrons: [mine, mine, theirs] })
    expect(after[0].uid).toBe(before[0].uid)
    expect(after[2].uid).toBe(before[1].uid)
  })

  it('tells which squadron was clicked, and the table not', async () => {
    const onsquadron = vi.fn()
    const onpoint = vi.fn()
    const { container } = render(PlayArea, { area: AREA, squadrons, onsquadron, onpoint, pointer: true })
    await fireEvent.click(tokens(container)[1])
    expect(onsquadron.mock.calls).toEqual([[squadrons[1].uid, null, expect.any(Event)]])
    expect(onpoint).not.toHaveBeenCalled()
  })

  it('has a touch area of at least the least size, which gives the nearest squadron, and lies under every base', async () => {
    layOut()
    const onsquadron = vi.fn()
    const { container } = render(PlayArea, { area: AREA, squadrons, ships: PLACED.ships, onsquadron })
    const areas = all(container, '[data-touch]')
    expect(areas).toHaveLength(squadrons.length)
    for (const area of areas) expect(area.getAttribute('stroke-width')).toBe(String(TOUCH_TARGET_PX)) // a screen length
    // A line without length whose round ends make the disc: a browser takes taps on a dot-sized circle's line only
    // along its outer edge (seen in Chromium).
    expect(areas.map((area) => [area.getAttribute('d'), area.getAttribute('stroke-linecap')])).toEqual(
      squadrons.map(({ centre: [x, y] }) => [`M${x} ${y}h0`, 'round']),
    )
    expect(areas[0].compareDocumentPosition(container.querySelector('[data-ship]')!) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()

    // Beside the first squadron's base, on the area of the second: the first is nearer.
    const [x, y] = squadrons[0].centre
    const clientX = SCREEN.e + (x + squadrons[0].radius + 1) * SCREEN.a
    const clientY = SCREEN.f + (AREA.depth_mm - y) * SCREEN.d
    expect(clientToTable(tableView(AREA), SCREEN, clientX, clientY)![1]).toBeCloseTo(y, 6)
    await fireEvent.click(areas[1], { clientX, clientY })
    expect(onsquadron.mock.calls.map(([uid]) => uid)).toEqual([squadrons[0].uid])
  })

  it('leaves the ground beside a base to the table while the table takes spots: a squadron may be set down there', () => {
    const { container } = render(PlayArea, { area: AREA, squadrons, onsquadron: vi.fn(), onpoint: vi.fn(), pointer: true })
    expect(container.querySelector('[data-touch]')).toBeNull()
  })

  it('has no touch areas and takes no clicks when nobody asks for them', async () => {
    const onpoint = vi.fn()
    layOut()
    const { container } = render(PlayArea, { area: AREA, squadrons, onpoint, pointer: true })
    expect(container.querySelector('[data-touch]')).toBeNull()
    await fireEvent.click(tokens(container)[0])
    expect(onpoint).toHaveBeenCalledTimes(1)
  })

  it('keeps the drawings upright for either seat', () => {
    for (const [viewer, upright] of [[0, 'matrix(1, 0, 0, -1, 0, 0)'], [1, 'matrix(-1, 0, 0, 1, 0, 0)']] as const) {
      const { container, unmount } = render(PlayArea, { area: AREA, squadrons, viewer })
      const sheet = container.querySelector<SVGGElement>('g[data-table]')!
      expect(sheet.style.getPropertyValue('--table-upright').replace(/-0/g, '0')).toBe(upright)
      unmount()
    }
  })
})
