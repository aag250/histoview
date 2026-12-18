<script lang="ts">
	import { formatJdn, type Tick } from '#lib/dates.ts';
	import { AXIS_H } from '#lib/layout.ts';
	import type { AppState } from '#lib/state.svelte.ts';

	interface Props {
		app: AppState;
		ticks: Tick[];
		scale: (j: number) => number;
		width: number;
	}
	let { app, ticks, scale, width = $bindable() }: Props = $props();
	const span = $derived(app.domain[1] - app.domain[0]);
</script>

<div class="axis-wrap" bind:clientWidth={width}>
	<svg class="axis" {width} height={AXIS_H} aria-hidden="true">
		{#each ticks as t (t.jdn)}
			<g transform="translate({scale(t.jdn)},0)">
				<line y1={t.major ? 16 : 22} y2={AXIS_H} class:major={t.major} />
				<text x="3" y="13" class:major={t.major}>{t.label}</text>
			</g>
		{/each}
		{#if app.cursor !== null}
			{@const cx = scale(app.cursor)}
			<line class="cursor" x1={cx} x2={cx} y1="0" y2={AXIS_H} />
			<g transform="translate({Math.min(Math.max(cx, 50), width - 50)},{AXIS_H - 2})">
				<rect x="-48" y="-15" width="96" height="15" rx="3" class="cursor-tag" class:pinned={app.pinned} />
				<text text-anchor="middle" y="-4" class="cursor-text">{formatJdn(app.cursor, span)}</text>
			</g>
		{/if}
	</svg>
</div>

<style>
	.axis-wrap {
		min-width: 0;
		position: sticky;
		top: 0;
		z-index: 3;
		background: var(--panel);
		border-bottom: 1px solid var(--line);
	}
	.axis {
		display: block;
		user-select: none;
	}
	.axis line {
		stroke: var(--muted);
		stroke-width: 1;
	}
	.axis text {
		font-size: 11px;
		fill: var(--muted);
	}
	.axis text.major {
		fill: var(--fg);
		font-weight: 600;
	}
	.cursor {
		stroke: var(--fg);
		opacity: 0.6;
	}
	.cursor-tag {
		fill: var(--fg);
	}
	.cursor-tag.pinned {
		fill: var(--accent);
	}
	.cursor-text {
		fill: var(--bg);
		font-size: 11px;
		font-weight: 600;
	}
</style>
