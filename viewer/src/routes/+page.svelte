<script lang="ts">
	import { onMount } from 'svelte';
	import { asset } from '$app/paths';
	import { replaceState } from '$app/navigation';
	import { scaleLinear } from 'd3-scale';
	import { Index, loadIndex } from '#lib/data.ts';
	import { TileLoader } from '#lib/tiles.svelte.ts';
	import { computeLayout, lodThreshold } from '#lib/layout.ts';
	import { AppState } from '#lib/state.svelte.ts';
	import { buildLineage } from '#lib/lineage.ts';
	import Timeline from '#lib/components/Timeline.svelte';
	import Lineage from '#lib/components/Lineage.svelte';
	import DetailPanel from '#lib/components/DetailPanel.svelte';
	import Toolbar from '#lib/components/Toolbar.svelte';

	const app = new AppState();
	let index = $state<Index | null>(null);
	let loader = $state<TileLoader | null>(null);
	let error = $state<string | null>(null);
	let width = $state(0);

	onMount(async () => {
		try {
			const indexUrl = asset('data/index.json');
			const idx = await loadIndex(fetch, indexUrl);
			app.init(idx.ds.categories.map((c) => c.id));
			app.fromQuery(location.search);
			const tl = new TileLoader(idx, indexUrl.replace(/index\.json$/, ''), fetch);
			await tl.ensureView(app.domain, lodThreshold(app.domain, app.detail));
			if (app.selected?.kind === 'record') await tl.ensureRecord(app.selected.id);
			index = idx;
			loader = tl;
			void tl.loadSearch();
		} catch (e) {
			error = e instanceof Error ? e.message : String(e);
		}
	});

	const scale = $derived(scaleLinear().domain(app.domain).range([0, Math.max(width, 1)]));

	// fetch the tiles the current view needs (records arrive asynchronously)
	$effect(() => {
		if (loader) void loader.ensureView(app.domain, lodThreshold(app.domain, app.detail));
	});

	const lanes = $derived(
		index && width > 0 && (loader?.version ?? 0) >= 0
			? computeLayout({
					index,
					lanes: app.lanes,
					expanded: new Set(app.expanded),
					categories: new Set(app.categories),
					detail: app.detail,
					showDerived: app.showDerived,
					showImported: app.showImported,
					domain: app.domain,
					width,
					scale
				})
			: []
	);

	// Lineage depends only on which lanes are open, not on zoom
	const laneSpec = $derived(JSON.stringify(lanes.map((l) => ({ region: l.region, name: l.name, isRoot: l.isRoot }))));
	const lineage = $derived(index && app.view === 'lineage' ? buildLineage(index, JSON.parse(laneSpec)) : null);

	// Keep the URL in step with the view (FR-V18), throttled.
	let urlTimer: ReturnType<typeof setTimeout> | undefined;
	$effect(() => {
		if (!index) return;
		const q = app.toQuery();
		clearTimeout(urlTimer);
		urlTimer = setTimeout(() => {
			if (location.search.slice(1) !== q) replaceState(`?${q}`, {});
		}, 250);
	});
</script>

{#if error}
	<p class="error">Failed to load data: {error}</p>
{:else if !index}
	<p class="loading">Loading…</p>
{:else}
	<div class="app">
		<Toolbar {index} {app} {loader} />
		<main>
			<div class="tl">
				{#if lineage}
					<Lineage {index} {app} layout={lineage} scale={(j) => scale(j)} invert={(x) => scale.invert(x)} bind:width />
				{:else}
					<Timeline {index} {app} {lanes} scale={(j) => scale(j)} invert={(x) => scale.invert(x)} bind:width />
				{/if}
			</div>
			<DetailPanel {index} {app} {lanes} />
		</main>
	</div>
{/if}

<style>
	.app {
		display: flex;
		flex-direction: column;
		height: 100vh;
	}
	main {
		flex: 1;
		min-height: 0;
		display: grid;
		grid-template-columns: 1fr clamp(320px, 22vw, 460px);
	}
	.tl {
		min-width: 0;
		min-height: 0;
	}
	.loading,
	.error {
		padding: 2rem;
	}
	.error {
		color: #b91c1c;
	}
</style>
