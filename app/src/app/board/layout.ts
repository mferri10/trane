// The board's geometry, pure. Units: UNIT px per unit at scale 1. The board is a grid of stop clusters in recording
// order, read like a page, COLS to a row. A cluster is the classic on top, the pairing on the spine under it, the avant
// cousin under that with the stop's further answers beside the cousin. Era tints run behind the clusters of one era
// in one row. The title strip (the intro) spans the top; the thread shelf stands on the right. An open branch lays
// its children in a column beside the node: the clusters to its right in that row move aside, and a tall branch
// pushes the rows under it down. Lines are edges between node ids; their geometry is read off the nodes at render.

import type { Era, Pairing, Thread, Timeline, TimelineRecord } from '../core/types';

export const UNIT = 120;
export const COLS = 4;
export const NODE_H = 1, PAIR_H = 1, GAP_IN = 0.18;
export const FULL_W = 2.75, COUSIN_W = 1.75, OTHER_W = 1.15, OTHER_GAP = 0.12;
export const CL_GAP_X = 0.55, CL_GAP_Y = 0.75;
/** A cluster's height: the classic, the pairing, the cousin, the two gaps between. */
export const CL_H = NODE_H + GAP_IN + PAIR_H + GAP_IN + NODE_H;
export const MARGIN = 0.4, STRIP_H = 0.9, ERA_LINE = 0.5;
export const SHELF_W = 2.3, SHELF_GAP = 0.5, THREAD_H = 0.82, THREAD_GAP = 0.22;
export const CHILD_W = 2.4, CHILD_H = 0.55, CHILD_GAP = 0.1, BRANCH_GAP = 0.35;
/** The tint runs this far above a row (the era label line) and below it. */
export const BAND_UP = 0.45, BAND_DOWN = 0.17;

export type NodeKind = 'record' | 'pairing' | 'thread' | 'intro' | 'track' | 'source';
export type Action = 'tracks' | 'sources';

/** A child of a branch: a track (`id` = `<record>:<track>`) or a source (`id` = `src:<record>:<i>`). */
export interface Child { id: string; label: string; sub?: string; track?: string; pane?: string }
export interface Branch { node: string; action: Action; items: Child[] }

export interface Node {
  id: string;
  kind: NodeKind;
  x: number; y: number; w: number; h: number;
  /** The record (a record node, or the parent of a child). */
  r: TimelineRecord | null;
  /** The classic whose cluster the node belongs to. */
  stop: string | null;
  /** A further answer: a small node. */
  small: boolean;
  pairing?: Pairing;
  /** The other questions these two records ask, on the pairing node. */
  more?: Pairing[];
  thread?: Thread;
  parent?: string;
  action?: Action;
  item?: Child;
  /** Opacity while a branch opens; 1 at rest. */
  o?: number;
}

export type EdgeKind = 'spine' | 'answer' | 'branch' | 'cross';
export interface Edge { kind: EdgeKind; from: string; to: string; pairings?: Pairing[] }

export interface Cluster { id: string; x: number; y: number; w: number; h: number; row: number; col: number; ids: string[] }
export interface Band { era: Era; x: number; y: number; w: number; h: number; label: string; empty: boolean }
export interface Box { x: number; y: number; w: number; h: number }
export interface Pt { x: number; y: number }
export interface Knot extends Pt { node: string; i: number }
export interface Line { thread: Thread; points: Knot[]; d: string }

export interface Layout {
  nodes: Node[];
  byId: Map<string, Node>;
  /** Record id by album id, for the threads' clips. */
  byAlbum: Map<string, string>;
  clusters: Cluster[];
  edges: Edge[];
  bands: Band[];
  width: number;
  height: number;
}

/** "1959" for a one-year era, else "Swing · 1930–1944"; an open era ends in a dash. */
export function eraLabel(e: Era): string {
  if (e.to === e.from) return e.title;
  return `${e.title} · ${e.from}–${e.to ?? ''}`;
}

