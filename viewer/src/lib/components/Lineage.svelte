<script lang="ts">
	import type { Index } from '#lib/data.ts';
	import { ticks as makeTicks } from '#lib/dates.ts';
	import { createInteraction } from '#lib/interaction.ts';
	import { AXIS_H } from '#lib/layout.ts';
	import type { LineageLayout, LineageLink, Strand } from '#lib/lineage.ts';
	import type { AppState, Selection } from '#lib/state.svelte.ts';
	import Axis from './Axis.svelte';

	interface Props {
		index: Index;
		app: AppState;
		layout: LineageLayout;
		scale: (j: number) => number;
		invert: (x: number) => number;
		width: number;
	}
	let { index, app, layout, scale, invert, width = $bindable() }: Props = $props();

	const LABEL_W = 210;
	const STROKE = 6;
	const axisTicks = $derived(width > 0 ? makeTicks(app.domain[0], app.domain[1], Math.max(4, width / 110)) : []);

	let svgEl: SVGSVGElement | undefined = $state();
	// svelte-ignore state_referenced_locally
	const ix = createInteraction(app, { width: () => width, invert: (x) => invert(x), svg: () => svgEl });
	const wheel = ix.wheel;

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

	const yOf = (pid: string) => layout.rows[layout.strands.get(pid)!.row].y;

	// ---------- focus: the hovered/selected polity's whole lineage ----------
	const focusId = $derived.by(() => {
		const s = app.hovered ?? app.selected;
		if (s?.kind === 'polity' && layout.strands.has(s.id)) return { kind: 'polity', id: s.id };
		if (s?.kind === 'transition') return { kind: 'transition', id: s.id };
		return null;
	});

	/** Polities and links upstream and downstream of the focus, along flows and continuity. */
	const focus = $derived.by(() => {
		if (!focusId) return null;
		const nodes = new Set<string>();
		const edges = new Set<LineageLink>();
		const lineal = layout.links.filter((l) => l.kind === 'flow' || l.kind === 'continuity');
		const walk = (start: string[], dir: 'up' | 'down') => {
			const stack = [...start];
			const seen = new Set<string>();
			while (stack.length) {
				const id = stack.pop()!;
				if (seen.has(id)) continue;
				seen.add(id);
				nodes.add(id);
				for (const l of lineal) {
					if (dir === 'down' && l.source === id) {
						edges.add(l);
						stack.push(l.target);
					} else if (dir === 'up' && l.target === id) {
						edges.add(l);
						stack.push(l.source);
					}
				}
			}
		};
		if (focusId.kind === 'polity') {
			walk([focusId.id], 'up');
			walk([focusId.id], 'down');
			for (const l of layout.links) {
				if ((l.kind === 'member' || l.kind === 'bond') && (l.source === focusId.id || l.target === focusId.id)) {
					edges.add(l);
					nodes.add(l.source).add(l.target);
				}
			}
		} else {
			for (const l of layout.links) {
				if (l.transition?.id === focusId.id) {
					edges.add(l);
					nodes.add(l.source).add(l.target);
				}
			}
			const t = index.transitions.get(focusId.id);
			for (const p of t?.participants ?? []) if (layout.strands.has(p.polity)) nodes.add(p.polity);
		}
		return { nodes, edges };
	});

	// ---------- geometry ----------
	const xc = (j: number) => Math.max(-50, Math.min(width + 50, scale(j)));

	interface LinkGeom {
		link: LineageLink;
		d: string;
		x: number;
		x0: number;
		x1: number;
		y0: number;
		y1: number;
		c0: string;
		c1: string;
		gid: string;
	}

	/** Half-width of a flow curve: wide enough to read as a bend, not a tick. */
	const halfSpan = (rows: number) => Math.min(90, 22 + rows * 14);
	const NEAR = 366 * 2;

	const linkGeoms = $derived.by(() => {
		const out: LinkGeom[] = [];
		layout.links.forEach((l, i) => {
			const a = layout.strands.get(l.source);
			const b = layout.strands.get(l.target);
			if (!a || !b) return;
			const x = scale(l.at);
			if (x < -200 || x > width + 200) return;
			const y0 = yOf(l.source);
			const y1 = yOf(l.target);
			let d: string;
			let x0 = x;
			let x1 = x;
			if (l.kind === 'member' || l.kind === 'bond') {
				d = `M${x},${y0}L${x},${y1}`;
			} else {
				const h = halfSpan(Math.abs(layout.strands.get(l.source)!.row - layout.strands.get(l.target)!.row));
				x0 = x - h;
				x1 = x + h;
				d =
					y0 === y1
						? `M${x0},${y0}L${x1},${y1}`
						: `M${x0},${y0}C${x},${y0} ${x},${y1} ${x1},${y1}`;
			}
			out.push({ link: l, d, x, x0, x1, y0, y1, c0: a.polity.color, c1: b.polity.color, gid: `lg${i}` });
		});
		return out;
	});

	/**
	 * Where strands are cut back so flows read as one continuous line: a polity
	 * that ends at a full flow stops where its curve leaves; a polity that
	 * starts at a flow begins where the curve arrives.
	 */
	const trims = $derived.by(() => {
		const endAt = new Map<string, number>();
		const startAt = new Map<string, number>();
		for (const g of linkGeoms) {
			const l = g.link;
			if (l.kind !== 'flow' && l.kind !== 'continuity') continue;
			const a = layout.strands.get(l.source)!;
			const b = layout.strands.get(l.target)!;
			if (l.kind === 'flow' && !l.flow!.partial && Math.abs(a.end - l.at) < NEAR) {
				endAt.set(l.source, Math.min(endAt.get(l.source) ?? Infinity, g.x0));
			}
			if (Math.abs(b.start - l.at) < NEAR) {
				startAt.set(l.target, Math.max(startAt.get(l.target) ?? -Infinity, g.x1));
			}
		}
		return { endAt, startAt };
	});

	/** Transition junctions: one clickable marker per transition, at its centre. */
	const junctions = $derived.by(() => {
		const byT = new Map<string, { id: string; title: string; x: number; y0: number; y1: number }>();
		for (const g of linkGeoms) {
			const t = g.link.transition;
			if (!t) continue;
			const j = byT.get(t.id) ?? { id: t.id, title: `${t.title} (${t.date.text})`, x: g.x, y0: Infinity, y1: -Infinity };
			j.y0 = Math.min(j.y0, g.y0, g.y1);
			j.y1 = Math.max(j.y1, g.y0, g.y1);
			byT.set(t.id, j);
		}
		return [...byT.values()];
	});

	interface StrandGeom {
		s: Strand;
		y: number;
		x0: number;
		x1: number;
		c0: number;
		c1: number;
		label: string;
		lx: number;
	}

	const strandGeoms = $derived.by(() => {
		const out: StrandGeom[] = [];
		for (const s of layout.strands.values()) {
			const x0 = trims.startAt.get(s.polity.id) ?? xc(s.start);
			const x1 = trims.endAt.get(s.polity.id) ?? xc(s.end);
			if (x1 < 0 || x0 > width) continue;
			const c0 = Math.min(Math.max(xc(s.startCore), x0), x1);
			const c1 = Math.max(Math.min(xc(s.endCore), x1), c0);
			const lx = Math.max(x0, 0) + 4;
			const room = Math.min(x1, width) - lx - 4;
			const n = Math.floor(room / 6.3);
			const name = index.polityName(s.polity.id, Math.max(s.startCore, invert(lx)));
			const label = n >= name.length ? name : n > 4 ? name.slice(0, n - 1) + '…' : '';
			out.push({ s, y: layout.rows[s.row].y, x0, x1, c0, c1, label, lx });
		}
		return out;
	});

	const dim = (id: string) => (focus ? !focus.nodes.has(id) : false);
	const dimJunction = (tid: string) =>
		focus ? ![...focus.edges].some((l) => l.transition?.id === tid) && focusId?.id !== tid : false;
	const dimLink = (l: LineageLink) => (focus ? !focus.edges.has(l) : false);

	function linkTitle(l: LineageLink): string {
		const a = index.polityName(l.source);
		const b = index.polityName(l.target);
		switch (l.kind) {
			case 'flow': {
				const f = l.flow!;
				const regs = f.regions.map((r) => index.regions.get(r)?.name ?? r).join(', ');
				return `${l.transition!.title} (${l.transition!.date.text})\n${a} → ${b}${regs ? ` · ${regs}` : ''}${
					f.share ? ` · ${Math.round(f.share * 100)}%` : ''
				}${f.partial ? ' · part of its territory' : ''}${f.inferred ? '' : ' · curated flow'}`;
			}
			case 'continuity':
				return `${a} → ${b}: continuity`;
			case 'member':
				return `${a} is part of ${b}`;
			case 'bond':
				return `${l.transition!.title} (${l.transition!.date.text})`;
		}
	}
