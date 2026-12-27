// The shapes of the v2 bundle (`/content/v2/`), as `trane/v2/build.py` writes them. `docs/architecture.md`, "The v2
// bundle", is the contract. The app reads the bundle, never the store.

export type Layer = 'social' | 'historical' | 'critical' | 'sound' | 'tune';
export type TagType = 'person' | 'label' | 'place' | 'era' | 'style' | 'term' | 'tune' | 'event';
export type Direction = 'aligned' | 'oppositional';
export type V2Cover = Record<'160' | '320' | '640', string>;

/** One line of `records.json`. */
export interface V2RecordLine {
  id: string;
  title: string;
  artist: string;
  year: number | null;
  recorded_on: string | null;
  label: string | null;
  featured: string | null;
  tracks: number;
  connections: number;
  cover: V2Cover | null;
}

export interface V2Track {
  /** `<record>/<slug>`. */
  id: string;
  slug: string;
  disc: number;
  position: number;
  title: string;
  duration: number | null;
  works: { mbid: string; title: string; tag: string | null }[];
}

export interface V2Target {
  track: string | null;
  start: number | null;
  end: number | null;
  origin: string;
  ref: string;
  named_by: string | null;
  dissent: string | null;
  track_title?: string | null;
}

/** How many independent sources name a record by an era or a style, and how many refuse the name. */
export interface V2Named { sources: number; critic: number; artist: number; dissent: number; record: boolean }

export interface V2Tag {
  id: string;
  type: TagType;
  name: string;
  short: string;
  targets: V2Target[];
  named: V2Named | null;
}

/** A source at the foot of a text (`trane.v2.write.foot`). */
export interface V2Foot { id?: string; short?: string; cite?: string; url?: string }

export interface V2Text {
  id: number | string;
  kind: 'essay' | 'featured' | 'note' | 'panel' | 'path';
  track: string | null;
  t: number | null;
  body: string;
  sources: (V2Foot | string)[] | null;
  /** A note's place in words, and why it exists (`source`, `form` or `outlier`), when the bundle carries them. */
  where?: string | null;
  reason?: string | null;
}

export interface V2Quote {
  id: string;
  quote: string;
  why: string;
  source: string;
  cite: string;
  href: string;
  stance: string;
  record: string | null;
  track: string | null;
  t: number | null;
}

/** A portrait (trane-a112): two widths under `/content/v2/`, cut to 4 by 5, and where the photograph comes from. */
export interface V2Portrait { '240': string; '560': string; page: string; author: string; licence: string; licence_url: string }

/** `portrait`: absent in a bundle from before trane-a112. */
export interface V2Person { tag: string; name: string; roles: string[]; facts: string[]; tracks: string[] | null; portrait?: V2Portrait | null }

/** The four families are the four stems; `other` holds the rest and the bands. */
export type Family = 'horn' | 'piano' | 'bass' | 'drums' | 'other';
export type WallOrder = 'records' | 'year' | 'name';
/** One person of `people.json`, the file of the Players page. `sort` is what A to Z reads. */
export interface V2Player {
  tag: string; name: string; sort: string; band: boolean; instrument: string; family: Family; records: string[];
  from: number | null; to: number | null; profile: boolean; portrait: V2Portrait | null;
}

/** One tag of `tags.json`. */
export interface V2TagLine { id: string; type: TagType; name: string; short: string; aliases: string[]; records: number }

export interface V2Record {
  record: {
    id: string; title: string; artist: string; year: number | null; recorded: string | null; recorded_on: string | null;
    label: string | null; featured: string | null; seed: string; came_from: string;
  };
  cover: V2Cover | null;
  tracks: V2Track[];
  personnel: V2Person[];
  tags: V2Tag[];
  quotes: V2Quote[];
  texts: V2Text[];
  connections: { records: number; tracks: number };
}

export type V2Lane = 'horn' | 'piano' | 'bass' | 'drums';
/** The strip of one track (trane-a110): 360 whole numbers from 0 to 100 per lane. A null lane: its instrument does not play.
 * `tempo` (trane-a125): 360 whole numbers, 100 at the track's own tempo, null where no steady beat runs. A null `tempo`:
 * the track has no steady beat. No `tempo`: a bundle from before. */
