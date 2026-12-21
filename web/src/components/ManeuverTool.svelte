<!--
  The maneuver tool, for a `course` decision: one row per joint of the tool, each turned a click
  at a time with ‹ (one click more to the left) and › (to the right) as far as the ship's speed
  chart allows that joint (the view's `course.max_clicks`, either way), and the side of the ship
  the tool goes on (`course.sides`). A small drawing shows the tool bent as set.

  Every change of the setting is sent as a `preview` once the player stops clicking
  (`PREVIEW_DEBOUNCE_MS`); the screen draws the server's answer on the table (the tool's segments
  and where the ship ends). Whether the course is allowed is the server's word alone: an answer
  that it is not shows the server's sentence and closes "Move ship"; until the answer to the
  setting now shown has come, the line says it is being checked and "Move ship" stays open (the
  server refuses a course that is not allowed, in the same words). "Move ship" answers with a
  `course` message: every joint's clicks and the side.

  A way a joint cannot turn any further is marked `aria-disabled` rather than disabled, so the
  button keeps the keyboard focus that pressed it.
-->
<script lang="ts">
  import { untrack } from 'svelte'

  import { PREVIEW_DEBOUNCE_MS, TEXT } from '../config'
  import type { DecisionProps } from '../lib/decisions'
  import { clampClick, clickWords } from '../lib/maneuver'
  import { ChoicePills, Button } from '../lib/ui'
  import { decisionTitle, sentence, shipOf } from '../lib/wording'
  import OptionList from './OptionList.svelte'

  let { view, decision, who, busy, highlight, answer, course, preview, previewed }: DecisionProps = $props()

  const wording = $derived({ scene: view.scene, who })
  // The limits are the view's: a new view is a new decision, and a new tool (Table remounts it).
  const limits = untrack(() => view.course ?? null)
  const tool = $derived(view.scene.measures.maneuver_tool)
  const uid = $props.id()

  let clicks = $state(limits ? limits.max_clicks.map(() => 0) : [])
  let side = $state<string>(limits?.sides[0] ?? '')
  const sideOrNull = () => (side === '' ? null : side)

  function turn(joint: number, by: number): void {
    if (!limits) return
    clicks[joint] = clampClick(clicks[joint] + by, limits.max_clicks[joint])
  }
  const closed = (joint: number, by: number) => !limits || clampClick(clicks[joint] + by, limits.max_clicks[joint]) === clicks[joint]

  // ---- asking the server where the course goes ----
  /** The setting as one string, to tell whether an answer is about the setting now shown. */
  const settingKey = $derived(JSON.stringify([clicks, side]))
  let asked = $state(0)
  let heard = $state(0)
  let askedFor = $state<string | null>(null)

  $effect(() => {
    if (!limits) return
    const setting = [...clicks]
    const at = sideOrNull()
    const key = settingKey
    const timer = setTimeout(() => {
      asked += 1
      askedFor = key
      preview(setting, at)
    }, PREVIEW_DEBOUNCE_MS)
    return () => clearTimeout(timer)
  })

  // Each answer the screen passes on is the answer to the next preview asked (the server answers in order).
  let firstAnswer = true
  $effect(() => {
    const answered = previewed
    if (firstAnswer) {
      firstAnswer = false
      return
    }
    if (answered) untrack(() => (heard += 1))
  })

  /** The server's answer about the setting now shown; null while it has not come. */
  const verdict = $derived(previewed && asked > 0 && heard >= asked && askedFor === settingKey ? previewed : null)
  const refused = $derived(verdict !== null && !verdict.legal)

  const line = $derived.by(() => {
    if (!verdict) return { text: TEXT.checkingCourse, tone: 'muted' }
    if (!verdict.legal) return { text: verdict.reason ?? 'That course is not allowed.', tone: 'refused' }
    if (verdict.actual?.destroyed) return { text: 'On this course the ship would be destroyed.', tone: 'warn' }
    if (verdict.differs) return { text: 'The ship would stop short of the end of the tool: it would overlap another ship.', tone: 'warn' }
    return { text: 'This course is allowed. The table shows where it takes the ship.', tone: 'ok' }
  })

  function move(): void {
    if (busy || refused || !limits) return
    course([...clicks], sideOrNull())
  }

  // ---- the small drawing of the tool, bent as set ----
  /** The tool's centre line from the ship's guides: straight up the drawing, each joint turned by its clicks. */
  const bends = $derived.by(() => {
    const lengths = [tool.start_length_mm, ...tool.segment_lengths_mm.slice(0, clicks.length)]
    let heading = Math.PI / 2
    let [x, y] = [0, 0]
    const points: [number, number][] = [[x, y]]
    lengths.forEach((length, piece) => {
      if (piece > 0) heading += (clicks[piece - 1] * tool.click_deg * Math.PI) / 180
      x += Math.cos(heading) * length
      y += Math.sin(heading) * length
      points.push([x, y])
    })
    return points
  })
  const drawingBox = $derived.by(() => {
    const pad = tool.segment_width_mm
    const xs = bends.map(([x]) => x)
    const ys = bends.map(([, y]) => -y)
    const [minX, maxX, minY, maxY] = [Math.min(...xs) - pad, Math.max(...xs) + pad, Math.min(...ys) - pad, Math.max(...ys) + pad]
    return `${minX} ${minY} ${maxX - minX} ${maxY - minY}`
  })
  const sideChoices = $derived((limits?.sides ?? []).map((one) => ({ value: one, label: `${sentence(one)} side` })))
</script>

