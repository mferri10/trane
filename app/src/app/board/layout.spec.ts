import { describe, expect, it } from 'vitest';
import { BRANCH_GAP, CHILD_GAP, CHILD_H, CHILD_W, CL_GAP_X, CL_GAP_Y, CL_H, COLS, COUSIN_W, FULL_W, GAP_IN, MARGIN, NODE_H, OTHER_GAP, OTHER_W, PAIR_H, SHELF_GAP, SHELF_W, STRIP_H, ERA_LINE, clusterWidth, crossPills, edgePath, eraLabel, fitBox, layout, nearest, threadLines, union, type Branch } from './layout';
import type { Pairing, Thread, Timeline, TimelineRecord } from '../core/types';

const rec = (o: Partial<TimelineRecord> & { id: string; year: number; role: TimelineRecord['role'] }): TimelineRecord =>
  ({ title: o.id, artist: '', album: o.id, cousin: null, others: [], state: 'draft', why: '', question: '', pairing: null, featured: null, ...o });

// Five stops, so the grid has two rows: 1928, 1939, 1953, 1959, 1964. Cousins, two further answers, a loose record.
const T: Timeline = {
  records: [
    rec({ id: 'hot', year: 1928, role: 'classic', cousin: 'bush', pairing: 'p-hot' }),
    rec({ id: 'body', year: 1939, role: 'classic', cousin: 'dolphy', others: ['alto'] }),
    rec({ id: 'massey', year: 1953, role: 'classic', cousin: 'else', pairing: 'p-massey' }),
    rec({ id: 'kob', year: 1959, role: 'classic', cousin: 'journey', others: ['loose59', 'more59'] }),
    rec({ id: 'als', year: 1964, role: 'classic' }),
    rec({ id: 'loose59', year: 1959, role: 'also' }),
    rec({ id: 'more59', year: 1960, role: 'also' }),
    rec({ id: 'alto', year: 1968, role: 'also' }),
    rec({ id: 'journey', year: 1970, role: 'avant', cousin: 'kob' }),
    rec({ id: 'dolphy', year: 1964, role: 'avant', cousin: 'body' }),
    rec({ id: 'else', year: 1958, role: 'avant', cousin: 'massey' }),
    rec({ id: 'bush', year: 1980, role: 'avant', cousin: 'hot' }),
  ],
  eras: [
    { id: 'early', from: 1917, to: 1944, title: 'Early', short: '' },
    { id: 'bebop', from: 1945, to: 1954, title: 'Bebop', short: '' },
    { id: '1959', from: 1959, to: 1959, title: '1959', short: '' },
    { id: 'after', from: 1960, to: 1964, title: 'After', short: '' },
    { id: 'later', from: 1965, to: null, title: 'Later', short: '' },
  ],
};
const clip = (album: string, track = 'a') => ({ album, track, start: 0, end: 1 });
const pairings: Pairing[] = [
  { id: 'p-hot', title: 'Hot', a: clip('hot'), b: clip('bush') },
  { id: 'p-massey', title: 'Massey', a: clip('massey'), b: clip('else') },
  { id: 'p-more', title: 'One more', a: clip('hot'), b: clip('bush') },
  { id: 'p-cross', title: 'Across', a: clip('massey'), b: clip('body') },
  { id: 'p-cross2', title: 'Across again', a: clip('body'), b: clip('massey') },
];
const threads: Thread[] = [{ id: 'time', title: 'Who keeps time?', clips: [clip('hot'), clip('kob', 'b'), clip('kob', 'c'), clip('nowhere'), clip('journey')] }];
const lib = { pairings, threads };

describe('clusterWidth', () => {
  it('is the full width without answers, and widens with each answer beside a narrower cousin', () => {
    expect(clusterWidth(0)).toBe(FULL_W);
    expect(clusterWidth(1)).toBeCloseTo(COUSIN_W + OTHER_W + OTHER_GAP);
    expect(clusterWidth(2)).toBeCloseTo(COUSIN_W + 2 * (OTHER_W + OTHER_GAP));
  });
});

describe('eraLabel', () => {
  it('names a one-year era by its title alone, and leaves an open era open', () => {
    expect(eraLabel(T.eras[2])).toBe('1959');
    expect(eraLabel(T.eras[0])).toBe('Early · 1917–1944');
    expect(eraLabel(T.eras[4])).toBe('Later · 1965–');
  });
});