export type V2Strip = Record<V2Lane, number[] | null> & { tempo?: (number | null)[] | null };
/** `strips/<record>.json`: a strip per track slug; null: the track has no stems yet. */
export interface V2Strips { record: string; tracks: Record<string, V2Strip | null> }

export interface V2Span { start: number; end: number }

/** What a critic wrote, on a factor of the critical layer. */
export interface V2Passage { author?: string; year?: number | null; class?: string; words?: string; text?: string; source?: string; pages?: string }

export interface V2Factor {
  id: number;
  layer: Layer;
  kind: string;
  direction: Direction;
  strength: number;
  line: string;
  evidence: string[];
  /** The clip of the pair's first item and of its second, by id order: `clipsOf` turns them to "mine" and "theirs". */
  clip_a: V2Span | null;
  clip_b: V2Span | null;
  data: { audible?: boolean; passages?: V2Passage[]; said?: V2Linking[]; credits?: V2Credit[] } & Record<string, unknown>;
}

/** A critic's text that links two records, as the engine read it (trane-a105): one line, and the verbatim words. */
export interface V2Linking { author?: string; year?: number | null; line?: string; words?: string; ref?: string; relation?: string }
/** The words of a text that a credit stands on (trane-a113): the discography does not hold that credit. */
export interface V2Credit { words: string; who: string; year: number | null }

/* ---------------- the curated lists (trane-a108, trane-a113) ---------------- */

export type CuratedList = 'alike' | 'apart';
/** Where a record keeps a connection. `basis` `memory`: no point of its story stands on the store. */
export interface V2Curated { list: CuratedList; position: number; basis?: 'grounded' | 'memory'; pinned?: boolean }
/** One sentence of a text. `grounds`: the references it stands on. `memory`: it stands on the model's memory. */
export interface V2Sentence { text: string; memory: boolean; grounds: string[] }
/** What one reference held on the day of the reading, and the part of the card that shows it. */
export type GroundPart = 'critic' | 'players' | 'hear' | 'facts';
export interface V2Ground { ref: string; kind: string; part: GroundPart; says: string; words: string; who: string; year: number | null }
export interface V2StorySide { track: string; title: string; clip: V2Span | null }
/** A pair of tracks under a text. `a` is a track of the first record of the pair in string order. */
export interface V2StoryPair { a: V2StorySide; b: V2StorySide; factor: number; line: string; list: CuratedList | null }
/** The text of a pair of records. `grounds`: absent in a bundle from before trane-a113. */
export interface V2Story {
  head: string; body: string; sentences: V2Sentence[]; grounds?: V2Ground[]; tracks: V2StoryPair[];
  sources: (V2Foot | string)[] | null; written_by?: string;
}

export interface V2Connection {
  /** The other record, or the other track (`<record>/<slug>`). */
  other: string;
  /** A pair of tracks: this record's track, and the title of the other one. */
  track?: string;
  other_title?: string;
  strength: number;
  direction: Direction;
  aligned: number;
  oppositional: number;
  /** The lists it belongs to: the engine's floors decide (`trane.v2.connect.core.passes`). */
  shows: Record<Direction, boolean>;
  same_leader: boolean;
  layers: Partial<Record<Layer, { aligned: number; oppositional: number; own: boolean }>>;
  lines: Partial<Record<Layer, string>>;
  factors: V2Factor[];
  /** The list this record, or this track, keeps the connection in; null: in none. Absent: a bundle from before
   * trane-a108. */
  curated?: V2Curated | null;
  /** The text of the pair, when this record keeps it. A pair of tracks has none. */
  story?: V2Story | null;
}

export interface V2Connections { record: string; records: V2Connection[]; tracks: V2Connection[] }

/** What the literature claims about people and ideas (trane-a107): one point, with everybody who makes it. */
export interface V2Said { quote: string; speaker: string; short: string; cite: string; href: string }
export interface V2Claim {
  id: string; relation: 'first' | 'break' | 'from' | 'against' | 'brought'; side: 'music' | 'society'; weight: number;
  line: string; subject: string | null; object: string | null;
  /** Independent voices: the people quoted, else the authors. */
  voices: number; said: V2Said[];
  /** The claims that contradict this one. */
  against?: { point: string; line: string; voices: number; said: V2Said[] }[];
}
/** `claims/<type>/<slug>.json`: every claim about a tag that has more than its file shows. */
export interface V2Claims { tag: string; claims: V2Claim[] }

