import { describe, expect, it } from 'vitest';
import { noteWindow } from './pure';
import type { Note } from '../core/types';

const notes: Note[] = [
  { id: 'late', t: 50, title: 'Late' },
  { id: 'quote', t: 20, title: 'A quote', kind: 'literature' },
  { id: 'early', t: 5, title: 'Early' },
];

describe('noteWindow', () => {
  it('starts a little before the note and runs to the next authored note, in time order', () => {
    expect(noteWindow(notes, 'early', 100)).toEqual([0, 50]);
    expect(noteWindow(notes, 'early', 100, 2)).toEqual([3, 50]);
  });
  it('runs to the end of the track after the last note', () => {
    expect(noteWindow(notes, 'late', 100)).toEqual([42, 100]);
  });
  it('is null for a note that is not there, or a literature note', () => {
    expect(noteWindow(notes, 'none', 100)).toBeNull();
    expect(noteWindow(notes, 'quote', 100)).toBeNull();
  });
});
