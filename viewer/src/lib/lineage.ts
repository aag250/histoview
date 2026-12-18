// Lineage view layout (FR-V19): polities as horizontal strands that fork,
// merge and end at transitions.
//
// Scope: polities with curated control rows in the regions of the visible
// lanes, their composite parents, and flow partners that hold no region at all
// (e.g. Muscovy before the Tsardom).
//
// Rows: a successor that starts where its predecessor ends continues on the
// same row, so "A becomes B" reads as one line that changes color. Rows are
// grouped by the top-level lane they belong to, then ordered within the group
// by a barycenter heuristic so connected strands sit close together.

import type { Index } from './data.ts';
import { civilToJdn, DAYS_PER_YEAR } from './dates.ts';
import type { Flow, Polity, Transition } from './types/dataset.ts';

export const STRAND_ROW = 30;
export const GROUP_HEAD = 24;
const OPEN_END = civilToJdn(2100, 1, 1);
const CHAIN_GAP = 2 * DAYS_PER_YEAR;

export interface Strand {
	polity: Polity;
	row: number;
	/** JDN bounds; core = certain part */
	start: number;
	startCore: number;
	end: number;
	endCore: number;
}

export type LinkKind = 'flow' | 'continuity' | 'member' | 'bond';

export interface LineageLink {
	kind: LinkKind;
	source: string;
	target: string;
	at: number;
	transition?: Transition;
	flow?: Flow;
}

export interface LineageRow {
	index: number;
	group: number;
	y: number;
	strands: Strand[];
	label: string;
}

export interface LineageGroup {
	name: string;
	y: number;
	height: number;
}

export interface LineageLayout {
	rows: LineageRow[];
	strands: Map<string, Strand>;
	links: LineageLink[];
	groups: LineageGroup[];
	height: number;
}

const mid = (a: number, b: number) => (a + b) / 2;

export interface LaneSpec {
	region: string;
	name: string;
	isRoot: boolean;
}

