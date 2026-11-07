// The page's pure part: the order of the blocks with the era headers between them, which stop a record belongs to,
// which block is current for a scroll position, the URL, and the window one lit note spans on the manifesto's strip.
// Tested in pure.spec.ts.

import type { Era, Note, Thread, TimelineRecord, Trace } from '../core/types';

export type PageItem = { kind: 'era'; era: Era; empty: boolean } | { kind: 'stop'; r: TimelineRecord };

/** The classics in timeline order (recording order), with one era header before the first stop of each era.
 * An era with no stop is a header alone, before the first stop after it. */
export function pageItems(records: TimelineRecord[], eras: Era[]): PageItem[] {
  return withEras(records.filter((r) => r.role === 'classic'), eras);
}

/** The Albums tab's order (trane-a71, q1 B): true recording order, by each album's first session. A record without
 * a date sorts after the dated ones of its year; ties keep the timeline's order. The stops keep the timeline's. */
export function albumOrder(records: TimelineRecord[]): TimelineRecord[] {
  const key = (r: TimelineRecord) => r.recorded_on || `${r.year}-99`;
  return records.map((r, i) => ({ r, i })).sort((a, b) => (key(a.r) < key(b.r) ? -1 : key(a.r) > key(b.r) ? 1 : a.i - b.i)).map((x) => x.r);
}

/** The Albums tab: every record in `albumOrder`, with the era headers as on the page. */
export function albumItems(records: TimelineRecord[], eras: Era[]): PageItem[] {
  return withEras(albumOrder(records), eras);
}

/** `records` in their order, with one era header before the first record of each era. An era with no record is a
 * header alone (`empty`), before the first record after it, or at the end. */
function withEras(records: TimelineRecord[], eras: Era[]): PageItem[] {
  const pending = [...eras].sort((a, b) => a.from - b.from);
  const out: PageItem[] = [];
  for (const r of records) {
    while (pending.length && pending[0].from <= r.year) {
      const era = pending.shift()!;
      out.push({ kind: 'era', era, empty: !(era.to == null || r.year <= era.to) });
    }
    out.push({ kind: 'stop', r });
  }
  for (const era of pending) out.push({ kind: 'era', era, empty: true });
  return out;
}

/** The album pages in the Albums tab's order (`albumOrder`), and the one before and after `id` (an album id). A
 * record without an album page is skipped. Null at either end, and both null for an album not in the list. */
export function albumNeighbours(records: TimelineRecord[], id: string): { prev: TimelineRecord | null; next: TimelineRecord | null } {
  const list = albumOrder(records).filter((r) => r.album);
  const i = list.findIndex((r) => r.album === id);
  if (i < 0) return { prev: null, next: null };
  return { prev: list[i - 1] ?? null, next: list[i + 1] ?? null };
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

/** `#/stops/<id>?p=<panes>`: the commands and the query for the router. An old `open` (the unfold of trane-a56)
 * is always written away. */
export function pageUrl(id: string | null, q: { p?: string | null } = {}): { commands: string[]; queryParams: Record<string, string | null> } {
  return { commands: id ? ['/stops', id] : ['/stops'], queryParams: { open: null, p: q.p || null } };
}

/** A thread counts as heard when any of its clips' tracks is in the trace. A mark, never a count. */
export const heardThread = (th: Thread, trace: Trace | null | undefined): boolean =>
  !!trace && th.clips.some((c) => !!trace.tracks[`${c.album}/${c.track}`]);

/** The latest record in the trace, with its date: one line of memory for the rail head. Null when nothing was heard. */
export function lastHeard(records: TimelineRecord[], trace: Trace | null | undefined): { id: string; title: string; date: string } | null {
  if (!trace) return null;
  let best: { id: string; title: string; date: string } | null = null;
  for (const [id, date] of Object.entries(trace.records)) {
    const r = records.find((x) => x.id === id);
    if (r && (!best || date > best.date)) best = { id, title: r.title, date };
  }
  return best;
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
/** `2026-10-21` as "21 Oct 2026". Any other string is returned as it is. */
export function fmtDay(s: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s);
  return m ? `${+m[3]} ${MONTHS[+m[2] - 1] || m[2]} ${m[1]}` : s;
}

/** From `lead` seconds before the note (so its marker sits inside the window) to the next authored note, or to the
 * end of the track. Null when the note is not there. */
export function noteWindow(notes: Note[], id: string, duration: number, lead = 8): [number, number] | null {
  const authored = notes.filter((n) => n.kind !== 'literature').sort((p, q) => p.t - q.t);
  const i = authored.findIndex((n) => n.id === id);
  if (i < 0) return null;
  const next = authored[i + 1];
  return [Math.max(0, authored[i].t - lead), next ? next.t : duration];
}
