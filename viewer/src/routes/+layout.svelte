<script lang="ts">
	import favicon from '#lib/assets/favicon.svg';
	import type { LayoutProps } from './$types';

	let { children }: LayoutProps = $props();
</script>

<svelte:head>
	<link rel="icon" href={favicon} />
	<title>Histoview — world history timelines</title>
</svelte:head>

{@render children()}

<style>
	:global(:root) {
		--bg: #ffffff;
		--bg-alt: #f6f6f3;
		--panel: #fbfbf9;
		--fg: #1d1d1f;
		--fg-soft: #3b3b40;
		--muted: #6e6e73;
		--line: #d9d9d4;
		--line-soft: #ececE7;
		--accent: #c2410c;
		--link: #1f5fa8;
		--focus: #2563eb;
		color-scheme: light;
	}
	@media (prefers-color-scheme: dark) {
		:global(:root) {
			--bg: #17181b;
			--bg-alt: #1d1f23;
			--panel: #1b1c20;
			--fg: #ececef;
			--fg-soft: #cfd0d4;
			--muted: #9a9ba1;
			--line: #34363c;
			--line-soft: #26282d;
			--accent: #f97316;
			--link: #7cb3f0;
			--focus: #60a5fa;
			color-scheme: dark;
		}
	}
	:global(html, body) {
		margin: 0;
		height: 100%;
		background: var(--bg);
		color: var(--fg);
		font-family: system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif;
	}
	:global(button, select, input) {
		font: inherit;
		font-size: 12.5px;
		color: var(--fg);
	}
	:global(select, input[type='search'], .toolbar > button) {
		background: var(--bg);
		border: 1px solid var(--line);
		border-radius: 4px;
		padding: 3px 7px;
	}
	:global(.toolbar > button) {
		cursor: pointer;
	}
</style>
