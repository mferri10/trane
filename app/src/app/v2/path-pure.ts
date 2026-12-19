// The pure rules of the paths (trane-a99), tested in `path-pure.spec.ts`.

import type { PathKind, V2PathHead, V2PathLine, V2PathStep } from './types';

/** What a path follows, in the words of the screen. */
export const PATH_KINDS: Record<PathKind, string> = { player: 'One player', term: 'One term', measure: 'One measure', tune: 'One tune' };
export const pathKind = (kind: string): string => PATH_KINDS[kind as PathKind] ?? 'A path';

/** "5 clips · 1953–1960", or "4 clips · 1956" when every clip is of one year. */
export function pathSpan(p: Pick<V2PathLine, 'steps' | 'from' | 'to'>): string {
  const years = p.from && p.to ? (p.from === p.to ? `${p.from}` : `${p.from}–${p.to}`) : '';
  return `${p.steps} clip${p.steps === 1 ? '' : 's'}${years ? ` · ${years}` : ''}`;
}

/** The id of the listened mark of one clip: the path and the track, never the place in the path, so the mark stays
 * on its clip when the path changes around it. */
export const pathMark = (path: string, track: string): string => `${path}/${track}`;

/** The key of a path clip on the one player. */
export const pathClipKey = (path: string, track: string): string => `path:${path}:${track}`;

/** When a path last changed, for the listener who comes back: null for a path with no date. `fresh` counts the clips
 * that entered at that change. */
export function pathChange(p: Pick<V2PathHead, 'created' | 'changed' | 'grew'>, steps: Pick<V2PathStep, 'new'>[] = []): { day: string; grew: boolean; fresh: number } | null {
  const day = (p.grew ? p.changed : p.created) ?? p.changed;
  return day ? { day, grew: p.grew, fresh: p.grew ? steps.filter((s) => s.new).length : 0 } : null;
}

/** The first sentence of an intro, for the list. */
export function firstSentence(text: string): string {
  const m = /^(.+?[.!?])(\s|$)/s.exec((text || '').trim());
  return m ? m[1] : (text || '').trim();
}