export function buildLineage(index: Index, lanes: LaneSpec[]): LineageLayout {
	// --- regions in scope, and which top-level lane (group) each belongs to ---
	const groupNames: string[] = [];
	const regionGroup = new Map<string, number>();
	for (const lane of lanes) {
		if (lane.isRoot) groupNames.push(lane.name);
		const g = groupNames.length - 1;
		for (const r of index.subtree.get(lane.region) ?? [lane.region]) {
			if (!regionGroup.has(r)) regionGroup.set(r, g);
		}
	}

	// --- polities in scope, with a weight per group ---
	const weight = new Map<string, number[]>();
	const addWeight = (pid: string, g: number, w: number) => {
		const arr = weight.get(pid) ?? new Array(groupNames.length).fill(0);
		arr[g] += w;
		weight.set(pid, arr);
	};
	const hasControl = new Set<string>();
	for (const c of index.ds.control) {
		if (c.origin !== 'manual') continue;
		hasControl.add(c.polity);
		const g = regionGroup.get(c.region);
		if (g === undefined || c.relation === 'claimed') continue;
		addWeight(c.polity, g, (c.end.latest - c.start.earliest) * (c.share ?? 0.5) + 1);
	}
	const inScope = new Set(weight.keys());
	// composite parents (the Commonwealth, the Spanish Monarchy…)
	for (const pid of [...inScope]) {
		for (const m of index.polities.get(pid)?.member_of ?? []) {
			if (!inScope.has(m.parent)) {
				inScope.add(m.parent);
				const w = weight.get(pid)!;
				addWeight(m.parent, w.indexOf(Math.max(...w)), 1);
			}
		}
	}
	// flow partners that hold no region anywhere (e.g. Muscovy -> Tsardom)
	for (const t of index.ds.transitions) {
		for (const f of t.flows) {
			for (const [a, b] of [
				[f.source, f.target],
				[f.target, f.source]
			]) {
				if (inScope.has(a) && !inScope.has(b) && !hasControl.has(b) && index.polities.has(b)) {
					inScope.add(b);
					const w = weight.get(a)!;
					addWeight(b, w.indexOf(Math.max(...w)), 1);
				}
			}
		}
	}
	const groupOf = (pid: string) => {
		const w = weight.get(pid)!;
		return w.indexOf(Math.max(...w));
	};

	// --- links ---
	const links: LineageLink[] = [];
	const linked = new Set<string>();
	for (const t of index.ds.transitions) {
		const at = mid(t.date.earliest, t.date.latest);
		const flows = t.flows.filter((f) => inScope.has(f.source) && inScope.has(f.target));
		for (const f of flows) {
			links.push({ kind: 'flow', source: f.source, target: f.target, at, transition: t, flow: f });
			linked.add(`${f.source}>${f.target}`).add(`${f.target}>${f.source}`);
		}
		if (!t.flows.length) {
			// personal unions etc.: no territory moves, but the parties are tied
			const parts = t.participants.map((p) => p.polity).filter((p) => inScope.has(p));
			for (let i = 1; i < parts.length; i++) {
				links.push({ kind: 'bond', source: parts[0], target: parts[i], at, transition: t });
			}
		}
	}
	for (const c of index.ds.continuity) {
		if (!inScope.has(c.source) || !inScope.has(c.target) || linked.has(`${c.source}>${c.target}`)) continue;
		const a = index.polities.get(c.source)!;
		links.push({ kind: 'continuity', source: c.source, target: c.target, at: a.end?.latest ?? OPEN_END });
	}
	for (const pid of inScope) {
		const p = index.polities.get(pid)!;
		for (const m of p.member_of) {
			if (!inScope.has(m.parent)) continue;
			const parent = index.polities.get(m.parent)!;
			const at = Math.max(m.start?.latest ?? p.start.latest, p.start.latest, parent.start.latest);
			links.push({ kind: 'member', source: pid, target: m.parent, at });
		}
	}

	// --- strands and row chaining ---
	const strands = new Map<string, Strand>();
	const polities = [...inScope]
		.map((id) => index.polities.get(id)!)
		.sort((a, b) => a.start.earliest - b.start.earliest || b.importance.effective - a.importance.effective);
	const rowEnd: number[] = [];
	const rowGroup: number[] = [];
	const rowStrands: Strand[][] = [];
	for (const p of polities) {
		const s: Strand = {
			polity: p,
			row: -1,
			start: p.start.earliest,
			startCore: p.start.latest,
			end: p.end?.latest ?? OPEN_END,
			endCore: p.end?.earliest ?? OPEN_END
		};
		const g = groupOf(p.id);
		// predecessors that end into this polity and whose row is free again
		const preds = links
			.filter(
				(l) =>
					l.target === p.id &&
					((l.kind === 'flow' && !l.flow!.partial) || l.kind === 'continuity') &&
					strands.has(l.source)
			)
			.map((l) => strands.get(l.source)!)
			.filter((a) => rowGroup[a.row] === g && rowEnd[a.row] <= s.startCore + CHAIN_GAP)
			.sort((a, b) => b.polity.importance.effective - a.polity.importance.effective);
		if (preds.length) {
			s.row = preds[0].row;
		} else {
			s.row = rowEnd.length;
			rowGroup.push(g);
			rowStrands.push([]);
			rowEnd.push(0);
		}
		rowEnd[s.row] = s.end;
		rowStrands[s.row].push(s);
		strands.set(p.id, s);
	}

	// --- order rows within groups (barycenter sweeps) ---
	const nRows = rowEnd.length;
	const neighbors: { other: number; w: number }[][] = Array.from({ length: nRows }, () => []);
	for (const l of links) {
		const a = strands.get(l.source)?.row;
		const b = strands.get(l.target)?.row;
		if (a === undefined || b === undefined || a === b) continue;
		const w = l.kind === 'member' ? 3 : l.kind === 'bond' ? 0.5 : 1;
		neighbors[a].push({ other: b, w });
		neighbors[b].push({ other: a, w });
	}
	const firstStart = (r: number) => rowStrands[r][0].start;
	let order = [...Array(nRows).keys()].sort(
		(a, b) => rowGroup[a] - rowGroup[b] || firstStart(a) - firstStart(b)
	);
	for (let iter = 0; iter < 12; iter++) {
		const pos = new Map(order.map((r, i) => [r, i]));
		const key = new Map<number, number>();
		for (const r of order) {
			const ns = neighbors[r].filter((n) => rowGroup[n.other] === rowGroup[r]);
			const wsum = ns.reduce((s, n) => s + n.w, 0);
			const bary = wsum ? ns.reduce((s, n) => s + n.w * pos.get(n.other)!, 0) / wsum : pos.get(r)!;
			key.set(r, 0.5 * pos.get(r)! + 0.5 * bary);
		}
		order = [...order].sort((a, b) => rowGroup[a] - rowGroup[b] || key.get(a)! - key.get(b)!);
	}

	// --- vertical positions ---
	const rows: LineageRow[] = [];
	const groups: LineageGroup[] = [];
	let y = 0;
	let current = -1;
	for (const r of order) {
		if (rowGroup[r] !== current) {
			if (groups.length) groups.at(-1)!.height = y - groups.at(-1)!.y;
			current = rowGroup[r];
			groups.push({ name: groupNames[current] ?? '', y, height: 0 });
			y += GROUP_HEAD;
		}
		rows.push({
			index: r,
			group: current,
			y: y + STRAND_ROW / 2 + 4,
			strands: rowStrands[r],
			label: rowStrands[r].map((s) => s.polity.name).join(' → ')
		});
		y += STRAND_ROW;
	}
	if (groups.length) groups.at(-1)!.height = y - groups.at(-1)!.y;
	// make strand.row refer to the displayed row position
	const displayed = new Map(rows.map((r, i) => [r.index, i]));
	for (const s of strands.values()) s.row = displayed.get(s.row)!;

	return { rows, strands, links, groups, height: y + 8 };
}
