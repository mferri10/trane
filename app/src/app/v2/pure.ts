// The rules of the new version's screens that need no component (trane-a97): the route of the record page, the rows
// of the connection figure, the three lists of connections, the line a connection shows first, whose clip is whose,
// and which tags stand where. Since trane-a98 also the rules of the home screen: which lines the board draws, what the
// search finds and why, and what a job line says. Since trane-a109 the camera of the board: what it shows, how it
// flies, where an arrow key travels, and how a line hangs between two cards. Since trane-a110 the light strip of the
// record page: its lanes, its numbers, and the words of the head. Since trane-a112 the wall of the players and the
// glossary: who shows in which order, and which words the box finds. Tested in pure.spec.ts.

import type { UrlMatchResult, UrlSegment } from '@angular/router';
import type { Note } from '../core/types';
import type { Family, IngestRequest, Layer, Place, Places, V2Card, V2Claim, V2Connection, V2Factor, V2MapLine, V2Person, V2Player, V2Record, V2RecordLine, V2Search, V2Span, V2Strip, V2Tag, V2TagLine, V2Text, V2Track, WallOrder } from './types';

/** `v2/record/<id>` and `v2/record/<id>/<track>` as ONE route, so a track that opens keeps the page component. */
export function recordMatcher(segs: UrlSegment[]): UrlMatchResult | null {
  if (segs[0]?.path !== 'v2' || segs[1]?.path !== 'record' || segs.length < 3 || segs.length > 4) return null;
  const posParams: Record<string, UrlSegment> = { record: segs[2] };
  if (segs[3]) posParams['track'] = segs[3];
  return { consumed: segs, posParams };
}

/** `#/v2/record/<id>` or `#/v2/record/<id>/<slug>` for a track id `<id>/<slug>`. */
export const recordHref = (id: string): string => `#/v2/record/${id}`;
export const slugOf = (trackId: string): string => trackId.slice(trackId.indexOf('/') + 1);
export const recordOf = (trackId: string): string => trackId.slice(0, trackId.indexOf('/'));

/* ---------------- what the books say (trane-a107) ---------------- */

/** The heads of the full list, in reading order: what the tag did itself, then what others took from it, then the rest. */
const CLAIM_HEADS = ['First', 'Brought in', 'Broke with', 'Came out of', 'Set against', 'What others took', 'In claims about others'] as const;
const OWN_HEAD: Record<V2Claim['relation'], (typeof CLAIM_HEADS)[number]> = { first: 'First', brought: 'Brought in', break: 'Broke with', from: 'Came out of', against: 'Set against' };

/** Every claim under one head; the order inside a head is the order of the list. */
export function claimHeads(list: V2Claim[], tag: string): { name: string; claims: V2Claim[] }[] {
  const by = new Map<string, V2Claim[]>();
  for (const c of list) {
    const name = c.subject === tag || c.relation === 'against' ? OWN_HEAD[c.relation] : c.relation === 'from' ? 'What others took' : 'In claims about others';
    by.set(name, [...(by.get(name) || []), c]);
  }
  return CLAIM_HEADS.filter((h) => by.has(h)).map((name) => ({ name, claims: by.get(name)! }));
}

/* ---------------- the connection figure ---------------- */

/** The five rows of the figure, always in this order, with the word a listener reads for each layer. */
export const LAYERS: readonly [Layer, string][] = [
  ['social', 'Players'], ['historical', 'Time'], ['critical', 'Critics'], ['sound', 'Sound'], ['tune', 'Tunes'],
];

/** A score under this draws no bar: the engine does not count such a layer either (`settings.FACTOR_MIN`). */
const BAR_MIN = 0.05;

export interface FigRow {
  layer: Layer;
  name: string;
  /** 0 to 1: the bar to the right (alike) and the bar to the left (apart). 0 draws none. */
  alike: number;
  apart: number;
  /** False: a pair of tracks takes this layer from its two records. */
  own: boolean;
  holds: boolean;
  line: string;
  /** The factors of this layer that the connection lists: its own ones. */
  factors: V2Factor[];
}

export function figRows(c: V2Connection): FigRow[] {
  return LAYERS.map(([layer, name]) => {
    const l = c.layers[layer];
    const alike = l && l.aligned >= BAR_MIN ? Math.min(1, l.aligned) : 0;
    const apart = l && l.oppositional >= BAR_MIN ? Math.min(1, l.oppositional) : 0;
    const holds = alike > 0 || apart > 0;
    return { layer, name, alike, apart, own: l ? l.own !== false : true, holds, line: holds ? c.lines[layer] || '' : '',
      factors: c.factors.filter((f) => f.layer === layer).sort((a, b) => b.strength - a.strength) };
  });
}