</script>

<!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_noninteractive_element_interactions -->
<div class="lineage" tabindex="0" onkeydown={ix.onKey} role="region" aria-label="Lineage view. Arrow keys pan, plus and minus zoom.">
	<div class="grid" style:grid-template-columns="{LABEL_W}px 1fr">
		<div class="corner sticky" style:height="{AXIS_H}px">
			<span>{layout.strands.size} polities</span>
		</div>
		<Axis {app} ticks={axisTicks} {scale} bind:width />

		<div class="labels" style:height="{layout.height}px">
			{#each layout.groups as g, i (g.name + i)}
				<div class="group" class:alt={i % 2 === 1} style:top="{g.y}px" style:height="{g.height}px">
					<div class="gname">{g.name}</div>
					<div class="sub">region of most of their territory</div>
				</div>
			{/each}
		</div>

		<!-- svelte-ignore a11y_no_static_element_interactions -->
		<svg
			bind:this={svgEl}
			class="plot"
			{width}
			height={layout.height}
			use:wheel
			onpointerdown={ix.onPointerDown}
			onpointermove={ix.onPointerMove}
			onpointerup={ix.onPointerUp}
			onpointerleave={ix.onPointerLeave}
		>
			<defs>
				{#each linkGeoms as g (g.gid)}
					{#if g.link.kind === 'flow'}
						<linearGradient id={g.gid} gradientUnits="userSpaceOnUse" x1={g.x0} x2={g.x1} y1="0" y2="0">
							<stop offset="0" stop-color={g.c0} />
							<stop offset="1" stop-color={g.c1} />
						</linearGradient>
					{/if}
				{/each}
				{#each strandGeoms as g (g.s.polity.id)}
					{@const w = Math.max(g.x1 - g.x0, 1)}
					<linearGradient id="sg-{g.s.polity.id}" gradientUnits="userSpaceOnUse" x1={g.x0} x2={g.x1} y1="0" y2="0">
						<stop offset="0" stop-color={g.s.polity.color} stop-opacity={g.c0 > g.x0 ? 0.1 : 1} />
						<stop offset={(g.c0 - g.x0) / w} stop-color={g.s.polity.color} />
						<stop offset={(g.c1 - g.x0) / w} stop-color={g.s.polity.color} />
						<stop offset="1" stop-color={g.s.polity.color} stop-opacity={g.x1 > g.c1 ? 0.1 : 1} />
					</linearGradient>
				{/each}
				<clipPath id="lineage-clip"><rect x="0" y="0" {width} height={layout.height} /></clipPath>
			</defs>

			<g clip-path="url(#lineage-clip)">
				{#each layout.groups as g, i (g.name + i)}
					<rect class="group-bg" class:alt={i % 2 === 1} x="0" y={g.y} {width} height={g.height} />
				{/each}
				{#each axisTicks as t (t.jdn)}
					<line class="grid-line" class:major={t.major} x1={scale(t.jdn)} x2={scale(t.jdn)} y1="0" y2={layout.height} />
				{/each}

				<!-- transition junctions -->
				{#each junctions as j (j.id)}
					<g
						class="junction"
						class:dim={dimJunction(j.id)}
						class:selected={isSel(app.selected, 'transition', j.id)}
						data-item
						role="button"
						tabindex="0"
						aria-label={j.title}
						onclick={() => select('transition', j.id)}
						onkeydown={(e) => itemKey(e, 'transition', j.id)}
						onpointerenter={() => (app.hovered = { kind: 'transition', id: j.id })}
						onpointerleave={() => (app.hovered = null)}
					>
						<title>{j.title}</title>
						<rect class="jbar" x={j.x - 2.5} y={j.y0 - 5} width="5" height={j.y1 - j.y0 + 10} rx="2.5" />
					</g>
				{/each}

				<!-- strands -->
				{#each strandGeoms as g (g.s.polity.id)}
					{@const id = g.s.polity.id}
					<g
						class="strand"
						class:dim={dim(id)}
						class:selected={isSel(app.selected, 'polity', id)}
						data-item
						role="button"
						tabindex="0"
						aria-label="{g.s.polity.name}, {g.s.polity.start.text} to {g.s.polity.end?.text ?? 'present'}"
						onclick={() => select('polity', id)}
						onkeydown={(e) => itemKey(e, 'polity', id)}
						onpointerenter={() => (app.hovered = { kind: 'polity', id })}
						onpointerleave={() => (app.hovered = null)}
					>
						<rect class="hit" x={g.x0} y={g.y - 13} width={Math.max(g.x1 - g.x0, 2)} height="20" />
						<line class="halo" x1={g.x0} x2={g.x1} y1={g.y} y2={g.y} />
						<line
							class="body"
							x1={g.x0}
							x2={g.x1}
							y1={g.y}
							y2={g.y}
							stroke="url(#sg-{id})"
							stroke-width={STROKE}
						/>
					</g>
				{/each}

				<!-- links over strands, with a casing so they read as bridges over unrelated strands -->
				{#each linkGeoms as g (g.gid)}
					{@const l = g.link}
					{#if l.kind === 'flow'}
						<path class="casing" class:dim={dimLink(l)} d={g.d} stroke-width={l.flow?.partial ? 6 : 9} />
					{/if}
					<path
						class="link {l.kind}"
						class:dim={dimLink(l)}
						class:partial={l.flow?.partial}
						d={g.d}
						stroke={l.kind === 'flow' ? `url(#${g.gid})` : l.kind === 'member' ? g.c1 : undefined}
					>
						<title>{linkTitle(l)}</title>
					</path>
				{/each}

				<!-- names on top of everything -->
				{#each strandGeoms as g (g.s.polity.id)}
					{#if g.label}
						<text x={g.lx} y={g.y - 6} class="slabel" class:dim={dim(g.s.polity.id)}>{g.label}</text>
					{/if}
				{/each}

				{#if app.cursor !== null}
					<line class="cursor" x1={scale(app.cursor)} x2={scale(app.cursor)} y1="0" y2={layout.height} />
				{/if}
			</g>
		</svg>
	</div>
</div>

<style>
	.lineage {
		height: 100%;
		overflow-y: auto;
		overflow-x: hidden;
		outline: none;
		background: var(--bg);
	}
	.lineage:focus-visible {
		box-shadow: inset 0 0 0 2px var(--focus);
	}
	.grid {
		display: grid;
	}
	.sticky {
		position: sticky;
		top: 0;
		z-index: 3;
		background: var(--panel);
	}
	.corner {
		display: flex;
		align-items: flex-end;
		padding: 0 8px 4px;
		font-size: 11px;
		color: var(--muted);
		border-right: 1px solid var(--line);
		border-bottom: 1px solid var(--line);
	}
	.labels {
		position: relative;
		border-right: 1px solid var(--line);
	}
	.group {
		position: absolute;
		left: 0;
		right: 0;
		box-sizing: border-box;
		padding: 5px 8px;
		border-bottom: 1px solid var(--line-soft);
		background: var(--bg);
	}
	.group.alt,
	.group-bg.alt {
		background: var(--bg-alt);
		fill: var(--bg-alt);
	}
	.group-bg {
		fill: var(--bg);
	}
	.gname {
		font-weight: 700;
		font-size: 13px;
	}
	.sub {
		font-size: 10.5px;
		color: var(--muted);
	}
	.plot {
		display: block;
		user-select: none;
		touch-action: pan-y;
	}
	.grid-line {
		stroke: var(--line-soft);
	}
	.grid-line.major {
		stroke: var(--line);
	}

	.link {
		fill: none;
		transition: opacity 0.12s;
	}
	.link.flow {
		stroke-width: 6;
	}
	.link.flow.partial {
		stroke-width: 3;
		stroke-dasharray: 6 3;
	}
	.casing {
		fill: none;
		stroke: var(--bg);
		opacity: 0.9;
	}
	.casing.dim {
		opacity: 0;
	}
	.link.continuity {
		stroke: var(--muted);
		stroke-width: 1.8;
		stroke-dasharray: 2 3;
	}
	.link.member {
		stroke-width: 1.4;
		stroke-dasharray: 1 3;
		stroke-linecap: round;
	}
	.link.bond {
		stroke: var(--muted);
		stroke-width: 1.4;
		stroke-dasharray: 4 3;
	}
	.link.dim,
	.slabel.dim,
	.strand.dim,
	.junction.dim {
		opacity: 0.15;
	}

	.strand {
		cursor: pointer;
		outline: none;
		transition: opacity 0.12s;
	}
	.strand .hit {
		fill: transparent;
	}
	.strand .halo {
		stroke: transparent;
		stroke-width: 10;
	}
	.strand .body {
		stroke-linecap: butt;
	}
	.strand.selected .halo {
		stroke: var(--fg);
		opacity: 1;
	}
	.strand:focus-visible .halo {
		stroke: var(--focus);
		opacity: 1;
	}
	.slabel {
		font-size: 11px;
		fill: var(--fg);
		paint-order: stroke;
		stroke: var(--bg);
		stroke-width: 3px;
		stroke-linejoin: round;
		pointer-events: none;
	}
	.junction {
		cursor: pointer;
		outline: none;
	}
	.jbar {
		fill: var(--fg);
		opacity: 0.07;
	}
	.junction:hover .jbar,
	.junction.selected .jbar,
	.junction:focus-visible .jbar {
		opacity: 0.55;
	}
	.cursor {
		stroke: var(--fg);
		opacity: 0.5;
		pointer-events: none;
	}
</style>
