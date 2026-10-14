# Trane architecture

Trane is a listening app for jazz albums. It plays albums from the local music library.
It shows annotations in time with the music. The phone is the primary screen.

## Runtime

- One Python process serves everything. It is a Starlette app run by uvicorn.
- A systemd user service (`trane.service`) runs it from this checkout. The checkout is production.
- The default port is 7070. The tailnet URL is `http://jellyfin:7070`.
- There is no database, no container, and no build step.

Environment variables:

| Variable | Default | Purpose |
|---|---|---|
| `TRANE_PORT` | `7070` | Listen port |
| `TRANE_HOST` | `0.0.0.0` | Listen address |
| `TRANE_MUSIC` | `/mnt/media1/Music` | Root of the music library (read only) |
| `TRANE_ASK_MODEL` | `deepseek/deepseek-v4.1-flash` | The OpenRouter model behind Ask more |

## Components

| Path | Role |
|---|---|
| `trane/server.py` | HTTP routes: JSON API, audio streaming, static files |
| `trane/content.py` | Loads the YAML content. Merges browser edits from `data/overrides.json` |
| `trane/analyze.py` | Packs the evidence stages `beats` and `curves` into the analysis JSON the browser draws. One file per track |
| `trane/evidence/` | The evidence stages, their cache and the batch CLI. See Evidence |
| `trane/listen.py` | The text digest and picture sheets the model reads before it writes a note. See Evidence |
| `trane/scaffold.py` | Writes an album YAML skeleton from a library folder and its audio tags |
| `trane/check.py` | Validates the content against itself and the music library |
| `trane/covers.py` | Finds, caches and serves record covers |
| `trane/sources.py` | The literature harvest CLI: search, fetch, ingest, quote verification. See Literature |
| `trane/ask/` | Ask more: the literature index, the tool loop, the citation check, the CLI and the eval. See `docs/ask.md` |
| `data/ask/` | The Ask index (`index.sqlite`), the run log (`runs.jsonl`) and the eval answers. Git ignores it |
| `bench/ask/questions.yaml` | The 15 Ask eval questions |
| `content/albums/*.yaml` | One file per album: tracks, form spans, sections, notes |
| `content/records.yaml` | The timeline's spine: one entry per record, owned or not |
| `content/eras.yaml` | Spans of jazz history between the stops |
| `content/concepts.yaml` | Concept cards and glossary terms. Notes and pairings link to them by `id`. Texts link to them by alias |
| `content/pairings.yaml` | A/B clip comparisons across albums |
| `content/threads.yaml` | Threads: one concept followed across the albums, clip after clip |
| `content/sources.yaml` | Bibliographic records of the literature |
| `content/literature/*.yaml` | One file per album, plus `intro.yaml` and `eras.yaml`: excerpts from the literature |
| `content/intro.md` | Optional. The text before the first stop of the timeline |
| `data/analysis/` | Generated analysis. Git ignores it |
| `data/evidence/` | Evidence per track: one JSON per stage, Opus stems, picture sheets. Git ignores it |
| `data/overrides.json` | Timing edits saved from Edit mode. Committed data |
| `data/sources/` | Plain text of every source the harvest read, plus a `.json` with where it came from. Quotes are verified against it. Git ignores it |
| `.env` | Optional. `OXYLABS_USERNAME` and `OXYLABS_PASSWORD` for the harvest, `OPENROUTER_API_KEY` for Ask more. Git ignores it |
| `docs/annotation-guide.md` | The rules every annotation obeys: voice, note density, the evidence rule, the stop texts, the cost baseline |
| `data/covers/` | Cached covers. Git ignores it |
| `data/trace.json` | The trace: `records` (record id → the date it was first heard) and `tracks` (`<album>/<track>` → the same). Git ignores it |
| `web/index.html`, `web/*.js`, `web/views/*.js`, `web/app.css` | The single-page app. Vanilla ES modules, hash routing, no build step. See Frontend. Rewrite in progress: Angular, see trane-p3 |
| `bench/` | Listening bench: truth set, candidate methods, scoring. Its own uv project on Python 3.12. See `bench/README.md` |
| `docs/pedagogy.md`, `docs/ux-map.md` | The learning charter, the route map and the stop template. Every screen obeys them |
| `docs/listening-review.md` | Measured accuracy of each way to map a track, and the recommended stack |

## Data flow

1. An author runs `uv run python -m trane.scaffold <folder>`. It writes `content/albums/<id>.yaml` from the folder and its audio tags, and never overwrites a file. `--stdout` prints instead. The author keeps only the tracks to annotate.
2. `uv run python -m trane.analyze` reads each track's audio. It writes `data/analysis/<album>/<track>.json`. `uv run python -m trane.evidence` writes the fuller evidence the model reads (see Evidence).
3. `uv run python -m trane.check` validates the content. It prints one line per problem and exits 1 if there is any.
4. The server reads the YAML on every request. A content change needs no restart.
5. `content.load_albums()` applies `data/overrides.json` on top of the YAML. An overridden item carries `edited: true`.
6. The browser fetches the library, the album, and the track analysis. It draws the views from that JSON.
7. In Edit mode, the browser posts timing changes. The server writes them to `data/overrides.json`.

An album appears in the app only when it has a YAML file. Folders in the library without YAML stay hidden.

## Content model

