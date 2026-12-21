import { fireEvent, render, screen } from '@testing-library/svelte'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { PREVIEW_DEBOUNCE_MS, TEXT } from '../config'
import { gameCourse, previewIllegal, previewLegal, previewUndrawable } from '../lib/fixtures'
import type { CoursePreview, PreviewResult } from '../lib/types'
import { clampClicks, clickWords, poseOnBase } from '../lib/maneuver'
import { wrapDegrees } from '../lib/table'
import { propsFor } from '../testing/decisions'
import ManeuverTool from './ManeuverTool.svelte'

const VIEW = gameCourse.view // the real server's: you (Grace) move Nebulon-B 1 at speed 3
const LIMITS = VIEW.course! // max clicks [0, 1, 2], sides left and right

const button = (name: string | RegExp) => screen.getByRole<HTMLButtonElement>('button', { name })
const left = (joint: number) => button(`Joint ${joint}: one click more to the left`)
const right = (joint: number) => button(`Joint ${joint}: one click more to the right`)
const setting = (joint: number) => document.querySelector(`[data-joint="${joint - 1}"] [data-clicks]`)!
const move = () => button(/^Move ship/)
const waited = () => vi.advanceTimersByTimeAsync(PREVIEW_DEBOUNCE_MS)
const blocked = (control: HTMLButtonElement) => control.getAttribute('aria-disabled') === 'true'
const verdictLine = () => document.querySelector('[data-course-verdict]')!
/** What the connection holds for a preview of `clicks` and `side`: the server's answer once it has come. */
const about = (clicks: number[], result: PreviewResult | null, side: string | null = LIMITS.sides[0], refused = false): CoursePreview => ({
  clicks, side, result, refused,
})
const STRAIGHT = LIMITS.max_clicks.map(() => 0)

beforeEach(() => {
  vi.useFakeTimers()
})
afterEach(() => {
  vi.useRealTimers()
})

