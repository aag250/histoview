// Julian Day Number helpers. Mirrors pipeline/histoview/dates.py: dates before
// 1582-10-15 are shown in the Julian calendar, later ones in the Gregorian.

export const GREGORIAN_START_JDN = 2299161;
export const DAYS_PER_YEAR = 365.2425;
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

const fdiv = (a: number, b: number) => Math.floor(a / b);

export function gregorianToJdn(y: number, m: number, d: number): number {
	const a = fdiv(14 - m, 12);
	const yy = y + 4800 - a;
	const mm = m + 12 * a - 3;
	return d + fdiv(153 * mm + 2, 5) + 365 * yy + fdiv(yy, 4) - fdiv(yy, 100) + fdiv(yy, 400) - 32045;
}

export function julianToJdn(y: number, m: number, d: number): number {
	const a = fdiv(14 - m, 12);
	const yy = y + 4800 - a;
	const mm = m + 12 * a - 3;
	return d + fdiv(153 * mm + 2, 5) + 365 * yy + fdiv(yy, 4) - 32083;
}

export function civilToJdn(y: number, m: number, d: number): number {
	const g = gregorianToJdn(y, m, d);
	return g >= GREGORIAN_START_JDN ? g : julianToJdn(y, m, d);
}

export function jdnToCivil(jdn: number): [number, number, number] {
	const j = Math.floor(jdn);
	let c: number;
	let yearBase: number;
	if (j >= GREGORIAN_START_JDN) {
		const a = j + 32044;
		const b = fdiv(4 * a + 3, 146097);
		c = a - fdiv(146097 * b, 4);
		yearBase = 100 * b;
	} else {
		c = j + 32082;
		yearBase = 0;
	}
	const d = fdiv(4 * c + 3, 1461);
	const e = c - fdiv(1461 * d, 4);
	const m = fdiv(5 * e + 2, 153);
	return [yearBase + d - 4800 + fdiv(m, 10), m + 3 - 12 * fdiv(m, 10), e - fdiv(153 * m + 2, 5) + 1];
}

/** Astronomical year (1 BCE = 0) to display text. */
export function formatYear(y: number): string {
	return y <= 0 ? `${1 - y} BCE` : `${y}`;
}

export const yearStart = (y: number) => civilToJdn(y, 1, 1);

export function jdnToDecimalYear(j: number): number {
	return (j - 1721058) / DAYS_PER_YEAR;
}

/** Format a JDN at a resolution suited to the visible span (in days). */
export function formatJdn(j: number, spanDays: number): string {
	const [y, m, d] = jdnToCivil(j);
	if (spanDays < 120) return `${d} ${MONTHS[m - 1]} ${formatYear(y)}`;
	if (spanDays < 3 * 365) return `${MONTHS[m - 1]} ${formatYear(y)}`;
	return formatYear(y);
}

export interface Tick {
	jdn: number;
	label: string;
	major: boolean;
}

const YEAR_STEPS = [1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000];

/** Axis ticks for the domain [t0, t1] with roughly `target` labelled ticks. */
export function ticks(t0: number, t1: number, target: number): Tick[] {
	const span = t1 - t0;
	const out: Tick[] = [];
	const years = span / DAYS_PER_YEAR;
	if (years / target >= 1) {
		const step = YEAR_STEPS.find((s) => years / s <= target) ?? 1000;
		const majorStep = step * (step === 25 || step === 250 ? 4 : step >= 5 && String(step)[0] === '5' ? 2 : 5);
		const [y0] = jdnToCivil(t0);
		const [y1] = jdnToCivil(t1);
		// v is a round historical year (negative = BCE, so -3000 = 3000 BCE); there is
		// no year 0, so the tick for v = 0 sits on 1 CE
		for (let v = Math.floor(y0 / step) * step; v <= y1 + step; v += step) {
			const astro = v < 0 ? v + 1 : Math.max(v, 1);
			const j = yearStart(astro);
			if (j < t0 || j > t1) continue;
			const label = v < 0 ? `${-v} BCE` : v === 0 ? '1 CE' : `${v}`;
			out.push({ jdn: j, label, major: v % majorStep === 0 });
		}
		return out;
	}
	if (span / 30 > target / 3) {
		const monthsTotal = span / 30.44;
		const step = [1, 2, 3, 6].find((s) => monthsTotal / s <= target) ?? 6;
		let [y, m] = jdnToCivil(t0);
		m = Math.floor((m - 1) / step) * step + 1;
		for (let i = 0; i < 400; i++) {
			const j = civilToJdn(y, m, 1);
			if (j > t1) break;
			if (j >= t0) out.push({ jdn: j, label: m === 1 ? formatYear(y) : `${MONTHS[m - 1]} ${y}`, major: m === 1 });
			m += step;
			if (m > 12) {
				m -= 12;
				y += 1;
			}
		}
		return out;
	}
	const step = [1, 2, 5, 7, 14].find((s) => span / s <= target) ?? 14;
	for (let j = Math.ceil(t0 / step) * step; j <= t1; j += step) {
		const [y, m, d] = jdnToCivil(j);
		out.push({ jdn: j, label: `${d} ${MONTHS[m - 1]} ${y}`, major: d === 1 });
	}
	return out;
}
