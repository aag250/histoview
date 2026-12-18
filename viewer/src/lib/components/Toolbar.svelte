<script lang="ts">
	import type { TileLoader } from '#lib/tiles.svelte.ts';
	import { formatJdn } from '#lib/dates.ts';
	import type { Index } from '#lib/data.ts';
	import { jumpTo } from '#lib/navigate.ts';
	import { PRESETS, type AppState, type Selection } from '#lib/state.svelte.ts';
	import { REL_STYLE } from '#lib/styles.ts';

	interface Props {
		index: Index;
		app: AppState;
		loader: TileLoader | null;
	}
	let { index, app, loader }: Props = $props();

	// ---------- categories (FR-V16, global) ----------
	function toggleCat(id: string) {
		if (app.categories.has(id)) app.categories.delete(id);
		else app.categories.add(id);
	}
	function soloCat(e: MouseEvent, id: string) {
		e.preventDefault();
		app.categories.clear();
		app.categories.add(id);
	}
	function allCats() {
		for (const c of index.ds.categories) app.categories.add(c.id);
	}

	// ---------- views (FR-V3) ----------
	let viewChoice = $state('');
	function onView(e: Event) {
		const v = (e.target as HTMLSelectElement).value;
		if (v.startsWith('p:')) app.apply(PRESETS[Number(v.slice(2))]);
		else if (v.startsWith('s:')) {
			const found = app.savedViews.find((x) => x.name === v.slice(2));
			if (found) app.apply(found);
		}
		viewChoice = '';
	}
	function saveView() {
		const name = prompt('Name for this view (lanes, time window, filters):');
		if (name?.trim()) app.saveView(name.trim());
	}

	// ---------- add lane ----------
	const regionOptions = $derived(
		index.ds.regions
			.filter((r) => r.id !== 'world')
			.map((r) => ({ id: r.id, label: `${'  '.repeat(Math.max(0, r.depth - 1))}${r.name}` }))
	);
	function onAddLane(e: Event) {
		const sel = e.target as HTMLSelectElement;
		if (sel.value) app.addLane(sel.value);
		sel.value = '';
	}

	const importedCount = $derived(loader ? loader.search.filter((e) => e.imported).length : 0);

	// ---------- search (FR-V17) ----------
	let query = $state('');
	let active = $state(0);
	let open = $state(false);
	interface Hit {
		sel: Selection;
		label: string;
		detail: string;
	}
	const hits = $derived.by((): Hit[] => {
		const q = query.trim().toLowerCase();
		if (q.length < 2) return [];
		const out: Hit[] = [];
		const score = (s: string) => {
			const i = s.toLowerCase().indexOf(q);
			return i < 0 ? -1 : i === 0 ? 2 : 1;
		};
		// every record, loaded or not, via the search index (T4)
		for (const r of loader?.search ?? []) {
			if (r.imported && !app.showImported) continue;
			const s = score(r.title);
			if (s >= 0)
				out.push({
					sel: { kind: 'record', id: r.id },
					label: r.title,
					detail: formatJdn(r.start, 365 * 50),
					_s: s * 100 + r.importance
				} as Hit & { _s: number });
		}
		for (const p of index.ds.polities) {
			const s = Math.max(score(p.name), ...p.names.map((n) => score(n.value)));
			if (s >= 0) out.push({ sel: { kind: 'polity', id: p.id }, label: p.name, detail: 'polity', _s: s * 100 + 60 } as Hit & { _s: number });
		}
		for (const t of index.ds.transitions) {
			const s = score(t.title);
			if (s >= 0) out.push({ sel: { kind: 'transition', id: t.id }, label: t.title, detail: `${t.type}, ${t.date.text}`, _s: s * 100 + 40 } as Hit & { _s: number });
		}
		return (out as (Hit & { _s: number })[]).sort((a, b) => b._s - a._s).slice(0, 12);
	});
	async function choose(h: Hit) {
		if (h.sel.kind === 'record' && loader) await loader.ensureRecord(h.sel.id);
		jumpTo(index, app, h.sel);
		query = '';
		open = false;
	}
	function onSearchKey(e: KeyboardEvent) {
		if (e.key === 'ArrowDown') active = Math.min(active + 1, hits.length - 1);
		else if (e.key === 'ArrowUp') active = Math.max(active - 1, 0);
		else if (e.key === 'Enter' && hits[active]) choose(hits[active]);
		else if (e.key === 'Escape') {
			query = '';
			open = false;
		} else return;
		e.preventDefault();
	}

	let legendOpen = $state(false);
	const RELATIONS = Object.entries(REL_STYLE);
