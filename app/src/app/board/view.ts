// The board's view state, pure: the four semantic zoom levels, the URL codec (`z`, `at`, `p`) and the
// transforms that put a node at the centre of the viewport.

import { UNIT } from './layout';

export type Level = 'decade' | 'stop' | 'record' | 'track';
export const LEVELS: Level[] = ['decade', 'stop', 'record', 'track'];
/** The scale each level is authored at. A cell's template is laid out at K[level] and follows the scale between. */
export const K: Record<Level, number> = { decade: 1, stop: 3, record: 5, track: 7 };
export const SCALE_EXTENT: [number, number] = [0.3, 9];

/** The level a scale falls in: half way between the authored scales. */
export const levelOf = (k: number): Level => (k < 2 ? 'decade' : k < 4 ? 'stop' : k < 6 ? 'record' : 'track');

export interface Transform { x: number; y: number; k: number }
export interface Box { x: number; y: number; w: number; h: number }

export interface View { z: Level; at: string | null; p: string[] }

export const isLevel = (z: unknown): z is Level => LEVELS.includes(z as Level);

export function parseView(q: { z?: string | null; at?: string | null; p?: string | null }): View {
  return { z: isLevel(q.z) ? q.z : 'decade', at: q.at || null, p: q.p ? q.p.split(',').filter(Boolean) : [] };
}

/** The query of a view: `z` and `at` always, `p` only with panes. */
export function viewQuery(v: View): Record<string, string | null> {
  return { z: v.z, at: v.at, p: v.p.length ? v.p.join(',') : null };
}

/** `at` names a record, or a track as `<record>:<track>` (a colon survives the query encoding), or an era, or `intro`. */
export const atOf = (record: string, track?: string | null): string => (track ? `${record}:${track}` : record);
export const splitAt = (at: string | null): { record: string | null; track: string | null } => {
  if (!at) return { record: null, track: null };
  const i = at.indexOf(':');
  return i < 0 ? { record: at, track: null } : { record: at.slice(0, i), track: at.slice(i + 1) };
};

/** The transform that puts a board point (in units) at the viewport centre, at scale k. */
export function centreOn(px: number, py: number, k: number, vw: number, vh: number): Transform {
  return { x: vw / 2 - px * UNIT * k, y: vh / 2 - py * UNIT * k, k };
}

/** The board point (in units) under the viewport centre. */
export function centreOf(t: Transform, vw: number, vh: number): { x: number; y: number } {
  return { x: (vw / 2 - t.x) / (UNIT * t.k), y: (vh / 2 - t.y) / (UNIT * t.k) };
}

/** The point to centre for a node at a level, given the viewport height in units at that level: the cell's centre, or
 * its top when the cell is taller than the viewport; at the stop level a classic shows with its cousin under it. */
export function focusPoint(n: Box & { row?: number }, z: Level, vh = Infinity): { x: number; y: number } {
  const x = n.x + n.w / 2, want = z === 'stop' && n.row === 0 ? n.h / 2 + 0.55 : n.h / 2;
  return { x, y: n.y + Math.min(want, vh / 2 - 0.03) };
}

/** The scale that fits a board of w × h units in a viewport, within [lo, 1]. */
export function fitScale(w: number, h: number, vw: number, vh: number, lo = SCALE_EXTENT[0]): number {
  return Math.max(lo, Math.min(1, vw / (w * UNIT), vh / (h * UNIT)));
}