/* ---------------- the lists ---------------- */

export interface ConnGroups { alike: V2Connection[]; apart: V2Connection[]; same: V2Connection[] }

/** The three lists of the record page. Alike: every connection that shows as aligned, between two leaders. Apart: every
 * connection that shows as oppositional; one between two records of one leader stays here, because it is news. Same:
 * the aligned connections between two records of one leader, true and obvious (Marco, 2026-12-17: keep them, list them
 * apart). A connection that is alike and apart stands in both lists. The strongest first. */
export function groups(list: V2Connection[]): ConnGroups {
  const by = (k: 'aligned' | 'oppositional') => (a: V2Connection, b: V2Connection) => b[k] - a[k];
  return {
    alike: list.filter((c) => c.shows.aligned && !c.same_leader).sort(by('aligned')),
    apart: list.filter((c) => c.shows.oppositional).sort(by('oppositional')),
    same: list.filter((c) => c.same_leader && !c.shows.oppositional).sort(by('aligned')),
  };
}

/** The connections of one track, as two lists: every one of them, the strongest first. A same-leader pair of tracks
 * stays in its list with its tag. */
export function trackGroups(list: V2Connection[], track: string): { alike: V2Connection[]; apart: V2Connection[] } {
  const mine = list.filter((c) => c.track === track);
  return {
    alike: mine.filter((c) => c.shows.aligned).sort((a, b) => b.aligned - a.aligned),
    apart: mine.filter((c) => c.shows.oppositional).sort((a, b) => b.oppositional - a.oppositional),
  };
}

const isEmbed = (f: V2Factor | undefined): boolean => !!f && f.kind.startsWith('embed:');

/** The one line a connection shows in a list. In the Apart list: the strongest factor that sets the two apart. Else
 * the line of the strongest layer that is not the date. An embedding factor has no words beyond "sound alike": it
 * never leads when another line exists. */
export function leadLine(c: V2Connection, apart: boolean): string {
  if (apart) {
    const f = c.factors.filter((x) => x.direction === 'oppositional').sort((a, b) => b.strength - a.strength)[0];
    if (f) return f.line;
    const l = (Object.entries(c.layers) as [Layer, { oppositional: number }][]).sort((a, b) => b[1].oppositional - a[1].oppositional)[0];
    if (l && l[1].oppositional > 0 && c.lines[l[0]]) return c.lines[l[0]]!;
  }
  const own = c.factors.filter((f) => f.direction === 'aligned' && f.layer !== 'historical' && !isEmbed(f)).sort((a, b) => b.strength - a.strength)[0];
  const layers = (Object.entries(c.layers) as [Layer, { aligned: number; oppositional: number }][])
    .sort((a, b) => Math.max(b[1].aligned, b[1].oppositional) - Math.max(a[1].aligned, a[1].oppositional));
  const worded = (l: Layer) => { const s = c.lines[l] || ''; return s && !/embedding network/.test(s) ? s : ''; };
  // A pair of tracks leads with what the tracks themselves share; a pair of records with its strongest layer.
  if (c.track && own) return own.line;
  for (const [l] of layers) if (l !== 'historical' && worded(l)) return worded(l);
  return own?.line || Object.values(c.lines)[0] || '';
}

/** The two clips of a factor from where the listener stands: `a` is the clip of `me` (this record's track), `b` the
 * clip of the other track. The bundle keeps `clip_a` for the pair's first id in plain string order (the store's
 * `a < b`), so the two swap when `me` is the second. Null: the factor cannot be heard. */
export function clipsOf(f: V2Factor, me: string, other: string): { a: V2Span; b: V2Span } | null {
  if (!f.clip_a || !f.clip_b) return null;
  return me < other ? { a: f.clip_a, b: f.clip_b } : { a: f.clip_b, b: f.clip_a };
}

/** The words of a critic on a factor that states a contrast, with who wrote them. */
export function contrastWords(f: V2Factor): { words: string; who: string } | null {
  if (f.kind !== 'contrast') return null;
  const p = (f.data.passages || []).find((x) => x.words);
  if (!p?.words) return null;
  return { words: p.words.replace(/\s+([,.;:])/g, '$1'), who: [p.author, p.year].filter(Boolean).join(', ') };
}

