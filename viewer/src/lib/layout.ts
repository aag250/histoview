// Lane layout: which lanes are visible, which items each shows at the current
// zoom (level of detail, FR-V9), and how they pack into sub-rows (FR-V5).

import type { Index } from './data';
import { DAYS_PER_YEAR } from './dates';
import type { Control, HistoryRecord, Transition } from './types/dataset';

export const AXIS_H = 34;
export const BAND_H = 13;
export const BAND_GAP = 2;
export const ROW_H = 19;
export const LANE_PAD = 6;
export const MIN_LANE_H = 30;
export const MIN_SUMMARY_H = 54;
export const MAX_ROWS = 14;
const CHAR_W = 6.1; // approx. width of an 11px label character
const MARKER_W = 12;

export type Scale = (jdn: number) => number;

export interface BandItem {
	control: Control;
	derived: boolean;
	/** core = certain part, [x0, x1] = including uncertainty */
	x0: number;
	x1: number;
	core0: number;
	core1: number;
	row: number;
	label: string;
}

export interface RecordItem {
	record: HistoryRecord;
	x0: number;
	x1: number;
	core0: number;
	core1: number;
	row: number;
	labelInside: boolean;
	color: string;
}

export interface TransitionMark {
	transition: Transition;
	x: number;
}

export interface LaneLayout {
	region: string;
	name: string;
	depth: number;
	isRoot: boolean;
	summary: boolean;
	hasChildren: boolean;
	expanded: boolean;
	y: number;
	height: number;
	bandsY: number;
	bandRows: number;
	bands: BandItem[];
	recordsY: number;
	records: RecordItem[];
	hidden: number;
	transitions: TransitionMark[];
	threshold: number;
}

export interface LayoutInput {
	index: Index;
	lanes: string[];
	expanded: Set<string>;
	categories: Set<string>;
	detail: number;
	showDerived: boolean;
	domain: [number, number];
	width: number;
	scale: Scale;
}

/** Importance threshold for the visible span: more detail as you zoom in. */
export function lodThreshold(domain: [number, number], detail: number): number {
	const years = (domain[1] - domain[0]) / DAYS_PER_YEAR;
	const base = Math.round(30 * Math.log10(Math.max(years, 1) / 8));
	return Math.max(0, Math.min(95, base - detail));
}

export const SUMMARY_BOOST = 22;

export function visibleLanes(index: Index, lanes: string[], expanded: Set<string>) {
	const out: { region: string; depth: number; isRoot: boolean }[] = [];
	const seen = new Set<string>();
	const visit = (id: string, depth: number, isRoot: boolean) => {
		if (seen.has(id) || !index.regions.has(id)) return;
		seen.add(id);
		out.push({ region: id, depth, isRoot });
		if (expanded.has(id)) for (const c of index.regions.get(id)!.children) visit(c, depth + 1, false);
	};
	for (const id of lanes) visit(id, 0, true);
	return out;
}

/**
 * Assign sub-rows so items don't overlap (FR-V5). Items are placed in the
 * order given, each in the first row where it fits, so callers put the most
 * important items first.
 */
function pack<T extends { x0: number; row: number }>(items: T[], extent: (t: T) => number): number {
	const rows: [number, number][][] = [];
	for (const it of items) {
		const a = it.x0;
		const b = extent(it) + 3;
		let r = rows.findIndex((occ) => occ.every(([s, e]) => b <= s || a >= e));
		if (r === -1) {
			r = rows.length;
			rows.push([]);
		}
		rows[r].push([a, b]);
		it.row = r;
	}
	return rows.length;
}

export function labelWidth(text: string): number {
	return text.length * CHAR_W + 6;
}

/** Records shown in a lane, before level-of-detail filtering. */
export function laneRecords(index: Index, region: string): { record: HistoryRecord; own: boolean }[] {
	const sub = index.subtree.get(region) ?? new Set([region]);
	const seen = new Set<string>();
	const out: { record: HistoryRecord; own: boolean }[] = [];
	for (const id of sub) {
		for (const r of index.recordsByRegion.get(id) ?? []) {
			if (seen.has(r.id)) continue;
			seen.add(r.id);
			out.push({ record: r, own: r.regions.includes(region) });
		}
	}
	return out;
}

export function recordVisible(
	r: HistoryRecord,
	own: boolean,
	summary: boolean,
	expanded: boolean,
	threshold: number,
	categories: Set<string>
): boolean {
	if (!r.categories.some((c) => categories.has(c))) return false; // FR-D20
	// An expanded parent shows only its own records; its children have lanes.
	if (summary && expanded && !own) return false;
	const need = summary && !own ? threshold + SUMMARY_BOOST : threshold;
	return r.importance.effective >= need;
}

