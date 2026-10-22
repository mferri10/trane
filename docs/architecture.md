# Trane architecture

Trane is a listening app for jazz albums. It plays albums from the local music library.
It shows annotations in time with the music. The phone is the primary screen.

## Runtime

- One Python process serves everything. It is a Starlette app run by uvicorn.
- A systemd user service (`trane.service`) runs it from this checkout. The checkout is production.
- The default port is 7070. The tailnet URL is `http://jellyfin:7070`.
- There is no database and no container. The only build is the Angular app's (`cd app && npm run build`).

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
| `trane/server.py` | HTTP routes: JSON API, audio streaming, the app shell. Content handlers run in the threadpool; JSON goes out gzipped. See Request path |
| `trane/content.py` | Loads the YAML content through one mtime-stamped cache. Merges browser edits from `data/overrides.json` |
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
| `content/landing.md` | The landing's words: a YAML front matter (`pairing`, `strip: {album, track, note}`, `thread`: the ids its pictures use), a lead, and one `## ` section per pane in the order pairing, strip, thread, board. At most 120 words in the lead and the bodies; `trane.check` fails above that, on a missing section, or on an id that is not there |
| `data/analysis/` | Generated analysis. Git ignores it |
| `data/evidence/` | Evidence per track: one JSON per stage, Opus stems, picture sheets. Git ignores it |
| `data/overrides.json` | Timing edits saved from Edit mode. Committed data |
| `data/sources/` | Plain text of every source the harvest read, plus a `.json` with where it came from. Quotes are verified against it. Git ignores it |
| `.env` | Optional. `OXYLABS_USERNAME` and `OXYLABS_PASSWORD` for the harvest, `OPENROUTER_API_KEY` for Ask more. Git ignores it |
| `docs/annotation-guide.md` | The rules every annotation obeys: voice, note density, the evidence rule, the stop texts, the cost baseline |
| `data/covers/` | Cached covers. Git ignores it |
| `data/trace.json` | The trace: `records` (record id → the date it was first heard) and `tracks` (`<album>/<track>` → the same). Git ignores it |
| `app/` | The Angular app: `src/app/core` (services, pure modules and their specs), `src/app/shared` (components), `src/app/views` (one per route), `src/styles.css`. `npm run build` writes `app/dist/browser/`, which git ignores. See Frontend |
| `bench/` | Listening bench: truth set, candidate methods, scoring. Its own uv project on Python 3.12. See `bench/README.md` |
| `docs/pedagogy.md`, `docs/ux-map.md` | The learning charter, the route map and the stop template. Every screen obeys them |
| `docs/listening-review.md` | Measured accuracy of each way to map a track, and the recommended stack |

## Data flow

1. An author runs `uv run python -m trane.scaffold <folder>`. It writes `content/albums/<id>.yaml` from the folder and its audio tags, and never overwrites a file. `--stdout` prints instead. The author keeps only the tracks to annotate.
2. `uv run python -m trane.analyze` reads each track's audio. It writes `data/analysis/<album>/<track>.json`. `uv run python -m trane.evidence` writes the fuller evidence the model reads (see Evidence).
3. `uv run python -m trane.check` validates the content. It prints one line per problem and exits 1 if there is any.
4. `uv run python -m trane.build` compiles the content into the bundle: one JSON file per view under `data/build/` (see Content bundle). The deploy runs it. The server also keeps the bundle current by itself: a changed content file rebuilds it before the next read. No restart.
5. `content.load_albums()` applies `data/overrides.json` on top of the YAML. An overridden item carries `edited: true`.
6. The browser fetches the bundle files (`/content/…`), the track analysis and the evidence. It draws the views from that JSON.
7. In Edit mode, the browser posts timing changes. The server writes them to `data/overrides.json` and rewrites the record and stop files of the bundle.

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
  - Two files belong to no album: `content/literature/intro.yaml` (the intro) and `eras.yaml` (the eras). They take the same fields, but no `track` or `t`. An excerpt in `eras.yaml` may carry `era`, an id from `content/eras.yaml`. No album may have the id `intro` or `eras`. The record bundle does not carry these files, and nothing renders them.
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

## Content bundle

`trane/build.py` compiles the content into `data/build/` (gitignored): one JSON file per view, plus the covers as WebP. YAML stays the authoring format, in git; the bundle is a build artifact like `app/dist`. The files are the Angular app's data contract. A shape change is an action.

| File | Shape |
|---|---|
| `timeline.json` | `{records, eras}`. One line per record: `id, title, artist, year, role, album, cousin, others, state, why, question, pairing, featured`; records sorted by year, then classic, avant, also. One line per era: `id, from, to, title, short`. No texts, no refs, no heard marks (the trace is live, `GET /api/trace`). About 9 KB |
| `stop/<classic-id>.json` | `{id, classic, cousin, others, pairing, albums, sources}`. `classic`, `cousin` (or null) and each of `others` carry every record field (`history`, `reception`, `importance`, `relation`, `essay`, `canon`, `returns`, `links`, `also_hear`, `personnel`, `why`, `state`, `cousin`, `others`) plus `refs` (source ids cited in the card texts and `also_hear` lines) and `essay_refs`; never `match`, `folder` or `mbid`. `pairing` is the stop's pairing from `pairings.yaml`, or null. `albums` maps each album id of the stop to `{id, title, artist, year, record, tracks: [{id, title}]}`. `sources` is `{id: {cite, href}}` for every ref. One file answers the whole stop pane |
| `record/<album-id>.json` | The album in full with overrides applied. `literature` holds its excerpts. A timed excerpt also appears in its track's `notes`. `stop` is the classic whose stop holds the album's record, or null |
| `concept/<id>.json` | `{concept, notes, excerpts}`: the concept, every note that names it (with album and track titles and the album year) and every excerpt that names it. Albums by year, then by their order in `records.yaml` |
| `library.json` | Album summaries (with `record`), the concepts in full, the pairings, the threads, and `covers`: record id → `{"160": path, "320": path, "640": path}` for every record with a cached cover (the paths below). The app loads it once |
| `text/<era-id>.json`, `text/intro.json` | An era in full (`kind: era`, `title, from, to, short, body, places, people, sources`), or the intro (`kind: intro`, `title`, `body`: the text of `content/intro.md`). The panel's text pane |
| `landing.json` | `{pairing, strip, thread, lead, panes, words}` from `content/landing.md`: the three ids, the lead, one `{id, title, body}` per section (`id` by position: `pairing`, `strip`, `thread`, `board`), and the word count the check reads. Without the file: nulls, an empty lead, no panes |
| `cover/<record-id>-<width>.<hash>.webp` | The record's cover at 160, 320 and 640 px (the long side), WebP quality 80, from the cached original in `data/covers/`. `hash` is the first 8 hex of the original's SHA-1, so a new picture is a new name. 160 fills a board cell on a desktop and the phone's board at its fitted scale, 320 the stop pane's picture on a phone, 640 the media session artwork. About 5, 14 and 32 KB each |
| `manifest.json` | `built` (UTC), `commit`, the `content`, `overrides` and `covers` stamps the bundle was built from, `files` (path → bytes, covers included) |

The build: `uv run python -m trane.build [--out DIR] [--no-check]` runs `trane.check` first; a red check writes nothing and exits 1. The files go to a temp dir next to the target and one rename makes them live, so a reader never sees a half bundle. A full build takes about 0.25 s (234 files, 99 of them covers, 4 MB) after the loaders are warm; the check itself takes about 40 s on the live content. The build records three stamps in the manifest: a digest of every file under `content/` (name, mtime, size), one of `data/overrides.json` and one of `data/covers/`.

Every JSON file of 1 KB and more gets a `.br` and a `.gz` twin next to it, written by the build (`brotli`, `gzip` level 6), so the server sends a file instead of compressing on each request. The checked build, the deploy's, spends brotli quality 11 (about 2.5 s for the whole bundle, 548 KB); a build inside a request takes quality 7 (50 ms, about 12 % more bytes). The covers are never compressed twice.

