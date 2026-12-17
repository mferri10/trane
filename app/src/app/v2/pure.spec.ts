import { clipsOf, contrastWords, figRows, groups, headPeople, headTags, leadLine, noteMarks, notesOf, recordMatcher, trackGroups, trackTags } from './pure';
import type { V2Connection, V2Factor, V2Record } from './types';

const factor = (over: Partial<V2Factor>): V2Factor => ({ id: 1, layer: 'sound', kind: 'measure:tempo', direction: 'aligned', strength: 0.5, line: 'a line', evidence: ['feature:1'], clip_a: null, clip_b: null, data: {}, ...over });
const conn = (over: Partial<V2Connection>): V2Connection => ({ other: 'b', strength: 1, direction: 'aligned', aligned: 1, oppositional: 0, shows: { aligned: true, oppositional: false }, same_leader: false, layers: {}, lines: {}, factors: [], ...over });
const seg = (...p: string[]) => p.map((path) => ({ path })) as never;

describe('the record route', () => {
  it('takes a record and an optional track, nothing else', () => {
    expect(recordMatcher(seg('v2', 'record', 'kind-of-blue'))!.posParams!['record'].path).toBe('kind-of-blue');
    expect(recordMatcher(seg('v2', 'record', 'kind-of-blue', 'so-what'))!.posParams!['track'].path).toBe('so-what');
    expect(recordMatcher(seg('v2'))).toBeNull();
    expect(recordMatcher(seg('v2', 'record'))).toBeNull();
    expect(recordMatcher(seg('album', 'x', 'y'))).toBeNull();
  });
});

describe('the figure', () => {
  it('has five rows in a fixed order, and an empty row for a layer that holds nothing', () => {
    const rows = figRows(conn({ layers: { sound: { aligned: 0, oppositional: 0.45, own: true }, social: { aligned: 0.84, oppositional: 0, own: false } }, lines: { sound: 's', social: 'p' } }));
    expect(rows.map((r) => r.name)).toEqual(['Players', 'Time', 'Critics', 'Sound', 'Tunes']);
    expect(rows[0]).toMatchObject({ alike: 0.84, apart: 0, own: false, holds: true, line: 'p' });
    expect(rows[1]).toMatchObject({ holds: false, line: '' });
    expect(rows[3]).toMatchObject({ alike: 0, apart: 0.45, holds: true });
  });
  it('draws no bar for a score under the floor of a factor, and none past 1', () => {
    const rows = figRows(conn({ layers: { critical: { aligned: 0.04, oppositional: 1.3, own: true } } }));
    expect(rows[2]).toMatchObject({ alike: 0, apart: 1 });
  });
});

describe('the lists', () => {
  const a = conn({ other: 'a', aligned: 1.2 });
  const both = conn({ other: 'both', aligned: 1.5, oppositional: 2.4, shows: { aligned: true, oppositional: true } });
  const same = conn({ other: 'same', aligned: 2.9, same_leader: true });
  const sameApart = conn({ other: 'same-apart', aligned: 2.1, oppositional: 1.6, same_leader: true, shows: { aligned: true, oppositional: true } });
  it('keeps the records of one leader apart, unless the two are set against each other', () => {
    const g = groups([a, both, same, sameApart]);
    expect(g.alike.map((c) => c.other)).toEqual(['both', 'a']);
    expect(g.apart.map((c) => c.other)).toEqual(['both', 'same-apart']);
    expect(g.same.map((c) => c.other)).toEqual(['same']);
  });
  it('lists every connection of a track, the strongest first', () => {
    const t = (other: string, al: number, op: number) => conn({ track: 'r/t', other, aligned: al, oppositional: op, shows: { aligned: al >= 1.8, oppositional: op >= 2.4 } });
    const g = trackGroups([t('x/1', 2, 0), t('x/2', 3, 2.5), { ...t('x/3', 9, 9), track: 'r/other' }], 'r/t');
    expect(g.alike.map((c) => c.other)).toEqual(['x/2', 'x/1']);
    expect(g.apart.map((c) => c.other)).toEqual(['x/2']);
  });
});

describe('the first line', () => {
  it('is the strongest contrast in the Apart list', () => {
    const c = conn({ factors: [factor({ direction: 'oppositional', strength: 0.3, line: 'weak' }), factor({ direction: 'oppositional', strength: 0.9, line: 'far apart' }), factor({ strength: 1, line: 'alike' })] });
    expect(leadLine(c, true)).toBe('far apart');
  });
  it('is never the date and never an embedding while another line exists', () => {
    const c = conn({
      layers: { historical: { aligned: 0.95, oppositional: 0, own: true }, sound: { aligned: 0.9, oppositional: 0, own: true }, social: { aligned: 0.4, oppositional: 0, own: true } },
      lines: { historical: 'recorded 2 months apart', sound: 'the drums parts sound alike to the embedding network', social: 'Elvin Jones plays drums on both' },
    });
    expect(leadLine(c, false)).toBe('Elvin Jones plays drums on both');
  });
  it('is what the two tracks share, for a pair of tracks', () => {
    const c = conn({ track: 'r/t', layers: { social: { aligned: 1, oppositional: 0, own: false } }, lines: { social: 'X leads both' },
      factors: [factor({ kind: 'embed:drums', strength: 0.9, line: 'embed' }), factor({ strength: 0.6, line: 'both have a fast tempo' })] });
    expect(leadLine(c, false)).toBe('both have a fast tempo');
  });
});