/* ---------------- tags ---------------- */

const live = (t: V2Tag, on: (track: string | null) => boolean) => t.targets.some((x) => !x.dissent && on(x.track));
const HEAD_ORDER = ['style', 'era', 'label', 'place', 'event', 'term'];
/** Roles that put no player on a record: such a person is not a chip in the head. */
const STAFF = /^(engineer|recording|liner notes|mastering|artwork|photography|design|art direction|graphic design|transfer|remixer|mixer|illustration)\b/;

/** The chips of the record's head, apart from its people: the styles and eras, the label, the place, then the terms
 * that stand on the whole record. A tag that stands only on a track is a chip of that track. */
export function headTags(tags: V2Tag[]): V2Tag[] {
  return tags.filter((t) => HEAD_ORDER.includes(t.type) && live(t, (track) => !track))
    .sort((a, b) => HEAD_ORDER.indexOf(a.type) - HEAD_ORDER.indexOf(b.type) || a.name.localeCompare(b.name));
}

/** The people of the record's head: who plays (or produces), the leader first, then by how many tracks. */
export function headPeople(r: V2Record): V2Person[] {
  const n = (p: V2Person) => (p.tracks ? p.tracks.length : r.tracks.length);
  const lead = (p: V2Person) => (p.roles.includes('leader') || p.name === r.record.artist ? 1 : 0);
  return r.personnel.filter((p) => !p.roles.length || p.roles.some((x) => !STAFF.test(x)))
    .sort((a, b) => lead(b) - lead(a) || n(b) - n(a) || a.name.localeCompare(b.name));
}

/** A person's roles for a chip's tooltip: "tenor saxophone, leader". The roles with a bracket repeat a plain one. */
export const rolesOf = (p: V2Person): string => p.roles.filter((x) => !x.includes('(')).join(', ') || p.roles.join(', ');

/** The chips of one track: the terms, styles and eras that stand on the track or on a moment of it, then its tunes. */
export function trackTags(r: V2Record, t: V2Track): { id: string; name: string; at: number | null }[] {
  const out = r.tags.filter((g) => ['term', 'style', 'era'].includes(g.type) && live(g, (track) => track === t.id))
    .map((g) => ({ id: g.id, name: g.name, at: g.targets.find((x) => !x.dissent && x.track === t.id && x.start != null)?.start ?? null }));
  for (const w of t.works) if (w.tag && !out.some((x) => x.id === w.tag)) out.push({ id: w.tag, name: w.title, at: null });
  return out;
}

/* ---------------- texts ---------------- */

export const essayOf = (r: V2Record): V2Text | null => r.texts.find((x) => x.kind === 'essay') ?? null;
export const featuredText = (r: V2Record): V2Text | null => r.texts.find((x) => x.kind === 'featured') ?? null;

/** The notes of a track: the timed ones in order, then the ones about the whole track. */
export function notesOf(r: V2Record, trackId: string): V2Text[] {
  const ns = r.texts.filter((x) => x.kind === 'note' && x.track === trackId);
  return [...ns.filter((x) => x.t != null).sort((a, b) => a.t! - b.t!), ...ns.filter((x) => x.t == null)];
}

/** The timed notes as the marks of the listening strip. A note from a source is a filled diamond, as in legacy. */
export function noteMarks(notes: V2Text[]): Note[] {
  return notes.filter((x) => x.t != null).map((x) => ({ id: String(x.id), t: x.t!, title: x.where || '', kind: x.reason === 'source' ? 'literature' : undefined, checked: true }));
}

/** The foot of a text: one entry per source, with the words to show and the link out. */
export function footOf(x: { sources: V2Text['sources'] } | null | undefined): { label: string; title: string; href: string }[] {
  return (x?.sources || []).map((s) => (typeof s === 'string' ? { label: s, title: '', href: '' } : { label: s.short || s.cite || s.id || '', title: s.cite || '', href: s.url || '' }))
    .filter((s) => s.label);
}

/** Tracks by disc, when the record has more than one. */
export function byDisc(tracks: V2Track[]): { disc: number; tracks: V2Track[] }[] {
  const out: { disc: number; tracks: V2Track[] }[] = [];
  for (const t of tracks) {
    const last = out[out.length - 1];
    if (last?.disc === t.disc) last.tracks.push(t); else out.push({ disc: t.disc, tracks: [t] });
  }
  return out;
}

