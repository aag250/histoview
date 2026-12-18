<script lang="ts">
	import type { Index } from '#lib/data.ts';
	import { formatJdn } from '#lib/dates.ts';
	import { pct } from '#lib/format.ts';
	import type { LaneLayout } from '#lib/layout.ts';
	import type { AppState, Selection } from '#lib/state.svelte.ts';
	import type { Control, FuzzyDate, HistoryRecord } from '#lib/types/dataset.ts';

	interface Props {
		index: Index;
		app: AppState;
		lanes: LaneLayout[];
	}
	let { index, app, lanes }: Props = $props();

	const span = $derived(app.domain[1] - app.domain[0]);
	const t = $derived(app.cursor);

	// ---------- what's active at the cursor (FR-V12) ----------
	interface LaneNow {
		region: string;
		name: string;
		control: Control[];
		spans: HistoryRecord[];
		events: HistoryRecord[];
	}
	const now = $derived.by((): LaneNow[] => {
		if (t === null) return [];
		const tol = (span / 1000) * 6; // events within ~6px of the cursor
		const visible = new Set(lanes.map((l) => l.region));
		const out: LaneNow[] = [];
		for (const lane of lanes) {
			const regions = new Set<string>([lane.region]);
			// a collapsed parent stands in for its whole subtree
			if (lane.summary && !lane.expanded) for (const r of index.subtree.get(lane.region) ?? []) regions.add(r);
			const seen = new Set<string>();
			const spans: HistoryRecord[] = [];
			const events: HistoryRecord[] = [];
			for (const reg of regions) {
				if (reg !== lane.region && visible.has(reg)) continue;
				for (const r of index.recordsByRegion.get(reg) ?? []) {
					if (seen.has(r.id) || !r.categories.some((c) => app.categories.has(c))) continue;
					if (r.status === 'imported' && !app.showImported) continue;
					seen.add(r.id);
					if (r.kind === 'span' && r.start.earliest <= t && t <= r.end.latest) spans.push(r);
					else if (r.kind === 'event' && r.start.earliest - tol <= t && t <= r.end.latest + tol) events.push(r);
				}
			}
			const control = lane.summary
				? []
				: (index.controlByRegion.get(lane.region) ?? []).filter(
						(c) => (app.showDerived || c.origin !== 'derived') && c.start.earliest <= t && t <= c.end.latest
					);
			if (control.length || spans.length || events.length) {
				spans.sort((a, b) => b.importance.effective - a.importance.effective);
				control.sort((a, b) => (b.share ?? 0) - (a.share ?? 0));
				out.push({ region: lane.region, name: lane.name, control, spans, events });
			}
		}
		return out;
	});

	// ---------- helpers ----------
	function sel(kind: Selection['kind'], id: string) {
		app.selected = { kind, id };
		if (kind === 'record') {
			const r = index.records.get(id);
			if (r && (r.end.latest < app.domain[0] || r.start.earliest > app.domain[1])) app.focus(r.start.earliest, r.end.latest);
		}
	}

	function bounds(d: FuzzyDate): string {
		if (d.earliest === d.latest) return '';
		return `between ${formatJdn(d.earliest, 0)} and ${formatJdn(d.latest, 0)}`;
	}

	const relLabel = (r: string) => r.replace('_', ' ');
	const regionName = (id: string) => index.regions.get(id)?.name ?? id;
	const selected = $derived(app.selected);
	const rec = $derived(selected?.kind === 'record' ? index.records.get(selected.id) : undefined);
	const ctl = $derived(selected?.kind === 'control' ? index.control.get(selected.id) : undefined);
	const tr = $derived(selected?.kind === 'transition' ? index.transitions.get(selected.id) : undefined);
	const pol = $derived(
		selected?.kind === 'polity' ? index.polities.get(selected.id) : ctl ? index.polities.get(ctl.polity) : undefined
	);
	const members = $derived(pol ? index.ds.polities.filter((p) => p.member_of.some((m) => m.parent === pol.id)) : []);
	const regionVisible = (id: string) => lanes.some((l) => l.region === id);
	function showRegion(id: string) {
		if (!regionVisible(id)) {
			const anc = index.ancestors(id).find((a) => lanes.some((l) => l.region === a));
			if (anc) {
				for (const a of [...index.ancestors(id).slice(index.ancestors(id).indexOf(anc))]) app.expanded.add(a);
			} else app.addLane(id);
		}
	}
