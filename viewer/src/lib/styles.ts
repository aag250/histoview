import type { Relation } from './types/dataset';

/** How each control relation is drawn (FR-V6); shared by the timeline and legend. */
export const REL_STYLE: Record<Relation, { fill: number; overlay?: string; dash?: string; label: string }> = {
	direct: { fill: 0.88, label: 'Direct rule' },
	vassal: { fill: 0.6, overlay: 'hatch', label: 'Vassal' },
	protectorate: { fill: 0.5, overlay: 'hatch', label: 'Protectorate' },
	personal_union: { fill: 0.32, dash: '2 2', label: 'Personal union' },
	occupied: { fill: 0.6, overlay: 'cross', label: 'Military occupation' },
	contested: { fill: 0.45, overlay: 'dots', dash: '5 3', label: 'Contested' },
	claimed: { fill: 0.0, dash: '4 3', label: 'Claimed only' },
	nominal: { fill: 0.16, dash: '1 2', label: 'Nominal suzerainty' }
};