The cover step is incremental and never touches the network: it reads only `data/covers/`, the cache `covers.cover()` fills (Covers, below). A cover file whose name exists in the current bundle is hard-linked into the new one; only a new or changed original is decoded and encoded (about 60 ms per cover; the first build after a fresh clone encodes every cover once, about 2 s). An original Pillow cannot read is skipped. A record with no cached cover is absent from `covers` in `library.json`; the app asks `/api/cover/<id>` for it, that call caches the original, and the covers stamp moves, so the next `/content/` read rebuilds the bundle with it.

The server keeps the bundle current without the check (`build.ensure()`, called at startup and before every `/content/` read): when the content stamp or the covers stamp moved it rebuilds everything; when only the overrides stamp moved (an Edit-mode save) it rewrites the record and stop files in place; when nothing moved it does nothing (one stat per content file, about a millisecond). A YAML edit therefore still shows on the next request, with no restart and no manual build. The deploy still runs `trane.build` after a merge, so a red check is seen before the restart.

The bundle is served at `/content/<path>`. A JSON file goes with `Cache-Control: no-cache`, an ETag and `Vary: Accept-Encoding`; the server sends the `.br` twin when the client accepts `br`, else the `.gz`, else the plain file, each with its own ETag; a browser revalidates every read and gets a 304 when the file did not change. The twins are never addressed by name (404). A cover goes as `image/webp` with `Cache-Control: max-age=31536000, immutable`: its name carries the hash, so it never changes.

## HTTP routes

| Route | Response |
|---|---|
| `GET /content/{path}` | One file of the bundle (above), after `build.ensure()`. A `.json`: `application/json`, `Cache-Control: no-cache`, ETag, `Vary: Accept-Encoding`, sent as its `.br` or `.gz` twin with `Content-Encoding` when the client accepts it; 304 on a matching `If-None-Match`. A `.webp` cover: `image/webp`, `Cache-Control: max-age=31536000, immutable`. 404 for a missing file, a path outside the bundle, a twin by name or any other suffix |
| `GET /api/analysis/{album}/{track}` | Analysis JSON. 404 when the track is not analyzed |
| `GET /api/evidence/{album}/{track}` | Slim evidence: `lanes` (`step`, `source`, one 0..1 list per `horn`, `piano`, `bass`, `drums`), `beats` (`beats`, `downbeats`, `tempo`, `meter`, `source`), `truth` (`chorusStarts`, `sections`) for a dataset-covered track, and `notes`, the solo lane: `items` (`[t, dur, pitch, dataset]`, sorted; `dataset` is 1 for a hand-transcribed note, 0 for a machine note), `solos` (`start`, `end`, `performer`, `instrument` of each transcribed solo) and `machine` (the machine source, or null). Dataset notes fill the transcribed solos; machine notes fill the rest. A missing stage is `null`. 404 when no lanes or beats exist |
| `POST /api/edit/{album}/{track}/{item}` | Saves editable fields for one item, then rewrites the bundle's record and stop files |
| `GET /api/owned` | Folder names in the music library |
| `POST /api/heard/{album}/{track}` | Marks the track and the album's record as heard today. Each keeps its first date. 404 for an unknown album or track |
| `POST /api/heard/{album}` | Marks the album's record only. An older page still posts it. 404 when no record points to the album |
| `GET /api/trace` | `{records, tracks}`: what was heard, each with its first date |
| `GET /api/cover/{record}` | The record's cover. A placeholder SVG when none is found |
| `GET /audio/{album}/{track}` | The audio file, with its type from the extension (mp3, flac, m4a, ogg, wav, aiff). Range requests work |
| `POST /api/ask` | Starts an Ask run for `{question, context}`. Returns `{run}`. 400 for an empty or too long question, 503 without the index. See `docs/ask.md` |
| `GET /api/ask/{run}` | Server-sent events: the run's steps, then the answer or the error, then `event: end`. 404 for an unknown run |
| `GET /downloads` | 301 to `/#/` |
| any other path | A file of the build (`app/dist/browser/<path>`) when one exists, else `index.html` with `Cache-Control: no-cache`, so the hash router gets every route and a new build is picked up on the next load. 503 with a one-line message when the build is missing |

The edit endpoint has no authentication. Access control is the tailnet. The old read API (`/api/library`, `/api/timeline`, `/api/album`, `/api/concept`) is gone: its payloads are bundle files. An unknown `/api/…` path falls through to the app shell.

## Request path

Four facts decide how fast a request answers.

**The bundle.** Content is never parsed at request time: `/content/` reads are files (Content bundle, above). The loaders below serve the build, the live handlers (`heard`, `cover`, `audio`, `edit`) and the CLIs.

**The content cache.** `content.py` keeps every parsed file in one in-process dict, `_CACHE`, keyed by the file's resolved path and stamped with its mtime and size. `load_yaml`, `load_overrides`, `load_literature`, `music_folders` and `load_albums` go through it (`load_albums` stamps every album file, `records.yaml` and the overrides together). A loader hands out a deep copy (4 ms for the whole album tree), because `records_index()` and the handlers write into the records. One re-entrant lock guards the cache: two threads never parse the same file at once. YAML parses with `yaml.CSafeLoader` (libyaml), six times faster than the pure-Python loader; `SafeLoader` is the fallback. A file younger than 0.1 s never counts as a hit: file clocks tick every few milliseconds, so two writes of the same size inside one tick would share a stamp. The in-process writers (`save_override`, `mark_heard`) hold a write lock and `save_override` drops the whole cache. `warm()` parses everything once at startup (the app's lifespan), so the first request after a restart is as fast as the rest.

**The threadpool.** Every handler that reads the content tree is a plain `def`. Starlette runs it in its threadpool, so a parse never holds the event loop and requests run side by side. `edit` reads its body on the loop and does the rest in the pool. Only the Ask routes and the app shell stay `async def`.

**Compression.** The bundle's JSON is precompressed at build time (Content bundle, above): a `/content/` read sends the `.br` or `.gz` file with a Content-Length. `GZipMiddleware(minimum_size=1024, compresslevel=6)` still wraps the app for the live API and the app build; it leaves a response that already carries `Content-Encoding` alone. Starlette skips audio, images and the Ask event stream by content type. The library is 71 KB raw and 22 KB as brotli.

**Caching.** `index.html` and the bundle's JSON: `no-cache` with an ETag, so an edit or a new build shows on the next load. Everything whose name carries a hash never changes and is cached for a year (`max-age=31536000, immutable`): the app build's `main-*.js`, `styles-*.css` and `media/*` (the fonts), and the bundle's covers. The favicon has no hash and is revalidated.

`scripts/perf.mjs` measures a running server: `node scripts/perf.mjs [base-url] [--api-only] [--no-throttle]` (Playwright from the npx cache, see the deploy notes). It prints the warm latency, the bytes on the wire and the encoding of every bundle and API call, four sets of parallel calls with their wire bytes, the app's routes on a Pixel 7 with a cold cache and the network throttled to 4 Mbit/s and 60 ms (bytes as the browser counted them), the desktop board cold with its covers, and the seek latency.

Measured for trane-a51 (worktree server, before = the a50 server on the same machine):

| Cold route | before wire KB | after wire KB | before idle ms | after idle ms |
|---|---:|---:|---:|---:|
| phone `#/` (the landing) | 6300 | 592 | 13895 | 2339 |
| phone `#/board` | 6209 | 481 | 13704 | 2076 |
| phone `#/board?z=stop&at=kind-of-blue` (the a50 board; today `#/board?at=kind-of-blue`) | 2242 | 519 | 5548 | 2062 |
| phone `#/album/kind-of-blue` (no covers) | 410 | 408 | 1786 | 1816 |
| desktop `#/board`, no throttle | 6209 | 481 | last cover at 13239 | last cover at 1584 |

