// The shapes the content bundle (`/content/*.json`, written by `trane.build`) and the live API serve.
// Fields the app reads; the YAML carries more. `docs/architecture.md` lists the bundle files.

export interface Note {
  id: string;
  t: number;
  title: string;
  text?: string;
  kind?: string;
  concepts?: string[];
  checked?: boolean;
  source?: string;
  href?: string;
  edited?: boolean;
  motif?: { label: string; ranges: [number, number][] };
}

export interface Section {
  id: string;
  start: number;
  end?: number;
  label: string;
  kind?: string;
  edited?: boolean;
}

/** One span of a track's form: chorus, vamp, break, free, rubato. */
export interface Span {
  id: string;
  kind: string;
  start: number;
  end?: number;
  anchor: number;
  beatsPerBar: number;
  bars?: number;
  firstBar?: number;
  name?: string;
  key?: string;
  mode?: string;
  chord?: string;
  chords?: string[];
  rows?: number[];
  perRow?: number;
  barTimes?: number[];
  before?: string;
  chordsNote?: string;
  anchorBy?: string;
  checked?: boolean;
  source?: string;
  edited?: boolean;
}

export interface Track {
  id: string;
  title: string;
  summary?: string;
  duration?: number;
  form: Span[];
  sections: Section[];
  notes: Note[];
}

export interface Excerpt {
  id: string;
  why: string;
  quote: string;
  cite: string;
  href?: string;
  track?: string;
  t?: number;
  concepts: string[];
  album?: string;
  albumTitle?: string;
  trackTitle?: string;
}

export interface Album {
  id: string;
  title: string;
  artist: string;
  year: number;
  record?: string;
  recorded?: string;
  personnel?: string[];
  intro?: string;
  blurb?: string;
  stop?: string;
  tracks: Track[];
  literature?: Excerpt[];
  /** The record's own story, for the album page's Intro tab (trane-a72); null for an album with no record. */
  about?: AlbumAbout | null;
}

export interface AlbumAbout {
  history: string;
  reception: string;
  importance: string;
  links: { label?: string; url: string; kind?: string }[];
  sources: { cite: string; href: string }[];
}

export interface Analysis {
  duration: number;
  peaks: number[];
  pulse: number[];
  curveStep: number;
  beats: number[];
  downbeats?: number[];
  meter?: number | null;
}

export interface Lanes {
  step: number;
  horn?: number[];
  piano?: number[];
  bass?: number[];
  drums?: number[];
}

/** [start, duration, pitch, fromDataset] per note. */
export type LaneItem = [number, number, number, number];

export interface NoteLane {
  items: LaneItem[];
  solos: { start: number; end: number; performer?: string }[];
  machine?: boolean;
}

export interface Evidence {
  lanes?: Lanes;
  notes?: NoteLane;
}

export interface ClipSrc {
  album: string;
  track: string;
  start: number;
  end: number;
  label?: string;
}

export interface Concept {
  id: string;
  name: string;
  short?: string;
  body?: string;
  listen?: string;
  later?: string;
  tier?: string;
  aliases?: string[];
  clip?: ClipSrc;
}

export interface Pairing {
  id: string;
  title: string;
  years?: string;
  question?: string;
  text?: string;
  concept?: string;
  a?: ClipSrc;
  b?: ClipSrc;
}

export interface ThreadClip extends ClipSrc {
  line?: string;
  /** `<album>/<track>@<start>`: the clip's listened-mark id, stable when the thread's clips change order. */
  key: string;
}

export interface Thread {
  id: string;
  title: string;
  concept?: string;
  intro?: string;
  clips: ThreadClip[];
}

export interface LibraryAlbum {
  id: string;
  title: string;
  artist: string;
  year: number;
  record?: string;
  tracks: { id: string; title: string }[];
}

export type CoverWidth = '160' | '320' | '640';

export interface Library {
  albums: LibraryAlbum[];
  concepts: Concept[];
  pairings: Pairing[];
  threads: Thread[];
  /** Record id → the bundle's WebP cover at each width (`cover/<id>-<w>.<hash>.webp`). Absent: not cached yet. */
  covers: Record<string, Record<CoverWidth, string>>;
}

