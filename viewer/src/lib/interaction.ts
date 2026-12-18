// Pan, zoom, cursor and keyboard handling shared by the lane and lineage views.

import type { AppState } from './state.svelte.ts';

export interface TimeView {
	width: () => number;
	invert: (x: number) => number;
	svg: () => SVGSVGElement | undefined;
}

export function createInteraction(app: AppState, view: TimeView) {
	let drag: { x: number; domain: [number, number]; moved: boolean } | null = null;
	const span = () => app.domain[1] - app.domain[0];

	function localX(e: PointerEvent | WheelEvent) {
		const r = view.svg()!.getBoundingClientRect();
		return e.clientX - r.left;
	}

	function onPointerDown(e: PointerEvent) {
		if (e.button !== 0) return;
		drag = { x: e.clientX, domain: [...app.domain] as [number, number], moved: false };
	}

	function onPointerMove(e: PointerEvent) {
		if (drag) {
			const dx = e.clientX - drag.x;
			if (!drag.moved && Math.abs(dx) > 3) {
				drag.moved = true;
				// capture only once dragging, so plain clicks still reach items
				(e.currentTarget as Element).setPointerCapture(e.pointerId);
			}
			if (drag.moved) {
				const days = (-dx * (drag.domain[1] - drag.domain[0])) / view.width();
				app.domain = [drag.domain[0] + days, drag.domain[1] + days];
			}
		}
		if (!app.pinned) app.cursor = view.invert(localX(e));
	}

	function onPointerUp(e: PointerEvent) {
		const wasDrag = drag?.moved;
		drag = null;
		if (wasDrag) return;
		// click on empty space: pin/unpin the cursor
		if ((e.target as Element).closest('[data-item]')) return;
		app.pinned = !app.pinned;
		app.cursor = view.invert(localX(e));
	}

	function onPointerLeave() {
		if (!app.pinned && !drag) app.cursor = null;
	}

	/** Svelte action: wheel zooms around the pointer, horizontal wheel pans. */
	function wheel(node: SVGSVGElement) {
		const handler = (e: WheelEvent) => {
			if (e.shiftKey) return; // let the page scroll vertically
			e.preventDefault();
			const unit = e.deltaMode === 1 ? 33 : e.deltaMode === 2 ? 400 : 1;
			const dx = e.deltaX * unit;
			const dy = e.deltaY * unit;
			if (Math.abs(dx) > Math.abs(dy)) app.pan((dx * span()) / view.width());
			else app.zoom(Math.exp(dy * 0.0016), view.invert(localX(e)));
		};
		node.addEventListener('wheel', handler, { passive: false });
		return { destroy: () => node.removeEventListener('wheel', handler) };
	}

	/** Keyboard navigation (NFR6). */
	function onKey(e: KeyboardEvent) {
		if ((e.target as HTMLElement).closest('input, select, button')) return;
		const center = (app.domain[0] + app.domain[1]) / 2;
		const step = e.shiftKey ? 0.5 : 0.12;
		switch (e.key) {
			case 'ArrowLeft':
				app.pan(-span() * step);
				break;
			case 'ArrowRight':
				app.pan(span() * step);
				break;
			case '+':
			case '=':
				app.zoom(0.8, app.cursor ?? center);
				break;
			case '-':
			case '_':
				app.zoom(1.25, app.cursor ?? center);
				break;
			case 'Escape':
				if (app.selected) app.selected = null;
				else app.pinned = false;
				break;
			default:
				return;
		}
		e.preventDefault();
	}

	return { onPointerDown, onPointerMove, onPointerUp, onPointerLeave, wheel, onKey };
}
