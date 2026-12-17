// The rules of the new version's screens that need no component (trane-a97): the route of the record page, the rows
// of the connection figure, the three lists of connections, the line a connection shows first, whose clip is whose,
// and which tags stand where. Tested in pure.spec.ts.

import type { UrlMatchResult, UrlSegment } from '@angular/router';
import type { Note } from '../core/types';
import type { Layer, V2Connection, V2Factor, V2Person, V2Record, V2Span, V2Tag, V2Text, V2Track } from './types';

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