export const clusterWidth = (others: number): number => (others ? Math.max(FULL_W, COUSIN_W + others * (OTHER_W + OTHER_GAP)) : FULL_W);

const rec = (r: TimelineRecord, stop: string, x: number, y: number, w: number, small = false): Node =>
  ({ id: r.id, kind: 'record', r, stop, x, y, w, h: NODE_H, small });

export function layout(T: Timeline, open: Branch[] = [], lib: { pairings?: Pairing[]; threads?: Thread[] } = {}): Layout {
  const pairings = lib.pairings || [], threads = lib.threads || [];
  const byRecord = new Map(T.records.map((r) => [r.id, r]));
  const classics = T.records.filter((r) => r.role === 'classic');
  const byAlbum = new Map<string, string>();
  for (const r of T.records) if (r.album) byAlbum.set(r.album, r.id);
  const nodes: Node[] = [], edges: Edge[] = [], clusters: Cluster[] = [];

  // The members of each cluster, before any x is known.
  const members = classics.map((c) => {
    const cousin = c.cousin ? byRecord.get(c.cousin) : null;
    const others = c.others.map((id) => byRecord.get(id)).filter((r): r is TimelineRecord => !!r && r.id !== c.id && r.id !== cousin?.id);
    return { c, cousin: cousin && cousin.id !== c.id ? cousin : null, others, w: clusterWidth(others.length) };
  });
  const colW = Array.from({ length: COLS }, (_, i) => Math.max(0, ...members.filter((_, j) => j % COLS === i).map((m) => m.w)));
  const rows = Math.ceil(members.length / COLS);

  // A branch's column: its items stacked beside the node. Both actions open: the second column stands right of the first.
  const branches = new Map<string, Branch[]>();
  for (const b of open) { if (b.items.length) branches.set(b.node, [...(branches.get(b.node) || []), b]); }
  const branchW = (id: string) => (branches.get(id) || []).length * (BRANCH_GAP + CHILD_W);
  const branchH = (id: string) => Math.max(0, ...(branches.get(id) || []).map((b) => b.items.length * (CHILD_H + CHILD_GAP) - CHILD_GAP));

  // The offset of each node in its cluster and the room each cluster needs, with its branches.
  const inCluster = (m: (typeof members)[number]) => {
    const cousinY = NODE_H + GAP_IN + PAIR_H + GAP_IN, cousinW = m.others.length ? COUSIN_W : FULL_W;
    const at = new Map<string, Box>([[m.c.id, { x: 0, y: 0, w: FULL_W, h: NODE_H }]]);
    if (m.cousin) at.set(m.cousin.id, { x: 0, y: cousinY, w: cousinW, h: NODE_H });
    m.others.forEach((o, i) => at.set(o.id, { x: cousinW + OTHER_GAP + i * (OTHER_W + OTHER_GAP), y: cousinY, w: OTHER_W, h: NODE_H }));
    let right = m.w, bottom = CL_H;
    for (const [id, b] of at) {
      if (!branches.has(id)) continue;
      right = Math.max(right, b.x + b.w + branchW(id));
      bottom = Math.max(bottom, b.y + branchH(id));
    }
    return { at, right, bottom };
  };
  const shapes = members.map(inCluster);
  const rowH = Array.from({ length: rows }, (_, r) => Math.max(CL_H, ...shapes.filter((_, j) => Math.floor(j / COLS) === r).map((s) => s.bottom)));

  const top = MARGIN + STRIP_H + ERA_LINE;
  let gridRight = 0;
  members.forEach((m, j) => {
    const row = Math.floor(j / COLS), col = j % COLS, s = shapes[j];
    let x = MARGIN;
    for (let c = 0; c < col; c++) x += Math.max(colW[c], shapes[row * COLS + c]?.right ?? 0) + CL_GAP_X;
    let y = top;
    for (let r = 0; r < row; r++) y += rowH[r] + CL_GAP_Y;
    clusters.push({ id: m.c.id, x, y, w: colW[col], h: CL_H, row, col, ids: [...s.at.keys()] });
    gridRight = Math.max(gridRight, x + Math.max(colW[col], s.right));
    for (const [id, b] of s.at) nodes.push(rec(byRecord.get(id)!, m.c.id, x + b.x, y + b.y, b.w, b.w === OTHER_W));
    const pairing = m.c.pairing ? pairings.find((p) => p.id === m.c.pairing) : null;
    nodes.push({ id: `pair:${m.c.id}`, kind: 'pairing', r: m.c, stop: m.c.id, x, y: y + NODE_H + GAP_IN, w: FULL_W, h: PAIR_H, small: false, pairing: pairing || undefined, more: [] });
    if (m.cousin) edges.push({ kind: 'spine', from: m.c.id, to: m.cousin.id });
    for (const o of m.others) edges.push({ kind: 'answer', from: m.c.id, to: o.id });
    // The branches: the children in a column beside the node, an elbow each.
    for (const [id, b] of s.at) {
      (branches.get(id) || []).forEach((br, bi) => {
        const cx = x + b.x + b.w + BRANCH_GAP + bi * (BRANCH_GAP + CHILD_W);
        br.items.forEach((item, i) => {
          nodes.push({ id: item.id, kind: br.action === 'tracks' ? 'track' : 'source', r: byRecord.get(id)!, stop: m.c.id, x: cx, y: y + b.y + i * (CHILD_H + CHILD_GAP), w: CHILD_W, h: CHILD_H, small: false, parent: id, action: br.action, item });
          edges.push({ kind: 'branch', from: id, to: item.id });
        });
      });
    }
  });

  // The other questions: a pairing that is no stop's own. Inside a cluster it is a chip on the pairing node; between two
  // clusters it is a dashed line between the two records with a pill per question.
  const stopPairings = new Set(classics.map((c) => c.pairing).filter(Boolean));
  const byIdNow = new Map(nodes.map((n) => [n.id, n]));
  const cross = new Map<string, { from: string; to: string; pairings: Pairing[] }>();
  for (const p of pairings) {
    if (stopPairings.has(p.id) || !p.a || !p.b) continue;
    const a = byAlbum.get(p.a.album), b = byAlbum.get(p.b.album);
    if (!a || !b || a === b) continue;
    const na = byIdNow.get(a)!, nb = byIdNow.get(b)!;
    if (na.stop === nb.stop) { byIdNow.get(`pair:${na.stop}`)!.more!.push(p); continue; }
    const [from, to] = na.x <= nb.x ? [a, b] : [b, a], k = `${from}|${to}`;
    const c = cross.get(k) || { from, to, pairings: [] };
    c.pairings.push(p);
    cross.set(k, c);
  }
  for (const c of cross.values()) edges.push({ kind: 'cross', ...c });

  // The thread shelf, right of the grid.
  const shelfX = gridRight + SHELF_GAP;
  threads.forEach((t, i) => nodes.push({ id: `thread:${t.id}`, kind: 'thread', r: null, stop: null, x: shelfX, y: top + i * (THREAD_H + THREAD_GAP), w: SHELF_W, h: THREAD_H, small: false, thread: t }));
  const width = threads.length ? shelfX + SHELF_W + MARGIN : gridRight + MARGIN;
  const gridBottom = top + rowH.reduce((a, b) => a + b, 0) + Math.max(0, rows - 1) * CL_GAP_Y;
  const shelfBottom = top + threads.length * (THREAD_H + THREAD_GAP);

  // The title strip across the top.
  nodes.unshift({ id: 'intro', kind: 'intro', r: null, stop: null, x: MARGIN, y: MARGIN, w: width - 2 * MARGIN, h: STRIP_H, small: false });

  // Era tints: one run per row of consecutive clusters of one era, labelled on the era line. An era with no stop is a
  // label alone under the grid.
  const bands: Band[] = [];
  const eraOf = (y: number) => T.eras.find((e) => y >= e.from && (e.to == null || y <= e.to));
  for (const e of T.eras) {
    let run: Cluster[] = [];
    const flush = () => {
      if (!run.length) return;
      const first = run[0], last = run[run.length - 1], s = shapes[members.findIndex((m) => m.c.id === last.id)];
      bands.push({ era: e, x: first.x - 0.2, y: first.y - BAND_UP, w: last.x + Math.max(last.w, s.right) + 0.2 - (first.x - 0.2), h: rowH[first.row] + BAND_UP + BAND_DOWN, label: eraLabel(e), empty: false });
      run = [];
    };
    clusters.forEach((cl, i) => {
      const same = eraOf(members[i].c.year)?.id === e.id;
      if (same && run.length && run[run.length - 1].row !== cl.row) flush();
      if (same) run.push(cl); else flush();
    });
    flush();
  }
  let ex = MARGIN;
  const emptyY = gridBottom + BAND_DOWN + 0.1;
  for (const e of T.eras) {
    if (bands.some((b) => b.era.id === e.id)) continue;
    bands.push({ era: e, x: ex, y: emptyY, w: 0, h: 0.3, label: eraLabel(e), empty: true });
    ex += 3;
  }
  const height = Math.max(gridBottom + BAND_DOWN + (bands.some((b) => b.empty) ? 0.5 : 0), shelfBottom) + MARGIN;

  return { nodes, byId: new Map(nodes.map((n) => [n.id, n])), byAlbum, clusters, edges, bands, width, height };
}

