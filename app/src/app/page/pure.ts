// The page's pure part: the order of the blocks with the era headers between them, which stop a record belongs to,
// which block is current for a scroll position, and the URL. Tested in pure.spec.ts.

import type { Era, TimelineRecord } from '../core/types';

export type PageItem = { kind: 'era'; era: Era; empty: boolean } | { kind: 'stop'; r: TimelineRecord };

/** The classics in timeline order (recording order), with one era header before the first stop of each era.
 * An era with no stop is a header alone, before the first stop after it. */
export function pageItems(records: TimelineRecord[], eras: Era[]): PageItem[] {
  const stops = records.filter((r) => r.role === 'classic');
  const pending = [...eras].sort((a, b) => a.from - b.from);
  const out: PageItem[] = [];
  for (const r of stops) {
    while (pending.length && pending[0].from <= r.year) {
      const era = pending.shift()!;
      out.push({ kind: 'era', era, empty: !(era.to == null || r.year <= era.to) });
    }
    out.push({ kind: 'stop', r });
  }
  for (const era of pending) out.push({ kind: 'era', era, empty: true });
  return out;
}

/** The stop a record belongs to: itself for a classic, else the classic whose cousin or further answer it is. */
export function stopOf(records: TimelineRecord[], id: string): string | null {
  const r = records.find((x) => x.id === id);
  if (!r) return null;
  if (r.role === 'classic') return r.id;
  return records.find((c) => c.role === 'classic' && (c.cousin === id || c.others.includes(id)))?.id ?? null;
}

export interface BlockRect { id: string; top: number; bottom: number }

/** The current block for a viewport: the one that holds the point `y` (a third down the viewport), else the one
 * whose top is nearest to it. Null above the first block, where the head is in view. */
export function currentBlock(rects: BlockRect[], y: number): string | null {
  if (!rects.length || rects[0].top > y) return null;
  const inside = rects.find((b) => b.top <= y && y < b.bottom);
  if (inside) return inside.id;
  let best: BlockRect | null = null;
  for (const b of rects) if (!best || Math.abs(b.top - y) < Math.abs(best.top - y)) best = b;
  return best!.id;
}

/** `#/stops/<id>?open=<records>&p=<panes>`: the commands and the query for the router. `open` is for the unfold
 * (trane-a56); it is carried, never dropped. */
export function pageUrl(id: string | null, q: { open?: string | null; p?: string | null } = {}): { commands: string[]; queryParams: Record<string, string | null> } {
  return { commands: id ? ['/stops', id] : ['/stops'], queryParams: { open: q.open || null, p: q.p || null } };
}

export const parseOpen = (s: string | null | undefined): string[] => (s || '').split(',').filter(Boolean);
export const formatOpen = (ids: string[]): string | null => (ids.length ? ids.join(',') : null);

/** The open list with one record toggled: out when it is in, else appended. The others are left alone. */
export const toggleOpen = (ids: string[], id: string): string[] => (ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id]);
