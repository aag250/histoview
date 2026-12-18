// Record tiles (T1-T3) and the search index (T4).
//
// The index file lists tiles by importance band and time bucket. For the
// current view we need every band whose records can pass the level-of-detail
// threshold, for the buckets overlapping the visible window (plus a margin so
// panning does not show empty space while tiles load).

import type { Index } from './data.ts';
import type { SearchEntry, Tile, TileRef } from './types/dataset';

const MARGIN = 0.5; // of the visible span, on each side

export class TileLoader {
	/** Bumped whenever records are added, so layouts recompute. */
	version = $state(0);
	loading = $state(0);
	search = $state<SearchEntry[]>([]);
	private loaded = new Set<string>();
	private pending = new Map<string, Promise<void>>();
	private byKey = new Map<string, TileRef>();
	private searchById = new Map<string, SearchEntry>();

	constructor(
		private index: Index,
		private base: string,
		private fetchFn: typeof fetch
	) {
		// window.fetch must be called with the window as `this`
		this.fetchFn = fetchFn.bind(globalThis);
		for (const t of index.ds.tiles ?? []) this.byKey.set(t.key, t);
	}

	async loadSearch(): Promise<void> {
		const res = await this.fetchFn(this.base + 'search.json');
		if (!res.ok) return;
		this.search = (await res.json()) as SearchEntry[];
		for (const e of this.search) this.searchById.set(e.id, e);
	}

	/** Tiles needed to show records of importance >= minImportance in [t0, t1]. */
	needed(t0: number, t1: number, minImportance: number): TileRef[] {
		const pad = (t1 - t0) * MARGIN;
		const a = t0 - pad;
		const b = t1 + pad;
		return [...this.byKey.values()].filter(
			(t) => t.max_importance > minImportance && t.end > a && t.start < b
		);
	}

	ensureView(domain: [number, number], minImportance: number): Promise<void> {
		return this.ensure(this.needed(domain[0], domain[1], minImportance).map((t) => t.key));
	}

	/** Make sure a record is loaded (for search results and deep links). */
	async ensureRecord(id: string): Promise<boolean> {
		if (this.index.records.has(id)) return true;
		if (!this.search.length) await this.loadSearch();
		const e = this.searchById.get(id);
		if (!e) return false;
		await this.ensure([e.tile]);
		return this.index.records.has(id);
	}

	async ensure(keys: string[]): Promise<void> {
		const todo = keys.filter((k) => !this.loaded.has(k));
		if (!todo.length) return;
		await Promise.all(todo.map((k) => this.fetchTile(k)));
	}

	private fetchTile(key: string): Promise<void> {
		const existing = this.pending.get(key);
		if (existing) return existing;
		const ref = this.byKey.get(key);
		if (!ref) return Promise.resolve();
		this.loading++;
		const p = this.fetchFn(this.base + ref.path)
			.then((r) => {
				if (!r.ok) throw new Error(`tile ${key}: HTTP ${r.status}`);
				return r.json() as Promise<Tile>;
			})
			.then((tile) => {
				this.index.addTile(tile);
				this.loaded.add(key);
				this.version++;
			})
			.catch((e) => console.error(e))
			.finally(() => {
				this.pending.delete(key);
				this.loading--;
			});
		this.pending.set(key, p);
		return p;
	}
}
