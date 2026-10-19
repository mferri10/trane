// The board's view state, pure: the URL codec (`at`, `k`, `open`, `on`, `p`) and the transforms that put a node at
// the centre of the viewport or fit a box in it. Zoom is geometric: one scale, no levels.

import { UNIT, type Action, type Box } from './layout';

export const SCALE_EXTENT: [number, number] = [0.15, 8];
/** A tap never fits a node above this scale. */
export const FIT_MAX = 4;
export const ACTIONS: Action[] = ['tracks', 'sources'];

export interface Transform { x: number; y: number; k: number }
export interface Open { node: string; action: Action }
export interface View { at: string | null; k: number | null; open: Open[]; on: string[]; p: string[] }

export const isAction = (a: unknown): a is Action => ACTIONS.includes(a as Action);

/** `open` is `<node>:<action>,…`; the node may hold a colon itself, so the action is the last segment. */
export function parseOpen(s: string | null | undefined): Open[] {
  return (s || '').split(',').filter(Boolean).map((x) => {
    const i = x.lastIndexOf(':');
    return { node: x.slice(0, i), action: x.slice(i + 1) };
  }).filter((o): o is Open => !!o.node && isAction(o.action));
}
export const formatOpen = (open: Open[]): string | null => (open.length ? open.map((o) => `${o.node}:${o.action}`).join(',') : null);

export function parseView(q: { at?: string | null; k?: string | null; open?: string | null; on?: string | null; p?: string | null }): View {
  const k = q.k ? Number(q.k) : NaN;
  return {
    at: q.at || null,
    k: Number.isFinite(k) && k > 0 ? k : null,
    open: parseOpen(q.open),
    on: (q.on || '').split(',').filter(Boolean),
    p: q.p ? q.p.split(',').filter(Boolean) : [],
  };
}

/** The query of a view: `at` always, the rest only when set. */
export function viewQuery(v: View): Record<string, string | null> {
  return { at: v.at, k: v.k != null ? fmtK(v.k) : null, open: formatOpen(v.open), on: v.on.length ? v.on.join(',') : null, p: v.p.length ? v.p.join(',') : null };
}

export const fmtK = (k: number): string => (Math.round(k * 100) / 100).toString();

/** `at` names a node, or a track as `<record>:<track>` (a colon survives the query encoding), or an era, or `intro`. */
export const atOf = (record: string, track?: string | null): string => (track ? `${record}:${track}` : record);
export const splitAt = (at: string | null): { record: string | null; track: string | null } => {
  if (!at) return { record: null, track: null };
  const i = at.indexOf(':');
  return i < 0 ? { record: at, track: null } : { record: at.slice(0, i), track: at.slice(i + 1) };
};

/** Toggle one branch in the open list. */
export function toggleOpen(open: Open[], node: string, action: Action): Open[] {
  const has = open.some((o) => o.node === node && o.action === action);
  return has ? open.filter((o) => !(o.node === node && o.action === action)) : [...open, { node, action }];
}

/** The transform that puts a board point (in units) at the viewport centre, at scale k. */
export function centreOn(px: number, py: number, k: number, vw: number, vh: number): Transform {
  return { x: vw / 2 - px * UNIT * k, y: vh / 2 - py * UNIT * k, k };
}

/** The board point (in units) under the viewport centre. */
export function centreOf(t: Transform, vw: number, vh: number): { x: number; y: number } {
  return { x: (vw / 2 - t.x) / (UNIT * t.k), y: (vh / 2 - t.y) / (UNIT * t.k) };
}

/** The scale that fits a board of w × h units in a viewport, within [lo, hi]. */
export function fitScale(w: number, h: number, vw: number, vh: number, lo = SCALE_EXTENT[0], hi = 1): number {
  return Math.max(lo, Math.min(hi, vw / (w * UNIT), vh / (h * UNIT)));
}

/** The transform that fits a box, padded, in the viewport, no closer than `hi`. */
export function fitTransform(b: Box, vw: number, vh: number, pad = 0.25, hi = FIT_MAX): Transform {
  const k = fitScale(b.w + 2 * pad, b.h + 2 * pad, vw, vh, SCALE_EXTENT[0], hi);
  return centreOn(b.x + b.w / 2, b.y + b.h / 2, k, vw, vh);
}
