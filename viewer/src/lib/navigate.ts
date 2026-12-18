import type { Index } from './data';
import { visibleLanes } from './layout';
import type { AppState, Selection } from './state.svelte';

/** Make a region's own lane visible: expand an ancestor lane, or add a new lane. */
export function ensureRegion(index: Index, app: AppState, region: string) {
	const shown = new Set(visibleLanes(index, app.lanes, app.expanded).map((l) => l.region));
	if (shown.has(region)) return;
	const anc = index.ancestors(region);
	const i = anc.findIndex((a) => shown.has(a));
	if (i >= 0) for (const a of anc.slice(i)) app.expanded.add(a);
	else app.addLane(region);
}

/** Jump to an item: frame its dates, show a lane for it, select it (FR-V17). */
export function jumpTo(index: Index, app: AppState, sel: Selection) {
	let start: number | undefined;
	let end: number | undefined;
	let region: string | undefined;
	if (sel.kind === 'record') {
		const r = index.records.get(sel.id);
		if (!r) return;
		[start, end, region] = [r.start.earliest, r.end.latest, r.regions[0]];
	} else if (sel.kind === 'transition') {
		const t = index.transitions.get(sel.id);
		if (!t) return;
		[start, end, region] = [t.date.earliest, t.date.latest, t.regions[0]];
	} else if (sel.kind === 'polity') {
		const p = index.polities.get(sel.id);
		if (!p) return;
		const rows = index.ds.control.filter((c) => c.polity === p.id);
		start = Math.min(...rows.map((c) => c.start.earliest), p.start.earliest);
		end = Math.max(...rows.map((c) => c.end.latest), p.end?.latest ?? start);
		if (rows.length) {
			start = Math.min(...rows.map((c) => c.start.earliest));
			end = Math.max(...rows.map((c) => c.end.latest));
		}
		region = rows[0]?.region;
	} else {
		const c = index.control.get(sel.id);
		if (!c) return;
		[start, end, region] = [c.start.earliest, c.end.latest, c.region];
	}
	if (region) ensureRegion(index, app, region);
	if (start !== undefined && end !== undefined) app.focus(start, end);
	app.selected = sel;
}