What is left on the wire for a cold board, about 480 KB: the app build (128 KB gzipped), the two faces (the Latin files: Oswald 21 KB, Newsreader 132 KB upright and 63 KB italic, the same files Google served before), the shell and the JSON (about 40 KB as brotli), and 33 covers at 160 px (about 5 KB each). A warm visit sends the JSON revalidations only. Warm calls: `library.json` 22 KB as brotli in 6 ms, a 160 cover 5 KB in 2 ms, all 33 covers at 160 in 94 ms wall (a50: 33 originals, 5.9 MB, 300 ms).

With the bundle (trane-a50, worktree server, `--api-only`): the slowest warm call is the evidence at 16 ms (a49: 30 ms, the timeline); `timeline.json` is 9 KB raw and 2 KB on the wire (a49: 172 → 56 KB); the six calls of a stop page take 35 ms wall (a49: 91), eighteen take 78 ms (a49: 312). A full rebuild after a YAML change adds about 90 ms to the first read.

Measured on localhost, trane-a49, before (953faa3) and after:

| Call, warm | before ms | after ms | wire KB before → after |
|---|---:|---:|---|
| `/api/library` | 758 | 13 | 66 → 22 |
| `/api/timeline` | 902 | 30 | 172 → 56 |
| `/api/album/kind-of-blue` | 868 | 13 | 98 → 24 |
| `/api/evidence/kind-of-blue/so-what` | 718 | 28 | 112 → 22 |
| `/api/concept/chorus` | 2465 | 15 | 67 → 14 |
| `/api/cover/kind-of-blue` | 768 | 7 | 62 → 62 |
| `/audio` range request, 1 KB | 712 | 14 | 1 → 1 |

| Parallel calls | before ms | after ms |
|---|---:|---:|
| six, the shape of a stop page | 6606 | 91 |
| eighteen, three stop pages | 19684 | 312 |
| 33 covers | 25837 | 312 |

| Route on a phone, cold | content before → after ms | network idle before → after ms |
|---|---|---|
| `#/` | 1786 → 171 | 17860 → 873 |
| `#/stop/kind-of-blue` | 1778 → 160 | 2289 → 673 |
| `#/album/kind-of-blue` | 1778 → 158 | 2288 → 669 |
| `#/album/kind-of-blue/so-what` | 2487 → 161 | 2964 → 633 |
| `#/concept/chorus` | 846 → 121 | 3797 → 637 |
| `#/thread/who-keeps-time` | 848 → 116 | 1312 → 585 |

The desktop index's 21 visible covers all answer by 327 ms (before: 25 s for the lot). A seek to an unbuffered point moves the music in 225 ms (before: 2571 ms). The bytes per route did not drop much: the app bundles and the covers dominate; the content bundle and the wire steps of plan trane-p4 address them.

`heard` is the record's date in `data/trace.json`, or null. The player posts `POST /api/heard/<album>/<track>` when a full track ends. A clip never counts. The trace is a plain mark, never a count (`docs/pedagogy.md`, rule 11). A trace file from before tracks were kept is a flat map of record ids. It loads as `records`, and the next mark writes the new shape.

A record's `state` is `draft` or `checked` when it has an album YAML (the album `status`). Otherwise it is `owned` when a library folder matches it, else `not_owned`. `cousin` is `cousin_of` for an avant record, and the avant record that names it for a classic. `content.records_index()` computes these for every record; `content.timeline()` keeps the one-line fields of it.

## Covers

`covers.cover()` looks in this order and caches the first hit in `data/covers/<id>.jpg` (or `.png`):

1. The cache.
2. The embedded front picture of the first tagged audio file in the record's folder (`mutagen`).
3. `folder.jpg`, `cover.jpg` or `front.jpg` in that folder.
4. The Cover Art Archive. The release group is `mbid`, or the best three MusicBrainz search hits for title and artist. MusicBrainz gets at most one request per second. Each group tries `front-500`, `front-250`, then `front`.

A lookup that finds nothing leaves `<id>.miss` and is retried after a day. A network failure (`Transient`: MusicBrainz or the archive slow or down, up to three 15 s timeouts) leaves no file; the record id is remembered in the process (`_transient`, `TRANSIENT_TTL` ten minutes) and the route answers the placeholder at once until then, so the page's eight missing covers do not hold the browser's connections on every view. A later hit clears the memory; a restart clears it all. archive.org fails often, so some covers take a few requests to arrive.

The app shows the bundle's WebP copies of the cache (Content bundle, above): `shared/cover.ts` puts the three widths in a `srcset`, with the drawn width as `sizes`, so each screen takes its size. `GET /api/cover/<id>` is the fetcher and the fallback: the app calls it only for a record the bundle has no cover for, and that call fills the cache for the next build.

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

In the app, the unfolded record card lists the excerpts under "What was written". A timed excerpt is also a note of kind `literature` in its track: its title is the `why` line, its text is the quote and the citation. Edit mode cannot move it.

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
- Bars use the same rule as `barStarts()` and `spanBars()` in `app/src/app/core/viz.ts` (`listen.bar_starts`, `listen.span_bars`).

`uv run python -m trane.spans <album>/<track> [--propose]` proposes form spans without an ear. It prints YAML and writes nothing.

- Without `--propose`: an anchor per grid span in content. The first source that has one wins: a dataset chorus start or JAAH section start from 3 s before the span start to its end (chorus spans only), then the span's `phase` candidate, then the nearest tracked downbeat. It warns when `phase` ran on other span starts. An anchor before the span start moves the start back to it.
- `--propose`: one chorus span per section start, ids `form` and `form-<section>`. The author merges spans the form runs through and marks breaks, vamps and free time.

## Frontend

`app/` is an Angular 22 workspace: standalone components, signals, no zone, hash routing (`withHashLocation`), TypeScript. Node 24 and npm 11. `npm ci && npm run build` writes `app/dist/browser/`; the server serves it at `/`. `npm test` runs the Vitest specs. `app/node_modules`, `app/dist` and `app/.angular` are not in git.

