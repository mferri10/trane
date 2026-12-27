// The rules of the new version's screens that need no component (trane-a97): the route of the record page, the rows
// of the connection figure, the three lists of connections, the line a connection shows first, whose clip is whose,
// and which tags stand where. Since trane-a98 also the rules of the home screen: which lines the board draws, what the
// search finds and why, and what a job line says. Since trane-a109 the camera of the board: what it shows, how it
// flies, where an arrow key travels, and how a line hangs between two cards. Since trane-a110 the light strip of the
// record page: its lanes, its numbers, and the words of the head. Since trane-a112 the wall of the players and the
// glossary: who shows in which order, and which words the box finds. Tested in pure.spec.ts.

import type { UrlMatchResult, UrlSegment } from '@angular/router';
import type { CuratedList, Family, IngestRequest, Layer, Place, Places, V2Card, V2Claim, V2Connection, V2Credit, V2Factor, V2Lane, V2Map, V2MapLine, V2Person, V2Player, V2Record, V2RecordLine, V2Search, V2Span, V2Strip, V2Tag, V2TagLine, V2Text, V2Track, WallOrder } from './types';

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

/* ---------------- the curated lists and the ground of a text (trane-a113) ---------------- */

/** A record, and a track, show this many connections at most (the curator, trane-a108). */
export const CAP: Record<CuratedList, number> = { alike: 5, apart: 2 };

export interface RecordLists {
  /** True: the curator made the lists, and each connection has a text. False: the engine's lists, cut at the caps. */
  curated: boolean;
  alike: V2Connection[];
  apart: V2Connection[];
  /** "More by the leader": the engine's connections to records of the same leader that the lists do not keep. */
  same: V2Connection[];
  /** "Also computed": every other connection of the engine that shows. */
  also: V2Connection[];
}

/** The lists of the record page and of the sheet of the board. The curated lists come in the curator's order. A record
 * that the curator has not reached shows the engine's lists, cut at five and two, with no text. */
export function recordLists(list: V2Connection[]): RecordLists {
  const kept = (l: CuratedList) => list.filter((c) => c.curated?.list === l).sort((a, b) => a.curated!.position - b.curated!.position);
  const g = groups(list), curated = list.some((c) => !!c.curated);
  const alike = curated ? kept('alike') : g.alike.slice(0, CAP.alike), apart = curated ? kept('apart') : g.apart.slice(0, CAP.apart);
  const shown = new Set([...alike, ...apart]), same = g.same.filter((c) => !shown.has(c));
  const also = [...new Set([...g.alike, ...g.apart])].filter((c) => !shown.has(c) && !same.includes(c)).sort((a, b) => b.strength - a.strength);
  return { curated, alike, apart, same, also };
}

/** The connections of one track: five alike and two apart at most, as the bundle gives them (`curated` on each pair
 * of tracks, made by code). A bundle from before trane-a108 marks none: the engine's lists then, cut at the caps. */
export function trackLists(list: V2Connection[], track: string): { alike: V2Connection[]; apart: V2Connection[] } {
  const mine = list.filter((c) => c.track === track);
  if (!mine.some((c) => c.curated !== undefined)) { const g = trackGroups(list, track); return { alike: g.alike.slice(0, CAP.alike), apart: g.apart.slice(0, CAP.apart) }; }
  const kept = (l: CuratedList) => mine.filter((c) => c.curated?.list === l).sort((a, b) => a.curated!.position - b.curated!.position);
  return { alike: kept('alike'), apart: kept('apart') };
}

/** What a row of a list says first: the head of the story; with no story, the line that code made (`leadLine`). */
export const rowLead = (c: V2Connection, apart: boolean): string => c.story?.head || leadLine(c, apart);

/** One thing a text stands on, as the card shows it. `used`: a sentence of the text names its reference. */
export interface GroundItem {
  ref: string;
  /** What it says, in one line. */
  says: string;
  /** The verbatim words of the source, when it is a text. */
  words: string;
  /** Who wrote them, and when. */
  cite: string;
  used: boolean;
  /** The words behind a credit that a text makes. */
  credits?: V2Credit[];
  /** The two clips of a pair of tracks: `a` is the track of the record of the page. */
  clips?: { a: { track: string; title: string; span: V2Span }; b: { track: string; title: string; span: V2Span } };
}
/** The ground of one text, in the parts of the card. `more`: the texts of critics that link the two records and that
 * the story does not use (pre-brief q2: behind a count). */
