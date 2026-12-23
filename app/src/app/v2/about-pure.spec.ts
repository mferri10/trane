import { cameWords, keptRows, miniBoard, shareWords, stageView, stanceWords, type AboutRow } from './about-pure';
import type { V2RecordLine } from './types';

const row = (over: Partial<AboutRow>): AboutRow => ({ other: 'b', strength: 1, direction: 'aligned', aligned: 1, oppositional: 0, shows: { aligned: true, oppositional: false }, same_leader: false, layers: {}, lines: {}, factors: [], ...over });
const line = (id: string, year: number): V2RecordLine => ({ id, title: id.toUpperCase(), artist: 'x', year, recorded_on: null, label: null, featured: null, tracks: 1, connections: 0, cover: null });

describe('the About page', () => {
  it('names the stages of an ingest and marks the ones that call a model', () => {
    const v = stageView(['resolve', 'evidence', 'push', 'later']);
    expect(v.map((s) => s.label)).toEqual(['Record', 'Evidence', 'Cloud', 'later']);
    expect(v.map((s) => s.model)).toEqual([false, true, false, false]);
  });

  it('gives a stance its words, and none to a source that no rule places', () => {
    expect(stanceWords('musician')).toBe('the musician’s own words');
    expect(stanceWords('unset')).toBeNull();
  });

  it('draws the board in small inside its box', () => {
    const b = miniBoard({ a: [0, 0], b: [1000, 0], c: [500, 400] }, [{ a: 'a', b: 'b' }, { a: 'a', b: 'gone' }])!;
    expect(b.cards.map((c) => c.id)).toEqual(['a', 'b', 'c']);
    for (const c of b.cards) { expect(c.x).toBeGreaterThan(0); expect(c.x).toBeLessThan(100); expect(c.y).toBeGreaterThan(0); expect(c.y).toBeLessThan(100); }
    expect(b.curves.length).toBe(1);          // a pair with a record that left draws nothing
    expect(b.curves[0]).toMatch(/^M[\d.]+ [\d.]+Q[\d.]+ [\d.]+ [\d.]+ [\d.]+$/);
    expect(b.ratio).toBeGreaterThan(1);
    expect(miniBoard({}, [])).toBeNull();
  });

  it('lists the kept connections: alike first, in the order of the curator', () => {
    const records = new Map([line('b', 1960), line('c', 1961), line('d', 1962)].map((r) => [r.id, r]));
    const rows = [
      row({ other: 'b', curated: { list: 'apart', position: 1 }, story: { head: 'Apart', body: '', sentences: [], sources: [] }, layers: { sound: { aligned: 0, oppositional: 0.4, own: true } } as never }),
      row({ other: 'c', curated: { list: 'alike', position: 2 }, story: { head: 'Second', body: '', sentences: [], sources: [] } }),
      row({ other: 'd', curated: { list: 'alike', position: 1 }, story: { head: 'First', body: '', sentences: [], sources: [] }, layers: { critical: {}, social: {} } as never }),
      row({ other: 'e', curated: { list: 'alike', position: 3 } }),   // a record that the bundle does not hold
      row({ other: 'c', curated: null }),
    ];
    const k = keptRows(rows, records);
    expect(k.map((r) => r.head)).toEqual(['First', 'Second', 'Apart']);
    expect(k[0].layers).toEqual(['Players', 'Critics']);      // in the order of the figure
    expect(k[1].layers).toEqual([]);
    expect(k[2]).toMatchObject({ list: 'apart', title: 'B', year: 1960, layers: ['Sound'] });
  });

  it('says where the records came from', () => {
    expect(cameWords(2, 39)).toBe('2 of 39 records came in by a job. The other 37 came from the first version.');
    expect(cameWords(0, 37)).toBe('No record came in by a job yet. All 37 came from the first version.');
    expect(cameWords(3, 3)).toBe('All 3 records came in by a job.');
  });

  it('counts who shares the horn lane', () => {
    expect(shareWords(3)).toBe('three players, one lane');
    expect(shareWords(1)).toBeNull();
  });
});
