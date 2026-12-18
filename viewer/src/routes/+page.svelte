<script lang="ts">
	import { onMount } from 'svelte';
	import { asset } from '$app/paths';
	import { replaceState } from '$app/navigation';
	import { scaleLinear } from 'd3-scale';
	import { Index, loadDataset } from '#lib/data.ts';
	import { computeLayout } from '#lib/layout.ts';
	import { AppState } from '#lib/state.svelte.ts';
	import { buildLineage } from '#lib/lineage.ts';
	import Timeline from '#lib/components/Timeline.svelte';
	import Lineage from '#lib/components/Lineage.svelte';
	import DetailPanel from '#lib/components/DetailPanel.svelte';
	import Toolbar from '#lib/components/Toolbar.svelte';

	const app = new AppState();
	let index = $state<Index | null>(null);
	let error = $state<string | null>(null);
	let width = $state(0);

	onMount(async () => {
		try {
			const idx = await loadDataset(fetch, asset('data/dataset.json'));
			app.init(idx.ds.categories.map((c) => c.id));
			app.fromQuery(location.search);
			index = idx;
		} catch (e) {
			error = e instanceof Error ? e.message : String(e);
		}
	});

	const scale = $derived(scaleLinear().domain(app.domain).range([0, Math.max(width, 1)]));

	const lanes = $derived(
		index && width > 0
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
		<Toolbar {index} {app} />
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
