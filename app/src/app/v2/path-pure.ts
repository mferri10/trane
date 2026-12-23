// The pure rules of the paths (trane-a99, trane-a111), tested in `path-pure.spec.ts`.

import type { UrlMatchResult, UrlSegment } from '@angular/router';
import type { PlayReq } from '../core/player.service';
import type { PathKind, V2PathFile, V2PathHead, V2PathLine, V2PathStep } from './types';

/** `v2/paths` and `v2/paths/<id>` as ONE route, so the line stays in place when a path opens under it. */
export function pathMatcher(segs: UrlSegment[]): UrlMatchResult | null {
  if (segs[0]?.path !== 'v2' || segs[1]?.path !== 'paths' || segs.length > 3) return null;
  return { consumed: segs, posParams: segs[2] ? { id: segs[2] } : {} };
}

/** What a path follows, in the words of the screen: the plate of a group and of a path, the pill, one line. */
export const PATH_KINDS: readonly { kind: PathKind; name: string; pill: string; what: string }[] = [
  { kind: 'player', name: 'A player', pill: 'Players', what: 'Follow one musician from band to band.' },
  { kind: 'measure', name: 'The sound', pill: 'Sound', what: 'Follow one thing the stems measure, from one end to the other. The numbers run by value, not by year.' },
  { kind: 'term', name: 'An idea', pill: 'Ideas', what: 'Follow one term of the glossary through the moments that show it.' },
  { kind: 'tune', name: 'A tune', pill: 'Tunes', what: 'Follow one tune from version to version.' },
];
export const pathKind = (kind: string): string => PATH_KINDS.find((k) => k.kind === kind)?.name ?? 'A path';

/** The paths by kind, in the order of `PATH_KINDS`; a kind with no path has no group. In a group the path that starts
 * earliest stands first, then by title. */
export function pathGroups<T extends Pick<V2PathLine, 'kind' | 'from' | 'title'>>(paths: readonly T[]) {
  return PATH_KINDS.map((k) => ({ ...k, paths: paths.filter((p) => p.kind === k.kind).sort((a, b) => (a.from ?? 9999) - (b.from ?? 9999) || a.title.localeCompare(b.title)) }))
    .filter((g) => g.paths.length);
}

/* ---------------- the line of years ---------------- */

/** The room of one cover on the line, of a year with a record that no path plays, and of an empty year. */
const COVER = 54, BARE = 30, EMPTY = 1, AIR = 4;

export interface YearCol { year: number; /** The middle of the year, in percent of the line. */ x: number; /** A path plays a record of this year. */ hit: boolean }
export interface YearLine { cols: YearCol[]; /** The width of the line in units: a cover takes `COVER` of them. */ total: number; at: Map<number, number> }

/** One axis for every path, from the first year of the library to the last (pre-brief q1 A): a year is as wide as the
 * most covers that one path has in it, so every cover stands at its true year and none covers another. `runs` holds
 * the years of the steps of each path. */
export function yearLine(library: readonly (number | null)[], runs: readonly (number | null)[][]): YearLine {
  const most = new Map<number, number>();
  for (const run of runs) {
    const n = new Map<number, number>();
    for (const y of run) if (y) n.set(y, (n.get(y) ?? 0) + 1);
    for (const [y, c] of n) most.set(y, Math.max(most.get(y) ?? 0, c));
  }
  const has = new Set([...library.filter((y): y is number => !!y), ...most.keys()]);
  if (!has.size) return { cols: [], total: 0, at: new Map() };
  const mid: [number, number][] = [];
  let x = 0;
  for (let y = Math.min(...has), last = Math.max(...has); y <= last; y++) {
    const w = most.has(y) ? most.get(y)! * COVER + AIR : has.has(y) ? BARE : EMPTY;
    if (has.has(y)) mid.push([y, x + w / 2]);
    x += w;
  }
  const cols = mid.map(([year, m]) => ({ year, x: (m / x) * 100, hit: most.has(year) }));
  return { cols, total: x, at: new Map(cols.map((c) => [c.year, c.x])) };
}

/** The place of each step on the line, in percent, from the earliest to the latest. The covers of one year stand side
 * by side, in the order of the path. A step with no year has no place on the line. */
export function lane(line: YearLine, years: readonly (number | null)[]): { i: number; year: number; x: number }[] {
  const by = years.map((year, i) => ({ i, year })).filter((s): s is { i: number; year: number } => !!s.year && line.at.has(s.year)).sort((a, b) => a.year - b.year || a.i - b.i);
  return by.map((s) => {
    const same = by.filter((o) => o.year === s.year), k = same.indexOf(s);
    return { ...s, x: line.at.get(s.year)! + (((k - (same.length - 1) / 2) * COVER) / line.total) * 100 };
  });
}

/** "5 clips · 1953–1960", or "4 clips · 1956" when every clip is of one year. */
export function pathSpan(p: Pick<V2PathLine, 'steps' | 'from' | 'to'>): string {
  const years = p.from && p.to ? (p.from === p.to ? `${p.from}` : `${p.from}–${p.to}`) : '';
  return `${p.steps} clip${p.steps === 1 ? '' : 's'}${years ? ` · ${years}` : ''}`;
}

/* ---------------- the marks and the play ---------------- */

/** The id of the listened mark of one clip: the path and the track, never the place in the path, so the mark stays
 * on its clip when the path changes around it. */
export const pathMark = (path: string, track: string): string => `${path}/${track}`;

/** The key of a path clip on the one player, and the key of the run that holds the clips. */
export const pathClipKey = (path: string, track: string): string => `path:${path}:${track}`;
export const pathRunKey = (path: string): string => `path:${path}`;

export type PathMode = 'clips' | 'whole';

/** The steps of a path as play requests: the clips, or the whole tracks from their start. */
export function pathItems(v: Pick<V2PathFile, 'path' | 'steps'>, mode: PathMode): PlayReq[] {
  return v.steps.map((s) => ({
    album: s.record, track: s.slug, v2: true,
    ...(mode === 'whole' ? { at: 0 } : { clip: { key: pathClipKey(v.path.id, s.track), start: s.start, end: s.end, label: `${v.path.title} · ${s.title}` } }),
  }));
}

/** What a click on the strip at `t` changes in its step. In Clips, a click inside the window keeps the clip, so the
 * music stops at its end; a click outside plays the track from there to its end. In Whole tracks there is no clip. */
export function strikeAt(s: Pick<V2PathStep, 'start' | 'end'>, mode: PathMode, t: number): Partial<PlayReq> {
  return mode === 'clips' && t >= s.start && t < s.end ? { at: t } : { at: t, clip: null };
}

/** When a path last changed, for the listener who comes back: null for a path with no date. `fresh` counts the clips
 * that entered at that change. */
export function pathChange(p: Pick<V2PathHead, 'created' | 'changed' | 'grew'>, steps: Pick<V2PathStep, 'new'>[] = []): { day: string; grew: boolean; fresh: number } | null {
  const day = (p.grew ? p.changed : p.created) ?? p.changed;
  return day ? { day, grew: p.grew, fresh: p.grew ? steps.filter((s) => s.new).length : 0 } : null;
}