<div class="maneuver">
  <h2>{decisionTitle(decision, wording)}</h2>
  {#if !limits}
    <!-- The view says nothing of the tool: the engine's own list of courses still answers. -->
    <OptionList {view} {decision} {who} {busy} {answer} {highlight} />
  {:else}
    <p class="small muted">
      {sentence(shipOf(wording, limits.ship))} at <strong class="speed">Speed {limits.speed}</strong>:
      {limits.max_clicks.length === 1 ? 'the tool has one joint.' : `the tool has ${limits.max_clicks.length} joints.`}
    </p>

    {#if limits.max_clicks.length}
      <div class="tool">
        <svg class="drawing" viewBox={drawingBox} aria-hidden="true" focusable="false">
          <polyline class="segments" points={bends.map(([x, y]) => `${x},${-y}`).join(' ')} style:stroke-width={tool.segment_width_mm} />
          <polyline class="centre" points={bends.map(([x, y]) => `${x},${-y}`).join(' ')} />
          {#each bends.slice(1, -1) as [x, y], joint (joint)}
            <circle class={['joint-mark', { bent: clicks[joint] !== 0 }]} cx={x} cy={-y} r={tool.segment_width_mm / 3} />
          {/each}
        </svg>

        <div class="rows" role="group" aria-label="Maneuver tool">
          {#each limits.max_clicks as most, joint (joint)}
            <div class="joint" data-joint={joint}>
              <span class="name" id="{uid}-joint-{joint}">Joint {joint + 1}</span>
              <button
                type="button"
                class="click"
                aria-label="Joint {joint + 1}: one click more to the left"
                aria-disabled={closed(joint, 1)}
                onclick={() => turn(joint, 1)}
              >
                <span aria-hidden="true">‹</span>
              </button>
              <output class={['clicks', { bent: clicks[joint] !== 0 }]} data-clicks aria-labelledby="{uid}-joint-{joint}" aria-live="polite">{clickWords(clicks[joint])}</output>
              <button
                type="button"
                class="click"
                aria-label="Joint {joint + 1}: one click more to the right"
                aria-disabled={closed(joint, -1)}
                onclick={() => turn(joint, -1)}
              >
                <span aria-hidden="true">›</span>
              </button>
              <span class="most small muted">up to {most}</span>
            </div>
          {/each}
        </div>
      </div>
    {/if}

    {#if sideChoices.length > 1}
      <ChoicePills legend="The tool goes on the ship's" name="{uid}-side" choices={sideChoices} bind:value={side} />
    {:else if sideChoices.length === 1}
      <p class="small muted">The tool goes on the ship's {side} side.</p>
    {/if}

    <p class={['line', line.tone]} role="status" data-course-verdict={verdict ? (verdict.legal ? 'legal' : 'illegal') : 'checking'}>{line.text}</p>

    <Button variant="primary" disabled={busy || refused} onclick={move}>
      {limits.max_clicks.length ? 'Move ship' : 'Move ship: stay in place'}
    </Button>
  {/if}
</div>

<style>
  .maneuver {
    display: grid;
    gap: var(--space-3);
  }

  h2 {
    font-size: var(--text-md);
  }

  .small {
    font-size: var(--text-sm);
  }

  .speed {
    font-family: var(--font-display);
    color: var(--color-maneuver);
  }

  .tool {
    display: flex;
    gap: var(--space-3);
  }

  /* As tall as the joints' rows beside it, however many there are. */
  .drawing {
    flex: none;
    align-self: stretch;
    width: var(--control-height-small);
    min-height: var(--control-height);
  }

  .segments {
    fill: none;
    stroke: var(--color-maneuver);
    stroke-opacity: var(--table-tool-opacity);
    stroke-linejoin: round;
  }

  .centre {
    fill: none;
    stroke: var(--color-maneuver);
    stroke-width: var(--table-line-width);
    vector-effect: non-scaling-stroke;
  }

  .joint-mark {
    fill: var(--color-panel);
    stroke: var(--color-maneuver);
    stroke-width: var(--table-line-width);
    vector-effect: non-scaling-stroke;
  }

  .joint-mark.bent {
    fill: var(--color-maneuver);
  }

  .rows {
    display: grid;
    flex: 1;
    gap: var(--space-1);
  }

  .joint {
    display: grid;
    grid-template-columns: auto var(--control-height) minmax(0, var(--maneuver-row-value)) var(--control-height) auto;
    align-items: center;
    gap: var(--space-2);
  }

  .name {
    font-family: var(--font-display);
    font-size: var(--text-sm);
    white-space: nowrap;
  }

  .most {
    white-space: nowrap;
  }

  .click {
    height: var(--control-height-small);
    border: var(--border-width) solid var(--color-line-strong);
    background: var(--color-panel);
    color: var(--color-text);
    font-family: var(--font-display);
    font-size: var(--text-lg);
    line-height: 1;
    cursor: pointer;
  }

  .click:hover:not([aria-disabled='true']) {
    border-color: var(--color-text);
    background: var(--color-panel-raised);
  }

  .click[aria-disabled='true'] {
    cursor: not-allowed;
    opacity: var(--opacity-disabled);
  }

  .clicks {
    font-family: var(--font-display);
    font-size: var(--text-sm);
    text-align: center;
  }

  .clicks.bent {
    color: var(--color-maneuver);
  }

  .line {
    font-size: var(--text-sm);
  }

  .line.refused {
    color: var(--color-alert);
    font-weight: var(--weight-body-strong);
  }

  .line.warn {
    color: var(--color-maneuver);
  }
</style>