- A **record** is one entry in `content/records.yaml`, owned or not. It has `id`, `title`, `artist`, `year` (the recording year, not the folder year), `role`, `match`, and `why` (why to get it).
  - `role` is `classic` (top strand), `avant` (bottom strand) or `also` (on neither strand; heard from a stop's `also_hear`).
  - An `avant` record needs `cousin_of`: the id of a classic. A classic has at most one cousin.
  - An `also` record may carry `stop_of`: the id of a classic. The record then joins that stop as a further card after the cousin. The timeline does not show it. The timeline payload lists these record ids on the classic as `others`.
  - `match` is a list of regex terms. A folder belongs to the record when every term hits its normalised name (lower case, no accents, `_` and `-` as spaces).
  - `album` names the album YAML, when one exists. `featured` names a track in it.
  - `pairing` names the stop's pairing in `content/pairings.yaml`. Only a classic has one. The stop plays its two clips first, and its Pairing door opens it.
  - `mbid` is an optional MusicBrainz release-group id. It pins the cover when the title search misses.
  - `also_hear` lists record ids, or `{id, why}` pairs.
  - The stop fields of `docs/ux-map.md` (`question`, `history`, `personnel`, `reception`, `importance`, `relation`, `essay`, `canon`, `returns`, `links`) are optional. The loader fills empty ones with `""` or `[]`.
- An **era** is one entry in `content/eras.yaml`: `id`, `from`, `to` (empty means open), `title`, `short`, `body`, `places`, `people`, `sources`.
  - `short` is one line. `body` is light markdown, at most 150 words. `places` and `people` are lists of `{name, url, note}` (`url` optional; `places` always link out). `sources` is a list of full citation lines.
- An **album** has metadata, `status`, an `intro` in light markdown, and a list of tracks.
  - `status` is `draft` (the default) or `checked`. Only an action that verifies the album against a dataset or the literature sets `checked`.
  - The album is a companion when its record has `role: avant`. The old `companion: true` key still works.
  - The YAML lists only the tracks it annotates.
- A **track** has a `file` in the album folder and an `id`. The `id` defaults to a slug of the title. Optional `disc` and `duration`.
- A **form** is an ordered list of **form spans**. A span starts at `start` and ends where the next span starts (`end`, set by the loader; null for the last). An old single `form` mapping loads as a list of one span.
  - `kind`: `chorus` (the default: a bar grid), `vamp` (one mode or chord: `mode`; bars count in phrases of `bars`, default 4), `break` (a solo break out of the form: pulse, no grid), `free` (no grid), `rubato` (no steady time, no grid).
  - A grid span (`chorus`, `vamp`) has `anchor`, the time of bar `firstBar` (default 1; a span can start mid-chorus, for example on the bridge), default `start`, and `beatsPerBar`.
  - A chorus span has `bars`, `perRow` or `rows` (bars per line for an uneven form, for example 12, 12, 4, 12), optional `chords` (one per bar), `chordsNote`, `key`, `name`. It takes these, and `before`, from the chorus span before it unless it sets them. `rows` without `bars` sets `bars` to their sum.
  - `barTimes` lists explicit bar starts. They replace the tracked bars of that span, for stretches where the tracker drifts.
  - `anchorBy` records how the anchor was found: `dataset` (a dataset chorus start), `chart` (the `phase` stage), `downbeat` (the nearest tracked downbeat to the span start), `repeat` (the track's own repeat: chroma self-similarity, run by the authoring session). No anchor comes from an ear.
- A **section** is a coloured span. It ends where the next section starts. `kind` is one of `sax`, `piano`, `bass`, `drums`, `head`.
- A **note** is a timed listening note. It links to concept ids.
  - An optional `motif` is `{label, ranges}`. `ranges` lists `[start, end]` pairs in seconds, in time order, without overlap: the first statement, then each return (at least one). The note lane lights them (Track view).
- A **pairing** sets clip `a` against clip `b`. Each clip names an album, a track, a start and an end.
- A **thread** is one entry in `content/threads.yaml`: `id`, `title`, `concept` (a concept id), optional `intro` (light markdown) and `clips`.
  - A clip names `album`, `track`, `start`, `end`, a `label`, and a `line`: what changed since the clip before it (light markdown).
  - Clips run in recording order. A note or a timed excerpt of the track sits inside every clip, so no moment is invented.
- A **concept** is one entry in `content/concepts.yaml`: `id`, `name`, `short`, `body`, and optional `listen` (prose), `later`, `tier`, `aliases`, `clip`.
  - `tier` is `concept` (the default; a full card) or `term` (a glossary term; it needs `short`).
  - `aliases` are the words that the glossary underlines in texts. Only aliases match, never the `name`. An ambiguous word gets a phrase alias (`the head`, not `head`).
  - `clip` is `{album, track, start, end, label}`. It plays when the listener taps "Hear it". A clip is set only where an existing note describes that moment. An entry without one has no "Hear it".
- A **source** is one entry in `content/sources.yaml`: `id`, `title`, `kind` (`book`, `chapter`, `article`, `liner`, `review`, `interview`, `oral-history`, `web`), and optional `author`, `in` (the journal, magazine or book that holds it), `year`, `publisher`, `url`, `shelf`, `note`, `isbn`, `doi`. `isbn` is a quoted ISBN-10 or ISBN-13 whose check digit holds. `doi` is a bare DOI (`10.NNNN/suffix`), not a link. The harvest hands both to acad.
- An **excerpt** is one entry in `content/literature/<album>.yaml`: `id`, `source`, `quote` (verbatim, at most 80 words), `why` (one line), and optional `page`, `url` (a deep link), `track`, `t` and `concepts`.
  - The target is the album when `track` is empty, the track when `t` is empty, else the moment.
  - Two files belong to no album: `content/literature/intro.yaml` (the intro) and `eras.yaml` (the eras). They take the same fields, but no `track` or `t`. An excerpt in `eras.yaml` may carry `era`, an id from `content/eras.yaml`. No album may have the id `intro` or `eras`. The album page does not load these files, and nothing renders them.
  - The loader adds `cite` (light markdown: author, title, where, year, page) and `href` (the excerpt `url`, else the source `url`).
- Citations in the texts (the intro, era bodies and notes, stop fields, the essay):
  - Author-date in brackets: "(Rosenthal 1992, p. 35)". A bare "(p. 90)" continues the last named source in the same paragraph. An EPUB has no printed pages and is cited by chapter: "(Levy 2022, ch. 16)".
  - The page is the printed page of the edition that the source's `note` names. A stored text marks PDF pages as `[page N]`; the two differ by an offset per file.
  - The intro also uses `[^id]` notes for the full references. Stop fields carry author-date only.
  - The timeline payload resolves the author-date citations of each record. A citation "(Name Year)" matches the source of that year whose `author` ends with Name; a trailing "Jr." and a bracketed part of the author are ignored. "(Name, n.d.)" matches a source without a year. "(December 1955)" is a date, not a citation. Two sources with the same author and url are one work and count once.
- Time links in the texts (stop fields, the essay, `also_hear` lines): `[label](#/album/<album>/<track>?t=<seconds>)`. The label plays the moment in place; an arrow next to it opens the track view at that time. The checker accepts a time link only where a note or a timed excerpt of that track sits at that time. No time is invented for a link.
  - A direct quote in any of these texts is also an excerpt: in the album's literature file for stop fields and the essay, in `intro.yaml` or `eras.yaml` otherwise. `verify` then tests it.
- An album carries `record`: the id of the record in `records.yaml` that points to it, or null.

Every form span, section and note needs an `id`, unique within its track: notes, sections and form spans share one override key space. The first span keeps the id `form`, so the old key `<album>/<track>/form` still moves it; other span ids use `form-<name>`. Overrides use the key `<album>/<track>/<item>`.

A form span, section or note may carry provenance: `source` (`analysis`, `dataset` or `literature`) and `checked` (true or false). The API passes them through.
Edit mode can change only `t`, `start`, `anchor` and `beatsPerBar`. Overrides apply before span inheritance.

`trane.check` tests the spans: a known kind, starts that rise, an anchor inside its span, `bars` on a chorus span, `rows` that add up to `bars`, one chord per bar, `firstBar` within the chorus, rising `barTimes` inside the span, a known `anchorBy`, and no grid fields on a `break`, `free` or `rubato` span.

## HTTP routes

| Route | Response |
|---|---|
| `GET /api/library` | Album summaries (with `record`), concepts, pairings, threads |
| `GET /api/album/{album}` | Full album with overrides applied. `literature` holds its excerpts. A timed excerpt also appears in its track's `notes`. `stop` is the classic whose stop holds the album's record, or null |
| `GET /api/concept/{concept}` | The concept, `notes` (every note that names it, with album and track titles and the album year) and `excerpts` (every excerpt that names it). Albums by year, then by their order in `records.yaml`. 404 for an unknown concept |
| `GET /api/analysis/{album}/{track}` | Analysis JSON. 404 when the track is not analyzed |
| `GET /api/evidence/{album}/{track}` | Slim evidence: `lanes` (`step`, `source`, one 0..1 list per `horn`, `piano`, `bass`, `drums`), `beats` (`beats`, `downbeats`, `tempo`, `meter`, `source`), `truth` (`chorusStarts`, `sections`) for a dataset-covered track, and `notes`, the solo lane: `items` (`[t, dur, pitch, dataset]`, sorted; `dataset` is 1 for a hand-transcribed note, 0 for a machine note), `solos` (`start`, `end`, `performer`, `instrument` of each transcribed solo) and `machine` (the machine source, or null). Dataset notes fill the transcribed solos; machine notes fill the rest. A missing stage is `null`. 404 when no lanes or beats exist |
| `POST /api/edit/{album}/{track}/{item}` | Saves editable fields for one item |
| `GET /api/owned` | Folder names in the music library |
| `GET /api/timeline` | Records sorted by year, then classic, avant, also. Each carries `state`, `folder`, `cousin`, `heard`, `refs` (source ids cited in its card texts and `also_hear` lines) and `essay_refs` (source ids cited in its `essay`). Plus the eras, `intro` (the text of `content/intro.md`, or `""`) and `sources` (`{id: {cite, href}}` for every cited source) |
| `POST /api/heard/{album}/{track}` | Marks the track and the album's record as heard today. Each keeps its first date. 404 for an unknown album or track |
| `POST /api/heard/{album}` | Marks the album's record only. An older page still posts it. 404 when no record points to the album |
| `GET /api/trace` | `{records, tracks}`: what was heard, each with its first date |
| `GET /api/cover/{record}` | The record's cover. A placeholder SVG when none is found |
| `GET /audio/{album}/{track}` | The audio file, with its type from the extension (mp3, flac, m4a, ogg, wav, aiff). Range requests work |
| `POST /api/ask` | Starts an Ask run for `{question, context}`. Returns `{run}`. 400 for an empty or too long question, 503 without the index. See `docs/ask.md` |
| `GET /api/ask/{run}` | Server-sent events: the run's steps, then the answer or the error, then `event: end`. 404 for an unknown run |
| `GET /downloads` | 301 to `/#/`. The timeline replaces the old checklist |
| `/static/*` | Files in `web/` |
| any other path | `web/index.html` |

The edit endpoint has no authentication. Access control is the tailnet.

`heard` is the record's date in `data/trace.json`, or null. The player posts `POST /api/heard/<album>/<track>` when a full track ends. A clip never counts. The trace is a plain mark, never a count (`docs/pedagogy.md`, rule 11). A trace file from before tracks were kept is a flat map of record ids. It loads as `records`, and the next mark writes the new shape.

A record's `state` is `draft` or `checked` when it has an album YAML (the album `status`). Otherwise it is `owned` when a library folder matches it, else `not_owned`. `cousin` is `cousin_of` for an avant record, and the avant record that names it for a classic.

## Covers

`covers.cover()` looks in this order and caches the first hit in `data/covers/<id>.jpg` (or `.png`):

1. The cache.
2. The embedded front picture of the first tagged audio file in the record's folder (`mutagen`).
3. `folder.jpg`, `cover.jpg` or `front.jpg` in that folder.
4. The Cover Art Archive. The release group is `mbid`, or the best three MusicBrainz search hits for title and artist. MusicBrainz gets at most one request per second. Each group tries `front-500`, `front-250`, then `front`.

A lookup that finds nothing leaves `<id>.miss` and is retried after a day. A network failure leaves nothing and is retried on the next request. archive.org fails often, so some covers take a few requests to arrive.

## Content check

`trane.check` fails on:

- albums: an unknown `status`, a missing folder, a duplicate track id, a duplicate item id, a missing audio file, a missing analysis file, an unknown concept id, a time outside the track, a bad `source` or `checked`, a `motif` without a label, with fewer than two ranges, or with ranges that run backward, overlap or leave the track;
- pairings: a duplicate id, an unknown concept, a clip that names a missing album or track, a clip that ends before it starts or after the track;
- records: a duplicate id, an unknown role, a year that is not a whole number or that no era covers, an avant record without a classic `cousin_of`, a classic with two cousins, `cousin_of` on a non-avant record, empty or shared `match` terms, a folder matched by two records, an `album` without YAML or whose folder `match` misses, a `featured` track that is not in the album, an `also_hear` id that does not exist, an album YAML that no record points to, a `pairing` on a record that is not a classic or that is not in `pairings.yaml`, a time link to an unknown track or to a time where no note or timed excerpt sits, an author-date citation that matches no source;
- threads: a duplicate id, no title, an unknown concept, fewer than two clips, a clip without a `line` or an `end`, a clip with the faults of a pairing clip, a clip from an earlier year than the clip above it, a clip that holds no note or timed excerpt;
- concepts: a duplicate id, an unknown `tier`, a `term` without `short`, an alias used twice (case-insensitive, across all entries), a `clip` with the same faults as a pairing clip;
- eras: a duplicate id, an era that ends before it starts, a `places` or `people` entry that is not a string or a mapping of `name`, `url`, `note` (a stray key usually means an unquoted comma in a flow map), an entry with an empty name, a `url` that does not start with `http://` or `https://`, a `sources` entry that is not a non-empty line;
- sources: a duplicate id, an unknown `kind`, an empty `title`, a `year` that is not a whole number, an `isbn` that is not a valid quoted ISBN-10 or ISBN-13, a `doi` that is not a bare `10.NNNN/suffix`;
- literature: a file that names no album and is not `intro` or `eras`, an album with the id `intro` or `eras`, a duplicate excerpt id, an unknown source, an empty quote or a quote over 80 words, an empty `why`, an unknown concept, a track not in the album, a `t` without a track or outside the track, a `track` or `t` in `intro.yaml` or `eras.yaml`, an `era` outside `eras.yaml` or not in `content/eras.yaml`, a quote not found in the stored source text.

A quote whose source text is not in `data/sources/` on this machine, or is thin, is not tested. `trane.check` then says how many quotes it skipped, on stderr, and still prints `ok`.

Track lengths come from the analysis file, else from the audio tags.

## Literature

Every quote in the app is found, verbatim, in a source text stored on this machine. Nothing else counts as verification.

- `uv run python -m trane.sources search <query>`: Google results through the Oxylabs realtime API (`google_search`, parsed). Google `/goto` and `/url` links are followed directly to the page they name, because Oxylabs refuses google.com.
- `fetch <source-id> <url>`: the page through Oxylabs (`universal`). A refusal, an error status or a short page (under 400 characters) falls back to a direct GET. A PDF URL and `--direct` go straight to the site. `--append` adds a page to the stored text.
- `ingest <source-id> <file>`: a PDF (`pypdf`, with `[page N]` marks), an EPUB, an HTML or a text file.
- The text goes to `data/sources/<id>.txt`, the origin to `<id>.json`.
- `verify [file]` tests one file in `content/literature/`, or all of them (`intro` and `eras` too).
- `find <source-id> <quote>` and `verify` match after normalisation: lower case, no accents, no soft hyphens (U+00AD), every run of non-word characters as one space. Fallback passes join words across a line-end hyphen (`improvi-⏎sation`, `inten -⏎sity`) and drop the space a PDF puts after a ligature (`ﬁ rst`, `Th e`). The ligature fold applies to the quote and the text alike, so a real "Sufi poetry" still matches. `...` or `…` in a quote skips ahead in the text; the parts must appear in order. A quote never needs a soft hyphen.
- A stored text is **thin** when it has under 50 words, or under 20 words per `[page N]` on average (a scan without a text layer, a login wall, an empty page). `ingest` and `fetch` refuse a thin text and exit 1; `--force` stores it anyway. A thin text counts as absent: its quotes are not tested, and `wanted` lists it with `(thin: N words)`.
- `wanted` lists the sources without a usable stored text, with the ISBN or DOI of each that has one. It is the fetch list.

The harvest is a Claude Code skill, `/harvest-literature <album>`. The `literature-scout` agent searches, fetches and proposes excerpts. The session keeps those that pass `find` and writes the YAML. The `literature-checker` agent then reads each excerpt in a fresh context and rejects a `why` line that says more than the quote. Essay mode drafts a classic's `essay` (at most 800 words) from verified excerpts only.

The books, chapters and articles on the `wanted` list are fetched by hand into `~/Books/trane/`; `ingest` then stores their text.

Ask more searches every stored text, not only the excerpts. It quotes only what its code check finds in a text (`docs/ask.md`).

In the app, the album page lists the excerpts under "What was written". A timed excerpt is also a note of kind `literature` in its track: its title is the `why` line, its text is the quote and the citation. Edit mode cannot move it.

## Annotation

Album annotation is a Claude Code procedure, not code. The rules are in `docs/annotation-guide.md`.

- `/annotate-album <folder>` runs the whole procedure for one album: record, scaffold, evidence, session facts, literature, form, notes, stop texts, check, and five "listen first" moments for the hand-off.
- `/annotate-track <album>/<track>` re-runs form, notes and check for one track. It keeps existing item ids, so Edit-mode overrides still apply.
- `/pair <concept>` writes one pairing. Its question becomes the stop's `question`.
- The agents each have one job and return JSON. The session writes every file. `session-researcher` finds session facts and stores their sources. `form-analyst` reads the digest and sheets and proposes spans and sections with a confidence per boundary. `note-writer` writes notes and proposes concepts. `stop-writer` writes the stop fields from stored sources. `checker` re-reads the evidence and the sources in a fresh context and returns keep, fix or drop per item.
- No step asks for an ear. Notes are `source: analysis`, `checked: false` unless a dataset or the checker's cross-check says more.

## Audio analysis

`analyze.py` runs the evidence stages `curves` and `beats` (cached; see Evidence) and packs these fields per track:

| Field | Meaning |
|---|---|
| `duration`, `tempo` | Track length in seconds. Tempo from the median beat interval |
| `peaks` | Waveform, 1600 bins, normalised to the loudest bin |
| `beats` | Beat times from beat_this. The form grid and the click use them |
| `downbeats` | Bar starts from beat_this. The form grid uses them when they fit (see Track view) |
| `meter` | Median beats per tracked bar |
| `beatsSource` | `beat_this`, or `librosa` when the ML venv is missing (then `downbeats` is empty and `meter` null) |
| `localTempo` | Tempo curve from 6 s windows |
| `pulse` | Beat steadiness, 0 to 1, over 12 s windows. Half and double time count as one tempo |
| `percussive` | Share of energy in the percussive layer. Drum solos rise here |
| `energy` | Normalised loudness |
| `boundaries` | Candidate section boundaries from MFCC and chroma novelty |

Curves have one point per 0.5 s (`curveStep`).

Without arguments, the analyzer processes only tracks with no output file.
An argument is a substring filter on `<album>/<track>`. A filtered run re-packs matching tracks from the cached stages.
A new track takes about 15 to 35 s (`curves`) plus 8 to 18 s (`beats`).

## Evidence

The model cannot hear. It reads evidence that code extracts from the audio. `docs/listening-review.md` measures each method.

`uv run python -m trane.evidence [<album>[/<track>] ...] [--stages a,b] [--force]` runs the stale stages of each selected content track. No selector means every track. It is a batch job; no request ever runs a stage.

| Stage | Needs | Output | Time per track |
|---|---|---|---|
| `stems` | | Demucs htdemucs_6s. Six mono Opus files (40 kbit/s) under `stems/`: drums, bass, piano, guitar, vocals, other. The WAV is deleted | 100 to 200 s (about 3.5x faster than real time) |
| `beats` | | beat_this beats and downbeats, `tempo`, `meter` | 8 to 18 s |
| `curves` | | The librosa curves of the analysis, plus librosa's own beats as a fallback | 15 to 35 s |
| `lanes` | `stems` | Activity 0..1 per family (`horn` = other + vocals + guitar, `piano`, `bass`, `drums`) in 0.5 s steps, and `leader`: a hint, not a label | 2 to 6 s |
| `notes` | `stems` | basic-pitch on other + vocals, one line in horn range. `approximate: true` | about 10 s |
| `truth` | | Dataset truth from `bench/truth/` when `bench/tracks.yaml` names this audio file, with `solo_notes`: the WJazzD solo transcriptions, aligned to our audio. `covered: false` otherwise. Version 2 since trane-a12 | instant |
| `phase` | `beats` | Bar-1 candidates for each chorus span with a chart of one chord per bar (`trane/evidence/phase.py`). When the span's beats per bar equals the tracked meter, the bar grid is the tracked downbeats and the chart picks only which downbeat is bar 1. Span edits do not make it stale: re-run with `--stages phase --force` | a few s |

- Output: `data/evidence/<album>/<track>/<stage>.json`. `manifest.json` records each stage's version, run time, run stamp and the stamps of its inputs.
- A stage re-runs when its output is missing, its version changed, or an input re-ran. Bump a stage's version in `stages.py` when its output changes.
- `stems`, `beats` and `notes` run in a separate ML venv (Python 3.12, torch on CPU), as a subprocess of `trane/evidence/_ml.py`. The server's own environment stays light.
  - Path: `TRANE_ML_PYTHON`, default `~/.local/share/trane/ml/bin/python`. It sits outside the checkout, so every worktree and the live checkout share it.
  - Setup: the header of `trane/evidence/requirements-ml.txt`. About 6 GB.
  - Without it, a heavy stage raises `MLUnavailable`. `analyze.py` then falls back to librosa beats.
- Stems are derived audio. They stay under `data/evidence/`, never in the music library.

`uv run python -m trane.listen <album>/<track> [--from s] [--to s] [--sheet] [--window s]` reads the evidence; it runs no stage.

- The digest: one row per bar of each grid span (`listen.span_bars`), and 2 s rows elsewhere, labelled with the span kind (`break`, `free`, `rubato`) or `-`. The header lists the spans. Columns: time, bar as `c<chorus>.<bar>` (`v.<bar>` in a vamp), counted from each span's anchor, the leader hint, the active families (above 0.5), energy, pulse, local tempo, horn notes (count and range), and marks: `S:` content section starts, `D:` dataset chorus starts and sections. The header names each source and its limits.
- `--sheet` writes one PNG per window to `sheets/`: spectrogram to 4 kHz with horn notes and the bass-stem pitch, one lane per family, beat lines, downbeat lines, and bar 1 of each chorus. It prints the paths. The model opens them as images.
- Bars use the same rule as `barStarts()` and `spanBars()` in `web/viz.js` (`listen.bar_starts`, `listen.span_bars`).

`uv run python -m trane.spans <album>/<track> [--propose]` proposes form spans without an ear. It prints YAML and writes nothing.

- Without `--propose`: an anchor per grid span in content. The first source that has one wins: a dataset chorus start or JAAH section start from 3 s before the span start to its end (chorus spans only), then the span's `phase` candidate, then the nearest tracked downbeat. It warns when `phase` ran on other span starts. An anchor before the span start moves the start back to it.
- `--propose`: one chorus span per section start, ids `form` and `form-<section>`. The author merges spans the form runs through and marks breaks, vamps and free time.

## Frontend

> Rewrite in progress: Angular, see trane-p3. This section describes the app that serves today. The target map is `docs/ux-map.md`.

`index.html` loads `router.js`. The modules import each other directly; there is no bundler.

| Module | Role |
|---|---|
| `router.js` | Routes on the URL hash: the timeline (`#/`), `#/stop/<id>`, `#/stop/<id>/theory`, `#/album/<id>`, `#/album/<id>/<track>?t=<s>`, `#/pair/<id>`, `#/thread/<id>`, `#/concept/<id>`. Runs the cleanup of the previous view. Plays a time link (`[data-play]`) in place |
| `player.js` | The one player. See below |
| `bar.js` | The sticky now-playing bar |
| `concepts.js` | Concept chips, the glossary tooltip, the concept bottom sheet |
| `md.js` | Light markdown, time links and the glossary pass |
| `viz.js` | The canvas drawing (`drawViz`: section strip, waveform, note markers, instrument lanes, tempo lane or pulse curve), the tempo curve (`tempoCurve`), bar-start maths per span (`barStarts`, `spanBars`, `spanAt`), the grid of one span (`gridHTML`, `gridPainter`) and the form panel (`formPanel`). The pairing view calls `drawViz` with the pulse curve |
| `roll.js` | The note lane (`noteRoll`): a piano roll that scrolls past a fixed playhead, the pitch range, the motif lookup and its caption (`motifsOf`, `motifAt`, `motifLine`) |
| `strip.js` | The listening strip: one canvas with its touch handling (scrub, tap a marker, double-tap or pinch to zoom). The track view and the stop's featured tracks use it |
| `data.js` | Library, album, analysis, evidence and concept fetches, cached (a missing evidence is `null`). The timeline and trace fetches are not cached, so the trace stays fresh. Edit-mode saves |
| `util.js` | Escaping, time format, `localStorage` wrapper, icons |
| `views/*.js` | One module per route. A view renders into `#app` and returns its cleanup function |

### The player

- `player.js` owns the only `<audio>` element. No view creates `Audio`. Navigation never stops the music.
- A view calls `player.play({album, track, at, clip})`. A `clip` is `{key, start, end, label}`. The player stops at `end`, or starts the next clip of a `chain([...])`. Without a clip, the full track plays.
- The player runs the click track. It recomputes bar starts per span from the loaded track's form and beats. Edit mode calls `regrid()` after a change; the spans are the album's own objects, so the edit is already in them.
- When a full track ends, the next track of the album plays from 0:00. This holds on every route. After the last track, the player stops. A clip never moves on to a track.
- `nextTrack()` and `prevTrack()` move through the album. `prevTrack()` goes back to 0:00 when more than 3 s have played. A paused player stays paused on the new track.
- When the player moves on from a track by itself or by a track button, `now().from` names that track (`<album>/<track>`). Any other load clears it.
- Media Session: metadata with the record cover, play, pause, seek, and previous and next track.
- `localStorage` holds the last position per track (`trane-pos`) and the last track (`trane-last`). On load, `restore()` cues the last track at its position, paused. Browsers block autoplay.
- The track view follows the player while the player holds its track. Otherwise it keeps its own position (from `?t=`, else the saved position), and Play loads the track there. When `from` names the view's track, the view opens the track the player moved to.
- The pairing view plays each side as a clip. "Play A, then B" is a chain of two clips.
- The stop's question clips use the pairing's clip keys (`pair:<id>:<0|1>`), so the pairing view shows the same clip as loaded. A listening strip on the stop follows the player while the player holds its track, like the track view.
- A time link plays its track from its time, as a full track, not a clip.

### The sticky bar

- Fixed at the top of every route: cover, title, artist and album (or the clip label), play and pause, time, a thin scrubber. A clip scrubs within its bounds.
- The title links back to the loaded track's view. The bar hides on that view, which has its own transport, and until something is loaded.
- The bar height sets `--bar-h`. The body and the track view's sticky header sit below it.

### Light markdown

- `md()` renders paragraphs, `- ` bullet lists, `**bold**`, `*italic*`, links and notes. `inline()` renders one line: the same, without blocks and without notes.
- `[label](url)` is a link that opens in a new tab. Only `http` and `https` URLs become links. Any other URL stays text.
- `[^n]` is a note marker. A block that starts with `[^n]: text` defines the note. A line in that block that is not a definition continues the note above it. `md()` removes the definition blocks and renders a numbered "Notes" list at the end of the text. Markers render as superscript numbers in order of first reference. Each referenced note has a back link (↩). A marker without a definition stays text.
- Note ids carry a prefix per `md()` call, so two texts on one page never share an id. A click on a marker or a back link scrolls in place (`router.js`). The `#` link never reaches the router.
- `[label](#/album/<album>/<track>?t=<s>)` is a time link: a button that plays the moment (`data-play`), the time, and an arrow link to the track view.
- Texts in light markdown: the intro, era bodies, album intros, notes, pairing texts, concept bodies, and on the stop the record texts, `also_hear` lines, the canon line and the essay. Other one-line texts go through `inline()`: links and time links work there, notes do not.

### The glossary

- `md()` runs the glossary pass on each paragraph and list item. The first match of each entry's aliases per block becomes `<dfn data-term>`. Matching is case-insensitive, whole-word, longest alias first. Text inside links, note markers (`sup`), buttons, code, headings and other `dfn` is skipped.
- Texts that pass through `md()`: the intro, era bodies, album intros, notes, pairing texts, concept bodies, the stop texts and the essay. A concept's own sheet never underlines that concept. Card blurbs and track summaries sit inside links and are not glossed.
- Touch: the first tap shows a tooltip (`short`, "Hear it" when the entry has a clip, "More"). A second tap on the term opens the bottom sheet. Mouse: hover shows the tooltip; a click opens the sheet.
- "Hear it" plays the entry's clip through the player.

### Album view

- Intro, personnel and the track list. A heard track carries a plain dot. "Around this record" links the album's stop, the pairings with a clip in it, and the threads that pass through it. Under them, "What was written": each excerpt with its `why` line, the quote, the citation, a "Source ↗" link out, and a link to its moment or track.

### Concept page

- `views/concept.js` renders `#/concept/<id>` from the library and `GET /api/concept/<id>`. From the top: tier, name, `short`, "Hear it" (the concept's clip), `body`, "Listen for", "Where it goes next".
- Then the threads and the pairings that name the concept, and "In the music": every note that names it, grouped by album. Each note is a time link: its title plays the full track from the note in place, and the track name opens the track view there.
- Then "What was written": every excerpt that names the concept, with its citation, its source link and a link to its moment, track or album.
- The tooltip and the bottom sheet stay for quick looks. The sheet has an "Open the page" link. The concepts in the timeline index link to the pages.

### Thread view

- `views/thread.js` renders `#/thread/<id>` from the library. The `intro`, then "Play the thread", then one card per clip: the album year, the clip bounds, a play button, the label, a link to the track at the clip start, a bar for the clip's progress, and the `line`.
- Each clip plays as a clip on the one player (`thread:<id>:<i>`). "Play the thread" chains every clip. A card's play button chains the thread from that clip on; on the loaded clip it plays or pauses.
- The album page and the stop list the threads that pass through their albums.

### Track view

- The track view draws one listening strip (`strip.js`). From the top: the section strip, the waveform with a line at bar 1 of each chorus, the note markers, the instrument lanes, and the tempo lane.
- Note markers: a triangle per authored note, solid when `checked` is true, hollow otherwise. A timed quote is a small diamond. A tap on a marker plays from that note. The note card and each form span name their source: "From the analysis · not checked", "From a dataset", "From the literature · quote verified in the source text".
- Instrument lanes: one heat row each for horn, piano, bass and drums, from `GET /api/evidence` (`lanes`). A row is dark where the family plays; values under 0.15 are blank. The span of the current note is lit behind the rows. A track without evidence has no lanes, and the legend says so.
- Note lane (`roll.js`): under the strip when the evidence has `notes`. Time runs left to right, 10 s on screen, past a fixed playhead at 35 % of the width. Pitch runs bottom to top, concert pitch, with a C label each octave. The rows cover the middle 96 % of the track's notes, at least two octaves. Bar lines come from the form panel; chorus lines are darker. Dataset notes are solid on a lighter ground; machine notes are pale. The note under the playhead is drawn in ink. A line under the lane names the source: "hand transcription (WJazzD) · <performer>", or "machine transcription · approximate". A drag moves the time.
- Motifs: every range of every `motif` is a faint band behind the notes. The current motif is the one whose range holds the playhead, else the current note's. Its bands are stronger, numbered (M for the first statement), and the band under the playhead is strongest. A line names it: "first statement", "return 3 of 8", "the return" when there is one, or "8 returns marked" between ranges.
- Tempo lane (`tempoCurve`): the local tempo of the tracked beats (6 s windows, one point per second) against the track's median tempo, the dotted middle line. Higher is faster, on a log scale. The line breaks where there is no steady beat: fewer than 3 beats in the window, or `pulse` under 0.2. A run of at least 8 s above 1.7× or under 0.6× the median is drawn in the drums colour and labelled "×2" or "½". The legend gives the median in beats a minute.
- Zoom: a double-tap, or a pinch out, zooms the strip to the chorus under the finger (bar 1 to the next bar 1, at most 120 s). Outside a chorus it shows 60 s. A zoomed strip moves on with the playhead, chorus by chorus. A second double-tap, or a pinch in, zooms out.
- The form panel counts choruses within the span that holds the playhead: "Chorus 2 of 4 · bar 3". The total is the span's bars (from `firstBar`) over the bars per chorus, rounded, so a short tag does not count. A vamp shows "Phrase n" without a total.
- Listen blind hides the section strip, the chorus lines, the note markers, the lanes, the note lane, the tempo lane, the form panel, the section name, the current note and the notes list. The waveform, the playhead, the time and the transport stay. A line says what is hidden. The click keeps its own toggle. Nothing is counted. The toggle stays on across tracks and visits (`trane-blind`).
- A heard track carries a plain dot after its title.
- The transport: previous track, previous note, play, next note, next track. On the loaded track the track buttons call the player; otherwise they open the neighbour track's view.
- A note of kind `literature` carries a "Written" mark in the list, "What was written" in its header, and a "Source ↗" link. Edit mode shows no nudge bar for it.
- The form panel shows the span that holds the playhead (before the first span: the first span). It swaps the grid when the span changes. Its head names the span (name and key, "Vamp · mode", or the kind), and "Chorus n · bar m" ("Phrase" in a vamp), counted from the span's anchor and `firstBar`. A `break`, `free` or `rubato` span shows a card in place of the grid. `rows` draw one line per row. The canvas draws a line at bar 1 of every chorus of every span.
- Bar starts of a span begin at `anchor` and stop at the span's end. `barTimes`, when set, are the bars. When `beatsPerBar` equals the tracked `meter`, the tracked downbeats after it are the bars, each moved by the anchor's offset in beats from its nearest downbeat. So an anchor one beat after the tracked phase keeps its own phase, and the tracked bar lengths still hold. Otherwise every `beatsPerBar`-th beat after the beat closest to `anchor` starts a bar.
- The click track uses the Web Audio API. In a grid span it plays on each beat, with an accent on bar 1. In a `break` it plays the tracked beats without an accent. It is silent in `free` and `rubato` spans and before the first span. It keeps playing after the listener leaves the view.
- Edit mode moves `anchor` and `beatsPerBar` of the span that holds the playhead, and saves them under that span's id. The anchor stays inside the span. The label names `anchorBy`. No span field needs the listener's ear.
- `localStorage` also holds the Edit, Click and Listen blind toggles.

### Timeline

- `views/timeline.js` renders `#/` from `GET /api/timeline`. A stop is one classic. Its cousin sits under it, with its year and the gap in years. A classic without a cousin shows a dashed slot: "no cousin chosen yet". `also` records are not on the timeline.
- A stop cell is a `<div>`, never an `<a>`: its canon text holds time links, and an anchor inside an anchor makes the parser split the cell into pieces (trane-a28). The classic's cover and title are the real link (`.tl-open`). In strip mode a tap anywhere else in the cell, outside a link or a play button, opens the stop too.
- Eras sit before the first stop of their span. An era shows its years, title and `short`. "More" expands `body`, `places`, `people` and `sources` in place. A list item is a string, or an object with `name` (or `label`, `title`), `url` (or `link`) and `note`.
- The intro cell sits before everything when `intro` is not empty. The question cell sits at the right end: "Why does this sound like this?", with a button that scrolls to the first stop.
- Two modes on one DOM, set by `data-mode` on `.tl`:
  - `strip`: a horizontal CSS scroll-snap carousel. One stop per screen on a phone. The axis runs through the middle of each stop cell. No custom touch handlers. The default on a phone; it opens at the right end, on the question.
  - `map`: every cover on one screen, no text. `fit()` picks the largest cover size that fits. Hover on an era divider shows its `short`. A tap on a stop switches to `strip` at that stop. The default on a wide screen with a mouse.
- `sessionStorage` (`trane-tl`) holds the mode, the stop at the left edge and the page scroll. Coming back to `#/` restores them.
- A record that is not on disk shows a grey cover, its `why` line and the folder name the matcher expects. An annotated record (`draft` or `checked`) carries "annotated". A heard record carries a plain dot.
- Under the timeline sits a plain index: pairings, threads, concepts. No album list: the cousins are on the map (trane-a29 dropped the Companions list).
### The stop

`views/stop.js` renders `#/stop/<id>` from `GET /api/timeline`, `GET /api/album/<id>` for both albums, and the analysis of both featured tracks. It reads top to bottom (`docs/ux-map.md`). An empty field hides its section; no placeholder sentence shows.

- Layer 0: the classic's `question` and the two clips of its `pairing`, as two play buttons. It fills the first screen under the sticky bar. "Read on" scrolls to layer 1. A stop without a question shows its title and no full screen.
- Layers 1 and 2: a card per record: the classic, the cousin, then each record whose `stop_of` names the classic ("Another answer", with its gap in years and its `relation` as "The records together"). Cover, label and year, title, artist, personnel (the record's, else the album's), `history`, `reception` ("At the time"), `importance` ("Why it matters"). A record with none of these texts shows its `why` line. The featured track is a listening strip: the same strip as the track view (lanes, tempo lane, zoom; no Listen blind), play and pause, the section, the chorus grid with the click toggle, the current note, and "Open the track". The cousin card has the gap in years above it, `relation` ("The two records") under it, then "Also hear".
- Under the cards: the `canon` line, then `returns` ("Heard before").
- Layer 3: two doors. *Theory* (`#/stop/<id>/theory`) shows when the classic has an `essay` or either album has literature. *Pairing* opens the stop's pairing. The other pairings of both albums, and the threads that pass through them, list under the doors.
- Layer 4: the albums of the stop, each with its track list (the album view's `tracksHTML`, with the heard dots).
- At the end: the `links` of all the stop's records ("Find more") and the sources cited in the card texts, folded.
- A record without an album YAML has no strip and says "Not on the drive." or "On the drive. Not annotated yet.". Without a classic album, layer 0 has no play buttons and says so.
- `views/theory.js` renders `#/stop/<id>/theory`: the `essay`, its sources (open), and "What was written" for each album of the stop (the album view's `writtenHTML`). The back link opens the stop at its branch (`?at=branch`).

## Operations

- Python change: `systemctl --user restart trane`.
- YAML or `web/` change: no restart.
- Logs: `journalctl --user -u trane`.
- A second instance for testing: `TRANE_PORT=<free port> uv run python -m trane.server`.
- After a harvest adds or changes texts in `data/sources/`: `uv run python -m trane.ask index`. No restart.

## Tests

Run `uv run pytest -q`. The suite lives in `tests/` and needs the uv `dev` group (`pytest`, `httpx2`).

- `tests/conftest.py` builds a synthetic library in `tmp_path`: two albums, `concepts.yaml`, `pairings.yaml`, `records.yaml`, `eras.yaml`, a fake mp3 and one analysis file. An autouse fixture points every path there.
- `server.py` copies `MUSIC_ROOT`, the analysis directory and the evidence directory into its own names at import. The fixture therefore patches `trane.server.MUSIC_ROOT`, `trane.server.ANALYSIS`, `trane.server.EVIDENCE`, `trane.check.ANALYSIS` and `trane.covers.COVERS` as well as the `trane.content` paths. It points `trane.evidence.core.EVIDENCE` into `tmp_path` and `ML_PYTHON` at a missing file, so no test runs torch.
- The fixture replaces `covers._get`, so a test that reaches the network fails. Cover tests fake it.
- No test reads the real `content/`, `data/` or the music library. `/` and `/static` read the real `web/` files.
- `test_content.py` covers `slug`, the defaults, the sort order, the override merge, the `edited` flag and the atomic save.
- `test_server.py` covers every route (with the threads in the library, the album's `stop` and the concept payload), the 404 paths, the audio types, the provenance pass-through and the editable-field filter of `POST /api/edit`.
- `test_timeline.py` covers the records and eras loaders, the intro, folder matching, states, cousins, the sort order, the trace (records, tracks, the old flat file, the track route), the citation reader and resolver, and the references in the timeline payload.
- `test_check.py` sets up a clean library, then breaks one thing per case and expects its line.
- `test_covers.py` covers each cover source, the cache, the miss file and its retry, and transient failures.
- `test_scaffold.py` covers the skeleton from file names, multi-disc sets, duplicate titles, the record id, and no overwrite.
- `test_literature.py` covers quote matching, text extraction (HTML, EPUB, text), the Oxylabs and direct fetch paths with fakes, the `.env` reader, the literature loader and citations, the album payload and its literature notes, every literature and source check, the `intro` and `eras` files, and the CLI. `sources.SOURCES` points into `tmp_path`; `_oxylabs` and `_direct` fail on use unless a test fakes them.
- `test_evidence.py` covers the stage cache (fresh, version bump, input re-run, force), track selection, the missing ML venv, the bar rule, chord parsing, the chart phase on synthetic chroma, the digest rows, the evidence route, the solo lane merge (dataset notes inside the transcribed solos, machine notes elsewhere) and the analysis packing. The `stages.py` stages themselves need audio and the ML venv; the bench runs them (`bench/candidates/production.py`).
- `test_ask.py` covers chunking, the incremental index, the query syntax, every rule of the citation check, the loop with a scripted fake model (grounded answer, fallback, bad tool arguments, cut-off, cost cap, step limit, wall clock), the tools, the context block, cost pricing and the two Ask routes. The fixture points the index and the run log into `tmp_path`, and `trane.ask.model._post` fails on use.
- One test is a strict xfail: `POST /api/edit` with a non-numeric value returns 500, not 400.

`bench/` measures analysis accuracy, not code correctness.
