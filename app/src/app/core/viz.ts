// The form grid maths, the tempo curve, and the geometry of the listening strip (SVG).
// Pure functions: no DOM, no signals. `bar_starts()` and `span_bars()` in trane/listen.py follow the same rules.

import { nearest, upperBound } from './util';
import type { Analysis, Lanes, Span } from './types';

export const KIND: Record<string, string> = { sax: '--k-sax', piano: '--k-piano', bass: '--k-bass', drums: '--k-drums', head: '--k-head' };
export const kindVar = (kind: string | undefined) => `var(${KIND[kind || ''] || '--k-head'})`;
export const LANES: [keyof Lanes, string, string][] = [['horn', '--k-sax', 'Horn'], ['piano', '--k-piano', 'Piano'], ['bass', '--k-bass', 'Bass'], ['drums', '--k-drums', 'Drums']];
const LANE_H = 6, LANE_GAP = 2;

export interface Layout { strip: [number, number]; wave: [number, number]; lanes?: [number, number]; curve?: [number, number]; h: number }

/** Rows of the strip, in px. The lanes sit between the note markers and the curve when the track has them.
 * Blind: the waveform only. */
export function vizLayout(o: { lanes: boolean; blind: boolean }): Layout {
  const L: Layout = { strip: [0, 6], wave: [12, 74], h: 80 };
  if (o.blind) return L;
  let y = 80;
  if (o.lanes) { L.lanes = [y + 6, y + 6 + LANES.length * (LANE_H + LANE_GAP) - LANE_GAP]; y = L.lanes[1]; }
  L.curve = [y + 4, y + 32];
  L.h = L.curve[1];
  return L;
}

/* ---------------- waveform ---------------- */

export const WAVE_STEP = 3, WAVE_BAR = 2;

/** One height per column of the waveform over [from, to] at width w. */
export function waveColumns(an: Analysis, from: number, to: number, w: number, half: number): number[] {
  const peaks = an.peaks, P = peaks.length, dur = an.duration, span = to - from;
  const out: number[] = [];
  for (let x = 0; x < w; x += WAVE_STEP) {
    const t0 = from + (x / w) * span, t1 = from + ((x + WAVE_STEP) / w) * span;
    const i0 = Math.floor((t0 / dur) * P), i1 = Math.max(i0 + 1, Math.ceil((t1 / dur) * P));
    let m = 0;
    for (let i = i0; i < i1 && i < P; i++) m = Math.max(m, peaks[i]);
    out.push(Math.max(1, Math.pow(m, 0.8) * half));
  }
  return out;
}

/** The waveform as two paths: the columns before the playhead and the rest. */
export function wavePaths(cols: number[], mid: number, nowX: number): { played: string; rest: string } {
  let played = '', rest = '';
  for (let i = 0; i < cols.length; i++) {
    const x = i * WAVE_STEP, h = cols[i];
    const d = `M${x} ${mid - h}h${WAVE_BAR}v${h * 2}h${-WAVE_BAR}z`;
    if (x < nowX) played += d; else rest += d;
  }
  return { played, rest };
}

/* ---------------- lanes ---------------- */

export interface LanePath { color: string; paths: { opacity: number; d: string }[] }

// One heat row per instrument family: dark where the family plays. Columns with the same shade share a path.
export function lanePaths(lanes: Lanes, from: number, to: number, w: number, L: Layout): LanePath[] {
  if (!L.lanes) return [];
  const span = to - from, st = lanes.step, step = 2, buckets = 8;
  return LANES.flatMap(([k, color], r) => {
    const v = lanes[k] as number[] | undefined;
    if (!v) return [];
    const y = L.lanes![0] + r * (LANE_H + LANE_GAP);
    const by: string[] = new Array(buckets).fill('');
    for (let x = 0; x < w; x += step) {
      const t0 = from + (x / w) * span, t1 = from + ((x + step) / w) * span;
      let m = 0;
      for (let i = Math.floor(t0 / st), e = Math.max(i + 1, Math.ceil(t1 / st)); i < e && i < v.length; i++) m = Math.max(m, v[i] ?? 0);
      if (m < 0.15) continue;
      const b = Math.min(buckets - 1, Math.floor(m * buckets));
      by[b] += `M${x} ${y}h${step}v${LANE_H}h${-step}z`;
    }
    const paths = by.map((d, b) => ({ opacity: 0.15 + 0.85 * ((b + 0.5) / buckets), d })).filter((p) => p.d);
    return [{ color: `var(${color})`, paths }];
  });
}

/* ---------------- the curves ---------------- */

export interface TempoCurve { step: number; ratio: (number | null)[]; marks: { kind: 'x2' | 'half'; start: number; end: number }[]; bpm: number }

