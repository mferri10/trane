import { lane, pathChange, pathClipKey, pathGroups, pathItems, pathKind, pathMark, pathMatcher, pathSpan, strikeAt, yearLine } from './path-pure';

const seg = (...p: string[]) => p.map((path) => ({ path })) as never;

describe('the paths', () => {
  it('names the kind of a path', () => {
    expect(pathKind('player')).toBe('A player');
    expect(pathKind('measure')).toBe('The sound');
    expect(pathKind('other')).toBe('A path');
  });

  it('counts the clips and spans the years', () => {
    expect(pathSpan({ steps: 5, from: 1953, to: 1960 })).toBe('5 clips · 1953–1960');
    expect(pathSpan({ steps: 4, from: 1956, to: 1956 })).toBe('4 clips · 1956');
    expect(pathSpan({ steps: 1, from: null, to: null })).toBe('1 clip');
  });

  it('keys a mark by the path and the track, not by the place', () => {
    expect(pathMark('term-vamp', 'kind-of-blue/so-what')).toBe('term-vamp/kind-of-blue/so-what');
    expect(pathClipKey('term-vamp', 'kind-of-blue/so-what')).toBe('path:term-vamp:kind-of-blue/so-what');
  });

  it('says when a path changed and how many clips are new', () => {
    expect(pathChange({ created: '2026-12-19', changed: '2026-12-19', grew: false })).toEqual({ day: '2026-12-19', grew: false, fresh: 0 });
    expect(pathChange({ created: '2026-12-19', changed: '2026-12-25', grew: true }, [{ new: false }, { new: true }, { new: true }]))
      .toEqual({ day: '2026-12-25', grew: true, fresh: 2 });
    expect(pathChange({ created: null, changed: null, grew: false })).toBeNull();
  });

  it('is one route with the open path in it', () => {
    expect(pathMatcher(seg('v2', 'paths'))!.posParams).toEqual({});
    expect(pathMatcher(seg('v2', 'paths', 'term-vamp'))!.posParams!['id'].path).toBe('term-vamp');
    expect(pathMatcher(seg('v2', 'paths', 'a', 'b'))).toBeNull();
    expect(pathMatcher(seg('v2', 'record'))).toBeNull();
    expect(pathMatcher(seg('v2'))).toBeNull();
  });

  it('groups the paths by kind, the earliest first, with no empty group', () => {
    const p = (title: string, kind: 'player' | 'term' | 'measure', from: number | null) => ({ title, kind, from });
    const g = pathGroups([p('b', 'term', 1956), p('c', 'player', 1965), p('a', 'term', 1956), p('d', 'term', 1928), p('e', 'term', null)]);
    expect(g.map((x) => x.name)).toEqual(['A player', 'An idea']);
    expect(g[1].paths.map((x) => x.title)).toEqual(['d', 'a', 'b', 'e']);
  });
});

describe('the line of years', () => {
  const runs = [[1959, 1956, 1959], [1956, 1960], [null, 1959]];
  const line = yearLine([1950, 1956, 1959, 1960, 2025, null], runs);
  it('gives a year the room of the most covers one path has in it, and an empty year next to none', () => {
    expect(line.cols.map((c) => c.year)).toEqual([1950, 1956, 1959, 1960, 2025]);
    expect(line.cols.map((c) => c.hit)).toEqual([false, true, true, true, false]);
    // 1950 bare 30, 5 empty, 1956 one cover 58, 2 empty, 1959 two covers 112, 1960 58, 64 empty, 2025 bare 30
    expect(line.total).toBe(30 + 5 + 58 + 2 + 112 + 58 + 64 + 30);
    expect(line.at.get(1956)).toBeCloseTo(((30 + 5 + 29) / line.total) * 100);
  });
  it('stands the covers from the earliest to the latest, those of one year side by side around it', () => {
    const l = lane(line, runs[0]);
    expect(l.map((s) => s.i)).toEqual([1, 0, 2]);
    expect(l[0].x).toBeCloseTo(line.at.get(1956)!);
    expect((l[1].x + l[2].x) / 2).toBeCloseTo(line.at.get(1959)!);
    expect(((l[2].x - l[1].x) / 100) * line.total).toBeCloseTo(54);
  });
  it('leaves out a step with no year, and draws nothing with no year at all', () => {
    expect(lane(line, runs[2]).map((s) => s.i)).toEqual([1]);
    expect(yearLine([null], [[null]]).cols).toEqual([]);
  });
});

describe('the play of a path', () => {
  const v = { path: { id: 'term-vamp', title: 'Vamps' }, steps: [{ track: 'r/one', record: 'r', slug: 'one', title: 'One', start: 10, end: 40 }] } as never;
  it('plays the clips, or the whole tracks from their start', () => {
    expect(pathItems(v, 'clips')).toEqual([{ album: 'r', track: 'one', v2: true, clip: { key: 'path:term-vamp:r/one', start: 10, end: 40, label: 'Vamps · One' } }]);
    expect(pathItems(v, 'whole')).toEqual([{ album: 'r', track: 'one', v2: true, at: 0 }]);
  });
  it('keeps the clip for a click inside its window only', () => {
    const s = { start: 10, end: 40 };
    expect(strikeAt(s, 'clips', 20)).toEqual({ at: 20 });
    expect(strikeAt(s, 'clips', 40)).toEqual({ at: 40, clip: null });
    expect(strikeAt(s, 'clips', 5)).toEqual({ at: 5, clip: null });
    expect(strikeAt(s, 'whole', 20)).toEqual({ at: 20, clip: null });
  });
});
