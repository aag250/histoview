<script lang="ts">
	import type { Index } from '#lib/data.ts';
	import { formatJdn, ticks as makeTicks } from '#lib/dates.ts';
	import {
		AXIS_H,
		BAND_GAP,
		BAND_H,
		ROW_H,
		type LaneLayout,
		type RecordItem
	} from '#lib/layout.ts';
	import type { AppState, Selection } from '#lib/state.svelte.ts';
	import { REL_STYLE } from '#lib/styles.ts';
	import { pct } from '#lib/format.ts';

	interface Props {
		index: Index;
		app: AppState;
		lanes: LaneLayout[];
		scale: (j: number) => number;
		invert: (x: number) => number;
		width: number;
	}
	let { index, app, lanes, scale, invert, width = $bindable() }: Props = $props();

	const LABEL_W = 210;
	const totalH = $derived(lanes.length ? lanes.at(-1)!.y + lanes.at(-1)!.height : 0);
	const span = $derived(app.domain[1] - app.domain[0]);
	const axisTicks = $derived(width > 0 ? makeTicks(app.domain[0], app.domain[1], Math.max(4, width / 110)) : []);

	const relStyle = REL_STYLE;

	// ---------- selection helpers ----------
	const isSel = (s: Selection | null, kind: string, id: string) => s?.kind === kind && s.id === id;
	function select(kind: Selection['kind'], id: string) {
		app.selected = isSel(app.selected, kind, id) ? null : { kind, id };
	}
	function itemKey(e: KeyboardEvent, kind: Selection['kind'], id: string) {
		if (e.key === 'Enter' || e.key === ' ') {
			e.preventDefault();
			select(kind, id);
		}
	}

	// Connectors between lanes for multi-region records (FR-V14)
	const connectorFor = $derived.by(() => {
		const target =
			app.hovered?.kind === 'record' ? app.hovered.id : app.selected?.kind === 'record' ? app.selected.id : null;
		if (!target) return null;
		const pts: { x: number; y: number }[] = [];
		for (const lane of lanes) {
			const it = lane.records.find((r) => r.record.id === target);
			if (it) pts.push({ x: centerX(it), y: lane.recordsY + it.row * ROW_H + (ROW_H - 4) / 2 });
		}
		return pts.length > 1 ? pts : null;
	});

	function centerX(it: RecordItem) {
		return it.record.kind === 'event' ? (it.core0 + it.core1) / 2 : (Math.max(it.x0, 0) + Math.min(it.x1, width)) / 2;
	}

	// ---------- pointer: pan, cursor, click ----------
	let svgEl: SVGSVGElement | undefined = $state();
	let drag: { x: number; domain: [number, number]; moved: boolean } | null = null;

	function localX(e: PointerEvent | WheelEvent) {
		const r = svgEl!.getBoundingClientRect();
		return e.clientX - r.left;
	}

	function onPointerDown(e: PointerEvent) {
		if (e.button !== 0) return;
		drag = { x: e.clientX, domain: [...app.domain] as [number, number], moved: false };
	}

	function onPointerMove(e: PointerEvent) {
		if (drag) {
			const dx = e.clientX - drag.x;
			if (!drag.moved && Math.abs(dx) > 3) {
				drag.moved = true;
				// capture only once dragging, so plain clicks still reach items
				(e.currentTarget as Element).setPointerCapture(e.pointerId);
			}
			if (drag.moved) {
				const days = (-dx * (drag.domain[1] - drag.domain[0])) / width;
				app.domain = [drag.domain[0] + days, drag.domain[1] + days];
			}
		}
		if (!app.pinned) app.cursor = invert(localX(e));
	}

	function onPointerUp(e: PointerEvent) {
		const wasDrag = drag?.moved;
		drag = null;
		if (wasDrag) return;
		// click on empty space: pin/unpin the cursor
		const target = e.target as Element;
		if (target.closest('[data-item]')) return;
		if (app.pinned) {
			app.pinned = false;
			app.cursor = invert(localX(e));
		} else {
			app.pinned = true;
			app.cursor = invert(localX(e));
		}
	}

	function onPointerLeave() {
		if (!app.pinned && !drag) app.cursor = null;
	}

	function wheel(node: SVGSVGElement) {
		const handler = (e: WheelEvent) => {
			if (e.shiftKey) return; // let the page scroll vertically
			e.preventDefault();
			const unit = e.deltaMode === 1 ? 33 : e.deltaMode === 2 ? 400 : 1;
			const dx = e.deltaX * unit;
			const dy = e.deltaY * unit;
			if (Math.abs(dx) > Math.abs(dy)) {
				app.pan((dx * span) / width);
			} else {
				app.zoom(Math.exp(dy * 0.0016), invert(localX(e)));
			}
		};
		node.addEventListener('wheel', handler, { passive: false });
		return { destroy: () => node.removeEventListener('wheel', handler) };
	}

	// ---------- keyboard (NFR6) ----------
	function onKey(e: KeyboardEvent) {
		if ((e.target as HTMLElement).closest('input, select, button')) return;
		const center = (app.domain[0] + app.domain[1]) / 2;
		const step = e.shiftKey ? 0.5 : 0.12;
		switch (e.key) {
			case 'ArrowLeft':
				app.pan(-span * step);
				break;
			case 'ArrowRight':
				app.pan(span * step);
				break;
			case '+':
			case '=':
				app.zoom(0.8, app.cursor ?? center);
				break;
			case '-':
			case '_':
				app.zoom(1.25, app.cursor ?? center);
				break;
			case 'Escape':
				if (app.selected) app.selected = null;
				else app.pinned = false;
				break;
			default:
				return;
		}
		e.preventDefault();
	}

	/** Dark or light text, whichever reads better on the band color. */
	function textOn(hex: string): string {
		const n = parseInt(hex.slice(1), 16);
		const [r, g, b] = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map((c) => {
			const x = c / 255;
			return x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4;
		});
		return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.32 ? '#111' : '#fff';
	}

	const fmtShare = (s?: number | null) => (s ? ` · ${pct(s)} of region` : '');
	const truncate = (text: string, px: number) => {
		const n = Math.floor((px - 8) / 6.1);
		return n >= text.length ? text : n > 3 ? text.slice(0, n - 1) + '…' : '';
	};
