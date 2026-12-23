import { READ, ZOOM_MAX, aim, between, boxOf, claimHeads, clipsOf, clock, contrastWords, detailWords, essayParts, figRows, flyStep, fold, glossaryOf, greyPath, groups, hang, headPeople, headTags, initials, jobView, laneShapes, leadLine, lineOn, linesOf, mapLines, markRows, midOf, noteMarks, notesOf, posterSize, recordMatcher, restCam, searchRecords, trackGroups, trackTags, travel, wallOf, whyOf, yearsOf, zoomAt } from './pure';
import type { IngestRequest, V2Claim, V2Connection, V2Factor, V2MapLine, V2Player, V2Record, V2RecordLine, V2Search, V2TagLine } from './types';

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

describe('what the books say', () => {
  const claim = (id: string, relation: V2Claim['relation'], subject: string | null, object: string | null = null): V2Claim => ({ id, relation, side: 'music', weight: 3, line: id, subject, object, voices: 1, said: [] });
  it('puts what the tag did before what others took from it', () => {
    const list = [claim('a', 'from', 'person:y', 'person:x'), claim('b', 'break', 'person:x'), claim('c', 'first', 'person:x'), claim('d', 'against', 'person:y', 'person:x'), claim('e', 'first', 'person:x'), claim('f', 'brought', 'person:y', 'person:x')];
    expect(claimHeads(list, 'person:x').map((h) => [h.name, h.claims.map((c) => c.id).join('')])).toEqual([
      ['First', 'ce'], ['Broke with', 'b'], ['Set against', 'd'], ['What others took', 'a'], ['In claims about others', 'f'],
    ]);
    expect(claimHeads([], 'person:x')).toEqual([]);
  });
});

describe('the light strip', () => {
  const strip = { horn: [0, 100], piano: null, bass: [50, 0], drums: [20, 20] };
  it('draws four lanes in a fixed order, and a flat one for an instrument that does not play', () => {
    const l = laneShapes(strip, 104);
    expect(l.map((x) => x.lane)).toEqual(['horn', 'piano', 'bass', 'drums']);
    expect(l.map((x) => x.flat)).toEqual([false, true, false, false]);
    expect(l[0].d).toBe('M0.0 12.6L360.0 1.0L360.0 25.0L0.0 13.4Z');   // around its own line, 12 px to each side
    expect(l[1].d).toBe('M0.0 38.6L360.0 38.6L360.0 39.4L0.0 39.4Z');
    expect(laneShapes(null, 104).every((x) => x.flat)).toBe(true);
  });
  it('is one shape when the listener is blind', () => {
    expect(greyPath(strip, 90)).toBe('M0.0 30.0L360.0 15.0L360.0 75.0L0.0 60.0Z');
    expect(greyPath(null, 90)).toContain('M0.0 44.6L360.0 44.6');
  });
  it('puts numbers that would cover each other in rows', () => {
    expect(markRows([0, 47, 585, 650], 1224, 838, 21)).toEqual([0, 0, 0, 0]);
    expect(markRows([0, 47, 585, 650], 1224, 358, 21)).toEqual([0, 1, 0, 1]);
    expect(markRows([10, 10, 10, 300], 300, 600, 21)).toEqual([0, 1, 2, 0]);
    expect(markRows([], 300, 600, 21)).toEqual([]);
  });
});

