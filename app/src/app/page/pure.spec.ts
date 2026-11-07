import { describe, expect, it } from 'vitest';
import { albumItems, albumNeighbours, albumOrder, currentBlock, fmtDay, heardThread, lastHeard, noteWindow, pageItems, pageUrl, stopOf } from './pure';
import type { Era, Note, TimelineRecord } from '../core/types';

const rec = (id: string, year: number, role: TimelineRecord['role'], extra: Partial<TimelineRecord> = {}): TimelineRecord =>
  ({ id, title: id, artist: '', year, role, album: null, cousin: null, others: [], state: '', why: '', question: '', pairing: null, featured: null, ...extra });

const records = [
  rec('hot-fives', 1928, 'classic', { cousin: 'hot-cousin' }),
  rec('hot-cousin', 1960, 'avant'),
  rec('colossus', 1956, 'classic', { cousin: 'col-cousin', others: ['col-also'] }),
  rec('col-cousin', 1959, 'avant'),
  rec('col-also', 1957, 'also'),
  rec('kind-of-blue', 1959, 'classic'),
];
const eras: Era[] = [
  { id: 'early', from: 1917, to: 1929, title: 'Early', short: '' },
  { id: 'swing', from: 1930, to: 1944, title: 'Swing', short: '' },
  { id: 'hard-bop', from: 1955, to: 1958, title: 'Hard bop', short: '' },
  { id: '1959', from: 1959, to: 1959, title: '1959', short: '' },
  { id: 'later', from: 1965, to: null, title: 'Later', short: '' },
];

describe('pageItems', () => {
  it('puts the classics in timeline order with an era header before the first stop of each era', () => {
    const items = pageItems(records, eras).map((x) => (x.kind === 'era' ? `era:${x.era.id}${x.empty ? '!' : ''}` : x.r.id));
    expect(items).toEqual(['era:early', 'hot-fives', 'era:swing!', 'era:hard-bop', 'colossus', 'era:1959', 'kind-of-blue', 'era:later!']);
  });
  it('leaves cousins and further answers out of the order', () => {
    expect(pageItems(records, eras).filter((x) => x.kind === 'stop')).toHaveLength(3);
  });
  it('is the stops alone with no eras', () => {
    expect(pageItems(records, []).every((x) => x.kind === 'stop')).toBe(true);
  });
});

describe('stopOf', () => {
  it('is the classic itself, or the classic a cousin or a further answer belongs to', () => {
    expect(stopOf(records, 'colossus')).toBe('colossus');
    expect(stopOf(records, 'col-cousin')).toBe('colossus');
    expect(stopOf(records, 'col-also')).toBe('colossus');
    expect(stopOf(records, 'hot-cousin')).toBe('hot-fives');
  });
  it('is null for an unknown record', () => {
    expect(stopOf(records, 'nope')).toBeNull();
  });
});

describe('currentBlock', () => {
  const rects = [{ id: 'a', top: 100, bottom: 900 }, { id: 'b', top: 1000, bottom: 1800 }, { id: 'c', top: 1900, bottom: 2700 }];
  it('is the block that holds the point', () => {
    expect(currentBlock(rects, 500)).toBe('a');
    expect(currentBlock(rects, 1000)).toBe('b');
  });
  it('is the block whose top is nearest when the point falls between two', () => {
    expect(currentBlock(rects, 940)).toBe('b');
    expect(currentBlock([{ id: 'a', top: 100, bottom: 900 }, { id: 'b', top: 3000, bottom: 3800 }], 1200)).toBe('a');
  });
  it('is null above the first block, where the head is in view, and empty with no blocks', () => {
    expect(currentBlock(rects, 50)).toBeNull();
    expect(currentBlock([], 50)).toBeNull();
  });
  it('is the last block below the last one', () => {
    expect(currentBlock(rects, 5000)).toBe('c');
  });
});

describe('the URL', () => {
  it('names the stop, or the page alone at the head', () => {
    expect(pageUrl('kind-of-blue')).toEqual({ commands: ['/stops', 'kind-of-blue'], queryParams: { open: null, p: null } });
    expect(pageUrl(null, { p: 'text:intro' })).toEqual({ commands: ['/stops'], queryParams: { open: null, p: 'text:intro' } });
  });
  it('carries p, drops it when empty, and always writes an old open away', () => {
    expect(pageUrl('a', { p: '' }).queryParams).toEqual({ open: null, p: null });
    expect(pageUrl('a', { p: 'concept:vamp' }).queryParams).toEqual({ open: null, p: 'concept:vamp' });
  });
});