</script>

<!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_noninteractive_element_interactions -->
<div class="timeline" tabindex="0" onkeydown={onKey} role="region" aria-label="Timeline. Arrow keys pan, plus and minus zoom.">
	<div class="grid" style:grid-template-columns="{LABEL_W}px 1fr">
		<!-- corner -->
		<div class="corner sticky" style:height="{AXIS_H}px">
			<span class="lod" title="Minimum importance shown at this zoom (FR-V9)">
				detail ≥ {lanes[0]?.threshold ?? 0}
			</span>
		</div>

		<!-- axis -->
		<div class="axis-wrap sticky" bind:clientWidth={width}>
			<svg class="axis" width={width} height={AXIS_H} aria-hidden="true">
				{#each axisTicks as t (t.jdn)}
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

		<!-- lane labels -->
		<div class="labels" style:height="{totalH}px">
			{#each lanes as lane, i (lane.region)}
				<div
					class="label"
					class:alt={i % 2 === 1}
					class:summary={lane.summary}
					style:top="{lane.y}px"
					style:height="{lane.height}px"
					style:padding-left="{8 + lane.depth * 14}px"
				>
					<div class="label-row">
						{#if lane.hasChildren}
							<button
								class="exp"
								onclick={() => app.toggleExpanded(lane.region)}
								aria-expanded={lane.expanded}
								aria-label="{lane.expanded ? 'Collapse' : 'Expand'} {lane.name}"
							>{lane.expanded ? '▾' : '▸'}</button>
						{:else}
							<span class="exp-spacer"></span>
						{/if}
						<span class="name" title={lane.summary ? `${lane.name}: summary lane (high-importance items only)` : lane.name}>{lane.name}</span>
						{#if lane.isRoot}
							<span class="lane-ctl">
								<button onclick={() => app.moveLane(lane.region, -1)} aria-label="Move {lane.name} up">↑</button>
								<button onclick={() => app.moveLane(lane.region, 1)} aria-label="Move {lane.name} down">↓</button>
								<button onclick={() => app.removeLane(lane.region)} aria-label="Remove {lane.name}">×</button>
							</span>
						{/if}
					</div>
					{#if lane.summary}<div class="sub">summary</div>{/if}
					{#if lane.hidden}<div class="sub">+{lane.hidden} not shown</div>{/if}
				</div>
			{/each}
		</div>

		<!-- lanes -->
		<!-- svelte-ignore a11y_no_static_element_interactions -->
		<svg
			bind:this={svgEl}
			class="lanes"
			width={width}
			height={totalH}
			use:wheel
			onpointerdown={onPointerDown}
			onpointermove={onPointerMove}
			onpointerup={onPointerUp}
			onpointerleave={onPointerLeave}
		>
			<defs>
				<!-- fuzzy edges (FR-V10): fade from transparent to opaque -->
				<linearGradient id="g-in"><stop offset="0" stop-color="#fff" stop-opacity="0" /><stop offset="1" stop-color="#fff" /></linearGradient>
				<linearGradient id="g-out"><stop offset="0" stop-color="#fff" /><stop offset="1" stop-color="#fff" stop-opacity="0" /></linearGradient>
				<mask id="fade-in" maskContentUnits="objectBoundingBox"><rect width="1" height="1" fill="url(#g-in)" /></mask>
				<mask id="fade-out" maskContentUnits="objectBoundingBox"><rect width="1" height="1" fill="url(#g-out)" /></mask>
				<pattern id="p-hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
					<line x1="0" y1="0" x2="0" y2="6" stroke="rgba(255,255,255,.75)" stroke-width="2.2" />
				</pattern>
				<pattern id="p-cross" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
					<path d="M0 0V6M0 0H6" stroke="rgba(0,0,0,.45)" stroke-width="1.6" />
				</pattern>
				<pattern id="p-dots" width="5" height="5" patternUnits="userSpaceOnUse">
					<circle cx="2.5" cy="2.5" r="1.1" fill="rgba(255,255,255,.85)" />
				</pattern>
				<clipPath id="plot-clip"><rect x="0" y="0" width={width} height={totalH} /></clipPath>
			</defs>

			<g clip-path="url(#plot-clip)">
				{#each lanes as lane, i (lane.region)}
					<rect class="lane-bg" class:alt={i % 2 === 1} x="0" y={lane.y} width={width} height={lane.height} />
				{/each}
				{#each axisTicks as t (t.jdn)}
					<line class="grid-line" class:major={t.major} x1={scale(t.jdn)} x2={scale(t.jdn)} y1="0" y2={totalH} />
				{/each}

				{#each lanes as lane (lane.region)}
					<!-- polity control bands -->
					{#each lane.bands as b (b.control.id)}
						{@const st = relStyle[b.control.relation]}
						{@const color = index.polities.get(b.control.polity)?.color ?? '#888'}
						{@const y = lane.bandsY + b.row * (BAND_H + BAND_GAP)}
						{@const sel = isSel(app.selected, 'control', b.control.id)}
						{@const vx0 = Math.max(b.x0, -2)}
						{@const vx1 = Math.min(b.x1, width + 2)}
						<g
							class="band"
							class:derived={b.derived}
							data-item
							role="button"
							tabindex="0"
							aria-label="{b.label}, {b.control.relation.replace('_', ' ')}, {b.control.start.text} to {b.control.end.text}"
							onclick={() => select('control', b.control.id)}
							onkeydown={(e) => itemKey(e, 'control', b.control.id)}
							onpointerenter={() => (app.hovered = { kind: 'control', id: b.control.id })}
							onpointerleave={() => (app.hovered = null)}
						>
							<title>{b.derived ? '[derived from Cliopatria] ' : ''}{b.label} — {b.control.relation.replace('_', ' ')}{fmtShare(b.control.share)}
{b.control.start.text} – {b.control.end.text}{b.control.note ? `\n${b.control.note}` : ''}</title>
							{#each [['fade-in', b.x0, b.core0], ['', b.core0, b.core1], ['fade-out', b.core1, b.x1]] as [mask, a, z]}
								{#if (z as number) - (a as number) > 0.5}
									<rect
										x={a as number}
										y={y}
										width={(z as number) - (a as number)}
										height={BAND_H}
										fill={color}
										fill-opacity={st.fill}
										mask={mask ? `url(#${mask})` : undefined}
									/>
									{#if st.overlay}
										<rect x={a as number} y={y} width={(z as number) - (a as number)} height={BAND_H} fill="url(#p-{st.overlay})" mask={mask ? `url(#${mask})` : undefined} />
									{/if}
								{/if}
							{/each}
							{#if b.derived}
								<rect x={vx0} y={y + 0.5} width={Math.max(vx1 - vx0, 0)} height={BAND_H - 1} fill="none" stroke={color} stroke-width="1.5" />
							{/if}
							{#if st.dash}
								<rect x={vx0} y={y + 0.5} width={Math.max(vx1 - vx0, 0)} height={BAND_H - 1} fill="none" stroke={color} stroke-width="1.3" stroke-dasharray={st.dash} />
							{/if}
							{#if sel}
								<rect x={vx0 - 1} y={y - 1} width={Math.max(vx1 - vx0 + 2, 0)} height={BAND_H + 2} class="sel-outline" />
							{/if}
							{#if vx1 - vx0 > 30}
								<text class="band-label" fill={st.fill < 0.5 ? 'var(--fg)' : textOn(color)} x={vx0 + 4} y={y + BAND_H - 3}>{truncate(b.label, vx1 - vx0)}</text>
							{/if}
						</g>
					{/each}

					<!-- transition markers (FR-V15) -->
					{#each lane.transitions as tm (tm.transition.id)}
						{@const sel = isSel(app.selected, 'transition', tm.transition.id)}
						<g
							class="transition"
							class:sel
							data-item
							role="button"
							tabindex="0"
							aria-label="Transition: {tm.transition.title}, {tm.transition.date.text}"
							transform="translate({tm.x},{lane.y + 1})"
							onclick={() => select('transition', tm.transition.id)}
							onkeydown={(e) => itemKey(e, 'transition', tm.transition.id)}
						>
							<title>{tm.transition.type}: {tm.transition.title} ({tm.transition.date.text})</title>
							<line y1="0" y2={lane.recordsY - lane.y - 2} />
							<path d="M-5 0 L5 0 L0 7 Z" />
						</g>
					{/each}

					<!-- records -->
					{#each lane.records as it (it.record.id)}
						{@const r = it.record}
						{@const y = lane.recordsY + it.row * ROW_H}
						{@const h = ROW_H - 5}
						{@const sel = isSel(app.selected, 'record', r.id)}
						{@const hov = app.hovered?.kind === 'record' && app.hovered.id === r.id}
						<g
							class="record"
							class:sel
							class:hov
							data-item
							role="button"
							tabindex="0"
							aria-label="{r.title}, {r.start.text}{r.kind === 'span' ? ` to ${r.end.text}` : ''}"
							onclick={() => select('record', r.id)}
							onkeydown={(e) => itemKey(e, 'record', r.id)}
							onpointerenter={() => (app.hovered = { kind: 'record', id: r.id })}
							onpointerleave={() => (app.hovered = null)}
						>
							<title>{r.title}
{r.kind === 'span' ? `${r.start.text} – ${r.end.text}` : r.start.text}</title>
							{#if r.kind === 'span'}
								{#each [['fade-in', it.x0, it.core0], ['', it.core0, it.core1], ['fade-out', it.core1, it.x1]] as [mask, a, z]}
									{#if (z as number) - (a as number) > 0.3}
										<rect x={a as number} y={y} width={(z as number) - (a as number)} height={h} fill={it.color} mask={mask ? `url(#${mask})` : undefined} />
									{/if}
								{/each}
								{#if sel || hov}
									<rect class="sel-outline" x={Math.max(it.x0, -2) - 1} y={y - 1} width={Math.min(it.x1, width + 2) - Math.max(it.x0, -2) + 2} height={h + 2} />
								{/if}
								{#if it.labelInside}
									<text class="rec-label inside" x={Math.max(it.x0, 0) + 4} y={y + h - 4}>{truncate(r.title, Math.min(it.x1, width) - Math.max(it.x0, 0))}</text>
								{:else}
									<text class="rec-label" x={it.x1 + 4} y={y + h - 4}>{r.title}</text>
								{/if}
							{:else}
								{@const cx = (it.core0 + it.core1) / 2}
								{#if it.x1 - it.x0 > 2}
									<rect x={it.x0} y={y + h / 2 - 2} width={it.x1 - it.x0} height="4" fill={it.color} opacity="0.3" rx="2" />
								{/if}
								<path
									d="M{cx} {y} L{cx + 6} {y + h / 2} L{cx} {y + h} L{cx - 6} {y + h / 2} Z"
									fill={it.color}
									class="diamond"
								/>
								<text class="rec-label" x={Math.max(it.x1, cx + 6) + 3} y={y + h - 4}>{r.title}</text>
							{/if}
						</g>
					{/each}
				{/each}

				{#if connectorFor}
					{@const pts = connectorFor}
					<polyline class="connector" points={pts.map((p) => `${p.x},${p.y}`).join(' ')} />
					{#each pts as p}
						<circle class="connector-dot" cx={p.x} cy={p.y} r="4" />
					{/each}
				{/if}

				{#if app.cursor !== null}
					<line class="cursor" class:pinned={app.pinned} x1={scale(app.cursor)} x2={scale(app.cursor)} y1="0" y2={totalH} />
				{/if}
			</g>
		</svg>
	</div>
</div>

<style>
	.timeline {
		height: 100%;
		overflow-y: auto;
		overflow-x: hidden;
		outline: none;
		position: relative;
		background: var(--bg);
	}
	.timeline:focus-visible {
		box-shadow: inset 0 0 0 2px var(--focus);
	}
	.grid {
		display: grid;
		position: relative;
	}
	.sticky {
		position: sticky;
		top: 0;
		z-index: 3;
		background: var(--panel);
		border-bottom: 1px solid var(--line);
	}
	.corner {
		display: flex;
		align-items: flex-end;
		padding: 0 8px 4px;
		font-size: 11px;
		color: var(--muted);
		border-right: 1px solid var(--line);
	}
	.axis-wrap {
		min-width: 0;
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
	.labels {
		position: relative;
		border-right: 1px solid var(--line);
	}
	.label {
		position: absolute;
		left: 0;
		right: 0;
		box-sizing: border-box;
		border-bottom: 1px solid var(--line-soft);
		padding-top: 5px;
		padding-right: 4px;
		background: var(--bg);
		overflow: hidden;
	}
	.label.alt {
		background: var(--bg-alt);
	}
	.label-row {
		display: flex;
		align-items: center;
		gap: 2px;
		font-size: 13px;
	}
	.label.summary .name {
		font-weight: 700;
	}
	.name {
		flex: 1;
		line-height: 1.2;
	}
	.sub {
		font-size: 10.5px;
		color: var(--muted);
		padding-left: 18px;
	}
	.exp,
	.lane-ctl button {
		border: none;
		background: none;
		color: var(--muted);
		cursor: pointer;
		padding: 0 3px;
		font-size: 12px;
		line-height: 1;
	}
	.exp {
		width: 16px;
	}
	.exp-spacer {
		width: 16px;
		display: inline-block;
	}
	.lane-ctl {
		opacity: 0;
		transition: opacity 0.1s;
		white-space: nowrap;
	}
	.label:hover .lane-ctl,
	.label:focus-within .lane-ctl {
		opacity: 1;
	}
	.exp:hover,
	.lane-ctl button:hover {
		color: var(--fg);
	}
	.lanes {
		display: block;
		cursor: crosshair;
		user-select: none;
		touch-action: none;
	}
	.lane-bg {
		fill: var(--bg);
		stroke: var(--line-soft);
	}
	.lane-bg.alt {
		fill: var(--bg-alt);
	}
	.grid-line {
		stroke: var(--line-soft);
	}
	.grid-line.major {
		stroke: var(--line);
	}
	.band.derived rect {
		fill-opacity: 0.22;
	}
	.band.derived {
		outline: none;
	}
	.band.derived .band-label {
		fill: var(--fg);
		font-style: italic;
	}
	.band,
	.record,
	.transition {
		cursor: pointer;
		outline: none;
	}
	.band-label {
		font-size: 10px;
		font-weight: 500;
		pointer-events: none;
	}
	.rec-label {
		font-size: 11px;
		fill: var(--fg);
		paint-order: stroke;
		stroke: var(--bg);
		stroke-width: 3px;
		stroke-linejoin: round;
	}
	.rec-label.inside {
		fill: #fff;
		stroke: none;
	}
	.record.sel .rec-label:not(.inside),
	.record.hov .rec-label:not(.inside) {
		font-weight: 700;
	}
	.diamond {
		stroke: var(--bg);
		stroke-width: 1;
	}
	.record.sel .diamond,
	.record.hov .diamond {
		stroke: var(--fg);
		stroke-width: 2;
	}
	.sel-outline {
		fill: none;
		stroke: var(--fg);
		stroke-width: 2;
		rx: 3;
	}
	.record:focus-visible .rec-label,
	.band:focus-visible .band-label {
		text-decoration: underline;
	}
	.record:focus-visible .diamond,
	.transition:focus-visible path {
		stroke: var(--focus);
		stroke-width: 3;
	}
	.transition line {
		stroke: var(--fg);
		stroke-width: 1;
		stroke-dasharray: 2 2;
	}
	.transition path {
		fill: var(--fg);
	}
	.transition.sel path,
	.transition:hover path {
		fill: var(--accent);
	}
	.connector {
		fill: none;
		stroke: var(--fg);
		stroke-width: 1.5;
		stroke-dasharray: 4 3;
		pointer-events: none;
	}
	.connector-dot {
		fill: none;
		stroke: var(--fg);
		stroke-width: 2;
		pointer-events: none;
	}
	.cursor {
		stroke: var(--fg);
		stroke-width: 1;
		pointer-events: none;
		opacity: 0.6;
	}
	.cursor.pinned {
		stroke: var(--accent);
		stroke-width: 2;
		opacity: 1;
	}
	.lod {
		white-space: nowrap;
	}
</style>