export interface StoryGround { critic: GroundItem[]; more: GroundItem[]; players: GroundItem[]; hear: GroundItem[]; facts: GroundItem[]; refs: Set<string> }

const tidy = (s: string | undefined | null): string => String(s ?? '').replace(/\s+([,.;:])/g, '$1').replace(/^…\s*/, '').replace(/\s*…$/, '').trim();
const by = (who: string | undefined, year: number | null | undefined): string => [who, year].filter(Boolean).join(', ');

/** The ground of the text of a connection that the record `me` keeps. A critic's text, a claim of a book, a stored
 * quote and a chapter stand under "What a critic says"; the shared players under "Who plays"; the named pairs of
 * tracks and the audible measures under "What you can hear"; a date, a tune and the stored facts of a record under
 * "The facts of the two records". `title` gives the title of a record. */
export function groundOf(c: V2Connection, me: string, title: (record: string) => string): StoryGround {
  const out: StoryGround = { critic: [], more: [], players: [], hear: [], facts: [], refs: new Set() };
  const story = c.story;
  if (!story) return out;
  const used = new Set(story.sentences.flatMap((s) => s.grounds)), grounds = story.grounds ?? [];
  const item = (ref: string, says: string, words = '', cite = ''): GroundItem => ({ ref, says: tidy(says), words: tidy(words), cite, used: used.has(ref) });
  // What a critic says: the texts that the story uses, then the other texts that link the two records.
  const seen = new Set<string>();
  for (const g of grounds) {
    if (g.part !== 'critic') continue;
    const x = item(g.ref, g.says, g.words, by(g.who, g.year) + (g.kind === 'chapter' ? ' · one chapter treats both' : ''));
    if (seen.has(`${x.cite}|${x.says}`)) continue;
    seen.add(`${x.cite}|${x.says}`); if (x.words) seen.add(x.words);
    (x.used ? out.critic : out.more).push(x);
  }
  for (const f of c.factors) for (const d of f.layer === 'critical' ? f.data.said ?? [] : []) {
    const x = item(d.ref ?? `factor:${f.id}`, d.line ?? '', d.words, by(d.author, d.year));
    if (!x.words || seen.has(x.words)) continue;
    seen.add(x.words); out.more.push({ ...x, used: false });
  }
  // Who plays: the shared players of the engine, each with the words behind a credit from a text.
  const placed = new Set<string>();
  for (const f of c.factors) if (f.layer === 'social') { placed.add(`factor:${f.id}`); out.players.push({ ...item(`factor:${f.id}`, f.line), credits: f.data.credits }); }
  // What you can hear: the pairs of tracks that the curator named, then the audible measures.
  for (const t of story.tracks) {
    const [a, b] = t.a.track.startsWith(`${me}/`) ? [t.a, t.b] : [t.b, t.a], ref = `factor:${t.factor}`;
    placed.add(ref);
    out.hear.push({ ...item(ref, t.line), clips: a.clip && b.clip ? { a: { track: a.track, title: a.title, span: a.clip }, b: { track: b.track, title: b.title, span: b.clip } } : undefined });
  }
  for (const f of c.factors) if (f.layer === 'sound' && f.data.audible) { placed.add(`factor:${f.id}`); out.hear.push(item(`factor:${f.id}`, f.line)); }
  // What the story names beside those: a factor that the engine no longer lists, a date, a tune.
  for (const g of grounds) {
    if (g.part === 'critic' || g.kind === 'essay' || placed.has(g.ref)) continue;
    placed.add(g.ref);
    out[g.part === 'players' ? 'players' : g.part === 'hear' ? 'hear' : 'facts'].push(item(g.ref, g.says));
  }
  for (const ref of used) if (ref.startsWith('record:')) {
    const essay = grounds.some((g) => g.ref === ref && g.kind === 'essay');
    out.facts.push(item(ref, `The stored facts of *${title(ref.slice(7))}*: its players, its dates, its label and its tracks${essay ? ', and its essay' : ''}.`));
  }
  for (const k of ['critic', 'more', 'players', 'hear', 'facts'] as const) for (const x of out[k]) out.refs.add(x.ref);
  return out;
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
export const STEMS: readonly [V2Lane, string, string][] = [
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

/** The tempo of a strip as one line around `mid`, at most `amp` px to each side, over a box 360 wide (trane-a125). The
 * middle is the track's own tempo; higher is faster. The scale opens small changes and presses large ones: 5 % is a
 * quarter of the way, twice the tempo five sixths. A stretch with no steady beat is a gap. Empty: no line. */
export function tempoPath(line: (number | null)[] | null | undefined, mid: number, amp: number): string {
  if (!line) return '';
  const y = (v: number) => { const q = Math.log2(v / 100); return (mid - (q / (Math.abs(q) + 0.2)) * amp).toFixed(1); };
  let d = '', on = false;
  line.forEach((v, i) => {
    if (v) d += on ? `L${i} ${y(v)}` : `M${i} ${y(v)}h.5`;
    on = !!v;
  });
  return d;
}

/** What one connection of a track says on its line, and the reason whose two clips stand beside the words (trane-a125):
 * the strongest reason of its list that can be heard, so the words and the clips agree. With none that can be heard:
 * the line that a row shows (`rowLead`), and no clips. */
export function trackLine(c: V2Connection, apart: boolean): { line: string; factor: V2Factor | null } {
  const f = c.factors.filter((x) => x.direction === (apart ? 'oppositional' : 'aligned') && x.clip_a && x.clip_b).sort((a, b) => b.strength - a.strength)[0];
  return f ? { line: f.line, factor: f } : { line: rowLead(c, apart), factor: null };
}

/* ---------------- the lines of the board (trane-a98, trane-a113) ---------------- */

/** A line of the board. `memory`: every record that keeps the pair keeps it on the model's memory alone. */
export interface BoardLine { a: string; b: string; alike: boolean; apart: boolean; memory: boolean }
/** A bundle with no curated list draws the best connections of the engine for each record, this many. */
export const MAP_BEST = 4;

/** The engine's connections as lines, for a bundle from before trane-a108: for each record its `best` strongest ones.
 * Two records of one leader that are only alike draw no line. */
function engineLines(lines: V2MapLine[], best: number): BoardLine[] {
  const all = lines.map((l) => ({ a: l.a, b: l.b, alike: l.aligned && !l.same_leader, apart: l.oppositional, memory: false, score: l.strength }))
    .filter((l) => l.alike || l.apart).sort((x, y) => y.score - x.score || x.a.localeCompare(y.a) || x.b.localeCompare(y.b));
  const taken = new Map<string, number>();
  const take = (id: string): boolean => { const n = taken.get(id) ?? 0; if (n >= best) return false; taken.set(id, n + 1); return true; };
  return all.filter((l) => { const a = take(l.a), b = take(l.b); return a || b; }).map(({ score, ...l }) => l);
}

/** The lines the board draws (pre-brief q3 B, Marco 2026-12-23: "the board draws the curated lines only"): one per
 * pair that a record keeps in a list. A pair that one record keeps as alike and the other as apart draws both. */
export function boardLines(map: Pick<V2Map, 'lines' | 'curated'>, best = MAP_BEST): BoardLine[] {
  if (!map.curated) return engineLines(map.lines, best);
  return map.curated.map((c) => ({ a: c.a, b: c.b, alike: c.kept.a === 'alike' || c.kept.b === 'alike', apart: c.kept.a === 'apart' || c.kept.b === 'apart', memory: !!c.memory }))
    .filter((l) => l.alike || l.apart);
}

/** The lines of the record in focus: its own lists, as the sheet shows them. A pair that only the other record keeps
 * is no line of this record. */
export function linesOfRecord(map: Pick<V2Map, 'lines' | 'curated'>, id: string): BoardLine[] {
  if (!map.curated) return engineLines(map.lines.filter((l) => l.a === id || l.b === id), Infinity);
  return map.curated.flatMap((c) => {
    const mine = c.a === id ? c.kept.a : c.b === id ? c.kept.b : null;
    return mine ? [{ a: c.a, b: c.b, alike: mine === 'alike', apart: mine === 'apart', memory: !!c.memory }] : [];
  });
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
 * curve on each side. Null: the two cards stand too near for a line. `q`: the curve as its three points; `d` and
 * `ends`: the same as SVG paths. `mid`: the middle of the curve. */
export function hang(pa: Place, pb: Place, sign: 1 | -1, card: V2Card): { q: [Place, Place, Place]; d: string; ends: string; mid: Place } | null {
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
  return { q: [p0, p1, p2], d: `M${f(p0)}Q${f(p1)} ${f(p2)}`, ends: `M${f(p0)}h.01M${f(p2)}h.01`, mid: at((t0 + t1) / 2, (t0 + t1) / 2) };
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