describe('ManeuverTool', () => {
  it('has one row per joint of the tool, each with its most clicks, straight to begin with', () => {
    render(ManeuverTool, propsFor(VIEW))
    expect(document.querySelectorAll('[data-joint]')).toHaveLength(LIMITS.max_clicks.length)
    LIMITS.max_clicks.forEach((most, joint) => {
      expect(setting(joint + 1).textContent).toBe('straight')
      expect(document.querySelector(`[data-joint="${joint}"]`)!.textContent).toContain(`up to ${most}`)
    })
    expect(screen.getByText(/Speed 3/)).toBeTruthy()
  })

  it('test_clicks_clamped_to_chart: no joint turns further than the speed chart allows, either way', async () => {
    const preview = vi.fn()
    render(ManeuverTool, propsFor(VIEW, { preview }))
    // Joint 1 takes no clicks at speed 3: both ways are closed, and pressing changes nothing.
    expect(blocked(left(1)) && blocked(right(1))).toBe(true)
    await fireEvent.click(left(1))
    expect(setting(1).textContent).toBe('straight')
    // Joint 3 takes two: a third click the same way is refused.
    for (let press = 0; press < 3; press++) await fireEvent.click(left(3))
    expect(setting(3).textContent).toBe('2 left')
    expect(blocked(left(3))).toBe(true)
    expect(blocked(right(3))).toBe(false)
    for (let press = 0; press < 5; press++) await fireEvent.click(right(3))
    expect(setting(3).textContent).toBe('2 right')
    expect(blocked(right(3))).toBe(true)
    await waited()
    expect(preview).toHaveBeenLastCalledWith([0, 0, -2], LIMITS.sides[0])
    // The arithmetic itself.
    expect(clampClicks([3, -4, 1, 9], [0, 1, 2])).toEqual([0, -1, 1])
    expect(clickWords(0)).toBe('straight')
    expect(clickWords(-1)).toBe('1 right')
  })

  it('a closed way keeps the focus: it is not disabled, only marked so', async () => {
    render(ManeuverTool, propsFor(VIEW))
    const way = left(2)
    way.focus()
    await fireEvent.click(way)
    expect(blocked(way)).toBe(true)
    expect(way.disabled).toBe(false)
    expect(document.activeElement).toBe(way)
  })

  it('test_preview_sent_on_change: the setting is previewed when the tool comes up, and once after each change', async () => {
    const preview = vi.fn()
    render(ManeuverTool, propsFor(VIEW, { preview }))
    await waited()
    expect(preview.mock.calls).toEqual([[[0, 0, 0], LIMITS.sides[0]]])
    // Two quick clicks are one preview, of where the player stopped.
    await fireEvent.click(left(3))
    await fireEvent.click(left(3))
    expect(preview).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(PREVIEW_DEBOUNCE_MS - 1)
    expect(preview).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(1)
    expect(preview).toHaveBeenCalledTimes(2)
    expect(preview).toHaveBeenLastCalledWith([0, 0, 2], LIMITS.sides[0])
    // The side of the ship the tool is on is part of the setting.
    await fireEvent.click(screen.getByRole('radio', { name: /Right/ }))
    await waited()
    expect(preview).toHaveBeenLastCalledWith([0, 0, 2], 'right')
    expect(preview).toHaveBeenCalledTimes(3)
  })

  it('test_illegal_preview_disables_move: a course that is not allowed says why, and cannot be sent', async () => {
    const course = vi.fn()
    const { rerender } = render(ManeuverTool, propsFor(VIEW, { course }))
    await waited()
    await rerender({ previewed: about(STRAIGHT, previewIllegal.result) })
    expect(screen.getByText(previewIllegal.result.reason!)).toBeTruthy()
    expect(move().disabled).toBe(true)
    await fireEvent.click(move())
    expect(course).not.toHaveBeenCalled()
    // A course that cannot even be drawn says so the same way.
    await fireEvent.click(left(3))
    await waited()
    await rerender({ previewed: about([0, 0, 1], previewUndrawable.result) })
    expect(screen.getByText(previewUndrawable.result.reason!)).toBeTruthy()
    expect(move().disabled).toBe(true)
    // A legal one opens it again.
    await fireEvent.click(right(3))
    await waited()
    await rerender({ previewed: about(STRAIGHT, previewLegal.result) })
    expect(screen.queryByText(previewIllegal.result.reason!)).toBeNull()
    expect(move().disabled).toBe(false)
  })

  it('an answer to an earlier setting says nothing about the one now set', async () => {
    const { rerender } = render(ManeuverTool, propsFor(VIEW))
    await waited()
    await fireEvent.click(left(3)) // changed before the answer came
    await rerender({ previewed: about(STRAIGHT, previewIllegal.result) })
    expect(screen.queryByText(previewIllegal.result.reason!)).toBeNull()
    expect(verdictLine().textContent).toBe(TEXT.courseNotChecked)
    expect(move().disabled).toBe(false) // the server still has the last word
    // Asked, and waiting for the answer.
    await rerender({ previewed: about([0, 0, 1], null) })
    expect(verdictLine().textContent).toBe(TEXT.checkingCourse)
    // Back to the first setting: its answer is the one there is.
    await fireEvent.click(right(3))
    await rerender({ previewed: about(STRAIGHT, previewIllegal.result) })
    expect(screen.getByText(previewIllegal.result.reason!)).toBeTruthy()
  })

  it('asks again for the setting shown when its answer is lost: a new copy of the view, or a new connection', async () => {
    const preview = vi.fn(() => true)
    const { rerender } = render(ManeuverTool, propsFor(VIEW, { preview }))
    await waited()
    expect(preview).toHaveBeenCalledTimes(1)
    await rerender({ previewed: about(STRAIGHT, null) }) // on its way: not asked twice
    await waited()
    expect(preview).toHaveBeenCalledTimes(1)
    await rerender({ previewed: about(STRAIGHT, previewIllegal.result) })
    expect(move().disabled).toBe(true)
    await rerender({ previewed: null }) // the connection forgot it
    expect(move().disabled).toBe(false)
    expect(verdictLine().textContent).toBe(TEXT.courseNotChecked)
    await waited()
    expect(preview).toHaveBeenCalledTimes(2)
    expect(preview).toHaveBeenLastCalledWith(STRAIGHT, LIMITS.sides[0])
  })

  it('asks nothing while busy, and asks as soon as it is not (a preview that could not be sent is not counted)', async () => {
    const preview = vi.fn(() => true)
    const { rerender } = render(ManeuverTool, propsFor(VIEW, { preview, busy: true }))
    await waited()
    expect(preview).not.toHaveBeenCalled()
    expect(verdictLine().textContent).toBe(TEXT.courseNotChecked)
    // The tool is not turned while busy either: the setting stays the one shown.
    await fireEvent.click(left(3))
    expect(setting(3).textContent).toBe('straight')
    expect(blocked(left(3))).toBe(true)
    await rerender({ busy: false })
    await waited()
    expect(preview.mock.calls).toEqual([[STRAIGHT, LIMITS.sides[0]]])
  })

  it('a preview the server would not check is not asked again by itself; the line says it has not been checked', async () => {
    const preview = vi.fn(() => true)
    const { rerender } = render(ManeuverTool, propsFor(VIEW, { preview }))
    await waited()
    await rerender({ previewed: about(STRAIGHT, null, LIMITS.sides[0], true) })
    await waited()
    expect(preview).toHaveBeenCalledTimes(1)
    expect(verdictLine().textContent).toBe(TEXT.courseNotChecked)
    expect(move().disabled).toBe(false)
    // A new setting is asked about as usual.
    await fireEvent.click(left(3))
    await waited()
    expect(preview).toHaveBeenCalledTimes(2)
  })

  it('nothing is asked after "Move ship", nor once the tool is gone', async () => {
    const preview = vi.fn(() => true)
    const course = vi.fn()
    const { unmount } = render(ManeuverTool, propsFor(VIEW, { preview, course }))
    await waited()
    await fireEvent.click(left(3))
    await fireEvent.click(move()) // before the preview of the new setting went
    expect(course).toHaveBeenCalledWith([0, 0, 1], LIMITS.sides[0])
    await waited()
    expect(preview).toHaveBeenCalledTimes(1)
    unmount()

    const later = vi.fn(() => true)
    const second = render(ManeuverTool, propsFor(VIEW, { preview: later }))
    await fireEvent.click(left(3))
    second.unmount()
    await waited()
    expect(later).not.toHaveBeenCalled()
  })

  it('test_move_sends_clicks_and_side: "Move ship" answers with every joint\'s clicks and the side', async () => {
    const course = vi.fn()
    const { rerender } = render(ManeuverTool, propsFor(VIEW, { course }))
    await fireEvent.click(left(2))
    await fireEvent.click(right(3))
    await fireEvent.click(screen.getByRole('radio', { name: /Right/ }))
    await waited()
    await rerender({ previewed: about([0, 1, -1], previewLegal.result, 'right') })
    await fireEvent.click(move())
    expect(course).toHaveBeenCalledWith([0, 1, -1], 'right')
  })

  it('sends nothing while busy (an answer on its way, or the control has only just come up)', async () => {
    const course = vi.fn()
    render(ManeuverTool, propsFor(VIEW, { course, busy: true }))
    expect(move().disabled).toBe(true)
    await fireEvent.click(move())
    expect(course).not.toHaveBeenCalled()
  })

  it('says whether the engine would leave the ship elsewhere than the tool does', async () => {
    const { rerender } = render(ManeuverTool, propsFor(VIEW))
    await waited()
    const result = previewLegal.result
    await rerender({ previewed: about(STRAIGHT, { ...result, differs: true, actual: { ...result.actual!, destroyed: false } }) })
    expect(screen.getByText(/would stop short of the end of the tool/)).toBeTruthy()
    await fireEvent.click(left(3))
    await waited()
    await rerender({ previewed: about([0, 0, 1], { ...result, differs: true, actual: { ...result.actual!, destroyed: true } }) })
    expect(screen.getByText(/would be destroyed/)).toBeTruthy()
  })

  it('finds the pose of a planned base from the ship\'s own corners', () => {
    const ship = VIEW.scene.ships.find((one) => one.uid === LIMITS.ship)!
    const pose = poseOnBase(ship, ship.base)!
    expect(pose.x).toBeCloseTo(ship.pose[0])
    expect(pose.y).toBeCloseTo(ship.pose[1])
    expect(wrapDegrees(pose.headingDeg - (ship.pose[2] * 180) / Math.PI)).toBeCloseTo(0)
    expect(poseOnBase(ship, [])).toBeNull()
  })
})