</script>

<header class="toolbar">
	<h1>Histoview <small>POC</small></h1>

	<div class="search">
		<input
			type="search"
			placeholder="Search events, polities…"
			bind:value={query}
			onfocus={() => (open = true)}
			onblur={() => setTimeout(() => (open = false), 150)}
			oninput={() => {
				active = 0;
				open = true;
			}}
			onkeydown={onSearchKey}
			aria-label="Search"
			aria-autocomplete="list"
			aria-controls="search-results"
		/>
		{#if open && hits.length}
			<ul id="search-results" class="results" role="listbox">
				{#each hits as h, i (h.sel.kind + h.sel.id)}
					<li role="option" aria-selected={i === active}>
						<button class:active={i === active} onmousedown={() => choose(h)}>
							<span>{h.label}</span><small>{h.detail}</small>
						</button>
					</li>
				{/each}
			</ul>
		{/if}
	</div>

	<div class="cats" role="group" aria-label="Categories (right-click to show only one)">
		{#each index.ds.categories as c (c.id)}
			<button
				class="cat"
				class:off={!app.categories.has(c.id)}
				style:--c={c.color}
				aria-pressed={app.categories.has(c.id)}
				onclick={() => toggleCat(c.id)}
				oncontextmenu={(e) => soloCat(e, c.id)}
				title="{c.label}: click to toggle, right-click to show only this"
			>
				<span class="dot"></span>{c.label}
			</button>
		{/each}
		{#if app.categories.size < index.ds.categories.length}
			<button class="cat all" onclick={allCats}>all</button>
		{/if}
	</div>

	<div class="seg" role="group" aria-label="View">
		<button class:on={app.view === 'lanes'} aria-pressed={app.view === 'lanes'} onclick={() => (app.view = 'lanes')}>Lanes</button>
		<button
			class:on={app.view === 'lineage'}
			aria-pressed={app.view === 'lineage'}
			title="Polities as strands that fork and merge at transitions (FR-V19)"
			onclick={() => (app.view = 'lineage')}>Lineage</button
		>
	</div>

	{#if app.view === 'lanes'}
	<label class="detail" title="Level of detail: show more or fewer items than the default for this zoom">
		Detail
		<input type="range" min="-30" max="40" step="5" bind:value={app.detail} />
	</label>

	<label class="detail" title="Also show control rows derived by overlaying Cliopatria polygons on the regions (FR-P10)">
		<input type="checkbox" bind:checked={app.showDerived} />
		Cliopatria
	</label>

	<label class="detail" title="Also show events imported from Wikidata that have not been reviewed yet">
		<input type="checkbox" bind:checked={app.showImported} />
		Wikidata{#if importedCount}&nbsp;<small>({importedCount})</small>{/if}
	</label>
	{/if}

	<div class="spacer"></div>

	<select aria-label="Add lane" onchange={onAddLane}>
		<option value="">+ Add lane…</option>
		{#each regionOptions as r (r.id)}
			<option value={r.id} disabled={app.lanes.includes(r.id)}>{r.label}</option>
		{/each}
	</select>

	<select aria-label="Views" bind:value={viewChoice} onchange={onView}>
		<option value="">Views…</option>
		<optgroup label="Presets">
			{#each PRESETS as p, i}<option value="p:{i}">{p.name}</option>{/each}
		</optgroup>
		{#if app.savedViews.length}
			<optgroup label="Saved">
				{#each app.savedViews as v (v.name)}<option value="s:{v.name}">{v.name}</option>{/each}
			</optgroup>
		{/if}
	</select>
	<button onclick={saveView}>Save view</button>
	{#if app.savedViews.length}
		<select
			aria-label="Delete a saved view"
			onchange={(e) => {
				const el = e.target as HTMLSelectElement;
				if (el.value && confirm(`Delete view "${el.value}"?`)) app.deleteView(el.value);
				el.value = '';
			}}
		>
			<option value="">Delete…</option>
			{#each app.savedViews as v (v.name)}<option value={v.name}>{v.name}</option>{/each}
		</select>
	{/if}
	<button aria-expanded={legendOpen} onclick={() => (legendOpen = !legendOpen)}>Legend</button>

	{#if legendOpen}
		<div class="legend" role="dialog" aria-label="Legend">
			<h3>Control bands</h3>
			<svg width="250" height={RELATIONS.length * 20} aria-hidden="true">
				{#each RELATIONS as [rel, st], i (rel)}
					<g transform="translate(0,{i * 20 + 3})">
						<rect width="60" height="13" fill="#4e79a7" fill-opacity={st.fill} />
						{#if st.overlay}<rect width="60" height="13" fill="url(#p-{st.overlay})" />{/if}
						{#if st.dash}<rect x="0.5" y="0.5" width="59" height="12" fill="none" stroke="#4e79a7" stroke-width="1.3" stroke-dasharray={st.dash} />{/if}
						<text x="70" y="11">{st.label}</text>
					</g>
				{/each}
			</svg>
			<p>Thin outlined bands below: control derived from Cliopatria polygons (when the overlay is on).</p>
			<h3>Records</h3>
			<p><span class="ev">◆</span> event &nbsp; <span class="sp"></span> span &nbsp; faded ends = uncertain date</p>
			<p>▼ polity transition (union, partition, conquest…)</p>
			<p>Summary lanes (bold) show only high-importance items from their sub-regions.</p>
		</div>
	{/if}
</header>

<style>
	.seg {
		display: flex;
		border: 1px solid var(--line);
		border-radius: 6px;
		overflow: hidden;
	}
	.seg button {
		border: none;
		background: none;
		color: var(--muted);
		font: inherit;
		font-size: 12px;
		padding: 3px 9px;
		cursor: pointer;
	}
	.seg button.on {
		background: var(--fg);
		color: var(--bg);
	}
	.toolbar {
		display: flex;
		align-items: center;
		gap: 8px;
		padding: 6px 12px;
		background: var(--panel);
		border-bottom: 1px solid var(--line);
		position: relative;
		flex-wrap: wrap;
	}
	h1 {
		font-size: 16px;
		margin: 0 6px 0 0;
		white-space: nowrap;
	}
	h1 small {
		font-weight: 400;
		color: var(--muted);
		font-size: 11px;
	}
	.search {
		position: relative;
	}
	.search input {
		width: 130px;
	}
	select {
		max-width: 150px;
	}
	.results {
		position: absolute;
		top: 100%;
		left: 0;
		z-index: 20;
		list-style: none;
		margin: 2px 0 0;
		padding: 4px 0;
		width: 380px;
		background: var(--bg);
		border: 1px solid var(--line);
		box-shadow: 0 6px 20px rgba(0, 0, 0, 0.15);
		border-radius: 4px;
	}
	.results button {
		display: flex;
		justify-content: space-between;
		gap: 8px;
		width: 100%;
		border: none;
		background: none;
		padding: 4px 10px;
		text-align: left;
		cursor: pointer;
		font: inherit;
		color: var(--fg);
	}
	.results button.active,
	.results button:hover {
		background: var(--bg-alt);
	}
	.results small {
		color: var(--muted);
		white-space: nowrap;
	}
	.cats {
		display: flex;
		gap: 4px;
		flex-wrap: wrap;
	}
	.cat {
		display: inline-flex;
		align-items: center;
		gap: 5px;
		border: 1px solid var(--line);
		background: var(--bg);
		border-radius: 12px;
		padding: 2px 7px 2px 5px;
		font-size: 12px;
		cursor: pointer;
		color: var(--fg);
	}
	.cat .dot {
		width: 9px;
		height: 9px;
		border-radius: 50%;
		background: var(--c);
	}
	.cat.off {
		color: var(--muted);
		text-decoration: line-through;
		background: transparent;
	}
	.cat.off .dot {
		background: transparent;
		border: 1.5px solid var(--c);
		width: 6px;
		height: 6px;
	}
	.cat.all {
		font-style: italic;
	}
	.detail {
		display: flex;
		align-items: center;
		gap: 5px;
		font-size: 12px;
		color: var(--muted);
		white-space: nowrap;
	}
	.detail input[type='range'] {
		width: 90px;
	}
	.detail input[type='checkbox'] {
		margin: 0;
	}
	.spacer {
		flex: 1;
	}
	.legend {
		position: absolute;
		right: 12px;
		top: 100%;
		z-index: 20;
		background: var(--bg);
		border: 1px solid var(--line);
		box-shadow: 0 6px 20px rgba(0, 0, 0, 0.15);
		padding: 10px 14px;
		border-radius: 4px;
		font-size: 12px;
		width: 280px;
	}
	.legend h3 {
		font-size: 11px;
		text-transform: uppercase;
		color: var(--muted);
		margin: 4px 0;
	}
	.legend text {
		font-size: 12px;
		fill: var(--fg);
	}
	.legend p {
		margin: 4px 0;
	}
	.ev {
		color: var(--fg);
	}
	.sp {
		display: inline-block;
		width: 24px;
		height: 8px;
		background: var(--fg);
		border-radius: 2px;
		vertical-align: middle;
	}
</style>
