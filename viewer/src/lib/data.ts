import type {
	Control,
	Dataset,
	HistoryRecord,
	Polity,
	Region,
	Source,
	Tile,
	Transition
} from './types/dataset';

export const CONTRACT_MAJOR = '0.';

/** Lookup tables over the dataset. Built once after loading. */
export class Index {
	readonly ds: Dataset;
	readonly regions = new Map<string, Region>();
	readonly polities = new Map<string, Polity>();
	readonly sources = new Map<string, Source>();
	readonly records = new Map<string, HistoryRecord>();
	readonly transitions = new Map<string, Transition>();
	readonly control = new Map<string, Control>();
	readonly categoryColor = new Map<string, string>();
	/** region id -> itself and all descendants */
	readonly subtree = new Map<string, Set<string>>();
	/** record ids by the exact region they are tagged with */
	readonly recordsByRegion = new Map<string, HistoryRecord[]>();
	readonly controlByRegion = new Map<string, Control[]>();
	readonly transitionsByRegion = new Map<string, Transition[]>();
	/** record id -> records that link to it (part_of etc.) */
	readonly backlinks = new Map<string, { type: string; source: string }[]>();

	constructor(ds: Dataset) {
		if (!ds.contract?.startsWith(CONTRACT_MAJOR)) {
			throw new Error(`Unsupported data contract ${ds.contract}; viewer expects ${CONTRACT_MAJOR}x`);
		}
		this.ds = ds;
		for (const r of ds.regions) this.regions.set(r.id, r);
		for (const p of ds.polities) this.polities.set(p.id, p);
		for (const s of ds.sources) this.sources.set(s.id, s);
		for (const c of ds.categories) this.categoryColor.set(c.id, c.color);
		for (const t of ds.transitions) {
			this.transitions.set(t.id, t);
			for (const r of t.regions) push(this.transitionsByRegion, r, t);
		}
		for (const c of ds.control) {
			this.control.set(c.id, c);
			push(this.controlByRegion, c.region, c);
		}
		this.addRecords(ds.records);
		const collect = (id: string): Set<string> => {
			const s = new Set([id]);
			for (const c of this.regions.get(id)?.children ?? []) for (const x of collect(c)) s.add(x);
			return s;
		};
		for (const r of ds.regions) this.subtree.set(r.id, collect(r.id));
	}

	/** Merge records (and their sources) from a tile; records already known are skipped. */
	addTile(tile: Tile) {
		for (const s of tile.sources) if (!this.sources.has(s.id)) this.sources.set(s.id, s);
		this.addRecords(tile.records);
	}

	private addRecords(records: HistoryRecord[]) {
		for (const r of records) {
			if (this.records.has(r.id)) continue;
			this.records.set(r.id, r);
			for (const reg of r.regions) push(this.recordsByRegion, reg, r);
			for (const rel of r.relations) push(this.backlinks, rel.target, { type: rel.type, source: r.id });
		}
	}

	/** Ancestors from the root down to (excluding) the region. */
	ancestors(id: string): string[] {
		const out: string[] = [];
		let cur = this.regions.get(id)?.parent;
		while (cur) {
			out.unshift(cur);
			cur = this.regions.get(cur)?.parent;
		}
		return out;
	}

	isLeaf(id: string): boolean {
		return (this.regions.get(id)?.children.length ?? 0) === 0;
	}

	/** Name of a polity at a given date (FR-D6: names change over time). */
	polityName(id: string, jdn?: number): string {
		const p = this.polities.get(id);
		if (!p) return id;
		if (jdn !== undefined) {
			for (const n of p.names) {
				const ok =
					(!n.start || n.start.earliest <= jdn) && (!n.end || jdn <= n.end.latest);
				if (ok) return n.value;
			}
		}
		return p.name;
	}

	/** Composite polities this polity belongs to at a date. */
	memberOf(id: string, jdn: number): string[] {
		const p = this.polities.get(id);
		if (!p) return [];
		return p.member_of
			.filter((m) => (!m.start || m.start.earliest <= jdn) && (!m.end || jdn <= m.end.latest))
			.map((m) => m.parent);
	}
}

function push<K, V>(m: Map<K, V[]>, k: K, v: V) {
	const arr = m.get(k);
	if (arr) arr.push(v);
	else m.set(k, [v]);
}

export async function loadIndex(fetchFn: typeof fetch, url: string): Promise<Index> {
	const res = await fetchFn(url);
	if (!res.ok) throw new Error(`Could not load data (${res.status}). Run "npm run data".`);
	return new Index((await res.json()) as Dataset);
}