describe('the clips', () => {
  const f = factor({ clip_a: { start: 55, end: 85 }, clip_b: { start: 155, end: 185 } });
  it('gives the listener the clip of the track on the page as A', () => {
    expect(clipsOf(f, 'giant-steps/giant-steps', 'kind-of-blue/flamenco-sketches')!.a.start).toBe(55);
    expect(clipsOf(f, 'kind-of-blue/flamenco-sketches', 'giant-steps/giant-steps')!.a.start).toBe(155);
    expect(clipsOf(factor({}), 'a/x', 'b/y')).toBeNull();
  });
  it('shows the words of a critic who sets two records apart', () => {
    const c = factor({ kind: 'contrast', data: { passages: [{ author: 'Ashley Kahn', year: 2002, words: 'A is not B , neither in style nor in effect.' }] } });
    expect(contrastWords(c)).toEqual({ words: 'A is not B, neither in style nor in effect.', who: 'Ashley Kahn, 2002' });
    expect(contrastWords(factor({}))).toBeNull();
  });
});

describe('tags and texts', () => {
  const target = (track: string | null, start: number | null = null, dissent: string | null = null) => ({ track, start, end: null, origin: 'quote', ref: 'quote:x', named_by: null, dissent });
  const r = {
    record: { id: 'r', title: 'R', artist: 'Lea Leader' },
    tracks: [{ id: 'r/one', slug: 'one', disc: 1, position: 1, title: 'One', duration: 60, works: [{ mbid: 'w', title: 'One', tag: 'tune:one' }] }, { id: 'r/two', slug: 'two', disc: 1, position: 2, title: 'Two', duration: 60, works: [] }],
    personnel: [
      { tag: 'person:ed', name: 'Ed Engineer', roles: ['engineer', 'recording'], facts: [], tracks: null },
      { tag: 'person:sid', name: 'Sid Sideman', roles: ['drums (drum set)', 'drums'], facts: [], tracks: ['r/one'] },
      { tag: 'person:lea', name: 'Lea Leader', roles: ['tenor saxophone'], facts: [], tracks: null },
    ],
    tags: [
      { id: 'term:vamp', type: 'term', name: 'Vamp', short: '', targets: [target('r/one', 12)], named: null },
      { id: 'term:drone', type: 'term', name: 'Drone', short: '', targets: [target(null)], named: null },
      { id: 'style:modal-jazz', type: 'style', name: 'Modal jazz', short: '', targets: [target(null)], named: null },
      { id: 'style:cool-jazz', type: 'style', name: 'Cool jazz', short: '', targets: [target(null, null, 'denies')], named: null },
      { id: 'label:impulse', type: 'label', name: 'impulse!', short: '', targets: [target(null)], named: null },
      { id: 'person:lea', type: 'person', name: 'Lea Leader', short: '', targets: [target(null)], named: null },
    ],
    texts: [
      { id: 3, kind: 'note', track: 'r/one', t: null, body: 'whole', sources: null },
      { id: 2, kind: 'note', track: 'r/one', t: 40, body: 'late', sources: [{ short: 'Kahn 2002' }], reason: 'source', where: 'the solo' },
      { id: 1, kind: 'note', track: 'r/one', t: 5, body: 'early', sources: null, reason: 'form' },
      { id: 4, kind: 'note', track: 'r/two', t: 1, body: 'other', sources: null },
    ],
  } as unknown as V2Record;
  it('puts the styles, the label and the whole-record terms in the head; a refused name is no chip', () => {
    expect(headTags(r.tags).map((t) => t.id)).toEqual(['style:modal-jazz', 'label:impulse', 'term:drone']);
  });
  it('lists who plays, the leader first, and no engineer', () => {
    expect(headPeople(r).map((p) => p.name)).toEqual(['Lea Leader', 'Sid Sideman']);
  });
  it('puts a term of a track and its tune on the track', () => {
    expect(trackTags(r, r.tracks[0])).toEqual([{ id: 'term:vamp', name: 'Vamp', at: 12 }, { id: 'tune:one', name: 'One', at: null }]);
    expect(trackTags(r, r.tracks[1])).toEqual([]);
  });
  it('orders the notes of a track by time, the untimed last, and marks only the timed ones', () => {
    const ns = notesOf(r, 'r/one');
    expect(ns.map((n) => n.body)).toEqual(['early', 'late', 'whole']);
    expect(noteMarks(ns).map((m) => [m.t, m.kind])).toEqual([[5, undefined], [40, 'literature']]);
  });
});