describe('the rail', () => {
  const trace = { records: { 'kind-of-blue': '2026-10-21', 'hot-fives': '2026-09-02', nope: '2027-01-01' }, tracks: { 'kob/so-what': '2026-10-21' } };
  const th = { id: 't', title: 'T', clips: [{ album: 'kob', track: 'so-what', start: 0, end: 1, label: '' }, { album: 'x', track: 'y', start: 0, end: 1, label: '' }] };
  it('marks a thread heard when any clip track is in the trace', () => {
    expect(heardThread(th, trace)).toBe(true);
    expect(heardThread({ ...th, clips: [th.clips[1]] }, trace)).toBe(false);
    expect(heardThread(th, null)).toBe(false);
  });
  it('names the latest record heard, ignoring ids not in the timeline', () => {
    expect(lastHeard(records, trace)).toEqual({ id: 'kind-of-blue', title: 'kind-of-blue', date: '2026-10-21' });
    expect(lastHeard(records, { records: {}, tracks: {} })).toBeNull();
    expect(lastHeard(records, null)).toBeNull();
  });
  it('formats a day', () => {
    expect(fmtDay('2026-10-21')).toBe('21 Oct 2026');
    expect(fmtDay('2026-01-05')).toBe('5 Jan 2026');
    expect(fmtDay('yesterday')).toBe('yesterday');
  });
});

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

describe('albumOrder', () => {
  it('sorts by the first session; an undated record after the dated ones of its year; ties keep their order', () => {
    const list = [
      rec('corners', 1956, 'classic', { recorded_on: '1956-10-09' }), rec('colossus', 1956, 'classic', { recorded_on: '1956-06-22' }),
      rec('undated', 1956, 'also'), rec('advance', 1956, 'also', { recorded_on: '1956-09-14' }), rec('hot', 1928, 'classic', { recorded_on: '1926-02-26' }),
      rec('twin-a', 1959, 'classic', { recorded_on: '1959-03-02' }), rec('twin-b', 1959, 'avant', { recorded_on: '1959-03-02' }),
    ];
    expect(albumOrder(list).map((r) => r.id)).toEqual(['hot', 'colossus', 'advance', 'corners', 'undated', 'twin-a', 'twin-b']);
  });
});

describe('albumItems', () => {
  it('keeps every record in the order given when none is dated, with the era headers', () => {
    const order = [records[0], records[2], records[4], records[3], records[5], records[1]];
    const items = albumItems(order, eras).map((x) => (x.kind === 'era' ? `era:${x.era.id}${x.empty ? '!' : ''}` : x.r.id));
    expect(items).toEqual(['era:early', 'hot-fives', 'era:swing!', 'era:hard-bop', 'colossus', 'col-also', 'era:1959', 'col-cousin', 'kind-of-blue', 'hot-cousin', 'era:later!']);
  });
});

describe('albumNeighbours', () => {
  const list = [rec('a', 1950, 'classic', { album: 'a' }), rec('b', 1951, 'also'), rec('c', 1952, 'avant', { album: 'c-album' }), rec('d', 1953, 'classic', { album: 'd' })];
  it('follows albumOrder', () => {
    const dated = [rec('x', 1956, 'classic', { album: 'x', recorded_on: '1956-10-01' }), rec('y', 1956, 'also', { album: 'y', recorded_on: '1956-06-01' })];
    expect(albumNeighbours(dated, 'y')).toEqual({ prev: null, next: dated[0] });
  });
  it('skips a record without an album page', () => {
    const n = albumNeighbours(list, 'c-album');
    expect([n.prev?.id, n.next?.id]).toEqual(['a', 'd']);
  });
  it('is null at the ends and for an unknown album', () => {
    expect(albumNeighbours(list, 'a').prev).toBeNull();
    expect(albumNeighbours(list, 'd').next).toBeNull();
    expect(albumNeighbours(list, 'nope')).toEqual({ prev: null, next: null });
  });
});
