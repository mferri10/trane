import { describe, expect, it } from 'vitest';
import { CELL_W, GAP_CAP, ROW, gutter, layout, nearest, threadLines } from './layout';
import type { Thread, Timeline, TimelineRecord } from '../core/types';

const rec = (o: Partial<TimelineRecord> & { id: string; year: number; role: TimelineRecord['role'] }): TimelineRecord =>
  ({ title: o.id, artist: '', album: o.id, cousin: null, others: [], state: 'draft', why: '', question: '', pairing: null, featured: null, ...o });

// Four stops: 1928, then a gap of eleven years, then two in 1959 and one in 1964; a cousin, an answer, two loose records.
const T: Timeline = {
  records: [
    rec({ id: 'hot', year: 1928, role: 'classic', cousin: 'bush' }),
    rec({ id: 'kob', year: 1959, role: 'classic', cousin: 'journey', others: ['loose59'] }),
    rec({ id: 'steps', year: 1959, role: 'classic' }),
    rec({ id: 'loose59', year: 1959, role: 'also' }),
    rec({ id: 'free', year: 1962, role: 'also' }),
    rec({ id: 'als', year: 1964, role: 'classic' }),
    rec({ id: 'alto', year: 1968, role: 'also' }),
    rec({ id: 'journey', year: 1970, role: 'avant', cousin: 'kob' }),
    rec({ id: 'bush', year: 1980, role: 'avant', cousin: 'hot' }),
  ],
  eras: [
    { id: 'early', from: 1917, to: 1944, title: 'Early', short: '' },
    { id: 'bebop', from: 1945, to: 1954, title: 'Bebop', short: '' },
    { id: 'fifties', from: 1955, to: 1959, title: 'Fifties', short: '' },
    { id: 'after', from: 1960, to: null, title: 'After', short: '' },
  ],
};

describe('gutter', () => {
  it('widens with the gap and caps at two columns', () => {
    expect(gutter(0)).toBe(0);
    expect(gutter(1)).toBe(0);
    expect(gutter(6)).toBe(1);
    expect(gutter(11)).toBe(GAP_CAP);
    expect(gutter(40)).toBe(GAP_CAP);
  });
});

describe('layout', () => {
  const L = layout(T);
  const at = (id: string) => L.byId.get(id)!;

  it('puts the intro at t = 0 and the stops in rank order', () => {
    expect(at('intro')).toMatchObject({ x: 0, y: 0, kind: 'intro' });
    expect(L.columns.map((c) => c.id)).toEqual(['hot', 'kob', 'steps', 'als']);
    // A gap of eleven years is a capped gutter; two stops in one year touch.
    expect(at('kob').x - (at('hot').x + 1)).toBe(GAP_CAP);
    expect(at('steps').x - at('kob').x).toBe(L.columns[1].w);
  });

  it('seats the cousin under its classic and the answer beside the cousin', () => {
    expect(at('journey')).toMatchObject({ x: at('kob').x, row: 1, y: ROW, stop: 'kob' });
    expect(at('loose59')).toMatchObject({ x: at('kob').x + 1, row: 1, stop: 'kob' });
    expect(L.columns[1].w).toBe(2);
    expect(at('bush')).toMatchObject({ x: at('hot').x, row: 1 });
  });

  it('puts a record of no stop in the third row under the last stop of its years', () => {
    expect(at('free')).toMatchObject({ row: 2, x: at('steps').x, stop: 'steps' });
    expect(at('alto')).toMatchObject({ row: 2, x: at('als').x, stop: 'als' });
  });

  it('ticks every skipped year in a widened gutter and labels the decades', () => {
    const between = L.ticks.filter((t) => t.year > 1928 && t.year < 1959);
    expect(between.map((t) => t.year)).toHaveLength(30);
    expect(between.filter((t) => t.label).map((t) => t.year)).toEqual([1930, 1940, 1950]);
    const xs = between.map((t) => t.x);
    expect(xs[0]).toBeGreaterThan(at('hot').x + 1);
    expect(xs[xs.length - 1]).toBeLessThan(at('kob').x);
    // The 1959 → 1964 gutter is narrower, but it still carries its years.
    expect(L.ticks.some((t) => t.year > 1959 && t.year < 1964)).toBe(true);
  });

  it('tiles the era bands across the stops and gives an empty era a narrow band', () => {
    const [early, bebop, fifties, after] = L.bands;
    expect(early.empty).toBe(false);
    expect(early.x).toBeCloseTo(at('hot').x - 0.3);
    expect(bebop.empty).toBe(true);
    expect(bebop.x).toBeCloseTo(early.x + early.w);
    expect(fifties.x).toBeCloseTo(bebop.x + bebop.w);
    // The fifties band ends half way through the gutter before 1964; the last band runs past the last stop.
    const steps = L.columns[2], als = L.columns[3];
    expect(fifties.x + fifties.w).toBeCloseTo(steps.x + steps.w + (als.x - steps.x - steps.w) / 2);
    expect(after.x + after.w).toBeCloseTo(als.x + als.w + 0.5);
    expect(L.width).toBeGreaterThan(als.x + als.w);
  });

  it('keeps every cell inside its slot', () => {
    for (const n of L.nodes) expect(n.w).toBe(CELL_W);
    expect(L.height).toBeGreaterThan(3 * ROW);
  });
});

describe('threadLines', () => {
  const L = layout(T);
  const thread: Thread = { id: 'time', title: 'Who keeps time?', clips: [
    { album: 'hot', track: 'a', start: 0, end: 1 },
    { album: 'kob', track: 'b', start: 0, end: 1 },
    { album: 'kob', track: 'c', start: 0, end: 1 },
    { album: 'nowhere', track: 'd', start: 0, end: 1 },
    { album: 'journey', track: 'e', start: 0, end: 1 },
  ] };

  it('runs through the cells of its clips in order, one point per record, and remembers the clip index', () => {
    const [line] = threadLines([thread], L);
    expect(line.points.map((p) => p.node)).toEqual(['hot', 'kob', 'journey']);
    expect(line.points.map((p) => p.i)).toEqual([0, 1, 4]);
    expect(line.points[1]).toMatchObject({ x: L.byId.get('kob')!.x + CELL_W / 2, y: L.byId.get('kob')!.y });
  });

  it('drops a thread with fewer than two points on the board', () => {
    expect(threadLines([{ ...thread, clips: thread.clips.slice(0, 1) }], L)).toEqual([]);
  });
});

describe('nearest', () => {
  const L = layout(T);
  it('finds the cell under a point, stops only when asked', () => {
    const j = L.byId.get('journey')!;
    expect(nearest(L, j.x + 0.4, j.y + 0.5, false)!.id).toBe('journey');
    expect(nearest(L, j.x + 0.4, j.y + 0.5, true)!.id).toBe('kob');
    expect(nearest(L, 0.2, 0.3, true)!.id).toBe('intro');
  });
});