describe('layout', () => {
  const L = layout(T, [], lib);
  const at = (id: string) => L.byId.get(id)!;
  const top = MARGIN + STRIP_H + ERA_LINE;

  it('lays the stops in reading order, COLS to a row, each column as wide as its widest cluster', () => {
    expect(L.clusters.map((c) => c.id)).toEqual(['hot', 'body', 'massey', 'kob', 'als']);
    expect(L.clusters.map((c) => [c.row, c.col])).toEqual([[0, 0], [0, 1], [0, 2], [0, 3], [1, 0]]);
    expect(at('hot')).toMatchObject({ x: MARGIN, y: top, w: FULL_W, h: NODE_H });
    // body has one answer, so its column is wider than the full node; hot's column is the full width.
    expect(at('body').x).toBeCloseTo(MARGIN + FULL_W + CL_GAP_X);
    expect(at('massey').x).toBeCloseTo(at('body').x + clusterWidth(1) + CL_GAP_X);
    expect(at('als').x).toBe(MARGIN);
    expect(at('als').y).toBeCloseTo(top + CL_H + CL_GAP_Y);
    expect(COLS).toBe(4);
  });

  it('seats the pairing on the spine, the cousin under it and each answer beside the cousin, small', () => {
    expect(at('pair:hot')).toMatchObject({ kind: 'pairing', x: MARGIN, y: top + NODE_H + GAP_IN, w: FULL_W, h: PAIR_H, stop: 'hot' });
    expect(at('pair:hot').pairing?.id).toBe('p-hot');
    expect(at('bush')).toMatchObject({ x: MARGIN, y: top + NODE_H + GAP_IN + PAIR_H + GAP_IN, w: FULL_W, stop: 'hot', small: false });
    expect(at('dolphy').w).toBe(COUSIN_W);
    expect(at('alto')).toMatchObject({ y: at('dolphy').y, w: OTHER_W, small: true });
    expect(at('alto').x).toBeCloseTo(at('body').x + COUSIN_W + OTHER_GAP);
    expect(at('more59').x).toBeCloseTo(at('loose59').x + OTHER_W + OTHER_GAP);
    expect(L.edges.filter((e) => e.kind === 'spine').map((e) => e.to)).toEqual(['bush', 'dolphy', 'else', 'journey']);
    expect(L.edges.filter((e) => e.kind === 'answer').map((e) => e.to)).toEqual(['alto', 'loose59', 'more59']);
  });

  it('puts a second question of the same two records on the pairing node, and one across two stops on a dashed line', () => {
    expect(at('pair:hot').more?.map((p) => p.id)).toEqual(['p-more']);
    const cross = L.edges.filter((e) => e.kind === 'cross');
    expect(cross).toHaveLength(1);
    expect(cross[0]).toMatchObject({ from: 'body', to: 'massey' });
    expect(cross[0].pairings?.map((p) => p.id)).toEqual(['p-cross', 'p-cross2']);
    const pills = crossPills(cross[0], L.byId);
    expect(pills).toHaveLength(2);
    expect(pills[0].x).toBeGreaterThan(at('body').x + at('body').w);
    expect(pills[0].x).toBeLessThan(at('massey').x);
    expect(pills[0].x).toBe(pills[1].x);
    expect(pills[1].y - pills[0].y).toBeCloseTo(0.24);
  });

  it('spans the title strip across the top and stands the threads on a shelf right of the grid', () => {
    expect(at('intro')).toMatchObject({ kind: 'intro', x: MARGIN, y: MARGIN, h: STRIP_H });
    expect(at('intro').w).toBeCloseTo(L.width - 2 * MARGIN);
    const shelf = at('thread:time'), kob = L.clusters[3];
    expect(shelf).toMatchObject({ kind: 'thread', y: top, w: SHELF_W });
    expect(shelf.x).toBeCloseTo(kob.x + kob.w + SHELF_GAP);
    expect(L.width).toBeCloseTo(shelf.x + SHELF_W + MARGIN);
  });

  it('tints one run per row of the clusters of an era, and labels an era with no stop under the grid', () => {
    const early = L.bands.filter((b) => b.era.id === 'early');
    expect(early).toHaveLength(1);
    expect(early[0]).toMatchObject({ empty: false, label: 'Early · 1917–1944' });
    expect(early[0].x).toBeCloseTo(MARGIN - 0.2);
    expect(early[0].x + early[0].w).toBeCloseTo(at('body').x + clusterWidth(1) + 0.2);
    expect(early[0].y).toBeLessThan(top);
    expect(L.bands.find((b) => b.era.id === 'after')).toMatchObject({ empty: false });
    const later = L.bands.find((b) => b.era.id === 'later')!;
    expect(later.empty).toBe(true);
    expect(later.y).toBeGreaterThan(at('als').y + CL_H);
    expect(L.height).toBeGreaterThan(later.y);
  });
});

