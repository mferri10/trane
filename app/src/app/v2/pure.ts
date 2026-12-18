// The rules of the new version's screens that need no component (trane-a97): the route of the record page, the rows
// of the connection figure, the three lists of connections, the line a connection shows first, whose clip is whose,
// and which tags stand where. Since trane-a98 also the rules of the home screen: which lines the map draws, where a
// point and a name stand, what the search finds and why, and what a job line says. Tested in pure.spec.ts.

import type { UrlMatchResult, UrlSegment } from '@angular/router';
import type { Note } from '../core/types';
import type { IngestRequest, Layer, V2Connection, V2Factor, V2MapLine, V2MapPoint, V2Person, V2Record, V2RecordLine, V2Search, V2Span, V2Tag, V2Text, V2Track } from './types';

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

/* ---------------- the map (trane-a98) ---------------- */

export type MapLayer = 'all' | Layer;
/** The pills over the map: every layer of the figure, with its word, after "All". */
export const MAP_LAYERS: readonly [MapLayer, string][] = [['all', 'All'], ...LAYERS];
/** The map draws the best connections of each record, this many: more is a hairball on a phone (the brief). */
export const MAP_BEST = 3;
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

/** The counts on the card of a point, as the three lists of the record page count them. */
export function mapCounts(lines: V2MapLine[], id: string): { alike: number; apart: number; same: number } {
  const mine = lines.filter((l) => l.a === id || l.b === id);
  return {
    alike: mine.filter((l) => l.aligned && !l.same_leader).length,
    apart: mine.filter((l) => l.oppositional).length,
    same: mine.filter((l) => l.same_leader && !l.oppositional).length,
  };
}

/** The side of a point in px: the covers fill about a tenth of the map, between 12 and 36 px. */
export const pointSize = (w: number, h: number, n: number): number => Math.max(12, Math.min(36, Math.sqrt(w * h) / Math.sqrt(Math.max(n, 1)) / 3.4));

export interface MapView { zoom: number; cx: number; cy: number }
export const WHOLE: MapView = { zoom: 1, cx: 0.5, cy: 0.5 };

/** The place of every point in a box of `w` by `h` px. Each axis of the layout is stretched to the box. A `tall` box
 * (a phone) turns the map: the long side of the layout runs down. `view` zooms about a centre. */
export function fitMap(points: V2MapPoint[], w: number, h: number, pad: number, tall: boolean, view: MapView = WHOLE): Map<string, [number, number]> {
  const xs = points.map((p) => p.x), ys = points.map((p) => p.y);
  const lo = [Math.min(...xs), Math.min(...ys)], span = [Math.max(...xs) - lo[0] || 1, Math.max(...ys) - lo[1] || 1];
  const out = new Map<string, [number, number]>();
  for (const p of points) {
    // One record sits in the middle; else each axis runs from 0 to 1.
    let u = points.length > 1 ? (p.x - lo[0]) / span[0] : 0.5, v = points.length > 1 ? (p.y - lo[1]) / span[1] : 0.5;
    if (tall) [u, v] = [v, u];
    out.set(p.id, [((u - view.cx) * view.zoom + 0.5) * (w - 2 * pad) + pad, ((v - view.cy) * view.zoom + 0.5) * (h - 2 * pad) + pad]);
  }
  return out;
}

/** Zoom by `factor` about a point of the box (px), between the whole map and six times. */
export function zoomMap(view: MapView, factor: number, px: number, py: number, w: number, h: number, pad: number): MapView {
  const zoom = Math.max(1, Math.min(6, view.zoom * factor));
  if (zoom === 1) return WHOLE;
  const ux = (px - pad) / (w - 2 * pad), uy = (py - pad) / (h - 2 * pad), k = 1 / view.zoom - 1 / zoom;
  return { zoom, cx: view.cx + (ux - 0.5) * k, cy: view.cy + (uy - 0.5) * k };
}

export interface MapLabel { id: string; text: string; x: number; y: number; me: boolean }

/** Which names the map writes, and where: the first of `want` first; a name that would cover one already written
 * is left out, but a name with `me` always shows. A name stays inside the box. */
export function placeLabels(want: { id: string; text: string; x: number; y: number; me: boolean }[], w: number): MapLabel[] {
  const boxes: number[][] = [], out: MapLabel[] = [];
  for (const l of want) {
    const per = l.me ? 7.4 : 6.4, width = Math.min(120, l.text.length * per + 10), rows = Math.ceil((l.text.length * per) / 110);
    const x = Math.max(width / 2 + 2, Math.min(w - width / 2 - 2, l.x));
    const box = [x - width / 2, l.y, x + width / 2, l.y + 14 * rows];
    if (!l.me && boxes.some((b) => box[0] < b[2] && box[2] > b[0] && box[1] < b[3] && box[3] > b[1])) continue;
    boxes.push(box);
    out.push({ ...l, x });
  }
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