</script>

<aside class="panel" aria-label="Details">
	{#if selected && (rec || ctl || tr || pol)}
		<section class="selected">
			<button class="close" onclick={() => (app.selected = null)} aria-label="Close details">×</button>

			{#if rec}
				<div class="kicker">
					{#each rec.categories as c, i}
						<span class="chip" style:--c={index.categoryColor.get(c)} class:primary={i === 0}>{c}</span>
					{/each}
				</div>
				<h2>{rec.title}</h2>
				{#if rec.status === 'imported'}
					<p class="imported-note">
						Imported from Wikidata, not yet reviewed. Dates, place and category come straight from
						<a href="https://www.wikidata.org/wiki/{rec.qid}" target="_blank" rel="noopener">{rec.qid}</a>.
					</p>
				{/if}
				<p class="when">
					{#if rec.kind === 'span'}{rec.start.text} – {rec.end.text}{:else}{rec.start.text}{/if}
				</p>
				<dl>
					{#if rec.kind === 'span'}
						<dt>Start</dt><dd>{rec.start.text} <small>({rec.start.precision}) {bounds(rec.start)}</small></dd>
						<dt>End</dt><dd>{rec.end.text} <small>({rec.end.precision}) {bounds(rec.end)}</small></dd>
					{:else}
						<dt>Date</dt><dd>{rec.start.text} <small>({rec.start.precision}) {bounds(rec.start)}</small></dd>
					{/if}
					<dt>Regions</dt>
					<dd>
						{#each rec.regions as r, i}{#if i}, {/if}<button class="link" onclick={() => showRegion(r)} title={regionVisible(r) ? '' : 'Add lane'}>{regionName(r)}</button>{/each}
					</dd>
					<dt>Importance</dt>
					<dd>
						{rec.importance.effective}
						<small>
							{#if rec.importance.override !== null && rec.importance.override !== undefined}set by curator{/if}
							{#if rec.importance.computed !== null && rec.importance.computed !== undefined} · computed {rec.importance.computed}{/if}
						</small>
					</dd>
					{#if rec.location}
						<dt>Location</dt><dd>{rec.location[0].toFixed(2)}, {rec.location[1].toFixed(2)}</dd>
					{/if}
				</dl>
				{#if rec.description}<p>{rec.description}</p>{/if}
				{#if rec.summary}
					<blockquote>{rec.summary}<footer>From Wikipedia (CC BY-SA 4.0)</footer></blockquote>
				{/if}
				{#if rec.relations.length || index.backlinks.get(rec.id)}
					<h3>Related</h3>
					<ul class="plain">
						{#each rec.relations as rel}
							{@const other = index.records.get(rel.target)}
							{#if other}<li><small>{relLabel(rel.type)}</small> <button class="link" onclick={() => sel('record', other.id)}>{other.title}</button></li>{/if}
						{/each}
						{#each index.backlinks.get(rec.id) ?? [] as bl}
							{@const other = index.records.get(bl.source)}
							{#if other}<li><small>{bl.type === 'part_of' ? 'includes' : bl.type === 'caused_by' ? 'led to' : 'related to'}</small> <button class="link" onclick={() => sel('record', other.id)}>{other.title}</button></li>{/if}
						{/each}
					</ul>
				{/if}
				{@const linkedT = index.ds.transitions.filter((x) => x.record === rec.id)}
				{#if linkedT.length}
					<h3>Polity transitions</h3>
					<ul class="plain">
						{#each linkedT as x}<li><button class="link" onclick={() => sel('transition', x.id)}>{x.title}</button></li>{/each}
					</ul>
				{/if}
				{@render sourcesList(rec.sources)}
			{:else if tr}
				<div class="kicker"><span class="chip">{tr.type}</span></div>
				<h2>{tr.title}</h2>
				<p class="when">{tr.date.text} <small>{bounds(tr.date)}</small></p>
				<h3>Participants</h3>
				<table class="parts">
					<thead><tr><th>Polity</th><th>Role</th><th>Regions</th></tr></thead>
					<tbody>
						{#each tr.participants as p}
							<tr>
								<td><button class="link" onclick={() => sel('polity', p.polity)}>{index.polityName(p.polity, tr.date.latest)}</button></td>
								<td>{p.role} <small>({p.side})</small></td>
								<td>{p.regions.map(regionName).join(', ')}</td>
							</tr>
						{/each}
					</tbody>
				</table>
				{#if tr.record && index.records.get(tr.record)}
					<p>Event: <button class="link" onclick={() => sel('record', tr.record!)}>{index.records.get(tr.record)!.title}</button></p>
				{/if}
				{@render sourcesList(tr.sources)}
			{:else if pol}
				{#if ctl}
					<div class="kicker"><span class="chip">{relLabel(ctl.relation)}</span><span class="chip">{ctl.origin}</span></div>
					<h2>{index.polityName(ctl.polity, ctl.start.latest)} <small>in {regionName(ctl.region)}</small></h2>
					<p class="when">{ctl.start.text} – {ctl.end.text}</p>
					<dl>
						{#if ctl.share}<dt>Share</dt><dd>{pct(ctl.share)} of modern {regionName(ctl.region)} <small>({ctl.origin === 'derived' ? 'polygon overlay' : 'hand estimate'})</small></dd>{/if}
						{#if ctl.overlord}<dt>Overlord</dt><dd><button class="link" onclick={() => sel('polity', ctl.overlord!)}>{index.polityName(ctl.overlord, ctl.start.latest)}</button></dd>{/if}
						{#each index.memberOf(ctl.polity, (ctl.start.latest + ctl.end.earliest) / 2) as parent}
							<dt>Part of</dt><dd><button class="link" onclick={() => sel('polity', parent)}>{index.polityName(parent)}</button></dd>
						{/each}
					</dl>
					{#if ctl.note}<p>{ctl.note}</p>{/if}
					{@render sourcesList(ctl.sources)}
					<hr />
				{/if}
				<div class="kicker"><span class="chip">polity</span></div>
				<h2>{pol.name}</h2>
				<p class="when">{pol.start.text} – {pol.end?.text ?? 'present'}</p>
				<dl>
					{#if pol.government}<dt>Government</dt><dd>{pol.government}</dd>{/if}
					{#if pol.names.length}
						<dt>Names</dt>
						<dd>{#each pol.names as n}<div>{n.value} <small>{n.start?.text ?? ''}–{n.end?.text ?? ''}</small></div>{/each}</dd>
					{/if}
					{#if pol.capitals.length}
						<dt>Capital</dt>
						<dd>{#each pol.capitals as n}<div>{n.value} {#if n.start || n.end}<small>{n.start?.text ?? ''}–{n.end?.text ?? ''}</small>{/if}</div>{/each}</dd>
					{/if}
					{#each pol.member_of as m}
						<dt>Part of</dt>
						<dd><button class="link" onclick={() => sel('polity', m.parent)}>{index.polityName(m.parent)}</button> <small>{m.start?.text ?? ''}–{m.end?.text ?? ''}</small></dd>
					{/each}
					{#if members.length}
						<dt>Members</dt>
						<dd>{#each members as m, i}{#if i}, {/if}<button class="link" onclick={() => sel('polity', m.id)}>{m.name}</button>{/each}</dd>
					{/if}
				</dl>
				{@const conts = index.ds.continuity.filter((c) => c.source === pol.id || c.target === pol.id)}
				{#if conts.length}
					<h3>Continuity</h3>
					<ul class="plain">
						{#each conts as c}
							{@const other = c.source === pol.id ? c.target : c.source}
							<li>
								<small>{c.source === pol.id ? `${relLabel(c.type)}:` : `${relLabel(c.type)} of`}</small>
								<button class="link" onclick={() => sel('polity', other)}>{index.polityName(other)}</button>
							</li>
						{/each}
					</ul>
				{/if}
				{@const ts = index.ds.transitions.filter((x) => x.participants.some((p) => p.polity === pol.id))}
				{#if ts.length}
					<h3>Transitions</h3>
					<ul class="plain">
						{#each ts as x}<li><small>{x.date.text}</small> <button class="link" onclick={() => sel('transition', x.id)}>{x.title}</button></li>{/each}
					</ul>
				{/if}
				{#if !ctl}{@render sourcesList(pol.sources)}{/if}
			{/if}
		</section>
	{/if}

	<section class="now">
		{#if t === null}
			<p class="hint">
				Move the pointer over the timeline to see what was happening at that moment. Click empty space to pin the
				cursor; click an item for details. Wheel or <kbd>+</kbd>/<kbd>−</kbd> zooms, drag or <kbd>←</kbd>/<kbd>→</kbd> pans.
			</p>
		{:else}
			<h3 class="now-title">
				{app.pinned ? 'Pinned' : 'At'} {formatJdn(t, span)}
				{#if app.pinned}<button class="link" onclick={() => (app.pinned = false)}>unpin</button>{/if}
			</h3>
			{#each now as l (l.region)}
				<div class="now-lane">
					<h4>{l.name}</h4>
					{#each l.control as c (c.id)}
						<button class="row ctl" onclick={() => sel('control', c.id)}>
							<span class="swatch" style:background={index.polities.get(c.polity)?.color}></span>
							<span class="t">{index.polityName(c.polity, t)}</span>
							<small>{c.origin === 'derived' ? 'Cliopatria ' : ''}{relLabel(c.relation)}{c.share ? ` ${pct(c.share)}` : ''}</small>
						</button>
					{/each}
					{#each l.events as r (r.id)}
						<button class="row" onclick={() => sel('record', r.id)}>
							<span class="dia" style:background={index.categoryColor.get(r.primary_category)}></span>
							<span class="t">{r.title}</span><small>{r.start.text}</small>
						</button>
					{/each}
					{#each l.spans as r (r.id)}
						<button class="row" onclick={() => sel('record', r.id)}>
							<span class="bar" style:background={index.categoryColor.get(r.primary_category)}></span>
							<span class="t">{r.title}</span>
						</button>
					{/each}
				</div>
			{:else}
				<p class="hint">Nothing recorded at this moment in the visible lanes.</p>
			{/each}
		{/if}
	</section>
</aside>

{#snippet sourcesList(ids: string[])}
	<h3>Sources</h3>
	<ul class="sources">
		{#each ids as id}
			{@const s = index.sources.get(id)}
			<li>
				{#if s?.url}<a href={s.url} target="_blank" rel="noopener">{s.title}</a>{:else}{s?.title ?? id}{/if}
				{#if s?.wikidata}<small> · <a href="https://www.wikidata.org/wiki/{s.wikidata}" target="_blank" rel="noopener">{s.wikidata}</a></small>{/if}
			</li>
		{/each}
	</ul>
{/snippet}

<style>
	.panel {
		height: 100%;
		overflow-y: auto;
		background: var(--panel);
		border-left: 1px solid var(--line);
		font-size: 13px;
	}
	section {
		padding: 12px 16px;
	}
	.selected {
		position: relative;
		border-bottom: 1px solid var(--line);
		background: var(--bg);
	}
	.close {
		position: absolute;
		right: 8px;
		top: 6px;
		border: none;
		background: none;
		font-size: 20px;
		cursor: pointer;
		color: var(--muted);
	}
	h2 {
		font-size: 17px;
		margin: 4px 24px 2px 0;
		line-height: 1.25;
	}
	h2 small {
		font-weight: 400;
		color: var(--muted);
		font-size: 13px;
	}
	h3 {
		font-size: 11px;
		text-transform: uppercase;
		letter-spacing: 0.05em;
		color: var(--muted);
		margin: 14px 0 4px;
	}
	.when {
		margin: 0 0 8px;
		font-weight: 600;
	}
	dl {
		display: grid;
		grid-template-columns: max-content 1fr;
		gap: 3px 10px;
		margin: 6px 0;
	}
	dt {
		color: var(--muted);
	}
	dd {
		margin: 0;
	}
	small {
		color: var(--muted);
	}
	blockquote {
		margin: 8px 0;
		padding: 6px 10px;
		border-left: 3px solid var(--line);
		color: var(--fg-soft);
		background: var(--bg-alt);
	}
	blockquote footer {
		margin-top: 4px;
		font-size: 11px;
		color: var(--muted);
	}
	.kicker {
		display: flex;
		gap: 4px;
		flex-wrap: wrap;
	}
	.imported-note {
		font-size: 12px;
		color: var(--muted);
		border-left: 3px dashed var(--line);
		padding-left: 8px;
		margin: 4px 0 8px;
	}
	.chip {
		font-size: 10.5px;
		padding: 1px 6px;
		border-radius: 8px;
		border: 1px solid var(--c, var(--line));
		color: var(--fg);
	}
	.chip.primary {
		background: var(--c);
		color: #fff;
	}
	ul.plain,
	ul.sources {
		list-style: none;
		padding: 0;
		margin: 0;
	}
	ul.plain li,
	ul.sources li {
		margin: 2px 0;
	}
	.link {
		border: none;
		background: none;
		padding: 0;
		color: var(--link);
		cursor: pointer;
		font: inherit;
		text-align: left;
	}
	.link:hover {
		text-decoration: underline;
	}
	a {
		color: var(--link);
	}
	table.parts {
		border-collapse: collapse;
		width: 100%;
	}
	.parts th,
	.parts td {
		text-align: left;
		padding: 3px 4px;
		border-bottom: 1px solid var(--line-soft);
		vertical-align: top;
	}
	.parts th {
		font-size: 11px;
		color: var(--muted);
		font-weight: 600;
	}
	hr {
		border: none;
		border-top: 1px solid var(--line);
		margin: 14px 0;
	}
	.hint {
		color: var(--muted);
		line-height: 1.5;
	}
	kbd {
		border: 1px solid var(--line);
		border-radius: 3px;
		padding: 0 3px;
		font-size: 11px;
	}
	.now-title {
		font-size: 14px;
		text-transform: none;
		letter-spacing: 0;
		color: var(--fg);
		margin-top: 0;
		display: flex;
		gap: 8px;
		align-items: baseline;
	}
	.now-title .link {
		font-size: 12px;
		font-weight: 400;
	}
	.now-lane h4 {
		margin: 10px 0 3px;
		font-size: 12px;
		color: var(--muted);
	}
	.row {
		display: flex;
		align-items: center;
		gap: 6px;
		width: 100%;
		border: none;
		background: none;
		padding: 2px 0;
		font: inherit;
		color: var(--fg);
		cursor: pointer;
		text-align: left;
	}
	.row:hover .t {
		text-decoration: underline;
	}
	.row .t {
		flex: 1;
	}
	.swatch {
		width: 10px;
		height: 10px;
		border-radius: 2px;
		flex: none;
	}
	.dia {
		width: 8px;
		height: 8px;
		transform: rotate(45deg);
		flex: none;
		margin: 0 1px;
	}
	.bar {
		width: 10px;
		height: 5px;
		border-radius: 2px;
		flex: none;
	}
</style>