export function computeLayout(inp: LayoutInput): LaneLayout[] {
	const { index, scale, width, domain } = inp;
	const threshold = lodThreshold(domain, inp.detail);
	const [t0, t1] = domain;
	let y = 0;
	const out: LaneLayout[] = [];

	for (const v of visibleLanes(index, inp.lanes, inp.expanded)) {
		const region = index.regions.get(v.region)!;
		const summary = region.children.length > 0;

		// polity control bands (leaf lanes only, FR-V6)
		const bands: BandItem[] = [];
		if (!summary) {
			for (const c of index.controlByRegion.get(v.region) ?? []) {
				if (c.end.latest < t0 || c.start.earliest > t1) continue;
				const derived = c.origin === 'derived';
				if (derived && !inp.showDerived) continue;
				const x0 = scale(c.start.earliest);
				const x1 = scale(c.end.latest);
				const mid = (c.start.latest + c.end.earliest) / 2;
				bands.push({
					control: c,
					derived,
					x0,
					x1,
					core0: scale(c.start.latest),
					core1: Math.max(scale(c.start.latest), scale(c.end.earliest)),
					row: 0,
					label: index.polityName(c.polity, Math.max(t0, Math.min(t1, mid)))
				});
			}
		}
		// curated bands first; derived (computed) bands in their own rows below
		const manual = bands.filter((b) => !b.derived).sort((a, b) => a.x0 - b.x0);
		const derivedBands = bands.filter((b) => b.derived).sort((a, b) => a.x0 - b.x0);
		const manualRows = pack(manual, (b) => b.x1);
		const derivedRows = pack(derivedBands, (b) => b.x1);
		for (const b of derivedBands) b.row += manualRows;
		const bandRows = manualRows + derivedRows;

		// records
		const records: RecordItem[] = [];
		for (const { record: r, own } of laneRecords(index, v.region)) {
			if (!recordVisible(r, own, summary, inp.expanded.has(v.region), threshold, inp.categories)) continue;
			const x0 = scale(r.start.earliest);
			const x1 = scale(r.end.latest);
			const lw = labelWidth(r.title);
			if (x1 + lw + MARKER_W < 0 || x0 > width) continue;
			const isSpan = r.kind === 'span';
			const inside = isSpan && x1 - x0 >= lw + 6;
			records.push({
				record: r,
				x0,
				x1,
				core0: scale(r.start.latest),
				core1: Math.max(scale(r.start.latest), scale(r.end.earliest)),
				row: 0,
				labelInside: inside,
				color: index.categoryColor.get(r.primary_category) ?? '#666'
			});
		}
		// most important first so they win the top rows
		records.sort(
			(a, b) => b.record.importance.effective - a.record.importance.effective || a.x0 - b.x0
		);
		const kept = records;
		const rows = pack(kept, (it) => {
			const isSpan = it.record.kind === 'span';
			if (it.labelInside) return it.x1;
			return it.x1 + (isSpan ? 4 : MARKER_W / 2 + 2) + labelWidth(it.record.title);
		});
		const shown = kept.filter((it) => it.row < MAX_ROWS);
		const hidden = kept.length - shown.length;
		const recRows = Math.min(rows, MAX_ROWS);

		const transitions: TransitionMark[] = summary
			? []
			: (index.transitionsByRegion.get(v.region) ?? [])
					.filter((t) => t.date.latest >= t0 && t.date.earliest <= t1)
					.map((t) => ({ transition: t, x: scale((t.date.earliest + t.date.latest) / 2) }));

		const bandsH = bandRows ? bandRows * (BAND_H + BAND_GAP) + 2 : 0;
		const recH = recRows * ROW_H;
		const height = Math.max(summary ? MIN_SUMMARY_H : MIN_LANE_H, LANE_PAD * 2 + bandsH + recH + (hidden ? 12 : 0));
		out.push({
			region: v.region,
			name: region.name,
			depth: v.depth,
			isRoot: v.isRoot,
			summary,
			hasChildren: region.children.length > 0,
			expanded: inp.expanded.has(v.region),
			y,
			height,
			bandsY: y + LANE_PAD,
			bandRows,
			bands,
			recordsY: y + LANE_PAD + bandsH,
			records: shown,
			hidden,
			transitions,
			threshold
		});
		y += height;
	}
	return out;
}
