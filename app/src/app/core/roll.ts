// The note lane maths: pitch rows, motifs and their captions. Pure functions; the SVG is NoteRollComponent.

import type { LaneItem, Note } from './types';

export const ROLL_H = 120;
export const ROLL_WINDOW = 10; // seconds on screen
export const ROLL_HEAD = 0.35; // playhead position, as a share of the width
export const ROLL_GUTTER = 26; // px for the octave labels
const NAMES = ['C', 'D♭', 'D', 'E♭', 'E', 'F', 'G♭', 'G', 'A♭', 'A', 'B♭', 'B'];

export const pitchName = (p: number): string => `${NAMES[p % 12]}${Math.floor(p / 12) - 1}`;

/** The pitch rows to show: the middle 96 % of the notes, at least two octaves. */
export function pitchRange(items: LaneItem[]): [number, number] {
  const ps = items.map((n) => n[2]).sort((a, b) => a - b);
  if (!ps.length) return [55, 79];
  let lo = ps[Math.floor(ps.length * 0.02)] - 2, hi = ps[Math.ceil(ps.length * 0.98) - 1] + 2;
  while (hi - lo < 24) { lo--; hi++; }
  return [lo, hi];
}

export interface Motif { note: string; label: string; ranges: [number, number][] }
export interface MotifHit { m: Motif; i: number }

/** The motifs marked in the notes. */
export const motifsOf = (notes: Note[]): Motif[] =>
  notes.filter((n) => n.motif?.ranges?.length).map((n) => ({ note: n.id, label: n.motif!.label, ranges: n.motif!.ranges }));

/** Where `now` sits among the motifs: the motif that holds it, else the active note's motif. */
export function motifAt(motifs: Motif[], now: number, activeNote: string | null | undefined): MotifHit | null {
  for (const m of motifs) {
    const i = m.ranges.findIndex(([a, b]) => a <= now && now < b);
    if (i >= 0) return { m, i };
  }
  const m = motifs.find((x) => x.note === activeNote);
  return m ? { m, i: -1 } : null;
}

/** What the caption says about a motif position. */
export function motifLine(hit: MotifHit | null): string {
  if (!hit) return '';
  const { m, i } = hit, n = m.ranges.length - 1;
  if (i === 0) return `${m.label} · first statement`;
  if (i > 0) return n === 1 ? `${m.label} · the return` : `${m.label} · return ${i} of ${n}`;
  return `${m.label} · ${n} return${n === 1 ? '' : 's'} marked`;
}
