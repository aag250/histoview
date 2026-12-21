import { SvelteSet } from 'svelte/reactivity';
import { civilToJdn, jdnToCivil } from './dates';

export type SelKind = 'record' | 'control' | 'transition' | 'polity';
export interface Selection {
	kind: SelKind;
	id: string;
}

export interface ViewConfig {
	name: string;
	lanes: string[];
	expanded: string[];
	domain: [number, number]; // JDN
	categories?: string[]; // undefined = all
	detail?: number;
}

const yr = (y: number) => civilToJdn(y, 1, 1);

export const PRESETS: ViewConfig[] = [
	{
		name: 'The world by continent, 3400 BCE–1980',
		lanes: ['europe', 'asia', 'africa', 'americas', 'oceania'],
		expanded: [],
		domain: [yr(-3500), yr(1990)]
	},
	{
		name: 'Ancient Near East, 3400–300 BCE',
		lanes: ['iq', 'eg', 'ir', 'sy', 'tr', 'il'],
		expanded: [],
		domain: [yr(-3450), yr(-250)]
	},
	{
		name: 'Mediterranean, 800 BCE–800 CE',
		lanes: ['it', 'gr', 'tr', 'eg', 'tn', 'es', 'fr'],
		expanded: [],
		domain: [yr(-850), yr(850)]
	},
	{
		name: 'Western Europe vs the Andes, 1450–1650',
		lanes: ['fr', 'es', 'pt', 'gb', 'pe', 'bo', 'ec', 'cl'],
		expanded: [],
		domain: [yr(1450), yr(1650)]
	},
	{
		name: 'Poland–Lithuania, 1300–1800',
		lanes: ['pl', 'lt', 'by'],
		expanded: [],
		domain: [yr(1300), yr(1800)]
	},
	{
		name: 'Ming → Qing next to the Commonwealth, 1600–1700',
		lanes: ['cn', 'pl', 'lt', 'by'],
		expanded: [],
		domain: [yr(1600), yr(1700)]
	},
	{
		name: 'East and South Asia, 500–1900',
		lanes: ['cn', 'jp', 'kr', 'in', 'vn', 'mn'],
		expanded: [],
		domain: [yr(450), yr(1950)]
	},
	{
		name: 'The Americas, 1400–1980',
		lanes: ['mx', 'us', 'pe', 'br', 'ar', 'cu'],
		expanded: [],
		domain: [yr(1380), yr(1990)]
	},
	{
		name: 'Twentieth century, 1900–1980',
		lanes: ['europe', 'asia', 'africa', 'americas'],
		expanded: ['europe'],
		domain: [yr(1895), yr(1985)]
	}
];

const VIEWS_KEY = 'histoview.views.v1';

export class AppState {
	lanes = $state<string[]>([]);
	expanded = new SvelteSet<string>();
	domain = $state<[number, number]>([yr(1300), yr(1800)]);
	categories = new SvelteSet<string>();
	allCategories: string[] = [];
	detail = $state(0); // level-of-detail offset; positive shows more
	showDerived = $state(false); // control rows computed from geometry (FR-P10)
	view = $state<'lanes' | 'lineage'>('lanes'); // FR-V19
	showImported = $state(false); // unreviewed records imported from Wikidata
	cursor = $state<number | null>(null);
	pinned = $state(false);
	selected = $state<Selection | null>(null);
	hovered = $state<Selection | null>(null);
	savedViews = $state<ViewConfig[]>([]);

	init(allCategories: string[]) {
		this.allCategories = allCategories;
		this.apply(PRESETS[0]);
		try {
			this.savedViews = JSON.parse(localStorage.getItem(VIEWS_KEY) ?? '[]');
		} catch {
			this.savedViews = [];
		}
	}

	apply(v: ViewConfig) {
		this.lanes = [...v.lanes];
		this.expanded.clear();
		for (const e of v.expanded) this.expanded.add(e);
		this.domain = [...v.domain];
		this.categories.clear();
		for (const c of v.categories ?? this.allCategories) this.categories.add(c);
		this.detail = v.detail ?? 0;
	}

	snapshot(name: string): ViewConfig {
		const cats = [...this.categories];
		return {
			name,
			lanes: [...this.lanes],
			expanded: [...this.expanded],
			domain: [Math.round(this.domain[0]), Math.round(this.domain[1])],
			categories: cats.length === this.allCategories.length ? undefined : cats,
			detail: this.detail || undefined
		};
	}