/* ---------------- the record page (trane-a110) ---------------- */

/** The four lanes of the light strip, top to bottom, with their colours. All horns share one stem: "Horns", never the
 * name of one instrument. */
export const STEMS: readonly [keyof V2Strip, string, string][] = [
  ['horn', '--k-sax', 'Horns'], ['piano', '--k-piano', 'Piano'], ['bass', '--k-bass', 'Bass'], ['drums', '--k-drums', 'Drums'],
];

/** One shape mirrored around the line `mid`, at most `amp` px to each side, over a box 360 wide. Never thinner than a
 * hairline: a silent stretch stays a line. */
function mirror(v: number[], mid: number, amp: number): string {
  const x = (i: number) => ((i / (v.length - 1)) * 360).toFixed(1), h = (n: number) => Math.max(0.4, (n / 100) * amp);
  const top = v.map((n, i) => `${x(i)} ${(mid - h(n)).toFixed(1)}`), low = v.map((n, i) => `${x(i)} ${(mid + h(n)).toFixed(1)}`).reverse();
  return `M${top.join('L')}L${low.join('L')}Z`;
}

/** The lanes of a strip `h` px high. A lane that does not play, and every lane of a track with no stems, is flat. */
export function laneShapes(s: V2Strip | null, h: number): { lane: string; color: string; flat: boolean; d: string }[] {
  const lh = h / STEMS.length;
  return STEMS.map(([lane, color], i) => {
    const v = s?.[lane] ?? null;
    return { lane, color, flat: !v, d: mirror(v ?? [0, 0], i * lh + lh / 2, lh / 2 - 1) };
  });
}

/** Listen blind: one shape for the whole track, the loudest lane at each point. It names no instrument. */
export function greyPath(s: V2Strip | null, h: number): string {
  const on = s ? STEMS.map(([k]) => s[k]).filter((v): v is number[] => !!v) : [];
  return mirror(on.length ? on[0].map((_, i) => Math.max(...on.map((v) => v[i]))) : [0, 0], h / 2, h / 3);
}

/** The row of each number over a strip `width` px wide: 0 touches the strip. A number that would cover one before it
 * goes to the lowest row with room. `room`: the least distance of two numbers in one row, in px. */
export function markRows(times: number[], duration: number, width: number, room: number): number[] {
  const last: number[] = [];
  return times.map((t) => {
    const x = (t / (duration || 1)) * width;
    let row = 0;
    while (last[row] !== undefined && x - last[row] < room) row++;
    last[row] = x;
    return row;
  });
}

