// The pure rules of the eras (trane-a122), tested in `era-pure.spec.ts`.

import type { UrlMatchResult, UrlSegment } from '@angular/router';
import type { PlayReq } from '../core/player.service';
import type { V2Era, V2EraAlso, V2EraDispute, V2EraPassage } from './types';

/** `v2/eras` and `v2/eras/<id>` as ONE route, so the line stays in place when an era opens in it. The eras have an
 * address of their own: under `v2/paths/` the id of an era would read as the id of a path. */
export function eraMatcher(segs: UrlSegment[]): UrlMatchResult | null {
  if (segs[0]?.path !== 'v2' || segs[1]?.path !== 'eras' || segs.length > 3) return null;
  return { consumed: segs, posParams: segs[2] ? { id: segs[2] } : {} };
}

/* ---------------- the line of years ---------------- */

export interface EraBox { id: string; year: number; /** The middle of the year, in percent of the line. */ x: number; /** 0 for the first record of a year, 1 for the one under it. */ row: number }
export interface EraRow { era: V2Era; left: number; width: number; /** The years stand at the left of a bar that ends near the right end. */ flip: boolean; boxes: EraBox[]; /** The most records of one year. */ deep: number }
export interface EraLine { /** The number of years on the line. */ years: number; ticks: { year: number; x: number }[]; rows: EraRow[] }

/** One axis for every era, a year as wide as any other: here the length of a bar is the length of a style. It holds
 * every year of an era and of a record. A record outside the years of its era stands at its own year, beside the bar.
 * The records of one year stand under each other, so each can be counted. */
export function eraLine(eras: readonly V2Era[], yearOf: (record: string) => number | null): EraLine {
  const all = eras.flatMap((e) => [e.from, e.to, ...e.records.map(yearOf)]).filter((y): y is number => !!y);
  if (!all.length) return { years: 0, ticks: [], rows: [] };
  const first = Math.min(...all), years = Math.max(...all) + 1 - first;
  const at = (year: number) => ((year - first) / years) * 100;
  const ticks = [];
  for (let y = Math.ceil(first / 10) * 10; y < first + years; y += 10) ticks.push({ year: y, x: at(y) });
  const rows = eras.map((era) => {
    const seen = new Map<number, number>();
    const boxes = era.records.flatMap((id) => {
      const year = yearOf(id);
      if (!year) return [];
      const row = seen.get(year) ?? 0;
      seen.set(year, row + 1);
      return [{ id, year, x: at(year + 0.5), row }];
    });
    return { era, left: at(era.from), width: at(era.to + 1) - at(era.from), flip: at(era.to + 1) > 85, boxes, deep: Math.max(1, ...seen.values()) };
  });
  return { years, ticks, rows };
}

/** "6 records, 2 listened"; `heard` is null when nobody can mark. */
export function eraCount(records: number, heard: number | null): string {
  return `${records} record${records === 1 ? '' : 's'}${heard === null ? '' : `, ${heard} listened`}`;
}

export const eraSpan = (e: Pick<V2Era, 'from' | 'to'>): string => (e.from === e.to ? `${e.from}` : `${e.from}–${e.to}`);

/* ---------------- a dispute ---------------- */

const plain = (s: string): string => s.replace(/[‘’“”"]/g, "'").toLowerCase();

/** A passage in pieces: `on` marks the words that the text lifts from it. The text and its passage may differ in the
 * form of a quotation mark; nothing else. */
export function litWords(words: string, texts: readonly string[]): { text: string; on: boolean }[] {
  const hay = plain(words), hit = new Array<boolean>(words.length).fill(false);
  for (const text of texts) {
    for (const [, q] of text.matchAll(/“([^”]+)”/g)) {
      const needle = plain(q).replace(/^[\s.,;:]+|[\s.,;:]+$/g, '');
      if (!needle) continue;
      for (let i = hay.indexOf(needle); i >= 0; i = hay.indexOf(needle, i + needle.length)) hit.fill(true, i, i + needle.length);
    }
  }
  const out: { text: string; on: boolean }[] = [];
  for (let i = 0, from = 0; i < words.length; i++) {
    if (i + 1 < words.length && hit[i + 1] === hit[from]) continue;
    out.push({ text: words.slice(from, i + 1), on: hit[from] });
    from = i + 1;
  }
  return out;
}

/** Who says it, and where: "Thelonious Monk, in Robin D. G. Kelley, *Thelonious Monk*, 2009, p. 135". */
export function passageCite(p: Pick<V2EraPassage, 'speaker' | 'cite' | 'pages'>): string {
  const pages = p.pages ? `, ${/[–,-]/.test(p.pages) ? 'pp.' : 'p.'} ${p.pages}` : '';
  return `${p.speaker ? `${p.speaker}, in ` : ''}${p.cite}${pages}`;
}

/** The passages of a dispute, in their order. Those that follow each other from one place share its line. */
export function passagesOf(d: Pick<V2EraDispute, 'sentences' | 'passages'>): { cite: string; href: string; words: { text: string; on: boolean }[][] }[] {
  const texts = d.sentences.map((s) => s.text), out: { cite: string; href: string; words: { text: string; on: boolean }[][] }[] = [];
  for (const p of d.passages) {
    const cite = passageCite(p), words = litWords(p.words, texts), last = out.at(-1);
    if (last?.cite === cite) last.words.push(words); else out.push({ cite, href: p.href, words: [words] });
  }
  return out;
}

/** The key of "Hear it" on the one player: its tracks play as one run, so the music stops after the last one. */
export const eraRunKey = (era: string, dispute: number): string => `era:${era}:${dispute}`;

/** The tracks of "Hear it", whole, from their start. */
export function hearItems(tracks: readonly string[]): PlayReq[] {
  return tracks.map((t) => { const i = t.indexOf('/'); return { album: t.slice(0, i), track: t.slice(i + 1), v2: true, at: 0 }; });
}

/* ---------------- a record ---------------- */

/** The name of a style inside a sentence: "free jazz", but "West Coast jazz". */
const inline = (name: string): string => (/^Latin\b/.test(name) || /[A-Z]/.test(name.slice(1)) ? name : name[0].toLowerCase() + name.slice(1));

/** "Critics also say hard bop, post-bop; of single tracks, modal jazz". Empty when they give no other name. */
export function alsoLine(also: readonly V2EraAlso[]): string {
  const on = also.filter((a) => a.record).map((a) => inline(a.name)), tracks = also.filter((a) => !a.record).map((a) => inline(a.name));
  if (!on.length && !tracks.length) return '';
  if (!on.length) return `Critics say of single tracks: ${tracks.join(', ')}`;
  return `Critics also say ${on.join(', ')}${tracks.length ? `; of single tracks, ${tracks.join(', ')}` : ''}`;
}