	saveView(name: string) {
		this.savedViews = [...this.savedViews.filter((v) => v.name !== name), this.snapshot(name)];
		localStorage.setItem(VIEWS_KEY, JSON.stringify(this.savedViews));
	}

	deleteView(name: string) {
		this.savedViews = this.savedViews.filter((v) => v.name !== name);
		localStorage.setItem(VIEWS_KEY, JSON.stringify(this.savedViews));
	}

	// --- lanes (FR-V3, FR-V4) ---
	toggleExpanded(id: string) {
		if (this.expanded.has(id)) this.expanded.delete(id);
		else this.expanded.add(id);
	}

	addLane(id: string) {
		if (!this.lanes.includes(id)) this.lanes = [...this.lanes, id];
	}

	removeLane(id: string) {
		this.lanes = this.lanes.filter((l) => l !== id);
	}

	moveLane(id: string, delta: number) {
		const i = this.lanes.indexOf(id);
		const j = i + delta;
		if (i < 0 || j < 0 || j >= this.lanes.length) return;
		const next = [...this.lanes];
		[next[i], next[j]] = [next[j], next[i]];
		this.lanes = next;
	}

	// --- time navigation (FR-V7) ---
	zoom(factor: number, anchor: number) {
		const [t0, t1] = this.domain;
		let n0 = anchor - (anchor - t0) * factor;
		let n1 = anchor + (t1 - anchor) * factor;
		const span = n1 - n0;
		const MIN = 20; // days
		const MAX = 6000 * 365.25;
		if (span < MIN) {
			n0 = anchor - MIN / 2;
			n1 = anchor + MIN / 2;
		} else if (span > MAX) return;
		this.domain = [n0, n1];
	}

	pan(days: number) {
		this.domain = [this.domain[0] + days, this.domain[1] + days];
	}

	focus(start: number, end: number) {
		const span = Math.max(end - start, 365 * 4);
		const pad = span * 0.6;
		this.domain = [start - pad, end + pad];
	}

	// --- URL state (FR-V18) ---
	toQuery(): string {
		const p = new URLSearchParams();
		p.set('l', this.lanes.join(','));
		if (this.expanded.size) p.set('x', [...this.expanded].join(','));
		p.set('t', this.domain.map((j) => fmtUrlDate(j)).join(','));
		if (this.categories.size !== this.allCategories.length) p.set('c', [...this.categories].join(','));
		if (this.detail) p.set('d', String(this.detail));
		if (this.showDerived) p.set('g', '1');
		if (this.view === 'lineage') p.set('v', 'lineage');
		if (this.showImported) p.set('w', '1');
		if (this.selected) p.set('s', `${this.selected.kind}:${this.selected.id}`);
		return p.toString().replace(/%2C/g, ',').replace(/%3A/g, ':');
	}

	fromQuery(q: string): boolean {
		const p = new URLSearchParams(q);
		this.showImported = p.get('w') === '1';
		if (!p.has('l') && !p.has('t')) return false;
		if (p.has('l')) this.lanes = p.get('l')!.split(',').filter(Boolean);
		this.expanded.clear();
		for (const e of (p.get('x') ?? '').split(',').filter(Boolean)) this.expanded.add(e);
		const t = (p.get('t') ?? '').split(',').map(parseUrlDate);
		if (t.length === 2 && t.every((x) => x !== null) && t[0]! < t[1]!) this.domain = [t[0]!, t[1]!];
		if (p.has('c')) {
			this.categories.clear();
			for (const c of p.get('c')!.split(',').filter(Boolean)) this.categories.add(c);
		}
		this.detail = Number(p.get('d') ?? 0) || 0;
		this.showDerived = p.get('g') === '1';
		this.view = p.get('v') === 'lineage' ? 'lineage' : 'lanes';
		this.showImported = p.get('w') === '1';
		const s = p.get('s');
		if (s && s.includes(':')) {
			const [kind, id] = s.split(':', 2);
			this.selected = { kind: kind as SelKind, id };
		}
		return true;
	}
}

/** Dates in URLs: astronomical year, with month/day when zoomed in. "1530" or "1530-03-01". */
function fmtUrlDate(j: number): string {
	const [y, m, d] = jdnToCivil(j);
	return m === 1 && d === 1 ? `${y}` : `${y}-${String(m).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
}

function parseUrlDate(s: string): number | null {
	const m = /^(-?\d+)(?:-(\d{1,2})-(\d{1,2}))?$/.exec(s.trim());
	if (!m) return null;
	return civilToJdn(Number(m[1]), Number(m[2] ?? 1), Number(m[3] ?? 1));
}