/** "Clifton “Jiggs” Chase" is "CC": the first letters, with no nickname, three at most. */
export function initials(name: string): string {
  return name.replace(/[“"].*?[”"]/g, ' ').split(/[^\p{L}\p{N}.'’-]+/u).filter(Boolean).map((w) => w[0].toUpperCase()).slice(0, 3).join('');
}

/** The size of the poster line for a title: a long title, or one long word, gets a smaller one. */
export function posterSize(title: string): 'xl' | 'l' | 'm' | 's' {
  const word = Math.max(...title.split(/\s+/).map((w) => w.length));
  if (title.length <= 12 && word <= 9) return 'xl';
  if (title.length <= 24 && word <= 13) return 'l';
  return title.length <= 44 ? 'm' : 's';
}

/** An essay as its first paragraph and the rest: a narrow page folds the rest behind "Read on". */
export function essayParts(body: string): { first: string; rest: string } {
  const [first, ...rest] = body.trim().split(/\n\s*\n/);
  return { first, rest: rest.join('\n\n') };
}

/** What stands behind "Detail" of a track: "tempo · 2 tags · 5 alike · 1 apart". */
export function detailWords(tags: number, alike: number, apart: number): string {
  return ['tempo', tags ? `${tags} ${tags === 1 ? 'tag' : 'tags'}` : '', alike ? `${alike} alike` : '', apart ? `${apart} apart` : ''].filter(Boolean).join(' · ');
}

/* ---------------- the map (trane-a98) ---------------- */

export type MapLayer = 'all' | Layer;
/** The pills over the map: every layer of the figure, with its word, after "All". */
export const MAP_LAYERS: readonly [MapLayer, string][] = [['all', 'All'], ...LAYERS];
/** The board draws the best connections of each record, this many, as the accepted mock-up does (trane-a109). */
export const MAP_BEST = 4;
/** A layer counts on a connection from this score, as in the engine (`settings.LAYER_MIN`). */
const LAYER_MIN = 0.1;

/** A line of the map. `obvious`: two records of one leader that are only alike: true and obvious, one thin grey line.
 * The kinds follow the lists of the record page (`groups`): such a pair that is also apart is news, and is apart. */
export interface MapLine { a: string; b: string; alike: boolean; apart: boolean; obvious: boolean; score: number }

/** What a connection is on one layer, or on all of them. Null: the layer holds nothing for it. */
export function lineOn(l: V2MapLine, layer: MapLayer): MapLine | null {
  let alike = l.aligned, apart = l.oppositional, score = l.strength;
  if (layer !== 'all') {
    const v = l.layers[layer];
    if (!v) return null;
    alike = v[0] >= LAYER_MIN; apart = v[1] >= LAYER_MIN; score = Math.max(v[0], v[1]);
    if (!alike && !apart) return null;
  }
  const obvious = l.same_leader && !apart;
  return { a: l.a, b: l.b, alike: alike && !l.same_leader, apart, obvious, score };
}

/** The lines the map draws with no point chosen: for each record its `best` strongest connections, and one grey
 * line to another record of its leader. A line shows when either of its two records keeps it. */
export function mapLines(lines: V2MapLine[], layer: MapLayer, best = MAP_BEST): MapLine[] {
  const all = lines.map((l) => lineOn(l, layer)).filter((l): l is MapLine => !!l)
    .sort((x, y) => y.score - x.score || x.a.localeCompare(y.a) || x.b.localeCompare(y.b));
  const taken = new Map<string, number>();
  const take = (id: string, obvious: boolean): boolean => {
    const key = `${obvious ? 'o' : 'n'}:${id}`, n = taken.get(key) ?? 0;
    if (n >= (obvious ? 1 : best)) return false;
    taken.set(key, n + 1);
    return true;
  };
  return all.filter((l) => { const a = take(l.a, l.obvious), b = take(l.b, l.obvious); return a || b; });
}

/** Every connection of one record on a layer, the strongest first: a chosen point shows all of them. */
export function linesOf(lines: V2MapLine[], id: string, layer: MapLayer): MapLine[] {
  return lines.filter((l) => l.a === id || l.b === id).map((l) => lineOn(l, layer)).filter((l): l is MapLine => !!l).sort((x, y) => y.score - x.score);
}

/* ---------------- the board (trane-a109) ---------------- */

/** The camera of the board: the board's point (0, 0) stands at (`x`, `y`) px of the window, at zoom `k`. */
export interface Cam { x: number; y: number; k: number }
/** The part of the window that the board may use: `w` wide from the left edge, `h` high from `top`. */
export interface BoardView { w: number; top: number; h: number }
/** At this zoom a card is readable: its cover is about 100 px wide. The board never rests further away, unless the
 * whole board still shows at 0.72 of it, or the listener asks for the whole board. */
export const READ = 0.6;
export const ZOOM_MIN = 0.14, ZOOM_MAX = 2.4;
/** A card stands at most this big when the camera goes to a few records. */
const NEAR = 1.15;

export interface Box { x0: number; y0: number; x1: number; y1: number }

/** The box around the cards of `ids`, with `pad` px of air. */
export function boxOf(ids: string[], at: Places, card: V2Card, pad: number): Box {
  const q = ids.map((i) => at[i]).filter(Boolean);
  if (!q.length) return { x0: -pad, y0: -pad, x1: pad, y1: pad };
  return {
    x0: Math.min(...q.map((p) => p[0])) - card.w / 2 - pad, x1: Math.max(...q.map((p) => p[0])) + card.w / 2 + pad,
    y0: Math.min(...q.map((p) => p[1])) - card.h / 2 - pad, y1: Math.max(...q.map((p) => p[1])) + card.h / 2 + pad,
  };
}

/** The camera that puts the board's point (`cx`, `cy`) in the middle of the view at zoom `k`. */
export const camAt = (cx: number, cy: number, k: number, v: BoardView): Cam => ({ k, x: v.w / 2 - cx * k, y: v.top + v.h / 2 - cy * k });
/** The board's point in the middle of the view. */
export const midOf = (c: Cam, v: BoardView): Place => [(v.w / 2 - c.x) / c.k, (v.top + v.h / 2 - c.y) / c.k];

/** The camera that shows the cards of `ids`. When they do not fit at the zoom `floor`, the camera stands at `floor`
 * over the record `mid`, or with no `mid` over the middle record of each axis, where the board is dense. */
export function aim(ids: string[], at: Places, card: V2Card, v: BoardView, floor = 0, mid: string | null = null): Cam {
  const b = boxOf(ids, at, card, ids.length > 8 ? 46 : 110);
  const k = Math.min(NEAR, v.w / (b.x1 - b.x0), v.h / (b.y1 - b.y0));
  if (k >= floor) return camAt((b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2, k, v);
  const med = (xs: number[]): number => xs.sort((m, n) => m - n)[xs.length >> 1];
  const q = ids.map((i) => at[i]).filter(Boolean);
  const c: Place = mid && at[mid] ? at[mid] : [med(q.map((p) => p[0])), med(q.map((p) => p[1]))];
  return camAt(c[0], c[1], floor, v);
}

/** The view at rest: the whole board when a cover then stays readable, else a readable size over the dense middle.
 * `whole`: the listener asked for the whole board. */
export function restCam(ids: string[], at: Places, card: V2Card, v: BoardView, whole = false): Cam {
  const all = aim(ids, at, card, v);
  return whole || all.k >= READ * 0.72 ? all : aim(ids, at, card, v, READ);
}

/** Zoom to `k` about the point (`px`, `py`) of the window: the board's point under it stays there. */
export function zoomAt(c: Cam, k: number, px: number, py: number): Cam {
  k = Math.max(ZOOM_MIN, Math.min(ZOOM_MAX, k));
  return { k, x: px - ((px - c.x) / c.k) * k, y: py - ((py - c.y) / c.k) * k };
}

/** A step of the fly from one camera to another, `e` from 0 to 1: the middle of the view travels on a straight
 * line, and the zoom changes by ratio. */
export function flyStep(from: Cam, to: Cam, e: number, v: BoardView): Cam {
  const a = midOf(from, v), b = midOf(to, v);
  return camAt(a[0] + (b[0] - a[0]) * e, a[1] + (b[1] - a[1]) * e, from.k * Math.pow(to.k / from.k, e), v);
}

/** The record that an arrow key travels to: the one of `pool` that lies most in the direction `dir` from `from`,
 * a near one before a far one. Null: none lies that way. */
export function travel(from: Place, dir: [number, number], pool: string[], at: Places): string | null {
  let best: string | null = null, score = 0.25;
  for (const id of pool) {
    const p = at[id];
    if (!p) continue;
    const dx = p[0] - from[0], dy = p[1] - from[1], d = Math.hypot(dx, dy);
    if (d < 1) continue;
    const s = ((dx * dir[0] + dy * dir[1]) / d) / (1 + d / 2500);
    if (s > score) { score = s; best = id; }
  }
  return best;
}

/** A line of the board: it hangs between two cards like a cable, from the edge of one card to the edge of the other,
 * with a dot at each end (`ends`). `sign` picks the side it hangs to: a connection that is alike and apart draws one
 * curve on each side. Null: the two cards stand too near for a line. `mid`: the middle of the curve. */
export function hang(pa: Place, pb: Place, sign: 1 | -1, card: V2Card): { d: string; ends: string; mid: Place } | null {
  let a = pa, b = pb;
  if (a[0] > b[0]) [a, b] = [b, a];
  const dx = b[0] - a[0], dy = b[1] - a[1], len = Math.hypot(dx, dy) || 1, sag = Math.min(150, len * 0.15) * sign;
  const c: Place = [(a[0] + b[0]) / 2 + (-dy / len) * sag, (a[1] + b[1]) / 2 + (dx / len) * sag];
  // The part of the curve from s to t, as its own curve: the point at (s, t) is its control point.
  const at = (s: number, t: number): Place => [0, 1].map((i) => (1 - s) * (1 - t) * a[i] + ((1 - s) * t + s * (1 - t)) * c[i] + s * t * b[i]) as Place;
  const out = (p: Place, o: Place): boolean => Math.abs(p[0] - o[0]) > card.w / 2 + 9 || Math.abs(p[1] - o[1]) > card.h / 2 + 9;
  let t0 = 0, t1 = 1;
  while (t0 < 0.5 && !out(at(t0, t0), a)) t0 += 0.01;
  while (t1 > 0.5 && !out(at(t1, t1), b)) t1 -= 0.01;
  if (t1 - t0 < 0.03) return null;
  const p0 = at(t0, t0), p1 = at(t0, t1), p2 = at(t1, t1), f = (p: Place): string => `${p[0].toFixed(1)} ${p[1].toFixed(1)}`;
  return { d: `M${f(p0)}Q${f(p1)} ${f(p2)}`, ends: `M${f(p0)}h.01M${f(p2)}h.01`, mid: at((t0 + t1) / 2, (t0 + t1) / 2) };
}

/** The word on a line of the record in focus: the layer that joins the two records most, the date apart (it joins
 * nearly every pair). `apart`: that layer sets them apart more than it joins them. */
export function whyOf(l: V2MapLine): { word: string; apart: boolean } | null {
  const best = (Object.entries(l.layers) as [Layer, [number, number]][]).filter(([k]) => k !== 'historical')
    .sort((x, y) => Math.max(...y[1]) - Math.max(...x[1]))[0];
  if (!best) return null;
  return { word: LAYERS.find((x) => x[0] === best[0])![1], apart: best[1][1] > best[1][0] };
}

/** The places between two arrangements, `e` from 0 to 1. A record with no old place starts at its new one. */
export function between(from: Places, to: Places, e: number): Places {
  if (e >= 1) return to;
  const out: Places = {};
  for (const id in to) { const a = from[id] ?? to[id], b = to[id]; out[id] = [a[0] + (b[0] - a[0]) * e, a[1] + (b[1] - a[1]) * e]; }
  return out;
}

/* ---------------- the search (trane-a98) ---------------- */

/** Lower case, no accents: "Coltrane" finds "COLTRANE", "a la radio" finds "À La Radio". */
export const fold = (s: string): string => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
const words = (s: string): string[] => fold(s).split(/[^a-z0-9]+/).filter(Boolean);

/** A record the search found. `why` is empty when the title, the artist or the year matched. */
export interface Found { id: string; rank: number; why: string }

const TAG_WORD: Record<string, string> = { style: 'Style', era: 'Era', label: 'Label', place: 'Place', event: 'Event', term: 'Term', tune: 'Tune' };

/** The records of Trane that match the words: by title, artist and year first, then by a player, then by a tag,
 * then by a tune. Every word must begin a word of ONE thing: "elvin jo" finds Elvin Jones, "john jones" nobody.
 * Inside a rank the records keep their order (the recording date). */
export function searchRecords(q: string, records: V2RecordLine[], index: V2Search | null): Found[] {
  const qs = words(q);
  if (!qs.length) return [];
  const has = (text: string): boolean => { const ws = words(text); return qs.every((t) => ws.some((x) => x.startsWith(t))); };
  const byId = new Map((index?.records ?? []).map((r) => [r.id, r]));
  const out: (Found & { at: number })[] = [];
  records.forEach((r, at) => {
    if (has(`${r.title} ${r.artist} ${r.year ?? ''}`)) { out.push({ id: r.id, rank: 0, why: '', at }); return; }
    const ix = byId.get(r.id);
    if (!ix) return;
    const person = ix.people.find((p) => has(p.name));
    if (person) { out.push({ id: r.id, rank: 1, why: person.role ? `${person.name}, ${person.role}` : person.name, at }); return; }
    const hit = (tune: boolean) => ix.tags.find((t) => (t.type === 'tune') === tune && (has(t.name) || t.aliases.some(has)));
    const tag = hit(false) ?? hit(true);
    if (tag) out.push({ id: r.id, rank: tag.type === 'tune' ? 3 : 2, why: `${TAG_WORD[tag.type] ?? 'Tag'}: ${tag.name}`, at });
  });
  return out.sort((a, b) => a.rank - b.rank || a.at - b.at).map(({ id, rank, why }) => ({ id, rank, why }));
}

/* ---------------- a job line (trane-a98) ---------------- */

export interface JobView {
  /** `queued`: no worker took the request yet. */
  state: 'queued' | 'running' | 'done' | 'failed' | 'stopped';
  stages: { name: string; state: 'done' | 'now' | 'todo' }[];
  /** "12:05", or "1:02:05" from one hour. */
  time: string;
  /** "0.37 of 3.00 USD". */
  cost: string;
  record: string | null;
  error: string;
}

export const clock = (seconds: number): string => {
  const s = Math.max(0, Math.round(seconds)), h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), two = (n: number) => String(n).padStart(2, '0');
  return h ? `${h}:${two(m)}:${two(s % 60)}` : `${m}:${two(s % 60)}`;
};

/** What a job line shows. A job that waits (the card of the other machine is busy) runs on by itself: it reads as
 * running. A job that stopped reached its cost limit. */
export function jobView(r: IngestRequest): JobView {
  const j = r.job;
  if (!j) return { state: 'queued', stages: [], time: '', cost: '', record: null, error: '' };
  const ended = j.status === 'done' || j.status === 'failed' || j.status === 'stopped';
  const state = ended ? (j.status as 'done' | 'failed' | 'stopped') : j.status === 'queued' && !j.done.length && !j.stage ? 'queued' : 'running';
  const names = j.stages?.length ? j.stages : [...j.done, ...(j.stage && !j.done.includes(j.stage) ? [j.stage] : [])];
  return {
    state,
    stages: names.map((name) => ({ name, state: j.done.includes(name) ? 'done' : name === j.stage && !ended ? 'now' : 'todo' })),
    time: clock(j.seconds),
    cost: `${j.cost_usd.toFixed(2)} of ${j.limit_usd.toFixed(2)} USD`,
    record: j.status === 'done' ? j.record : null,
    error: j.status === 'failed' ? j.error || 'The job failed.' : j.status === 'stopped' ? j.error || 'The job reached its cost limit.' : '',
  };
}

/* ---------------- the players and the glossary (trane-a112) ---------------- */

/** The families of the wall, in the order and the colours of the stems. */
export const FAMILIES: readonly [Family, string, string][] = [
  ['horn', '--k-sax', 'Horns'], ['piano', '--k-piano', 'Piano'], ['bass', '--k-bass', 'Bass'], ['drums', '--k-drums', 'Drums'], ['other', '--faint', 'Other'],
];
export const WALL_ORDERS: readonly [WallOrder, string][] = [['records', 'Most records'], ['year', 'First year'], ['name', 'A to Z']];

/** The tiles of the wall: one family or all, in one of three orders. A person with no year stands last by year. */
export function wallOf(people: V2Player[], family: Family | null, order: WallOrder): V2Player[] {
  const name = (a: V2Player, b: V2Player) => (a.sort < b.sort ? -1 : a.sort > b.sort ? 1 : 0);
  const by: Record<WallOrder, (a: V2Player, b: V2Player) => number> = {
    records: (a, b) => b.records.length - a.records.length || name(a, b),
    year: (a, b) => (a.from ?? 9999) - (b.from ?? 9999) || name(a, b),
    name,
  };
  return people.filter((p) => !family || p.family === family).sort(by[order]);
}

/** "1959–1967", or one year. */
export const yearsOf = (p: { from: number | null; to: number | null }): string => (!p.from ? '' : p.to && p.to !== p.from ? `${p.from}–${p.to}` : `${p.from}`);

export interface Glossary { named: V2TagLine[]; letters: { letter: string; terms: V2TagLine[] }[]; n: number }

/** What a word stands under: its name with no article, no accent and no leading sign. */
const headword = (t: V2TagLine): string => fold(t.name).replace(/^[^a-z0-9]+/, '').replace(/^the /, '');

/** The glossary: the styles, then the eras, the most records first; the terms by letter ("#" for a number). A tag on no
 * record is not here. The words of `query` must all start a word of the name, of another name or of the short text. */
export function glossaryOf(tags: V2TagLine[], query: string): Glossary {
  const want = words(query);
  const hit = (t: V2TagLine) => { if (!want.length) return true; const have = words([t.name, ...t.aliases, t.short].join(' ')); return want.every((w) => have.some((h) => h.startsWith(w))); };
  const live = tags.filter((t) => t.records > 0 && hit(t));
  const kinds = ['style', 'era'];
  const named = live.filter((t) => kinds.includes(t.type)).sort((a, b) => kinds.indexOf(a.type) - kinds.indexOf(b.type) || b.records - a.records || a.name.localeCompare(b.name));
  const terms = live.filter((t) => t.type === 'term').sort((a, b) => headword(a).localeCompare(headword(b)));
  const letters: Glossary['letters'] = [];
  for (const t of terms) {
    const c = headword(t).charAt(0).toUpperCase(), letter = /[A-Z]/.test(c) ? c : '#';
    if (letters[letters.length - 1]?.letter !== letter) letters.push({ letter, terms: [] });
    letters[letters.length - 1].terms.push(t);
  }
  return { named, letters, n: named.length + terms.length };
}