describe('a branch', () => {
  const tracks: Branch = { node: 'body', action: 'tracks', items: [1, 2, 3].map((i) => ({ id: `body:t${i}`, label: `Track ${i}`, track: `t${i}` })) };
  const tall: Branch = { node: 'hot', action: 'tracks', items: Array.from({ length: 8 }, (_, i) => ({ id: `hot:t${i}`, label: `T${i}`, track: `t${i}` })) };

  it('stacks the children in a column beside the node, each on an elbow', () => {
    const L = layout(T, [tracks], lib), body = L.byId.get('body')!, c2 = L.byId.get('body:t2')!;
    expect(c2).toMatchObject({ kind: 'track', parent: 'body', stop: 'body', w: CHILD_W, h: CHILD_H });
    expect(c2.x).toBeCloseTo(body.x + body.w + BRANCH_GAP);
    expect(c2.y).toBeCloseTo(body.y + CHILD_H + CHILD_GAP);
    expect(L.edges.filter((e) => e.kind === 'branch').map((e) => e.to)).toEqual(['body:t1', 'body:t2', 'body:t3']);
    expect(edgePath(L.edges.find((e) => e.to === 'body:t1')!, L.byId)).toMatch(/^M[\d.]+ [\d.]+L/);
  });

  it('moves the clusters right of the branch aside in that row, and no other row', () => {
    const L0 = layout(T, [], lib), L = layout(T, [tracks], lib);
    const shift = L.byId.get('massey')!.x - L0.byId.get('massey')!.x;
    expect(shift).toBeCloseTo(FULL_W + BRANCH_GAP + CHILD_W - clusterWidth(1));
    expect(L.byId.get('kob')!.x - L0.byId.get('kob')!.x).toBeCloseTo(shift);
    expect(L.byId.get('als')!.x).toBe(L0.byId.get('als')!.x);
    expect(L.byId.get('body')!.x).toBe(L0.byId.get('body')!.x);
    expect(L.width).toBeCloseTo(L0.width + shift);
    // The era tint of the row stretches with it.
    expect(L.bands.find((b) => b.era.id === 'early')!.w).toBeCloseTo(L0.bands.find((b) => b.era.id === 'early')!.w + shift);
  });

  it('pushes the rows under a tall branch down', () => {
    const L0 = layout(T, [], lib), L = layout(T, [tall], lib);
    const h = 8 * (CHILD_H + CHILD_GAP) - CHILD_GAP;
    expect(h).toBeGreaterThan(CL_H);
    expect(L.byId.get('als')!.y - L0.byId.get('als')!.y).toBeCloseTo(h - CL_H);
    expect(L.height - L0.height).toBeCloseTo(h - CL_H);
    expect(L.bands.find((b) => b.era.id === 'early')!.h - L0.bands.find((b) => b.era.id === 'early')!.h).toBeCloseTo(h - CL_H);
  });

  it('ignores a branch with no children yet', () => {
    expect(layout(T, [{ node: 'body', action: 'sources', items: [] }], lib).width).toBeCloseTo(layout(T, [], lib).width);
  });
});

describe('threadLines', () => {
  const L = layout(T, [], lib);
  it('runs through the tops of the records of its clips in order, one knot per record, and ends at the shelf', () => {
    const [line] = threadLines(threads, L);
    expect(line.points.map((p) => p.node)).toEqual(['hot', 'kob', 'journey']);
    expect(line.points.map((p) => p.i)).toEqual([0, 1, 4]);
    expect(line.points[1]).toMatchObject({ x: L.byId.get('kob')!.x + FULL_W / 2, y: L.byId.get('kob')!.y });
    expect(line.d.startsWith('M')).toBe(true);
    expect((line.d.match(/C/g) || []).length).toBe(3);
  });
  it('drops a thread with fewer than two records on the board', () => {
    expect(threadLines([{ ...threads[0], clips: threads[0].clips.slice(0, 1) }], L)).toEqual([]);
  });
});

describe('nearest and fitBox', () => {
  const L = layout(T, [{ node: 'kob', action: 'tracks', items: [{ id: 'kob:so', label: 'So', track: 'so' }] }], lib);
  it('finds the record under a point, never a pairing', () => {
    const p = L.byId.get('pair:hot')!;
    expect(nearest(L, p.x + 0.5, p.y + 0.1)!.id).toBe('hot');
    expect(nearest(L, p.x + 0.5, p.y + PAIR_H - 0.1)!.id).toBe('bush');
    expect(nearest(L, 1, MARGIN + 0.2)!.id).toBe('intro');
  });
  it('fits a record with its whole cluster and its open branches, a child alone, a thread along its curve', () => {
    const kob = L.clusters[3], child = L.byId.get('kob:so')!;
    expect(fitBox(L, 'journey')).toMatchObject({ x: kob.x, y: kob.y });
    expect(fitBox(L, 'kob')!.w).toBeCloseTo(child.x + child.w - kob.x);
    expect(fitBox(L, 'kob:so')).toBe(child);
    const t = fitBox(L, 'thread:time')!;
    expect(t.x).toBeCloseTo(L.byId.get('hot')!.x + FULL_W / 2);
    expect(t.x + t.w).toBeCloseTo(L.byId.get('thread:time')!.x + SHELF_W);
    expect(fitBox(L, 'time', threads)).toEqual(t);
    const early = L.bands.find((b) => b.era.id === 'early')!, eb = fitBox(L, 'early')!;
    expect([eb.x, eb.y, eb.w, eb.h].map((v) => Math.round(v * 1000))).toEqual([early.x, early.y, early.w, early.h].map((v) => Math.round(v * 1000)));
    expect(fitBox(L, 'intro')).toMatchObject({ x: 0, y: 0, w: L.width, h: L.height });
    expect(fitBox(L, 'nowhere')).toBeNull();
  });
  it('unions boxes', () => {
    expect(union([{ x: 1, y: 1, w: 1, h: 1 }, { x: 3, y: 0, w: 1, h: 1 }])).toEqual({ x: 1, y: 0, w: 3, h: 2 });
    expect(union([])).toBeNull();
  });
});
