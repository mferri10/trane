// The board's geometry, pure. Units: one column is 1, one row is ROW. Pixels are UNIT per unit at scale 1.
// Time runs along x in rank order: one column per stop (a classic), in recording order. A gap of years
// between two stops widens the gutter, capped at GAP_CAP columns, and the gutter carries a tick per skipped year.
// Rows: the classic on top, its avant cousin under it with the stop's further answers beside the cousin, and the
// further answers that belong to no stop in a third row, under the stop of their years. The intro is the cell at t = 0.

import type { Era, Thread, Timeline, TimelineRecord } from '../core/types';

export const UNIT = 120;
export const ROW = 1.3;
export const CELL_W = 0.92;
export const CELL_H = 1.2;
export const GAP_CAP = 2;
/** The era bands and their labels sit above the first row. */
export const TOP = -0.6;

export interface Node {
  id: string;
  kind: 'record' | 'intro';
  r: TimelineRecord | null;
  /** The stop (classic id) the node belongs to; the intro has none. */
  stop: string | null;
  row: number;
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface Column { id: string; year: number; x: number; w: number }
export interface Band { era: Era; x: number; w: number; empty: boolean }
export interface Tick { x: number; year: number; label: boolean }
export interface Point { x: number; y: number; node: string; i: number }
export interface Line { thread: Thread; points: Point[] }

export interface Layout {
  nodes: Node[];
  byId: Map<string, Node>;
  columns: Column[];
  bands: Band[];
  ticks: Tick[];
  width: number;
  height: number;
}

/** Extra gutter, in columns, for a gap of `gap` years between two stops. */
export const gutter = (gap: number): number => Math.min(GAP_CAP, Math.max(0, (gap - 1) / 5));

const node = (r: TimelineRecord, stop: string, row: number, x: number): Node =>
  ({ id: r.id, kind: 'record', r, stop, row, x, y: row * ROW, w: CELL_W, h: CELL_H });

export function layout(T: Timeline): Layout {
  const byRecord = new Map(T.records.map((r) => [r.id, r]));
  const classics = T.records.filter((r) => r.role === 'classic');
  const nodes: Node[] = [{ id: 'intro', kind: 'intro', r: null, stop: null, row: 0, x: 0, y: 0, w: CELL_W, h: CELL_H }];
  const columns: Column[] = [];

  // Which rows each stop holds, before any x is known.
  const row1 = new Map<string, TimelineRecord[]>(), row2 = new Map<string, TimelineRecord[]>();
  const placed = new Set<string>();
  for (const c of classics) {
    const r1 = [c.cousin && byRecord.get(c.cousin), ...c.others.map((id) => byRecord.get(id))].filter((r): r is TimelineRecord => !!r && r.id !== c.id);
    row1.set(c.id, r1);
    r1.forEach((r) => placed.add(r.id));
    row2.set(c.id, []);
  }
  // A record that belongs to no stop goes under the last stop recorded up to its year.
  for (const r of T.records) {
    if (r.role === 'classic' || placed.has(r.id) || !classics.length) continue;
    const host = [...classics].reverse().find((c) => c.year <= r.year) ?? classics[0];
    row2.get(host.id)!.push(r);
  }

  let x = 1.3;
  classics.forEach((c, i) => {
    if (i) x += gutter(c.year - classics[i - 1].year);
    const w = Math.max(1, row1.get(c.id)!.length, row2.get(c.id)!.length);
    columns.push({ id: c.id, year: c.year, x, w });
    nodes.push(node(c, c.id, 0, x));
    row1.get(c.id)!.forEach((r, j) => nodes.push(node(r, c.id, 1, x + j)));
    row2.get(c.id)!.forEach((r, j) => nodes.push(node(r, c.id, 2, x + j)));
    x += w;
  });

  // Year ticks in every widened gutter, labelled on the decades.
  const ticks: Tick[] = [];
  columns.forEach((col, i) => {
    if (!i) return;
    const prev = columns[i - 1], gap = col.year - prev.year, right = prev.x + prev.w, g = col.x - right;
    if (g <= 0) return;
    for (let y = prev.year + 1; y < col.year; y++) ticks.push({ x: right + (g * (y - prev.year)) / gap, year: y, label: y % 10 === 0 });
  });

  // Era bands tile the row of stops: each band runs from the middle of the gutter before its first stop to the
  // middle of the gutter after its last. An era with no stop gets a narrow band where it falls.
  const bands: Band[] = [];
  let cursor = columns.length ? columns[0].x - 0.3 : 1;
  T.eras.forEach((era) => {
    const cols = columns.filter((c) => c.year >= era.from && (era.to == null || c.year <= era.to));
    if (!cols.length) { bands.push({ era, x: cursor, w: 0.5, empty: true }); cursor += 0.5; return; }
    const last = cols[cols.length - 1], next = columns[columns.indexOf(last) + 1];
    const right = last.x + last.w, end = next ? right + (next.x - right) / 2 : right + 0.5;
    bands.push({ era, x: cursor, w: Math.max(0.3, end - cursor), empty: false });
    cursor = Math.max(cursor, end);
  });

  const width = Math.max(cursor, ...nodes.map((n) => n.x + n.w)) + 0.5;
  const height = 3 * ROW - TOP;
  return { nodes, byId: new Map(nodes.map((n) => [n.id, n])), columns, bands, ticks, width, height };
}

/** A thread as a line along the top edges of the cells of its clips, in clip order. Consecutive clips on one record share a point. */
export function threadLines(threads: Thread[], L: Layout): Line[] {
  const byAlbum = new Map<string, Node>();
  for (const n of L.nodes) if (n.r?.album) byAlbum.set(n.r.album, n);
  return threads.map((thread) => {
    const points: Point[] = [];
    thread.clips.forEach((c, i) => {
      const n = byAlbum.get(c.album);
      if (!n || points[points.length - 1]?.node === n.id) return;
      points.push({ x: n.x + n.w / 2, y: n.y, node: n.id, i });
    });
    return { thread, points };
  }).filter((l) => l.points.length > 1);
}

/** The node nearest to a board point. At the decade and stop levels only the stops and the intro count. */
export function nearest(L: Layout, x: number, y: number, stopsOnly: boolean): Node | null {
  let best: Node | null = null, bd = Infinity;
  for (const n of L.nodes) {
    if (stopsOnly && n.row !== 0) continue;
    const d = Math.hypot(n.x + n.w / 2 - x, n.y + n.h / 2 - y);
    if (d < bd) { bd = d; best = n; }
  }
  return best;
}