/** `tag/<type>/<slug>.json`. */
export interface V2TagFile {
  tag: { id: string; type: TagType; name: string; short: string; body: string; aliases: string[]; mbid: string | null;
    from: number | null; to: number | null; extra: Record<string, unknown> };
  panel: { body: string; sources: (V2Foot | string)[] | null; written_by: string; written_at: string } | null;
  portrait?: V2Portrait | null;
  hear: { record: string; track: string; start: number; end: number; label: string } | null;
  records: { id: string; title: string; artist: string; year: number | null; targets: V2Target[]; named: V2Named | null }[];
  quotes: V2Quote[];
  works: { mbid: string; title: string; tag: string | null; role: string; fact: string }[];
  /** An older bundle has none. */
  claims?: { count: number; top: V2Claim[] };
}

/* ---------------- the home screen (trane-a98): the map, the search, the ingest ---------------- */

/** `map.json` (trane-a98, trane-a109): the board. The build computes every place (`trane/v2/layout.py`); the app
 * computes no layout. A place is the middle of a card, in px of the board at zoom 1. `wide`: the constellation on a
 * wide window. `tall`: the constellation on a phone, its long side down. `years`: one column per year. `years` at the
 * top lists those columns: `x` is the middle of a column, and a year with no record is narrow. The file also holds
 * `points`, the seed of the next build; the app does not read them. A bundle from before trane-a109 has no `places`:
 * the home screen then shows the list only. */
export type Place = [number, number];
export type Places = Record<string, Place>;
export type Arrangement = 'wide' | 'tall' | 'years';
export interface V2YearColumn { year: number; x: number; w: number; has: boolean }
export interface V2Card { w: number; h: number }
export interface V2MapLine {
  a: string;
  b: string;
  strength: number;
  aligned: boolean;
  oppositional: boolean;
  same_leader: boolean;
  /** layer → [aligned score, oppositional score]. */
  layers: Partial<Record<Layer, [number, number]>>;
}
/** A pair that a record keeps (trane-a108). `kept`: the list in which each of the two keeps it. `memory`: every record
 * that keeps it keeps it on memory alone (trane-a113). `engine`: the engine holds a connection of the pair. */
export interface V2MapCurated { a: string; b: string; kept: { a: CuratedList | null; b: CuratedList | null }; memory?: boolean; engine: boolean }
/** `curated`: absent in a bundle from before trane-a108; the board then draws the engine's lines. */
export interface V2Map { card?: V2Card; places?: Record<Arrangement, Places>; years?: V2YearColumn[]; lines: V2MapLine[]; curated?: V2MapCurated[] }

/** `about.json` (trane-a114): what the About page reads. The numbers of today; the records that a job brought in,
 * the newest first; the stages of an ingest by their names in the code; and the examples of the pictures, which the
 * build picks (`trane/v2/build.py`, `_about`). An example is null when the store holds nothing that fits. */
export interface V2About {
  numbers: { records: number; tracks: number; sources: number; connections: number; paths: number; sentences: number; memory: number };
  ingested: { count: number; last: { id: string; seed: string }[] };
  stages: string[];
  examples: {
    /** A track with stems, and who sounds in each of its lanes. */
    strip: { record: string; track: string; who: Record<keyof V2Strip, string[]> } | null;
    quote: { record: string; id: string } | null;
    /** The record whose kept list the page shows. */
    lists: string | null;
    /** A pair whose text holds a sentence from memory; `a` keeps it, so the file of `a` holds the text. */
    story: { a: string; b: string } | null;
    tag: { id: string; name: string } | null;
  };
}

/** `search.json`: what the search box reads beside `records.json`. */
export interface V2SearchRecord {
  id: string;
  people: { name: string; role: string }[];
  tags: { type: TagType; name: string; aliases: string[] }[];
}
export interface V2Search { records: V2SearchRecord[] }

