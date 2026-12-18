/** Approximate share as text: "~40%", "<1%". */
export function pct(share: number): string {
	return share < 0.01 ? '<1%' : `~${Math.round(share * 100)}%`;
}
