import { describe, expect, it } from 'vitest';
import { motifAt, motifLine, motifsOf, pitchName, pitchRange } from './roll';
import type { LaneItem, Note } from './types';

describe('pitches', () => {
  it('names concert pitches', () => {
    expect(pitchName(60)).toBe('C4');
    expect(pitchName(61)).toBe('D♭4');
  });
  it('shows the middle 96 % of the notes, at least two octaves', () => {
    const items: LaneItem[] = Array.from({ length: 100 }, (_, i) => [i, 0.5, 60 + (i % 5), 1]);
    // 60–64 plus two rows each side is 58–66; widened to two octaves around it.
    expect(pitchRange(items)).toEqual([50, 74]);
    expect(pitchRange([])).toEqual([55, 79]);
  });
});

describe('motifs', () => {
  const notes: Note[] = [
    { id: 'a', t: 0, title: 'A', motif: { label: 'The call', ranges: [[10, 12], [30, 32], [50, 52]] } },
    { id: 'b', t: 5, title: 'B' },
  ];
  const motifs = motifsOf(notes);
  it('collects the marked motifs', () => {
    expect(motifs).toEqual([{ note: 'a', label: 'The call', ranges: [[10, 12], [30, 32], [50, 52]] }]);
  });
  it('finds the range that holds now, else the active note', () => {
    expect(motifAt(motifs, 31, null)).toEqual({ m: motifs[0], i: 1 });
    expect(motifAt(motifs, 20, 'a')).toEqual({ m: motifs[0], i: -1 });
    expect(motifAt(motifs, 20, 'b')).toBeNull();
  });
  it('captions the position', () => {
    expect(motifLine({ m: motifs[0], i: 0 })).toBe('The call · first statement');
    expect(motifLine({ m: motifs[0], i: 1 })).toBe('The call · return 1 of 2');
    expect(motifLine({ m: motifs[0], i: -1 })).toBe('The call · 2 returns marked');
    expect(motifLine(null)).toBe('');
  });
});
