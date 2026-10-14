// The shapes the API serves. Fields the app reads; the YAML carries more.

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
  stop?: string;
  tracks: Track[];
  literature?: Excerpt[];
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

export interface Library {
  albums: LibraryAlbum[];
  concepts: Concept[];
  pairings: Pairing[];
  threads: Thread[];
}

export interface Trace {
  records: Record<string, string>;
  tracks: Record<string, string>;
}

export interface TimelineRecord {
  id: string;
  title: string;
  artist: string;
  year: number;
  role: 'classic' | 'avant' | 'also';
  album?: string;
  cousin?: string;
  others: string[];
  state?: string;
  heard?: boolean;
  question?: string;
  pairing?: string;
  featured?: string;
  canon?: string;
  why?: string;
  essay?: string;
  refs?: string[];
  relation?: string;
}

export interface Era {
  id: string;
  from: number;
  to?: number;
  title: string;
  short?: string;
}

export interface Timeline {
  records: TimelineRecord[];
  eras: Era[];
  intro?: string;
  sources: Record<string, { cite: string; href?: string }>;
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
  route: 'track' | 'album' | 'stop' | 'theory' | 'thread' | 'concept';
  album?: string;
  track?: string;
  t?: number;
  stop?: string;
  thread?: string;
  concept?: string;
  player: { album?: string; track?: string; t?: number };
}