/* ---------------- geometry read off the nodes ---------------- */

const px = (v: number) => (v * UNIT).toFixed(1);
export const M = (p: Pt) => `M${px(p.x)} ${px(p.y)}`;
export const Lp = (p: Pt) => `L${px(p.x)} ${px(p.y)}`;

/** A Catmull-Rom curve through the points, in units, as a path in px. */
export function smooth(p: Pt[]): string {
  if (p.length < 2) return '';
  if (p.length === 2) return M(p[0]) + Lp(p[1]);
  let d = M(p[0]);
  for (let i = 0; i < p.length - 1; i++) {
    const p0 = p[i - 1] ?? p[i], p1 = p[i], p2 = p[i + 1], p3 = p[i + 2] ?? p2;
    d += `C${px(p1.x + (p2.x - p0.x) / 6)} ${px(p1.y + (p2.y - p0.y) / 6)} ${px(p2.x - (p3.x - p1.x) / 6)} ${px(p2.y - (p3.y - p1.y) / 6)} ${px(p2.x)} ${px(p2.y)}`;
  }
  return d;
}

export const centre = (b: Box): Pt => ({ x: b.x + b.w / 2, y: b.y + b.h / 2 });

/** The path of an edge, in px, from the nodes as they stand now (they move while a branch opens). */
export function edgePath(e: Edge, byId: Map<string, Node>): string {
  const a = byId.get(e.from), b = byId.get(e.to);
  if (!a || !b) return '';
  switch (e.kind) {
    case 'spine': return M({ x: a.x + 0.5, y: a.y + a.h }) + Lp({ x: a.x + 0.5, y: b.y });
    case 'answer': { const x = a.x + a.w - 0.3, mid = b.y - 0.08, cx = b.x + b.w / 2; return M({ x, y: a.y + a.h }) + Lp({ x, y: mid }) + Lp({ x: cx, y: mid }) + Lp({ x: cx, y: b.y }); }
    case 'branch': { const y = a.y + a.h / 2, x = a.x + a.w, mx = (x + b.x) / 2, cy = b.y + b.h / 2; return M({ x, y }) + Lp({ x: mx, y }) + Lp({ x: mx, y: cy }) + Lp({ x: b.x, y: cy }); }
    case 'cross': return M({ x: a.x + a.w, y: a.y + a.h / 2 }) + Lp({ x: b.x, y: b.y + b.h / 2 });
  }
}