| Path (under `app/src/app/`) | Role |
|---|---|
| `app.ts`, `app.config.ts`, `app.routes.ts` | The shell: the player bar, the routed view, the sheet, the tooltip, the Ask button. Document-level clicks on rendered content: a time link (`[data-play]`) plays in place, a note marker (`[data-fn]`) scrolls in place, a glossary term (`dfn[data-term]`) shows the tip or opens the concept (a pane on the board, the sheet elsewhere). The app initializer loads the library before the first route, then restores the player. Routes: `#/` (the landing), `#/board`, `#/stops` and `#/stops/<id>` (the page), `#/album/<id>`, `#/album/<id>/<track>?t=<s>`; `#/pair/<id>`, `#/thread/<id>`, `#/concept/<id>`, `#/stop/<id>` and `#/stop/<id>/theory` redirect into the board with the matching pane stack (a `redirectTo` function builds the URL tree); any other path goes to `#/`. Route params and the `t` query bind to component inputs. The router does not scroll: `RouteService` scrolls the window to the top on every route change except on `/stops`, where the page keeps its own scroll |
| `core/types.ts` | The shapes the bundle and the live API serve: `Timeline`, `Stop`, `Album`, `ConceptUses`, `Library` (with `covers`), `TextPane`, `Analysis`, `Evidence`, `Trace` |
| `core/data.service.ts` | The library (a signal, set before the first route), the timeline, stops, records (albums), concepts and texts from `/content/`, the analysis and the evidence from `/api/`, cached as promises (a missing evidence is `null`). The trace is not cached, so it stays fresh. `coverUrl(record, width)` and `coverSet(record)` read the library's `covers` map, with `/api/cover/<id>` as the fallback. Edit-mode saves, debounced per item; a save drops the album and every stop from the cache |
| `core/player.service.ts` | The one player. See below |
| `core/viz.ts` | Pure maths, tested: `vizLayout`, the tempo curve, bar starts per span (`barStarts`, `spanBars`, `spanAt`, `gridPos`, `chorusLines`, `choruses`), and the SVG geometry of the strip (wave columns and paths, lane paths, tempo and pulse paths) |
| `core/roll.ts` | Pure maths of the note lane, tested: the pitch range, the motifs and their captions |
| `core/md.ts` | Light markdown, time links, note markers and the glossary pass, as functions on strings. Tested |
| `core/glossary.service.ts`, `sheet.service.ts`, `ask.service.ts`, `prefs.service.ts`, `route.service.ts` | The glossary matcher and the tooltip state; the sheet state; Ask's screen context and suggestions; the Listen blind and Edit toggles; the current URL as a signal |
| `shared/strip.ts` | `ListeningStripComponent`: one SVG (section strip, waveform, note markers, lanes, tempo lane or pulse curve, playhead) with the touch handling (scrub, tap a marker, double-tap or pinch to zoom). Every input is a signal; the SVG follows by binding, there is no draw loop. A pairing card passes a fixed `range` and no tempo |
| `shared/roll.ts` | `NoteRollComponent`: the piano roll as SVG, drag to scrub |
| `shared/form-panel.ts` | The form panel: the span that holds the playhead, its grid lit at the bar and beat, Edit mode's anchor and beats per bar |
| `shared/cover.ts` | `CoverDirective` (`<img [appCover]="id" [size]="84">`): `src`, `srcset` (the bundle's 160, 320 and 640) and `sizes` from the library's covers map; the live route when the record has no bundled cover. `size` is the drawn CSS width, or a `sizes` string with media queries (a record node's cover: 96 px) |
| `shared/bar.ts`, `sheet.ts`, `tip.ts`, `ask.ts`, `nudge.ts`, `chips.ts`, `md.ts`, `icon.ts` | The sticky bar; the sheet and its concept pane; the tooltip; Ask more and its button; the nudge bar; chips, "hear it", the heard mark, the track list, "what was written"; the markdown host (`<app-md>`) and the `inline`, `gloss` and `fmt` pipes; the icon |
| `landing/landing.ts` | `LandingComponent` at `#/`: the brand, the lead, the four panes (each a picture, a title and a body from `landing.json`), "Open the board" and, under it, "The page →" (`#/stops`). One screen on a desktop (a 2 × 2 grid), one scroll on a phone. It shows on every visit: no flag, no skip. It loads `landing.json` and `timeline.json`; the library is already in |
| `landing/pictures.ts` | The three playing pictures, each the real thing in miniature on the one player: `LandingPairComponent` (two covers, the question, a play button each, the pairing node's clip keys `pair:<id>:<i>`), `LandingStripComponent` (one `ListeningStripComponent` on the window of one note, that note lit; a tap plays the track from the note's time as a time link does; its `record/<album>.json` and analysis load with the page), `LandingThreadComponent` (the thread's clips as a row of covers joined by a line, a knot per clip; a tap chains the thread from there with the board's keys `thread:<id>:<i>`) |
| `landing/board-mini.ts` | `BoardMiniComponent`: the whole board at rest as one SVG from `layout()`, fitted to its box. Sizes are in board units, so it is a map, not a counter-scaled board. The era tints, the twelve clusters with their covers, pairing boxes and spines, the title strip, the thread shelf; no thread drawn. A record is a link to `#/board?at=<id>`, a tint to `#/board?at=<era>`, a shelf node to `#/board?at=thread:<id>&on=<id>`. Not the `BoardComponent`: that one owns gestures and writes the URL |
| `landing/pure.ts` | Pure, tested: `noteWindow`, the strip's window for one lit note (a few seconds before it, up to the next authored note or the end of the track) |
| `views/track.ts` | The track page. It loads its data with a `resource` keyed on its route inputs and renders from signals. Per-frame state is computed from the player's `time` signal |
| `board/layout.ts`, `board/view.ts` | Pure, tested: the board's geometry (`layout(T, open, lib)`: the grid of stop clusters, the title strip, the thread shelf, the era tints, the edges, the branch children and the room they take; the paths read off the nodes; `threadLines`, `returnPath`, `nearest`, `fitBox`) and its view state (the URL codec for `at`, `k`, `open`, `on` and `p`; `toggleOpen`; the transforms that centre a point or fit a box). See The board |
| `board/board.ts` | `BoardComponent`: the surface under d3-zoom, the layout as drawn (tweened by d3-transition when a branch opens or folds), the URL effect, the lines (edges, thread curves, returns, cross-question pills), the actions on the focused record, the focus line (the board segments, then the pane segments), the taps, the thread knots, and the mounted `PanelComponent`; the pane stack and `p` stay in step through `panel/sync.ts` |
| `page/page.ts` | `PageComponent` at `#/stops` and `#/stops/<id>`: the rail, the head (the brand, the tab bar, the manifesto from `landing.json`, "Read the intro →"), the era headers, one `StopBlockComponent` per classic, the mounted `PanelComponent` beside the page, the scroll that names the URL, the taps. See "The page" below |
| `page/rail.ts`, `page/tabs.ts` | `RailComponent`: the navigator; a sticky column from 900 px ("Last heard", the stops, the threads; the tab in view open, the other a heading that switches the tab), one sticky line with a jump sheet below. A stop row on the page calls `PageService.goTo` so the panes stay; every other row is a link. `TabsComponent`: Stops \| Threads under the brand. See "The rail and the Threads tab" |
| `page/threads.ts`, `page/thread-clips.ts` | `ThreadsComponent` at `#/threads` and `#/threads/<id>`: the rail, the short head, the six threads, one unfolded to `ThreadClipsComponent` (the clip cards with the player's `thread:<id>:<i>` keys, "In the stops →"), the panel. The thread pane renders the same `ThreadClipsComponent` |
| `page/stop-block.ts`, `page/stop-card.ts` | `StopBlockComponent`: one stop as a block, from its `Stop` and the timeline passed down. `StopCardComponent`: one record as a card (full, or `small` for a further answer), with the featured track's play button and, on the page (`foldable`), the unfold toggle (`data-open=<record>`); the stop pane uses the same card without the toggle |
| `page/record-fold.ts` | `RecordFoldComponent`: the unfolded part of a card, from `record/<album>.json` (loaded on the first unfold, cached by the data service): `recorded`, the blurb, the intro whole, the personnel for a small card, the tracks (`TracksComponent` with a play button per row) and "What was written" as a closed `<details>` with the count (`WrittenComponent`) |
| `page/album-redirect.ts` | `AlbumRedirectComponent` at `#/album/<id>`: loads the record, then replaces the entry with `#/stops/<stop>?open=<record>` (`#/stops` with no stop, `#/` on a load error). `redirectTo` cannot wait for a load |
| `page/page.service.ts` | `PageService`: `current` (the classic whose block is in view, null at the head) and `goTo(id)` (a request the page answers with a scroll and a pushed URL). Ask more reads `current`; the rail reads it and calls `goTo` |
| `core/trace.service.ts` | `TraceService`: the trace as one resource, reloaded after every full track heard (`PlayerService.heard`). The page, the rail and the Threads tab read it |
| `page/pure.ts` | Pure, tested: `pageItems` (the classics in timeline order with an era header before the first stop of each era; an era with no stop is a header alone), `stopOf` (the classic a record belongs to), `currentBlock` (the block for a viewport point), `pageUrl`, `parseOpen`, `formatOpen`, `toggleOpen`, `heardThread`, `lastHeard`, `fmtDay` |
| `panel/sync.ts` | `syncPanes(p)`: the two effects that keep `PanelService.stack` and the host route's `p` query in step, both ways, with `wrote()` for a stack the host wrote together with something else. The board and the page each call it once; an effect dies with its component |
| `board/nodes.ts` | The node templates, one per kind: `RecordNodeComponent` (full, narrow and small), `PairingNodeComponent`, `ThreadNodeComponent`, `IntroNodeComponent`, `TrackNodeComponent`, `SourceNodeComponent` |
| `panel/panel.service.ts` | `PanelService`: the pane stack and its codec (`p=stop:kind-of-blue,theory:kind-of-blue,excerpt:kind-of-blue:evans-sowhat-form`; the id may hold a colon, so only the first one splits), the labels the panes report, the dock width, the phone sheet's half or full |
| `panel/panel.ts` | `PanelComponent`: the dock on a desktop (resizable by its left edge), the bottom sheet on a phone (full or half by its grip), the back and close buttons, the top pane. See The focus panel |
| `panel/stop-pane.ts`, `theory-pane.ts`, `excerpt-pane.ts`, `concept-pane.ts`, `thread-pane.ts`, `pair-pane.ts`, `text-pane.ts`, `ask-pane.ts` | One component per pane kind. `excerpt-pane.ts` also holds `ExcerptListComponent`, the one-line list that opens an excerpt. `thread-pane.ts` is a head, "On the Threads tab →" and the shared `ThreadClipsComponent` |
| `panel/focus.ts` | Pure, tested: the pane segments of the focus line (`paneCrumbs`), `shortCite` ("Gioia 2011" from a citation), `gapLabel` ("11 years later") |

Rendered markdown reaches the DOM through `[innerHTML]`. Its rules (`.md`, `.at-play`, `dfn.term`, `.hear`) and the shared blocks are global in `app/src/styles.css`, with the colour tokens (light and dark). A rule that belongs to one component sits in that component. The two faces, Oswald and Newsreader, are self-hosted: variable WOFF2 files in `app/src/assets/fonts/` (the Latin and Latin Extended subsets Google serves, with their OFL licences), declared with `@font-face` and `font-display: swap` at the top of `styles.css`; the builder emits them hashed under `media/`. Nothing loads from Google.

### The board

- `#/board?at=<node>&k=<scale>&open=<node:action,…>&on=<thread,…>&p=<panes>` (`views` → `board/board.ts`). `at` is a record id, `<record>:<track>` (a colon, because Angular encodes `/` in a query), `thread:<id>`, an era id or `intro`; `k` is the scale; `open` lists the branches open (`kind-of-blue:tracks`, `kind-of-blue:sources`); `on` lists the threads drawn; `p` is the pane stack. All five bind to component inputs. `#/` is the landing; "Open the board" goes to `#/board` with no `at`, so the board fits whole. There is no `z`: zoom is geometric.
- Geometry (`layout.ts`, in units; `UNIT` = 120 px at scale 1): a grid of stop clusters in recording order, `COLS` = 4 to a row, read like a page. A cluster is the classic (`FULL_W` × `NODE_H`) on top, the pairing node on the spine under it, the avant cousin under that (narrower when the stop has further answers) with each further answer beside it as a small node. A column is as wide as its widest cluster. The title strip (the intro) spans the top; the thread shelf stands right of the grid, one node per thread. Era tints run behind the consecutive clusters of one era in one row, labelled on the era line above the row; an era with no stop is a label alone under the grid. Edges are ids, not geometry: `spine` (classic → cousin), `answer` (classic → each further answer), `branch` (node → each child), `cross` (two records of different stops that another pairing joins; a pairing on the two records of one stop is a chip on the pairing node). Their paths are read off the nodes at render (`edgePath`), so they follow a move.
- Branches: `layout(T, open, lib)` takes the open branches with their children already resolved (`Branch {node, action, items}`; the board resolves `tracks` from the library and `sources` from the album's `literature` grouped by `shortCite`). The children stand in a column beside the node (`CHILD_W` × `CHILD_H` each, a second action a second column); the clusters to the right in that row move aside, a branch taller than the cluster pushes the rows under it down, and the era tint stretches with the row. A branch with no children yet (the album still loading) takes no room.
- Zoom (`view.ts`): d3-zoom (with d3-selection and d3-transition) owns wheel, drag and pinch on the board element and reports a transform `{x, y, k}`; the surface is one `translate(x, y) scale(k)`, scale extent 0.15 to 8. A plain wheel pans; ctrl + wheel zooms. Nothing counter-scales: a node is laid out at scale 1 (a child at scale 2, halved) and follows the zoom; strokes keep their width through `vector-effect: non-scaling-stroke`. A node shows more when it is large on screen (its `px` input, the width in screen px): a record above 240 px loads `record/<id>.json` and shows its personnel line and the featured track's play button; a track child above 480 px loads the analysis and shows its listening strip.
- Navigation: a tap is declared on the element as `data-go="<node>"`, `data-pane="<kind>:<id>"`, `data-act="tracks|sources|theory|threads"` (on the focused record's action row, `data-node` names it), `data-thread="<id>"` (a shelf node) or `data-fit`; one click handler on the board reads it (an old `<level>:` prefix on `data-go` is stripped). `go(at)` pushes `at` with no `k` and animates (500 ms, `interpolateZoom`) to `fitBox(at)`: a record or a pairing fits its whole cluster with every open branch in it (no closer than 3), a child fits itself (no closer than `FIT_MAX` = 4), a thread fits its curve, an era its tints, the intro the whole board. A `k` in the URL centres the node at that scale instead. An action writes `open` (or `on`) and lets the URL effect fit again; the layout effect tweens the nodes to their new places over 400 ms (a new child grows out of its parent, `o` is its opacity) and the edges follow. After a gesture (`end`, 150 ms), `settle()` writes the node nearest the centre (records, tracks, the intro) and the scale to the URL in place of the current entry; a move the board made never settles. The URL effect skips the views the board wrote itself and fits again when the layout changes under a fit (a sources branch got its children); a resize keeps the transform. With no `at`, the board fits whole.
- Nodes (`nodes.ts`): the record is the cover, year and role, title, artist and heard mark (a further answer: the cover on top, the year, one title line; a cousin beside answers: three title lines, no artist); the pairing is the question with the two clip buttons (the pairing view's keys `pair:<id>:<i>`) and a chip per other question of the same two records; the thread node is the title, clip count and concept, lit when on; the intro is the brand, the app's question and "Start here"; the track child is number, title, play, heard mark, "Page →" and the strip when large; the source child is the short citation and its excerpt count, a tap opening its first excerpt pane. The focused record's actions hang under it: Tracks and Sources toggle a branch, The stop pushes the stop pane, Theory pushes the stop and the theory panes, Threads switches the threads through the record on (or off when all are on).
- Lines over the nodes: a thread on is a Catmull-Rom curve through the top centres of its records in clip order, ending at its shelf node, with a knot per record; a tap on a knot chains the thread's clips from that one with the thread view's keys (`thread:<id>:<i>`), so the loaded knot fills. A focused stop's returns (`stop/<id>.json`, loaded on focus) are dotted curves arched back to the earlier classics, with a mark on each. A cross edge is a dashed line between the two records with a `+ Q` pill per question, stacked, each opening its pair pane.
- The focus line: the era (by the focused record's year, or the focused era), the record, then the track or source child, or the thread; each a tap target (`data-go`). "Fit" on the right fits the whole board. The document title follows the last segment.
- Panes: `PanelService.stack` and the `p` query stay in step both ways. A tap declared as `data-pane` pushes a pane; `data-pop="<i>"` (a focus-line segment) pops the stack back to pane i; an element with both `data-go` and `data-pane` (a return in the stop pane) refocuses the board and pushes the pane in one history entry (`go(at, panes)` writes `at` and `p` together, and the pane effect skips that write). Pane links into the board carry a node id: `data-go="<record>"` or `"<record>:<track>"`. The board re-centres the focus when the panel opens or closes: on a desktop the board column changes width, so `goTo` runs again on the next frame; on a phone the view shifts up by a quarter of the height while the sheet is open. A resize by itself keeps the transform. `settle()` skips while an animation is in flight, since an interrupted transition ends too.
- A phone shows the same board: the fitted grid is a map, a tap on a cluster fits it. No phone layout.

### The page

`#/stops` and `#/stops/<id>?open=<records>&p=<panes>` (`page/page.ts`). The page is trane-p5's surface; it lives beside the board until trane-a58 moves it to `#/`.

- Data: `landing.json`, `timeline.json` and the twelve `stop/<id>.json` load in one `Promise.all` on entry; the page renders whole, so a scroll to a block is exact. The trace loads once on entry and again after every full track heard (`PlayerService.heard`, a counter bumped after each `POST /api/heard`). The blocks take their data as inputs and fetch nothing.
- Layout: the document scrolls. On a desktop the host is a grid of the rail (168 px from 900 px of window width; below that one 44 px line over the page, `--rail-h`), the page column (at most 1100 px) and the panel, which is sticky under the player bar at the viewport's height; `--panel-w` is the dock's width, as on the board. On a phone (`max-width: 679px`) the panel's own rule makes it the fixed bottom sheet and the page does not move under it. A block is a container (`container-type: inline-size`): the classic and the cousin cards are two columns above 720 px of block width and one column under it (the dock open on a laptop, a phone), A over B with the gap line between.
- The head: the brand, the tab bar (Stops | Threads), the lead and the four sections of `landing.json` as text, then "Read the intro →" (`data-pane="text:intro"`): the intro essay stays and is read from the pane (post-ramble op1 A). An era header (`button.era`, `data-pane="text:<era>"`) stands before the first stop of each era; an era with no stop is a header alone.
- Scroll and URL: on every scroll (one read per animation frame) `currentBlock` picks the block that holds the point a third down the viewport, else the nearest top; above the first block the head is in view and the URL is bare. `PageService.current` and the `.block.current` class follow; the URL follows with a replaced entry; the document title names the classic. A navigation to `#/stops/<id>` (a link, back, a pushed entry) scrolls to the block: instant on entry, smooth within the page (`afterRenderEffect`, so the blocks are there). The ids the page wrote itself are kept in a set until the router answers, so its own writes never scroll it; a fast scroll writes several before the first answers, and the last one clears the rest.
- The place is kept: the page column changes width when the panel opens, closes or is resized, and everything above the current block reflows; a `ResizeObserver` on the page column puts the current block's top back where the last scroll left it.
- The unfold: `?open=` is a list of record ids; `openSet` goes down to every block and each card reads whether it is open. A card's toggle is `data-open=<record>`: `toggleOpen` pushes an entry with the list toggled, the stop in the URL and `p` unchanged, so back folds the card. The pane sync merges its `p` writes over `open`. An open card mounts `RecordFoldComponent`, which loads its album; a fold unmounts it.
- Taps: one click handler reads `data-open` (toggle an unfold), `data-pane` (push a pane), `data-pop` (pop to a pane) and `data-go` (`<record>` or `<record>:<track>`, the vocabulary of the pane links into the board): `stopOf` resolves the record to its classic and `go(id)` pushes `#/stops/<id>` and scrolls there. A plain link is left to the browser, except `a[data-go]` ("In the stops →" on a thread card): the handler takes it so the pane stays. A return in a block is a `data-go` on the earlier classic (op3 A). "On threads" is a link to `#/threads/<id>`. The pane links keep working on the page without a change to the panes.
- Ask more: `AskService.screen()` on `/stops` is the top pane with a subject, else `{route: 'stop', stop: PageService.current}`; null at the head, so the button hides there. `SheetService` sends concepts and Ask to the panel on `/stops` as on `/board`.
- Not yet: the cut-over (trane-a58).

### The rail and the Threads tab

- `RailComponent` (`page/rail.ts`) is mounted by the page and by the Threads tab with `tab` and `current` as inputs. It reads the timeline and the library from the data service's signals and the trace from `TraceService`. From 900 px it is a sticky column (`position: sticky` under the bar, scrolling on its own); below, a sticky 44 px line whose tap toggles the lists as a fixed sheet under it. A stop row on the page is taken by the rail's click handler (`PageService.goTo`, the panes kept); the other rows and the closed group's heading are plain links. A router event closes the sheet.
- `ThreadsComponent` (`page/threads.ts`) at `#/threads` and `#/threads/<id>?p=<panes>` loads the library, the timeline and `landing.json` (the thread line of the manifesto) in one `Promise.all`. One row per thread; the row whose id is in the URL mounts `ThreadClipsComponent`, which chains the clips on the one player with the keys `thread:<id>:<i>` (the thread pane, the board's knots and the landing's thread row use the same keys). The row scrolls into view on a navigation (`afterRenderEffect`; instant on entry). The pane stack syncs through `panel/sync.ts` as on the page; `SheetService` and `RouteService` treat `/threads` like `/stops` (panes, the scroll kept).
- "In the stops →" on a clip card is `a[href="#/stops/<classic>"][data-go="<record>"]`, the classic from `stopOf`; a record not on the timeline gets no link. On the tab the link navigates; on the page the page's click handler takes the `data-go` and keeps the pane.
- Ask more on `/threads`: the top pane with a subject, else `{route: 'thread', thread}` for the open thread, else null on the bare list.

### The player

- `PlayerService` owns the only `<audio>` element (in the document, hidden). No view creates `Audio`. Navigation never stops the music. Its state is signals: `album`, `track`, `a`, `t`, `clip`, `from`, `time`, `duration`, `paused`, `clickOn`, `loaded` (`<album>/<track>`). `time` moves every animation frame while the track plays, and on every seek.
- A view calls `player.play({album, track, at, clip})`. A `clip` is `{key, start, end, label}`. The player stops at `end`, or starts the next clip of a `chain([...])`. Without a clip, the full track plays.
- The player runs the click track. It recomputes bar starts per span from the loaded track's form and beats. Edit mode calls `regrid()` after a change; the spans are the album's own objects, so the edit is already in them.
- When a full track ends, the next track of the album plays from 0:00. This holds on every route. After the last track, the player stops. A clip never moves on to a track.
- `nextTrack()` and `prevTrack()` move through the album. `prevTrack()` goes back to 0:00 when more than 3 s have played. A paused player stays paused on the new track.
- When the player moves on from a track by itself or by a track button, `from()` names that track (`<album>/<track>`). Any other load clears it.
- Media Session: metadata with the record cover, play, pause, seek, and previous and next track.
- `localStorage` holds the last position per track (`trane-pos`) and the last track (`trane-last`). On load, `restore()` cues the last track at its position, paused. Browsers block autoplay.
- The track view follows the player while the player holds its track. Otherwise it keeps its own position (from `?t=`, else the saved position), and Play loads the track there. When `from` names the view's track, the view opens the track the player moved to.
- The pairing view plays each side as a clip. "Play A, then B" is a chain of two clips.
- The stop's question clips use the pairing's clip keys (`pair:<id>:<0|1>`), so the pairing view shows the same clip as loaded.
- A time link plays its track from its time, as a full track, not a clip.

### The sticky bar

- Fixed at the top of every route: cover, title, artist and album (or the clip label), play and pause, time, a thin scrubber. A clip scrubs within its bounds.
- The title links back to the loaded track's view. The bar hides on that view, which has its own transport, and until something is loaded.
- The bar measures its height after render and sets `--bar-h`. The body and the track view's sticky header sit below it.

### Light markdown

- `md()` renders paragraphs, `- ` bullet lists, `**bold**`, `*italic*`, links and notes; `<app-md [text]>` is its host. `inline()` renders one line: the same, without blocks and without notes; the `inline` pipe is its host, the `gloss` pipe adds the glossary pass to a line.
- `[label](url)` is a link that opens in a new tab. Only `http` and `https` URLs become links. Any other URL stays text.
- `[^n]` is a note marker. A block that starts with `[^n]: text` defines the note. A line in that block that is not a definition continues the note above it. `md()` removes the definition blocks and renders a numbered "Notes" list at the end of the text. Markers render as superscript numbers in order of first reference. Each referenced note has a back link (↩). A marker without a definition stays text.
- Note ids carry a prefix per `md()` call, so two texts on one page never share an id. A click on a marker or a back link scrolls in place (`app.ts`). The `#` link never reaches the router.
- `[label](#/album/<album>/<track>?t=<s>)` is a time link: a button that plays the moment (`data-play`), the time, and an arrow link to the track view.
- Texts in light markdown: album intros, notes, pairing texts, thread lines, concept bodies, and on the stop the relations, the canon line and the essay. Other one-line texts go through `inline()`: links and time links work there, notes do not.

### The glossary

- `md()` runs the glossary pass on each paragraph and list item. The first match of each entry's aliases per block becomes `<dfn data-term>`. Matching is case-insensitive, whole-word, longest alias first. Text inside links, note markers (`sup`), buttons, code, headings and other `dfn` is skipped.
- A concept's own sheet and page never underline that concept. Track summaries sit inside links and are not glossed.
- Touch: the first tap shows a tooltip (`short`, "Hear it" when the entry has a clip, "More"). A second tap on the term opens the bottom sheet. Mouse: hover shows the tooltip; a click opens the sheet.
- "Hear it" plays the entry's clip through the player.
- The sheet shows the concept's `short`, "Open the page", "Ask more", "Hear it", the body, "Listen for", "Where it goes next" and "In the notes": its pairings, then every note that names it, from `concept/<id>.json`.

### The album

- There is no album page (trane-a56). `#/album/<id>` redirects to the page with the record's card unfolded (`page/album-redirect.ts`). The unfold (`page/record-fold.ts`) shows what the page showed: `recorded`, the blurb, the intro, the personnel (a small card), the tracks with a play button each (a heard track carries a plain dot), and "What was written" folded under its count: each excerpt with its `why` line, the quote, the citation, a "Source ↗" link out, and a link to its moment or track.

### Concept page

- `views/concept.ts` renders `#/concept/<id>` from the library and `concept/<id>.json`. From the top: tier, name, `short`, "Hear it" (the concept's clip), `body`, "Listen for", "Where it goes next".
- Then the threads and the pairings that name the concept, and "In the music": every note that names it, grouped by album. Each note is a time link: its title plays the full track from the note in place, and the track name opens the track view there.
- Then "What was written": every excerpt that names the concept, with its citation, its source link and a link to its moment, track or album.
- The tooltip and the bottom sheet stay for quick looks. The sheet has an "Open the page" link. The concepts in the index link to the pages.

### Thread view

- `views/thread.ts` renders `#/thread/<id>` from the library. The `intro`, then "Play the thread", then one card per clip: the album year, the clip bounds, a play button, the label, a link to the track at the clip start, a bar for the clip's progress, and the `line`.
- Each clip plays as a clip on the one player (`thread:<id>:<i>`). "Play the thread" chains every clip. A card's play button chains the thread from that clip on; on the loaded clip it plays or pauses.
- The stop block and the stop pane list the threads that pass through their albums.

### Track view

- The track view (`views/track.ts`) draws one listening strip (`ListeningStripComponent`). From the top: the section strip, the waveform with a line at bar 1 of each chorus, the note markers, the instrument lanes, and the tempo lane.
- Note markers: a triangle per authored note, solid when `checked` is true, hollow otherwise. A timed quote is a small diamond. A tap on a marker plays from that note. The note card and each form span name their source: "From the analysis · not checked", "From a dataset", "From the literature · quote verified in the source text".
- Instrument lanes: one heat row each for horn, piano, bass and drums, from `GET /api/evidence` (`lanes`). A row is dark where the family plays; values under 0.15 are blank. The span of the current note is lit behind the rows. A track without evidence has no lanes, and the legend says so.
- Note lane (`NoteRollComponent`): under the strip when the evidence has `notes`. Time runs left to right, 10 s on screen, past a fixed playhead at 35 % of the width. Pitch runs bottom to top, concert pitch, with a C label each octave. The rows cover the middle 96 % of the track's notes, at least two octaves. Bar lines come from the form panel; chorus lines are darker. Dataset notes are solid on a lighter ground; machine notes are pale. The note under the playhead is drawn in ink. A line under the lane names the source: "hand transcription (WJazzD) · <performer>", or "machine transcription · approximate". A drag moves the time.
- Motifs: every range of every `motif` is a faint band behind the notes. The current motif is the one whose range holds the playhead, else the current note's. Its bands are stronger, numbered (M for the first statement), and the band under the playhead is strongest. A line names it: "first statement", "return 3 of 8", "the return" when there is one, or "8 returns marked" between ranges.
- Tempo lane (`tempoCurve`): the local tempo of the tracked beats (6 s windows, one point per second) against the track's median tempo, the dotted middle line. Higher is faster, on a log scale. The line breaks where there is no steady beat: fewer than 3 beats in the window, or `pulse` under 0.2. A run of at least 8 s above 1.7× or under 0.6× the median is drawn in the drums colour and labelled "×2" or "½". The legend gives the median in beats a minute.
- Zoom: a double-tap, or a pinch out, zooms the strip to the chorus under the finger (bar 1 to the next bar 1, at most 120 s). Outside a chorus it shows 60 s. A zoomed strip moves on with the playhead, chorus by chorus. A second double-tap, or a pinch in, zooms out.
- The form panel counts choruses within the span that holds the playhead: "Chorus 2 of 4 · bar 3". The total is the span's bars (from `firstBar`) over the bars per chorus, rounded, so a short tag does not count. A vamp shows "Phrase n" without a total.
- Listen blind hides the section strip, the chorus lines, the note markers, the lanes, the note lane, the tempo lane, the form panel, the section name, the current note and the notes list. The waveform, the playhead, the time and the transport stay. A line says what is hidden. The click keeps its own toggle. Nothing is counted. The toggle stays on across tracks and visits (`trane-blind`).
- A heard track carries a plain dot after its title.
- The transport: previous track, previous note, play, next note, next track. On the loaded track the track buttons call the player; otherwise they open the neighbour track's view.
- A note of kind `literature` carries a "Written" mark in the list, "What was written" in its header, and a "Source ↗" link. Edit mode shows no nudge bar for it.
- The form panel shows the span that holds the playhead (before the first span: the first span). It swaps the grid when the span changes. Its head names the span (name and key, "Vamp · mode", or the kind), and "Chorus n · bar m" ("Phrase" in a vamp), counted from the span's anchor and `firstBar`. A `break`, `free` or `rubato` span shows a card in place of the grid. `rows` draw one line per row. The strip draws a line at bar 1 of every chorus of every span.
- Bar starts of a span begin at `anchor` and stop at the span's end. `barTimes`, when set, are the bars. When `beatsPerBar` equals the tracked `meter`, the tracked downbeats after it are the bars, each moved by the anchor's offset in beats from its nearest downbeat. So an anchor one beat after the tracked phase keeps its own phase, and the tracked bar lengths still hold. Otherwise every `beatsPerBar`-th beat after the beat closest to `anchor` starts a bar.
- The click track uses the Web Audio API. In a grid span it plays on each beat, with an accent on bar 1. In a `break` it plays the tracked beats without an accent. It is silent in `free` and `rubato` spans and before the first span. It keeps playing after the listener leaves the view.
- Edit mode moves `anchor` and `beatsPerBar` of the span that holds the playhead, and saves them under that span's id. The anchor stays inside the span. The label names `anchorBy`. No span field needs the listener's ear.
- `localStorage` also holds the Edit, Click and Listen blind toggles (`trane-edit`, `trane-click`, `trane-blind`).
- Edit mode: a nudge bar under each authored note, under each section ("Sections"), and in the form panel. A nudge writes the album's own object, bumps the view's edit counter so every computed re-reads it, calls `regrid()` on the player when it holds the track, and saves after half a second. "Saved" flashes when the server has it.

### The focus panel

Reading never happens inside the board (`docs/ux-map.md`, "The focus panel"). `PanelComponent` sits in the board's grid, and in the page's: a second column of `--panel-w` px on a desktop (sticky under the player bar on the page) (a third of the window by default, dragged by the left edge, kept in `localStorage` as `trane-panel-w`), a fixed bottom sheet on a phone (`max-width: 679px`), full by default, half after a pull down or a tap on the grip. Only the top pane renders; the body scrolls on its own (`overscroll-behavior: contain`) and starts at the top for each new pane. The head shows "‹ <pane below>" and "×" (clear).

- Each pane is one component with an `id` input, loads from `DataService` and names itself with `panel.setLabel()` once its data is in; the focus line reads those labels (`paneCrumbs`), with the kind as the fallback.
- `stop:<id>`: `stop/<id>.json` plus the trace and the timeline (for the names of the returns and "Also hear"). The question and the two clips (the pairing's `pair:<id>:<i>` keys, so the pairing node lights the same clip), one `StopCardComponent` per record (cover, label and year, title with the heard mark, artist, personnel, history or `why`, "At the time", "Why it matters", a play button for the featured track from the stop's own track lists; the card is `page/stop-card.ts`, shared with the page's block; the pane's card has no unfold toggle), the gap in years before the cousin and each further answer, the relation, "Also hear", the canon line, "Heard before" (each a `data-go` + `data-pane` return), "Go deeper" (the theory, the other pairings of these albums, the threads through them: each a pane), "Find more" (links out), the sources of the card texts.
- `theory:<id>`: the essay with its `essay_refs`, then `ExcerptListComponent` for each album of the stop (`record/<album>.json` → `literature`): one line per excerpt (the `why`, the short citation, the time).
- `excerpt:<album>:<excerpt>`: the album line, the `why`, the quote, the citation and link out, a `data-play` button when the excerpt has a time, "<track> on the board →" (`data-go=<record>:<track>`), the concept chips.
- `concept:<id>`: the concept pane; its threads and pairings are panes, "In the music" groups the notes by album with the album as `data-go=record:`, the excerpts are an `ExcerptListComponent` without an album (each line names its own).
- `thread:<id>` and `pair:<id>`: the former thread and pairing pages, with the track links as `data-go=<record>:<track>` where the album has a record on the board.
- `text:<id>`: the era or the intro, with places, people and sources.
- `ask`: `AskComponent` with the context from `AskService.screen()`: on the board, the top pane with a subject (concept, thread, stop, theory, an excerpt's or a pairing's album) or else the focused node (a track child, a classic's stop, else the album); on the page, the top pane with a subject, else the block in view (`PageService.current`). The server receives the same routes as before; no server change.
- `SheetService` routes `openConcept` and `openAsk` to the panel while the URL is `/board` or `/stops`; the album and track pages keep the sheet.

## Operations

- Python change: `systemctl --user restart trane`.
- YAML change: no restart, no build: the server rebuilds the bundle before the next read. The deploy still runs `uv run python -m trane.build` after a merge, so the check runs once. `app/` change: `cd app && npm run build`, no restart.
- `uv run python -m trane.build` prints the file and cover counts and the size (`234 files (99 covers), 4075 KB`), or the check's problems and exits 1.
- Logs: `journalctl --user -u trane`.
- A second instance for testing: `TRANE_PORT=<free port> uv run python -m trane.server`.
- Speed: `node scripts/perf.mjs http://localhost:<port>` prints the tables of the Request path section for a running server.
- After a harvest adds or changes texts in `data/sources/`: `uv run python -m trane.ask index`. No restart.

## Tests

Run `uv run pytest -q`. The suite lives in `tests/` and needs the uv `dev` group (`pytest`, `httpx2`).

- `tests/conftest.py` builds a synthetic library in `tmp_path`: two albums, `concepts.yaml`, `pairings.yaml`, `records.yaml`, `eras.yaml`, a fake mp3 and one analysis file. An autouse fixture points every path there, `build.BUILD` included: the bundle builds into `tmp_path` on the first `/content/` read of each test (the test client does not run the lifespan).
- `server.py` copies `MUSIC_ROOT`, the analysis directory and the evidence directory into its own names at import. The fixture therefore patches `trane.server.MUSIC_ROOT`, `trane.server.ANALYSIS`, `trane.server.EVIDENCE`, `trane.check.ANALYSIS` and `trane.covers.COVERS` as well as the `trane.content` paths. It points `trane.evidence.core.EVIDENCE` into `tmp_path` and `ML_PYTHON` at a missing file, so no test runs torch.
- The fixture replaces `covers._get`, so a test that reaches the network fails. Cover tests fake it.
- No test reads the real `content/`, `data/` or the music library. The `dist` fixture writes a fake build into `tmp_path` and points `server.DIST` at it; no test needs `ng build`.
- The frontend has its own specs: `cd app && npm test` runs Vitest over the pure modules (`core/viz.ts`, `core/md.ts`, `core/roll.ts`, `board/layout.ts`, `board/view.ts`, `panel/focus.ts`, `landing/pure.ts`, `page/pure.ts`; 77 specs). No component tests; the phone smoke in the deploy notes covers the shell, the board and the page.
- `test_content.py` covers `slug`, the defaults, the sort order, the override merge, the `edited` flag, the atomic save, and the cache: a copy per call, invalidation on a changed file, a new album file and an override save, libyaml and the pure loader agree, a settled file parses once while a fresh one parses every time, `warm()`.
- `test_build.py` covers the bundle: every file from the fixture tree, the manifest and its stamps, the `.br` and `.gz` twins (from 1 KB, removed when a file shrinks), the covers (three sizes, one hash, hard-linked on a rebuild, a new name for a new picture, an unreadable original skipped, a new cached cover rebuilds on `ensure()`), the stop file (cousin, others, pairing, albums, no `match` or `folder`), the text files, a red check that writes nothing (the fixture lacks Beta's music file), a rebuild that replaces the old directory whole, the CLI, the server's rebuild on a changed YAML, an edit that rewrites the record and stop files but not the timeline, `ensure()` as a no-op and reading an existing manifest.
- `test_server.py` covers every route (the bundle files with the threads in the library, the record's `stop` and the concept payload; the ETag and the 304; the `.br` and `.gz` twins by `Accept-Encoding` with their own ETags, a small file sent plain, a twin by name 404, a cover as immutable WebP; a path outside the bundle; the immutable hashed build files), the 404 paths, the audio types, the provenance pass-through, the editable-field filter of `POST /api/edit`, gzip on the bundle and none on audio or the Ask stream, and the app: the index fallback, a built file, a path outside the build, the missing build.
- `test_timeline.py` covers the records index and the one-line timeline, the eras, the intro text file, folder matching, states, cousins, the sort order, the trace (records, tracks, the old flat file, the track route), the citation reader and resolver, and the references in the stop file.
- `test_check.py` sets up a clean library, then breaks one thing per case and expects its line.
- `test_covers.py` covers each cover source, the cache, the miss file and its retry, and transient failures.
- `test_scaffold.py` covers the skeleton from file names, multi-disc sets, duplicate titles, the record id, and no overwrite.
- `test_literature.py` covers quote matching, text extraction (HTML, EPUB, text), the Oxylabs and direct fetch paths with fakes, the `.env` reader, the literature loader and citations, the album payload and its literature notes, every literature and source check, the `intro` and `eras` files, and the CLI. `sources.SOURCES` points into `tmp_path`; `_oxylabs` and `_direct` fail on use unless a test fakes them.
- `test_evidence.py` covers the stage cache (fresh, version bump, input re-run, force), track selection, the missing ML venv, the bar rule, chord parsing, the chart phase on synthetic chroma, the digest rows, the evidence route, the solo lane merge (dataset notes inside the transcribed solos, machine notes elsewhere) and the analysis packing. The `stages.py` stages themselves need audio and the ML venv; the bench runs them (`bench/candidates/production.py`).
- `test_ask.py` covers chunking, the incremental index, the query syntax, every rule of the citation check, the loop with a scripted fake model (grounded answer, fallback, bad tool arguments, cut-off, cost cap, step limit, wall clock), the tools, the context block, cost pricing and the two Ask routes. The fixture points the index and the run log into `tmp_path`, and `trane.ask.model._post` fails on use.
- One test is a strict xfail: `POST /api/edit` with a non-numeric value returns 500, not 400.

`bench/` measures analysis accuracy, not code correctness.