/**
 * The tempo of the tracked beats, against the track's own tempo. One point per `step` s:
 * `ratio` (local beats per minute over the track's median), or null where there is no steady beat
 * (fewer than 3 beats in the 6 s window, or a steadiness under 0.2). `marks` are runs of at least 8 s
 * at about twice ("x2") or half ("half") the track's tempo.
 */
export function tempoCurve(an: Analysis, step = 1): TempoCurve | null {
  const b = an.beats || [];
  if (b.length < 8) return null;
  const ibi = b.slice(1).map((x, i) => x - b[i]);
  const median = (xs: number[]) => { const s = [...xs].sort((p, q) => p - q); return s[s.length >> 1]; };
  const med = median(ibi);
  const n = Math.ceil(an.duration / step), ratio: (number | null)[] = new Array(n).fill(null);
  for (let k = 0; k < n; k++) {
    const t = k * step;
    const pulse = an.pulse?.[Math.floor(t / (an.curveStep || 0.5))];
    if (pulse != null && pulse < 0.2) continue;
    const i0 = upperBound(b, t - 3), i1 = upperBound(b, t + 3);
    if (i1 - i0 < 3) continue;
    ratio[k] = med / median(ibi.slice(i0, i1 - 1));
  }
  const marks: TempoCurve['marks'] = [];
  const kindOf = (r: number | null) => (r == null ? null : r > 1.7 ? 'x2' : r < 0.6 ? 'half' : null);
  for (let k = 0; k < n;) {
    const kind = kindOf(ratio[k]);
    let e = k + 1;
    while (e < n && kindOf(ratio[e]) === kind) e++;
    if (kind && (e - k) * step >= 8) marks.push({ kind, start: k * step, end: e * step });
    k = e;
  }
  return { step, ratio, marks, bpm: Math.round(60 / med) };
}

export interface TempoGeometry { midY: number; segments: { d: string; accent: boolean }[]; marks: { x: number; y: number; label: string }[] }

// The tempo lane: a line around the track's own tempo (the middle rule). Higher is faster, on a log scale.
// A gap is time with no steady beat. A run at double or half tempo is drawn in the accent colour and labelled.
export function tempoGeometry(tc: TempoCurve, from: number, to: number, w: number, L: Layout): TempoGeometry | null {
  if (!L.curve) return null;
  const span = to - from;
  const [y0, y1] = L.curve, midY = (y0 + y1) / 2, h = (y1 - y0) / 2;
  const Y = (r: number) => midY - Math.max(-1, Math.min(1, Math.log2(r) / 1.2)) * h;
  const X = (t: number) => ((t - from) / span) * w;
  const inMark = (t: number) => tc.marks.find((m) => t >= m.start && t < m.end) || null;
  const segments: TempoGeometry['segments'] = [];
  let d = '', open = false, lastMark: TempoCurve['marks'][number] | null = null;
  const close = () => { if (open && d) segments.push({ d, accent: !!lastMark }); d = ''; open = false; };
  for (let x = 0; x <= w; x += 2) {
    const t = from + (x / w) * span;
    const r = tc.ratio[Math.min(tc.ratio.length - 1, Math.floor(t / tc.step))];
    const m = inMark(t);
    if (r == null || m !== lastMark) close();
    lastMark = m;
    if (r == null) continue;
    d += open ? `L${x.toFixed(1)} ${Y(r).toFixed(1)}` : `M${x.toFixed(1)} ${Y(r).toFixed(1)}`;
    open = true;
  }
  close();
  const marks = tc.marks.filter((m) => m.end >= from && m.start <= to)
    .map((m) => ({ x: Math.max(1, X(m.start)), y: y0 + 9, label: m.kind === 'x2' ? '×2' : '½' }));
  return { midY, segments, marks };
}

export interface PulseGeometry { line: string; area: string; baseY: number }

// The old steadiness curve: for strips that pass no tempo (the pairing cards).
export function pulseGeometry(an: Analysis, from: number, to: number, w: number, L: Layout): PulseGeometry | null {
  if (!L.curve) return null;
  const span = to - from, pulse = an.pulse, st = an.curveStep;
  const [cy0, cy1] = L.curve, ch = cy1 - cy0;
  let line = '';
  for (let x = 0; x <= w; x += 2) {
    const t = from + (x / w) * span;
    const v = pulse[Math.min(pulse.length - 1, Math.floor(t / st))] ?? 0;
    const y = (cy1 - v * ch).toFixed(1);
    line += x === 0 ? `M${x} ${y}` : `L${x} ${y}`;
  }
  return { line, area: `${line}L${w} ${cy1}L0 ${cy1}z`, baseY: cy1 - 0.5 };
}