/** Where the pills of a cross edge sit: on the middle of the line, stacked when there are several questions. */
export function crossPills(e: Edge, byId: Map<string, Node>): { x: number; y: number; pairing: Pairing }[] {
  const a = byId.get(e.from), b = byId.get(e.to), ps = e.pairings || [];
  if (!a || !b) return [];
  const x = (a.x + a.w + b.x) / 2, y = (a.y + a.h / 2 + b.y + b.h / 2) / 2;
  return ps.map((pairing, i) => ({ x, y: y + (i - (ps.length - 1) / 2) * 0.24, pairing }));
}

/** A thread as a curve through the top edges of the records of its clips, in clip order, ending at its shelf node.
 * Consecutive clips on one record share a knot. */
export function threadLines(threads: Thread[], L: Pick<Layout, 'byId' | 'byAlbum'>): Line[] {
  return threads.map((thread) => {
    const points: Knot[] = [];
    thread.clips.forEach((c, i) => {
      const id = L.byAlbum.get(c.album), n = id ? L.byId.get(id) : null;
      if (!n || points[points.length - 1]?.node === n.id) return;
      points.push({ x: n.x + n.w / 2, y: n.y, node: n.id, i });
    });
    const shelf = L.byId.get(`thread:${thread.id}`);
    const tail = shelf ? [{ x: shelf.x, y: shelf.y + shelf.h / 2 }] : [];
    return { thread, points, d: smooth([...points, ...tail]) };
  }).filter((l) => l.points.length > 1);
}

