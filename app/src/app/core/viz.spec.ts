import { describe, expect, it } from 'vitest';
import { barStarts, chorusLines, choruses, gridPos, spanAt, spanBars, tempoCurve, vizLayout } from './viz';
import type { Analysis, Span } from './types';

const beats = Array.from({ length: 64 }, (_, i) => i * 0.5); // 120 bpm, 32 s
const span = (o: Partial<Span>): Span => ({ id: 's', kind: 'chorus', start: 0, anchor: 0, beatsPerBar: 4, bars: 12, ...o });

describe('barStarts', () => {
  it('counts every bpb-th beat from the anchor', () => {
    expect(barStarts(span({ anchor: 1 }), beats).slice(0, 4)).toEqual([1, 3, 5, 7]);
  });
  it('follows the tracked downbeats when the meter matches, keeping the anchor phase', () => {
    const downbeats = [0, 2, 4, 6, 8];
    // The anchor sits one beat after the tracked downbeat: every bar moves by one beat.
    expect(barStarts(span({ anchor: 2.5 }), beats, downbeats, 4).slice(0, 3)).toEqual([2.5, 4.5, 6.5]);
  });
  it('ignores the downbeats when the meter differs', () => {
    expect(barStarts(span({ anchor: 0, beatsPerBar: 3 }), beats, [0, 2, 4], 4).slice(0, 3)).toEqual([0, 1.5, 3]);
  });
});

describe('spanBars', () => {
  it('cuts at the span end and prefers explicit barTimes', () => {
    const spans = [span({ end: 5 }), span({ id: 'v', kind: 'vamp', start: 5, anchor: 5, barTimes: [5, 7, 9] }), span({ id: 'b', kind: 'break', start: 9, anchor: 9 })];
    const g = spanBars(spans, beats);
    expect(g.map((x) => x.span.id)).toEqual(['s', 'v']);
    expect(g[0].starts).toEqual([0, 2, 4]);
    expect(g[1].starts).toEqual([5, 7, 9]);
  });
});

describe('gridPos', () => {
  const starts = [0, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22, 24, 26];
  it('gives bar, chorus and beat', () => {
    expect(gridPos(starts, span({}), 5.5)).toEqual({ bar: 2, chorus: 1, inChorus: 2, beat: 3 });
    expect(gridPos(starts, span({}), 24.1)).toEqual({ bar: 12, chorus: 2, inChorus: 0, beat: 0 });
  });
  it('respects firstBar for a span that starts mid-chorus', () => {
    expect(gridPos(starts, span({ firstBar: 11 }), 0.1)).toEqual({ bar: 0, chorus: 1, inChorus: 10, beat: 0 });
    expect(gridPos(starts, span({ firstBar: 11 }), 4.1)!.chorus).toBe(2);
  });
  it('is null before the first bar and after the span end', () => {
    expect(gridPos([2, 4, 6], span({ anchor: 2 }), 1)).toBeNull();
    expect(gridPos(starts, span({ end: 10 }), 10)).toBeNull();
  });
});

describe('chorus lines and choruses', () => {
  const g = spanBars([span({ bars: 4 })], beats);
  it('marks bar 1 of every chorus', () => {
    expect(chorusLines(g).slice(0, 3)).toEqual([0, 8, 16]);
    expect(choruses(g[0])).toBe(4);
  });
  it('shifts the lines by firstBar', () => {
    expect(chorusLines(spanBars([span({ bars: 4, firstBar: 3 })], beats)).slice(0, 2)).toEqual([4, 12]);
  });
  it('spanAt holds the first span before its start', () => {
    const spans = [span({ start: 2 }), span({ id: 'b', start: 10, anchor: 10 })];
    expect(spanAt(spans, 1)?.id).toBe('s');
    expect(spanAt(spans, 11)?.id).toBe('b');
  });
});

describe('tempoCurve', () => {
  const an: Analysis = { duration: 32, peaks: [], pulse: new Array(64).fill(1), curveStep: 0.5, beats };
  it('reads the bpm and a steady ratio of 1', () => {
    const tc = tempoCurve(an)!;
    expect(tc.bpm).toBe(120);
    expect(tc.ratio[10]).toBeCloseTo(1);
    expect(tc.marks).toEqual([]);
  });
  it('marks a run at double tempo', () => {
    // The last 8 s at double speed; the track's median tempo stays 120.
    const fast = beats.flatMap((b) => (b >= 24 ? [b, b + 0.25] : [b]));
    const tc = tempoCurve({ ...an, beats: fast })!;
    expect(tc.bpm).toBe(120);
    expect(tc.marks.some((m) => m.kind === 'x2' && m.end - m.start >= 8)).toBe(true);
  });
  it('is null with too few beats', () => {
    expect(tempoCurve({ ...an, beats: [0, 1, 2] })).toBeNull();
  });
});

describe('vizLayout', () => {
  it('stacks lanes and the curve under the wave', () => {
    expect(vizLayout({ lanes: false, blind: false }).h).toBe(112);
    const L = vizLayout({ lanes: true, blind: false });
    expect(L.lanes).toEqual([86, 116]);
    expect(L.h).toBe(148);
    expect(vizLayout({ lanes: true, blind: true }).h).toBe(80);
  });
});