/** What a user can mark as listened (trane-a76): a stop (its classic's record id), a thread clip (`ThreadClip.key`),
 * an album (an album page's id), a record of the new version (trane-a97: the server keeps one mark for a record and
 * its legacy album). */
export type MarkKind = 'stop' | 'clip' | 'album' | 'record' | 'path';
/** The user's listened marks: kind → id → the day it was set (`YYYY-MM-DD`). */
export type Marks = Record<MarkKind, Record<string, string>>;

/** One line per record: `timeline.json`. The listened marks are live (`GET /api/me`), not here. */
export interface TimelineRecord {
  id: string;
  title: string;
  artist: string;
  year: number;
  role: 'classic' | 'avant' | 'also';
  album: string | null;
  cousin: string | null;
  others: string[];
  state: string;
  /** One line: why the record is here. */
  why: string;
  question: string;
  pairing: string | null;
  featured: string | null;
  /** The album's first session, `YYYY-MM-DD`, from its `recorded` line at build time; null without an album. */
  recorded_on?: string | null;
}

export interface Era {
  id: string;
  from: number;
  to: number | null;
  title: string;
  short: string;
}

export interface Timeline {
  records: TimelineRecord[];
  eras: Era[];
}

/** A record with every stop field, as `stop/<id>.json` carries it. */
export interface StopRecord extends TimelineRecord {
  history: string;
  reception: string;
  importance: string;
  relation: string;
  essay: string;
  canon: string;
  why: string;
  personnel: string[];
  links: { label?: string; url?: string; kind?: string }[];
  /** Earlier stops, each with one line on why; old bundles carry the ids alone. */
  returns: (string | { id: string; why?: string })[];
  /** The sources the stop's texts cite: the question and the relation (trane-a73). */
  refs: string[];
}

export interface StopAlbum {
  id: string;
  title: string;
  artist: string;
  year: number;
  record: string | null;
  tracks: { id: string; title: string }[];
}

/** One stop: `stop/<classic-id>.json`. */
export interface Stop {
  id: string;
  classic: StopRecord;
  cousin: StopRecord | null;
  others: StopRecord[];
  pairing: Pairing | null;
  albums: Record<string, StopAlbum>;
  sources: Record<string, { cite: string; href: string }>;
}

/** The intro or one era in full: `text/<id>.json`. */
export interface TextPane {
  id: string;
  kind: 'intro' | 'era';
  title: string;
  body: string;
  from?: number;
  to?: number | null;
  short?: string;
  places?: { name: string; url?: string; note?: string }[];
  people?: { name: string; url?: string; note?: string }[];
  sources?: string[];
}

/** The landing: `landing.json`, from `content/landing.md`. One pane per `## ` section, in file order. */
export interface LandingPane {
  id: 'pairing' | 'strip' | 'thread' | 'page' | string;
  title: string;
  body: string;
}

export interface Landing {
  pairing: string | null;
  strip: { album: string; track: string; note: string } | null;
  thread: string | null;
  lead: string;
  panes: LandingPane[];
  words: number;
}

/** The About tab's annotation part (trane-a84): one track, the steps from the recording to the note. */
export interface AboutStep {
  id: 'recording' | 'stems' | 'beats' | 'notes' | 'truth' | 'reading' | 'literature' | 'note' | string;
  title: string;
  body: string;
}

export interface About {
  album: string | null;
  track: string | null;
  note: string | null;
  excerpt: string | null;
  digest: string;
  lead: string;
  steps: AboutStep[];
}

export interface UseNote {
  album: string;
  albumTitle: string;
  artist: string;
  year?: number;
  track: string;
  trackTitle: string;
  id: string;
  t: number;
  title: string;
}

export interface ConceptUses {
  concept: Concept;
  notes: UseNote[];
  excerpts: Excerpt[];
}

/** What is on screen, for Ask more. */
export interface AskContext {
  route: 'track' | 'album' | 'stop' | 'thread' | 'concept';
  album?: string;
  track?: string;
  t?: number;
  stop?: string;
  thread?: string;
  concept?: string;
  player: { album?: string; track?: string; t?: number };
}