/** A return: a dotted curve from the focused classic back to an earlier one, arched above both. */
export function returnPath(from: Box, to: Box): string {
  const s = { x: from.x + 0.2, y: from.y }, t = { x: to.x + to.w - 0.2, y: to.y + to.h };
  return smooth([s, { x: (s.x + t.x) / 2, y: Math.min(s.y, t.y) - 0.5 }, t]);
}

/** The node nearest to a board point, among the kinds given: the one under it, else the one whose edge is closest. */
export function nearest(L: Layout, x: number, y: number, kinds: NodeKind[] = ['record', 'track', 'intro']): Node | null {
  let best: Node | null = null, bd = Infinity;
  for (const n of L.nodes) {
    if (!kinds.includes(n.kind)) continue;
    const d = Math.hypot(Math.max(n.x - x, 0, x - n.x - n.w), Math.max(n.y - y, 0, y - n.y - n.h));
    if (d < bd) { bd = d; best = n; }
  }
  return best;
}

export function union(boxes: Box[]): Box | null {
  if (!boxes.length) return null;
  const x = Math.min(...boxes.map((b) => b.x)), y = Math.min(...boxes.map((b) => b.y));
  return { x, y, w: Math.max(...boxes.map((b) => b.x + b.w)) - x, h: Math.max(...boxes.map((b) => b.y + b.h)) - y };
}

/** The box a tap fits to the viewport: a record or a pairing shows its cluster with every open branch in it; a child
 * shows itself; a thread shows its curve; an era its tints; the intro the whole board. */
export function fitBox(L: Layout, at: string, threads: Thread[] = []): Box | null {
  const n = L.byId.get(at);
  if (n?.kind === 'track' || n?.kind === 'source') return n;
  if (n?.kind === 'thread') { const [line] = threadLines([n.thread!], L); return union([n, ...(line?.points || []).map((p) => ({ x: p.x, y: p.y, w: 0, h: 0 }))]); }
  if (n?.kind === 'intro') return { x: 0, y: 0, w: L.width, h: L.height };
  if (n?.stop) {
    const cl = L.clusters.find((c) => c.id === n.stop)!;
    return union([cl, ...L.nodes.filter((m) => m.stop === n.stop && m.kind !== 'pairing')]);
  }
  const bands = L.bands.filter((b) => b.era.id === at && !b.empty);
  if (bands.length) return union(bands);
  if (threads.some((t) => t.id === at)) return fitBox(L, `thread:${at}`);
  return null;
}
