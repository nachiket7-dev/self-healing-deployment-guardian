import type { PointerEvent } from "react";

/** Called with the window in focus, or null when there is none any more. */
export type OnFocus = (window: number | null) => void;

/** The window whose point is nearest on a chart. Null over the axis labels. */
export function pointAt(x: number, { left, right, count }: { left: number; right: number; count: number }): number | null {
  const step = (right - left) / Math.max(1, count - 1);
  const i = Math.round((x - left) / step);
  return x < left - Math.max(12, step / 2) ? null : Math.max(0, Math.min(count - 1, i));
}

/** The cell of the strip under `x`. */
export function cellAt(x: number, width: number, count: number): number | null {
  return x < 0 || x > width ? null : Math.min(count - 1, Math.floor((x / width) * count));
}

/** A mouse lets go of a window when it leaves. A finger always leaves, so a tapped window stays marked. */
const leave = (onFocus: OnFocus) => (e: PointerEvent) => {
  if (e.pointerType !== "touch") onFocus(null);
};

/**
 * For something that stands for one window: a table row, a timeline entry. It waits for a move or a tap, not for
 * "enter": entries come and go during a replay, and one that slides under a resting mouse must not take the marker.
 */
export function focusOn(window: number, onFocus?: OnFocus) {
  if (!onFocus) return {};
  const take = () => onFocus(window);
  return { onPointerMove: take, onPointerDown: take, onPointerLeave: leave(onFocus) };
}

/** For something that shows every window: a chart, the strip. A finger can also be dragged along it. */
export function focusAlong(at: (x: number, width: number) => number | null, onFocus?: OnFocus) {
  if (!onFocus) return {};
  const follow = (e: PointerEvent) => {
    const box = e.currentTarget.getBoundingClientRect();
    onFocus(at(e.clientX - box.left, box.width));
  };
  return { onPointerMove: follow, onPointerDown: follow, onPointerLeave: leave(onFocus) };
}