/* ---------------- form grid ---------------- */

// A track's form is an ordered list of spans (docs/architecture.md). Only `chorus` and `vamp` spans have bars.
export const GRID_KINDS = ['chorus', 'vamp'];
export const NO_GRID: Record<string, [string, string]> = {
  break: ['Break', 'The form stops. One player takes the time alone. The grid comes back with the band.'],
  free: ['Free time', 'No bars and no chorus here. Follow the steadiness curve and the energy instead.'],
  rubato: ['Rubato', 'The time stretches and breathes. No steady beat, so no bars.'],
};

export interface GridSpan { span: Span; starts: number[] }

/** Bar starts from the anchor on. When the form's beats per bar matches the tracked meter, the tracked
 * downbeats give the bars, each moved by the anchor's offset in beats from its nearest downbeat (an anchor
 * one beat after the tracked phase keeps that phase). Else every bpb-th beat counts. */
export function barStarts(form: Span, beats: number[], downbeats: number[] = [], meter: number | null = null): number[] {
  const bpb = Math.max(1, Math.round(form.beatsPerBar));
  if (downbeats.length && bpb === meter) {
    const d0 = nearest(downbeats, form.anchor);
    const k = nearest(beats, form.anchor) - nearest(beats, downbeats[d0]);
    const starts = [form.anchor];
    for (let j = d0 + 1; j < downbeats.length; j++) {
      const i = nearest(beats, downbeats[j]) + k;
      if (i >= 0 && i < beats.length) starts.push(beats[i]);
    }
    return starts;
  }
  const i0 = nearest(beats, form.anchor);
  const starts = [form.anchor];
  for (let i = i0 + bpb; i < beats.length; i += bpb) starts.push(beats[i]);
  return starts;
}

/** Bar starts per grid span, cut at the span's end. Explicit `barTimes` win over the tracked beats.
 * The same rule as span_bars() in trane/listen.py. */
export function spanBars(spans: Span[], beats: number[], downbeats: number[] = [], meter: number | null = null): GridSpan[] {
  return spans.filter((s) => GRID_KINDS.includes(s.kind)).map((s) => {
    const st = s.barTimes?.length ? [...s.barTimes] : barStarts(s, beats, downbeats ?? [], meter);
    return { span: s, starts: st.filter((x) => x < (s.end ?? Infinity)) };
  });
}

/** The span that holds time t. Before the first span: the first span. */
export function spanAt(spans: Span[], t: number): Span | null {
  let s = spans[0] || null;
  for (const x of spans) if (x.start <= t) s = x;
  return s;
}

/** Bars per chorus; a vamp counts in phrases of `bars` (default 4). */
export const phrase = (s: Span): number => (s.kind === 'vamp' ? s.bars || 4 : s.bars || 1);

/** Times of bar 1 of every chorus (or vamp phrase). */
export const chorusLines = (grids: GridSpan[]): number[] =>
  grids.flatMap((g) => g.starts.filter((_, i) => (i + (g.span.firstBar || 1) - 1) % phrase(g.span) === 0));

/** Choruses in a grid span: its bars, from `firstBar`, over the bars per chorus, rounded. A short tag at the
 * end does not count as a chorus. */
export const choruses = (g: GridSpan): number => Math.round((g.starts.length + (g.span.firstBar || 1) - 1) / phrase(g.span));

export interface GridPos { bar: number; chorus: number; inChorus: number; beat: number }

export function gridPos(starts: number[], form: Span, t: number): GridPos | null {
  if (!starts.length || t < starts[0] || t >= (form.end ?? Infinity)) return null;
  const n = phrase(form);
  const i = upperBound(starts, t) - 1;
  const len = (starts[i + 1] ?? starts[i] + (starts[i] - (starts[i - 1] ?? starts[i] - 2))) - starts[i];
  const frac = Math.min(0.999, Math.max(0, (t - starts[i]) / len));
  const k = i + (form.firstBar || 1) - 1; // a span may start mid-chorus: `firstBar` is the bar at its anchor
  return { bar: i, chorus: Math.floor(k / n) + 1, inChorus: k % n, beat: Math.floor(frac * 4) };
}

export function spanLabel(s: Span): string {
  if (s.kind === 'vamp') return ['Vamp', s.mode || s.chord || s.name].filter(Boolean).join(' · ');
  if (!GRID_KINDS.includes(s.kind)) return NO_GRID[s.kind]?.[0] || s.kind;
  return [s.name, s.key].filter(Boolean).join(' · ');
}

/** The section that holds time t, or null before the first. */
export function sectionAt<T extends { start: number }>(sections: T[], t: number): T | null {
  let s: T | null = null;
  for (const x of sections) if (x.start <= t) s = x;
  return s;
}
