<!--
  The fleet's points against the game's limit: the numbers, a bar, and in words how many points
  are left or how far over the limit the fleet is (the bar's colour only supports the words).
-->
<script lang="ts">
  interface Props {
    points: number
    limit: number
  }

  let { points, limit }: Props = $props()

  const over = $derived(points > limit)
  const verdict = $derived(over ? `${points - limit} points over the limit` : `${limit - points} points left`)
  const filled = $derived(limit > 0 ? Math.min(1, points / limit) : 0)
</script>

<div class={['points', { over }]}>
  <p class="line">
    <span class="muted">Fleet points</span>
    <strong class="number total">{points} <span class="muted">of</span> {limit}</strong>
  </p>
  <div
    class="track"
    role="meter"
    aria-label="Fleet points"
    aria-valuemin="0"
    aria-valuemax={limit}
    aria-valuenow={points}
    aria-valuetext="{points} of {limit} points, {verdict}"
  >
    <div class="fill" style:--filled={filled}></div>
  </div>
  <p class="verdict" aria-live="polite">{verdict}</p>
</div>

<style>
  .points {
    --tone: var(--color-accent);
    display: grid;
    gap: var(--space-2);
  }

  .over {
    --tone: var(--color-alert);
  }

  .line {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    justify-content: space-between;
    gap: var(--space-3);
  }

  .total {
    color: var(--tone);
    font-size: var(--text-lg);
    font-weight: var(--weight-display-strong);
  }

  .total .muted {
    font-size: var(--text-sm);
    font-weight: var(--weight-display);
  }

  .track {
    height: var(--meter-height);
    border: var(--border-width) solid var(--color-line-strong);
    background: var(--color-panel);
  }

  .fill {
    width: calc(var(--filled) * 100%);
    height: 100%;
    background: var(--tone);
    transition: width var(--motion-duration) var(--ease-out);
  }

  .verdict {
    color: var(--color-text-muted);
    font-size: var(--text-sm);
  }

  .over .verdict {
    color: var(--color-alert);
    font-weight: var(--weight-body-strong);
  }
</style>