/** An album of the Jellyfin library (`GET /api/library/search`). `record`: Trane holds it. `request`: its ingest
 * request, while the job has not ended. */
export interface LibraryAlbum {
  id: string;
  title: string;
  artist: string;
  year: number | null;
  folder: string | null;
  tracks: number | null;
  record: string | null;
  request: number | null;
}

export type JobStatus = 'queued' | 'running' | 'waiting' | 'done' | 'failed' | 'stopped';

export interface IngestJob {
  id: number;
  record: string | null;
  status: JobStatus;
  stage: string;
  done: string[];
  stages?: string[];
  seconds: number;
  cost_usd: number;
  limit_usd: number;
  error: string;
  log?: string[];
  ended?: string | null;
}

/** An ingest request with its job; `job` is null until the worker at home takes the request. */
export interface IngestRequest {
  id: number;
  album: string;
  title: string;
  artist: string;
  seed: string;
  user: string;
  status: string;
  job: IngestJob | null;
}

/* ---------------- the paths (trane-a99) ---------------- */

export type PathKind = 'player' | 'term' | 'measure' | 'tune';

/** The head of a path: in `paths.json` and in `path/<id>.json`. */
export interface V2PathHead {
  id: string;
  title: string;
  kind: PathKind;
  /** `person:<slug>`, `term:<slug>`, `measure:<name>` or `work:<mbid>`. */
  subject: string;
  /** The subject when it is a tag of the bundle: its pane opens. */
  tag: string | null;
  /** The subject in words: "Max Roach", "Melodic drumming". */
  name: string;
  /** The day the path was made, and the day its steps last changed (`YYYY-MM-DD`). */
  created: string | null;
  changed: string | null;
  /** True when a track entered the path after it was made. */
  grew: boolean;
}

/** One line of `paths.json`. */
export interface V2PathLine extends V2PathHead {
  steps: number;
  records: string[];
  tracks: string[];
  from: number | null;
  to: number | null;
  intro: string;
}

/** One clip of a path. */
export interface V2PathStep {
  /** `<record>/<slug>`. */
  track: string;
  slug: string;
  title: string;
  record: string;
  record_title: string;
  artist: string;
  year: number | null;
  start: number;
  end: number;
  /** What to listen for, written by the model; checked by code. */
  line: string;
  /** What joins the clip with the one before, or what the clip shows: made by code. */
  why: string;
  factor: number | null;
  tag: string | null;
  added: string | null;
  /** True for a clip that entered at the last change of the path. */
  new: boolean;
}

/** `path/<id>.json`. */
export interface V2PathFile {
  path: V2PathHead;
  steps: V2PathStep[];
  intro: { body: string; sources: V2Foot[] } | null;
}

/* ---------------- the eras (trane-a120, trane-a121, trane-a122) ---------------- */

/** A stored passage that a dispute stands on. `speaker`: the person quoted, when it is not the author. */
export interface V2EraPassage { id: string; words: string; speaker: string; author: string; year: number | null; pages: string; short: string; cite: string; href: string }
/** A question that the literature quarrels over, in prose, and the tracks that test it by ear (`<record>/<slug>`). */
export interface V2EraDispute {
  question: string; sentences: V2Sentence[]; passages: V2EraPassage[];
  hear: { head: string; text: string; tracks: string[] } | null;
}
/** The text of an era: the usual story, the turn to the disputes, the disputes. */
export interface V2EraText { story: V2Sentence[]; turn: V2Sentence[]; disputes: V2EraDispute[] }
/** `records`: ids, by first session date. `text`: null until it is written. */
export interface V2Era { id: string; name: string; from: number; to: number; records: string[]; text: V2EraText | null }
/** Another name that critics give a record. `record` false: they speak of single tracks only. */
export interface V2EraAlso { tag: string; name: string; sources: number; record: boolean }
/** The one home of a record, why it stands there, and whether that reason rests on the model's memory. */
export interface V2EraHome { era: string; reason: string; memory: boolean; also: V2EraAlso[] }
/** `eras.json`. `unfiled`: the records with no home. */
export interface V2Eras { eras: V2Era[]; records: Record<string, V2EraHome>; unfiled: string[] }
