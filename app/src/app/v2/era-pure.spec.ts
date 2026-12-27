import { alsoLine, eraCount, eraLine, eraMatcher, eraSpan, hearItems, litWords, passageCite, passagesOf } from './era-pure';
import { pathMatcher } from './path-pure';
import type { V2Era, V2EraPassage } from './types';

const seg = (...p: string[]) => p.map((path) => ({ path })) as never;
const era = (id: string, from: number, to: number, records: string[]) => ({ id, name: id, from, to, records, text: null }) as unknown as V2Era;
const passage = (o: Partial<V2EraPassage>) => ({ words: '', speaker: '', cite: 'A Book', pages: '', href: '', ...o }) as V2EraPassage;

describe('the eras', () => {
  it('has an address that no path has', () => {
    expect(eraMatcher(seg('v2', 'eras'))!.posParams).toEqual({});
    expect(eraMatcher(seg('v2', 'eras', 'bebop'))!.posParams!['id'].path).toBe('bebop');
    expect(eraMatcher(seg('v2', 'paths', 'bebop'))).toBeNull();
    expect(eraMatcher(seg('v2', 'eras', 'bebop', 'x'))).toBeNull();
    expect(pathMatcher(seg('v2', 'eras', 'bebop'))).toBeNull();
  });

  it('sets every bar and every record on one line', () => {
    const years: Record<string, number> = { a: 1920, b: 1920, c: 1929, d: 1939 };
    const l = eraLine([era('one', 1920, 1929, ['a', 'b', 'c']), era('two', 1925, 1934, ['d', 'x'])], (r) => years[r] ?? null);
    expect(l.years).toBe(20);
    expect(l.ticks).toEqual([{ year: 1920, x: 0 }, { year: 1930, x: 50 }]);
    expect([l.rows[0].left, l.rows[0].width, l.rows[0].flip, l.rows[0].deep]).toEqual([0, 50, false, 2]);
    expect(l.rows[0].boxes.map((b) => [b.id, b.x, b.row])).toEqual([['a', 2.5, 0], ['b', 2.5, 1], ['c', 47.5, 0]]);
    expect(l.rows[1].boxes).toEqual([{ id: 'd', year: 1939, x: 97.5, row: 0 }]);      // outside its bar; `x` has no year
  });

  it('holds an era of one record, and no era at all', () => {
    const l = eraLine([era('new', 2024, 2024, ['a'])], () => 2024);
    expect([l.years, l.rows[0].width, l.rows[0].boxes[0].x]).toEqual([1, 100, 50]);
    expect(eraLine([], () => null)).toEqual({ years: 0, ticks: [], rows: [] });
    expect(eraSpan({ from: 2024, to: 2024 })).toBe('2024');
    expect(eraSpan({ from: 1944, to: 1954 })).toBe('1944–1954');
  });

  it('counts the records, and the listened ones when somebody can mark', () => {
    expect(eraCount(6, 2)).toBe('6 records, 2 listened');
    expect(eraCount(1, 0)).toBe('1 record, 0 listened');
    expect(eraCount(6, null)).toBe('6 records');
  });

  it('marks the words that the text lifts from a passage', () => {
    expect(litWords('He was the inventor of bop, who left.', ['Hence “the inventor of bop,” he says.']))
      .toEqual([{ text: 'He was ', on: false }, { text: 'the inventor of bop', on: true }, { text: ', who left.', on: false }]);
    expect(litWords('to "whiten" the music', ['an attempt “to ‘whiten’ the music”'])).toEqual([{ text: 'to "whiten" the music', on: true }]);
    expect(litWords('Nothing here.', ['No quote.'])).toEqual([{ text: 'Nothing here.', on: false }]);
    expect(litWords('', ['“a”'])).toEqual([]);
  });

  it('names the speaker, the book and the page of a passage', () => {
    expect(passageCite(passage({ speaker: 'Monk', cite: 'Kelley, *Monk*, 2009', pages: '135' }))).toBe('Monk, in Kelley, *Monk*, 2009, p. 135');
    expect(passageCite(passage({ pages: '5–6' }))).toBe('A Book, pp. 5–6');
    expect(passageCite(passage({}))).toBe('A Book');
  });

  it('writes one line of source for the passages of one place', () => {
    const p = passagesOf({ sentences: [], passages: [passage({ words: 'a' }), passage({ words: 'b' }), passage({ words: 'c', cite: 'Another' }), passage({ words: 'd' })] });
    expect(p.map((x) => [x.cite, x.words.length])).toEqual([['A Book', 2], ['Another', 1], ['A Book', 1]]);
  });

  it('plays the tracks of a dispute whole', () => {
    expect(hearItems(['kind-of-blue/so-what'])).toEqual([{ album: 'kind-of-blue', track: 'so-what', v2: true, at: 0 }]);
  });

  it('says what else critics call a record', () => {
    const a = (name: string, record = true) => ({ tag: '', name, sources: 1, record });
    expect(alsoLine([a('Hard bop'), a('West Coast jazz'), a('Modal jazz', false)])).toBe('Critics also say hard bop, West Coast jazz; of single tracks, modal jazz');
    expect(alsoLine([a('Latin jazz', false)])).toBe('Critics say of single tracks: Latin jazz');
    expect(alsoLine([])).toBe('');
  });
});