describe('the head of a record', () => {
  it('has initials with no nickname', () => {
    expect(['Clifton “Jiggs” Chase', 'Tisziji Muñoz', 'Johnny Hodges, Otto Hardwick', 'Bob "Sticks" Drummer', 'Ólafur Arnalds'].map(initials)).toEqual(['CC', 'TM', 'JHO', 'BD', 'ÓA']);
  });
  it('gives a long title a smaller size', () => {
    expect(['Pharoah', 'Journey in Satchidananda', 'The Black Saint and the Sinner Lady', 'Never No Lament (Blanton–Webster Band) and one more long tail'].map(posterSize)).toEqual(['xl', 'l', 'm', 's']);
  });
  it('folds an essay after its first paragraph', () => {
    expect(essayParts('One.\n\nTwo.\n\nThree.')).toEqual({ first: 'One.', rest: 'Two.\n\nThree.' });
    expect(essayParts('One.')).toEqual({ first: 'One.', rest: '' });
  });
  it('says what stands behind Detail', () => {
    expect(detailWords(0, 0, 0)).toBe('tempo');
    expect(detailWords(1, 5, 2)).toBe('tempo · 1 tag · 5 alike · 2 apart');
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

/* ---------------- the home screen (trane-a98) ---------------- */

const line = (a: string, b: string, over: Partial<V2MapLine> = {}): V2MapLine => ({ a, b, strength: 1, aligned: true, oppositional: false, same_leader: false, layers: { social: [0.6, 0], sound: [0.3, 0] }, ...over });

describe('the lines of the map', () => {
  it('reads a connection as the lists of the record page do', () => {
    expect(lineOn(line('a', 'b'), 'all')).toMatchObject({ alike: true, apart: false, obvious: false, score: 1 });
    expect(lineOn(line('a', 'b', { oppositional: true }), 'all')).toMatchObject({ alike: true, apart: true, obvious: false });
    // Two records of one leader: only alike is obvious; apart is news, and only apart.
    expect(lineOn(line('a', 'b', { same_leader: true }), 'all')).toMatchObject({ alike: false, apart: false, obvious: true });
    expect(lineOn(line('a', 'b', { same_leader: true, oppositional: true }), 'all')).toMatchObject({ alike: false, apart: true, obvious: false });
  });
  it('reads one layer by its own two scores, and nothing under the floor of a layer', () => {
    const l = line('a', 'b', { layers: { sound: [0.05, 0.6], social: [0.9, 0], critical: [0.09, 0.02] } });
    expect(lineOn(l, 'sound')).toMatchObject({ alike: false, apart: true, score: 0.6 });
    expect(lineOn(l, 'social')).toMatchObject({ alike: true, apart: false, score: 0.9 });
    expect(lineOn(l, 'critical')).toBeNull();
    expect(lineOn(l, 'tune')).toBeNull();
  });
  it('draws the best connections of each record, and a line that either record keeps', () => {
    const hub = ['b', 'c', 'd', 'e', 'f'].map((x, i) => line('a', x, { strength: 5 - i }));
    const drawn = mapLines([...hub, line('e', 'f', { strength: 0.2 })], 'all', 3);
    // a keeps b, c, d; e and f keep their line to a too, because it is among their own best.
    expect(drawn.map((l) => l.a + l.b)).toEqual(['ab', 'ac', 'ad', 'ae', 'af', 'ef']);
    const far = mapLines([...hub, line('e', 'f', { strength: 9 }), line('e', 'g', { strength: 8 }), line('e', 'h', { strength: 7 })], 'all', 3);
    expect(far.map((l) => l.a + l.b)).not.toContain('ae');     // neither a nor e keeps it
    expect(far.map((l) => l.a + l.b)).toContain('af');
  });
  it('draws one grey line per record to another record of its leader, beside the best', () => {
    const same = ['b', 'c', 'd'].map((x, i) => line('a', x, { same_leader: true, strength: 9 - i }));
    const drawn = mapLines([...same, line('a', 'x'), line('a', 'y'), line('a', 'z')], 'all', 3);
    expect(drawn.filter((l) => l.obvious).map((l) => l.b)).toEqual(['b', 'c', 'd']);    // a keeps one; c and d keep their own
    expect(mapLines([same[0], same[1], line('b', 'c', { same_leader: true, strength: 10 })], 'all', 3).filter((l) => l.obvious).length).toBe(2);
    expect(drawn.filter((l) => !l.obvious).length).toBe(3);
  });
  it('shows every connection of a chosen record', () => {
    const all = [line('a', 'b'), line('c', 'a', { oppositional: true }), line('a', 'd', { same_leader: true }), line('a', 'e', { same_leader: true, oppositional: true }), line('x', 'y')];
    expect(linesOf(all, 'a', 'all').length).toBe(4);
    expect(linesOf(all, 'a', 'tune').length).toBe(0);
  });
});

describe('the camera of the board', () => {
  const card = { w: 160, h: 224 };
  const at = { a: [0, 0], b: [1000, 0], c: [500, 400], d: [5000, 3000] } as Record<string, [number, number]>;
  const view = { w: 1200, top: 100, h: 700 };
  it('boxes the cards with their air', () => {
    expect(boxOf(['a', 'b'], at, card, 10)).toEqual({ x0: -90, x1: 1090, y0: -122, y1: 122 });
  });
  it('shows a few cards whole, in the middle of the view, and never bigger than near', () => {
    const c = aim(['a', 'b', 'c'], at, card, view);
    expect(c.k).toBeCloseTo(700 / (400 + 224 + 220), 3);          // the height binds: 624 px of cards and 110 px of air on each side
    expect(midOf(c, view)[0]).toBeCloseTo(500, 3);
    expect(midOf(c, view)[1]).toBeCloseTo(200, 3);
    expect(aim(['a'], at, card, view).k).toBe(1.15);
  });
  it('stands at the floor over a record when the cards do not fit', () => {
    const c = aim(['a', 'b', 'c', 'd'], at, card, view, 0.5, 'c');
    expect(c.k).toBe(0.5);
    expect(midOf(c, view)).toEqual([500, 400]);
    // With no record named: over the middle record of each axis.
    expect(midOf(aim(['a', 'b', 'c', 'd'], at, card, view, 0.5), view)).toEqual([1000, 400]);
  });
  it('rests on the whole board only while a cover stays readable', () => {
    expect(restCam(['a', 'b', 'c'], at, card, view).k).toBeGreaterThan(READ * 0.72);
    expect(restCam(['a', 'b', 'c', 'd'], at, card, view).k).toBe(READ);
    expect(restCam(['a', 'b', 'c', 'd'], at, card, view, true).k).toBeLessThan(READ * 0.72);     // the listener asked for the whole
  });
  it('zooms about a point of the window, inside the limits', () => {
    const c = zoomAt({ x: 100, y: 50, k: 1 }, 2, 300, 250);
    expect(c).toEqual({ k: 2, x: -100, y: -150 });               // the point of the board under (300, 250) stays there
    expect(zoomAt(c, 99, 0, 0).k).toBe(ZOOM_MAX);
  });
  it('flies on a straight line, and changes the zoom by ratio', () => {
    const from = aim(['a'], at, card, view), to = aim(['d'], at, card, view, 0.2);
    const half = flyStep(from, to, 0.5, view);
    expect(midOf(half, view)[0]).toBeCloseTo(2500, 3);
    expect(flyStep(from, to, 0, view).k).toBeCloseTo(from.k, 6);
    expect(flyStep(from, to, 1, view).k).toBeCloseTo(to.k, 6);
  });
});

describe('the travel by arrow key', () => {
  const at = { a: [0, 0], right: [400, 30], far: [3000, 0], up: [20, -500], back: [-300, 0] } as Record<string, [number, number]>;
  const pool = ['right', 'far', 'up', 'back'];
  it('goes to the nearest record in that direction', () => {
    expect(travel(at['a'], [1, 0], pool, at)).toBe('right');
    expect(travel(at['a'], [0, -1], pool, at)).toBe('up');
    expect(travel(at['a'], [-1, 0], pool, at)).toBe('back');
  });
  it('stays when no record lies that way', () => {
    expect(travel(at['a'], [0, 1], pool, at)).toBeNull();
    expect(travel(at['a'], [1, 0], ['a'], at)).toBeNull();
  });
});

describe('a line of the board', () => {
  const card = { w: 160, h: 224 };
  it('hangs from the edge of one card to the edge of the other', () => {
    const g = hang([0, 0], [600, 0], 1, card)!;
    const [x0, , cx, cy, x1] = g.d.match(/-?[\d.]+/g)!.map(Number);
    expect(x0).toBeGreaterThan(80);                               // outside the first card
    expect(x1).toBeLessThan(520);                                 // and outside the second
    expect(cx).toBeCloseTo(300, 0);
    expect(cy).toBeGreaterThan(0);                                // it hangs down
    expect(g.mid[0]).toBeCloseTo(300, 0);
    expect(hang([0, 0], [600, 0], -1, card)!.mid[1]).toBeLessThan(0);     // the other side: alike and apart draw both
    expect(hang([600, 0], [0, 0], 1, card)!.d).toBe(g.d);         // the same line from either end
  });
  it('draws no line between two cards that touch', () => {
    expect(hang([0, 0], [180, 0], 1, card)).toBeNull();
  });
  it('names the layer that joins the two records most, never the date', () => {
    expect(whyOf(line('a', 'b', { layers: { social: [0.9, 0], historical: [1, 0], sound: [0.2, 0.6] } }))).toEqual({ word: 'Players', apart: false });
    expect(whyOf(line('a', 'b', { layers: { sound: [0.2, 0.6] } }))).toEqual({ word: 'Sound', apart: true });
    expect(whyOf(line('a', 'b', { layers: { historical: [1, 0] } }))).toBeNull();
  });
  it('moves the cards from one arrangement to the other', () => {
    const to = { a: [100, 0], b: [0, 50] } as Record<string, [number, number]>;
    expect(between({ a: [0, 0] }, to, 0.5)).toEqual({ a: [50, 0], b: [0, 50] });     // b is new: it starts at its place
    expect(between({ a: [0, 0] }, to, 1)).toBe(to);
  });
});

describe('the search', () => {
  const records = [
    { id: 'giant-steps', title: 'Giant Steps', artist: 'John Coltrane', year: 1959 },
    { id: 'kind-of-blue', title: 'Kind of Blue', artist: 'Miles Davis', year: 1959 },
    { id: 'comme', title: 'Comme À La Radio', artist: 'Brigitte Fontaine', year: 1969 },
  ] as V2RecordLine[];
  const index: V2Search = { records: [
    { id: 'giant-steps', people: [{ name: 'Paul Chambers', role: 'bass' }], tags: [{ type: 'tune', name: 'Naima', aliases: [] }, { type: 'term', name: 'Coltrane changes', aliases: ['giant steps changes'] }] },
    { id: 'kind-of-blue', people: [{ name: 'John Coltrane', role: 'tenor saxophone' }, { name: 'Paul Chambers', role: '' }], tags: [{ type: 'style', name: 'Modal jazz', aliases: ['modal'] }, { type: 'tune', name: 'Blue in Green', aliases: [] }] },
  ] };
  it('finds a record by its title, artist or year, with no reason to give', () => {
    expect(searchRecords('giant', records, index)).toEqual([{ id: 'giant-steps', rank: 0, why: '' }]);
    expect(searchRecords('  MILES  1959 ', records, index).map((f) => f.id)).toEqual(['kind-of-blue']);
    expect(searchRecords('a la radio', records, index).map((f) => f.id)).toEqual(['comme']);
  });
  it('finds a record by a player and says who, after the records of the artist', () => {
    expect(searchRecords('coltrane', records, index)).toEqual([
      { id: 'giant-steps', rank: 0, why: '' },
      { id: 'kind-of-blue', rank: 1, why: 'John Coltrane, tenor saxophone' },
    ]);
    expect(searchRecords('chambers', records, index).map((f) => f.why)).toEqual(['Paul Chambers, bass', 'Paul Chambers']);
  });
  it('finds a record by a tag or its alias, and a tune last', () => {
    expect(searchRecords('modal', records, index)).toEqual([{ id: 'kind-of-blue', rank: 2, why: 'Style: Modal jazz' }]);
    expect(searchRecords('blue', records, index)).toEqual([{ id: 'kind-of-blue', rank: 0, why: '' }]);
    expect(searchRecords('naima', records, index)).toEqual([{ id: 'giant-steps', rank: 3, why: 'Tune: Naima' }]);
    expect(searchRecords('steps changes', [records[1], records[0]], index).map((f) => f.why)).toEqual(['Term: Coltrane changes']);
  });
  it('wants every word in one thing, and a word from its start', () => {
    expect(searchRecords('john chambers', records, index)).toEqual([]);
    expect(searchRecords('teps', records, index)).toEqual([]);
    expect(searchRecords('pa cha', records, index).length).toBe(2);
    expect(searchRecords('   ', records, index)).toEqual([]);
    expect(searchRecords('miles', records, null).map((f) => f.id)).toEqual(['kind-of-blue']);
  });
  it('folds accents and case', () => { expect(fold('À La RADIO')).toBe('a la radio'); });
});

describe('a job line', () => {
  const req = (job: IngestRequest['job']): IngestRequest => ({ id: 4, album: 'x', title: 'Karma', artist: 'Pharoah Sanders', seed: '', user: 'marco', status: 'taken', job });
  const job = { id: 2, record: null, status: 'running', stage: 'evidence', done: ['resolve', 'stems'], stages: ['resolve', 'stems', 'evidence', 'harvest'], seconds: 725, cost_usd: 0.367, limit_usd: 3, error: '' } as NonNullable<IngestRequest['job']>;
  it('waits for the worker before a job exists', () => {
    expect(jobView(req(null))).toMatchObject({ state: 'queued', stages: [] });
    expect(jobView(req({ ...job, status: 'queued', stage: '', done: [] })).state).toBe('queued');
  });
  it('shows the stages, the time and the cost of a job that runs or waits', () => {
    const v = jobView(req(job));
    expect(v.state).toBe('running');
    expect(v.stages.map((s) => s.state)).toEqual(['done', 'done', 'now', 'todo']);
    expect([v.time, v.cost]).toEqual(['12:05', '0.37 of 3.00 USD']);
    expect(jobView(req({ ...job, status: 'waiting' })).state).toBe('running');
  });
  it('names the record of a job that is done, and the reason of one that failed or stopped', () => {
    const done = jobView(req({ ...job, status: 'done', stage: '', done: job.stages!, record: 'karma', seconds: 3725 }));
    expect(done).toMatchObject({ state: 'done', record: 'karma', time: '1:02:05', error: '' });
    expect(done.stages.every((s) => s.state === 'done')).toBe(true);
    expect(jobView(req({ ...job, status: 'failed', error: 'harvest: no answer' }))).toMatchObject({ state: 'failed', record: null, error: 'harvest: no answer' });
    expect(jobView(req({ ...job, status: 'failed', error: 'x' })).stages[2].state).toBe('todo');
    expect(jobView(req({ ...job, status: 'stopped' })).error).toMatch(/cost limit/);
  });
  it('writes a time', () => { expect([clock(0), clock(59.6), clock(3600)]).toEqual(['0:00', '1:00', '1:00:00']); });
});

describe('the wall of the players', () => {
  const p = (sort: string, n: number, from: number | null, family: V2Player['family'] = 'horn'): V2Player =>
    ({ tag: `person:${sort}`, name: sort, sort, band: false, instrument: '', family, records: Array(n).fill('r'), from, to: from, profile: false, portrait: null });
  const all = [p('tyner', 5, 1960, 'piano'), p('ayler', 2, 1964), p('young', 1, null, 'other'), p('davis', 5, 1959)];
  const names = (xs: V2Player[]) => xs.map((x) => x.sort);
  it('stands in three orders', () => {
    expect(names(wallOf(all, null, 'records'))).toEqual(['davis', 'tyner', 'ayler', 'young']);
    expect(names(wallOf(all, null, 'year'))).toEqual(['davis', 'tyner', 'ayler', 'young']);
    expect(names(wallOf(all, null, 'name'))).toEqual(['ayler', 'davis', 'tyner', 'young']);
    expect(all[0].sort).toBe('tyner');
  });
  it('takes one family', () => { expect(names(wallOf(all, 'horn', 'name'))).toEqual(['ayler', 'davis']); });
  it('writes the years', () => { expect([yearsOf({ from: 1959, to: 1967 }), yearsOf({ from: 1959, to: 1959 }), yearsOf({ from: null, to: null })]).toEqual(['1959–1967', '1959', '']); });
});

describe('the glossary', () => {
  const t = (id: string, name: string, records = 1, more: Partial<V2TagLine> = {}): V2TagLine => ({ id, type: id.split(':')[0] as V2TagLine['type'], name, short: '', aliases: [], records, ...more });
  const tags = [
    t('term:vamp', 'Vamp', 8, { short: 'A short figure, repeated.', aliases: ['riff'] }), t('term:12-bar-blues', 'The 12-bar blues'), t('term:form', 'The form'), t('term:fill', 'Fill'),
    t('term:gone', 'Gone', 0), t('era:bebop', 'Bebop', 10), t('style:free', 'Free jazz', 16), t('style:modal', 'Modal jazz', 20), t('person:x', 'X', 3),
  ];
  it('puts the styles before the eras, and the terms by letter with no article', () => {
    const g = glossaryOf(tags, '');
    expect(g.named.map((x) => x.name)).toEqual(['Modal jazz', 'Free jazz', 'Bebop']);
    expect(g.letters.map((l) => [l.letter, l.terms.map((x) => x.name)])).toEqual([['#', ['The 12-bar blues']], ['F', ['Fill', 'The form']], ['V', ['Vamp']]]);
    expect(g.n).toBe(7);
  });
  it('finds the start of a word in a name, another name or the short text', () => {
    const found = (q: string) => { const g = glossaryOf(tags, q); return [...g.named, ...g.letters.flatMap((l) => l.terms)].map((x) => x.name); };
    expect(found('jazz')).toEqual(['Modal jazz', 'Free jazz']);
    expect(found('riff')).toEqual(['Vamp']);
    expect(found('fig rep')).toEqual(['Vamp']);
    expect(found('amp')).toEqual([]);
  });
});
