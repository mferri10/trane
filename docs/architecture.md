# Trane architecture

Trane is a listening app for jazz albums. It plays albums from the local music library.
It shows annotations in time with the music. The phone is the primary screen.

## Runtime

- One Python process serves everything. It is a Starlette app run by uvicorn.
- Production is a VPS in Europe: OVHcloud VPS-1, Gravelines (France), Debian 13. Caddy in front of it serves `https://trane.marco-ferri.me`. See The cloud host.
- Jellyfin, at home, keeps a second copy: the systemd user service `trane.service` runs this checkout on port 7070, on the tailnet, with the login off. The analysis runs there only; the stems come from the machine with the graphics card (see The separator).
- The home process (`trane/home.py`, the user unit `trane-home`, `127.0.0.1:7071`) is the only door to Jellyfin: library search, play reports and ingest requests. The cloud host reaches it through one Funnel path on jellyfin; the home service on loopback. See The Jellyfin link.
- The ingest runner (`trane/v2/ingest/`, the user unit `trane-ingest`) turns an ingest request into a record of the new version, with no session present. See The ingest pipeline.
- Three databases: `data/users.sqlite` holds the users, their sessions, their listened marks, their Jellyfin users and the play queue (The login, Listened marks, The Jellyfin link); `data/v2/trane.sqlite` is the store of the new version, at home only (The new version); `data/home.sqlite` holds the plays and the ingest requests that reached home (The Jellyfin link). There is no container. The only build is the Angular app's (`cd app && npm run build`).

Environment variables:

| Variable | Default | Purpose |
|---|---|---|
| `TRANE_PORT` | `7070` | Listen port |
| `TRANE_HOST` | `0.0.0.0` | Listen address |
| `TRANE_MUSIC` | `/mnt/media1/Music` | Root of the music library (read only) |
| `TRANE_ASK_MODEL` | `deepseek/deepseek-v4.1-flash` | The OpenRouter model behind Ask more |
| `TRANE_AUTH` | `1` | `0` turns the login off (the home service) |
| `TRANE_USERS` | `data/users.sqlite` | The users database |
| `TRANE_LISTENER` | `marco` | Whose listened marks the server reads and writes when the login is off (the home service) |
| `TRANE_URL` | `http://localhost:7070` | The public base URL; the invite links start with it |
| `TRANE_SHELF` | unset | A file of folder names, one a line: the home library's shelf, on a host that holds only the annotated albums |
| `TRANE_HOME_TOKEN` | unset | The shared token of the home link. Unset: the link is off, plays wait in the queue, the library routes answer 503 |
| `TRANE_HOME_URL` | `http://127.0.0.1:7071/trane-home` | The home process with its prefix. On the cloud host, the Funnel URL (written by `push-cloud.sh --env` from the home `.env`'s `TRANE_HOME_PUBLIC_URL`) |
| `TRANE_SOURCE` | the host name | This server's name in the home log: `cloud` on the cloud host |
| `TRANE_JELLYFIN_URL` | `http://127.0.0.1:8096` | Jellyfin. Home only |
| `TRANE_JELLYFIN_KEY` | unset | A Jellyfin API key named `trane`. Home only |
| `TRANE_JELLYFIN_USER_TOKEN` | unset | A session of Marco's Jellyfin user, device `trane`: reports live plays. Home only. Unset: every play counts by the mark on its date |
| `TRANE_JELLYFIN_ROOT` | Jellyfin's music library locations | The music root as Jellyfin sees it (`/media/music/Music` at home, the same files as `TRANE_MUSIC`) |
| `TRANE_HOME_PORT`, `TRANE_HOME_DB` | `7071`, `data/home.sqlite` | The home process's port (always on `127.0.0.1`) and store |

Every variable may also sit in the checkout's `.env`; the environment wins.

## Components

| Path | Role |
|---|---|
| `trane/server.py` | HTTP routes: JSON API, audio streaming, the app shell. Content handlers run in the threadpool; JSON goes out gzipped. See Request path |
| `trane/content.py` | Loads the YAML content through one mtime-stamped cache. Merges browser edits from `data/overrides.json` |
| `trane/users.py` | The users, sessions, invites and listened marks in `data/users.sqlite`; scrypt hashes; the login rate limit; the CLI. See The login, Listened marks |
| `trane/jellyfin.py` | The Jellyfin client: search, the tracks of an album, the path map, play reports; `python -m trane.jellyfin users|search|map`. See The Jellyfin link |
| `trane/home.py` | The home process: the only door to Jellyfin, behind the shared token; the sender that delivers plays. See The Jellyfin link |
| `trane/homelink.py` | A server's side of the home link: `call()`, and the forwarder that sends the play queue home |
| `trane/login.py` | The gate in front of every route, the login page, `/logout`, `/api/me`, `listener` (whose marks a request reads). See The login |
| `deploy/` | The cloud host: `provision.sh` (a fresh Debian to a running host), `Caddyfile`, `trane.service`. See The cloud host. And `trane-home.service`, the user unit of the home process on jellyfin, and `trane-ingest.service`, the user unit of the ingest runner |
| `scripts/push-cloud.sh`, `scripts/pull-cloud.sh` | Jellyfin → host: code, app, bundle, data, audio. Host → jellyfin: `data/overrides.json` |
| `data/users.sqlite` | The users, sessions and listened marks. Mode 600. Each server keeps its own. Git ignores it |
| `trane/analyze.py` | Packs the evidence stages `beats` and `curves` into the analysis JSON the browser draws. One file per track |
| `trane/evidence/` | The evidence stages, their cache and the batch CLI. See Evidence |
| `trane/listen.py` | The text digest and picture sheets the model reads before it writes a note. See Evidence |
| `trane/scaffold.py` | Writes an album YAML skeleton from a library folder and its audio tags |
| `trane/check.py` | Validates the content against itself and the music library |
| `trane/covers.py` | Finds, caches and serves record covers |
| `trane/sources.py` | The literature harvest CLI: search, fetch, ingest, quote verification. See Literature |
| `trane/v2/` | The new version: the store (`store.py`), the legacy import (`import_legacy.py`), the MusicBrainz client (`musicbrainz.py`), the check (`check.py`) and the bundle build (`build.py`); the writing: the source pack (`pack.py`), the writer (`write.py`), the text check (`textcheck.py`) and the ledger of model calls (`ledger.py`); the ingest pipeline (`ingest/`). See The new version |
| `trane/canon.py` | The canon count: parses published lists, resolves records on MusicBrainz, counts, filters, writes `content/canon.yaml`. See The canon |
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
| `content/stances.yaml` | The rule that gives each source its stance: tables of kinds, authors, venues and sites |
| `content/literature/*.yaml` | One file per album, plus `intro.yaml` and `eras.yaml`: excerpts from the literature |
| `content/intro.md` | Optional. The essay before the first stop (the Hot Fives, 1928), read in the pane from "Read the intro →". Every direct quote in it is an entry in `content/literature/intro.yaml` |
| `content/landing.md` | The manifesto, on the About tab (its lead also heads the page): a YAML front matter (`pairing`, `strip: {album, track, note}`, `thread`: three ids the check proves exist), a lead, and one `## ` section per pane in the order pairing, strip, thread, page. At most 120 words in the lead and the bodies; `trane.check` fails above that, on a missing section, or on an id that is not there |
| `content/about.md` | How a track is annotated, on the About tab (trane-a84): a YAML front matter (`album`, `track`: the one track every picture draws; `note`: a note of that track; `excerpt`: an excerpt of the album's literature; `digest`: rows of `trane.listen` for that track, pasted as a block), a lead, and one `## ` section per step in the order recording, stems, beats, notes, truth, reading, literature, note. `trane.check` fails on a step count other than eight, a step over 80 words or five sentences, a lead over 60 words, an empty digest, an id that is not there, and a surname before its full name (the album's players and the source authors). No file is no problem |
| `data/analysis/` | Generated analysis. Git ignores it |
| `data/evidence/` | Evidence per track: one JSON per stage, Opus stems, picture sheets. Git ignores it |
| `data/overrides.json` | Timing edits saved from Edit mode. Committed data |
| `data/sources/` | Plain text of every source the harvest read, plus a `.json` with where it came from. Quotes are verified against it. Git ignores it |
| `data/sources-dropped/` | Stored texts taken out of the Ask index because they are no source: a shop or streaming page, a lyrics page, a chord chart, a forum thread, an anonymous upload, a page that is not the text (a bot check, a front page), or a second copy of a catalogued text. `dropped.json` gives the reason of each, the action and the date (trane-a104). Git ignores it |
| `.env` | Optional. `OXYLABS_USERNAME` and `OXYLABS_PASSWORD` for the harvest, `OPENROUTER_API_KEY` for Ask more; at home `TRANE_JELLYFIN_KEY`, `TRANE_HOME_TOKEN` and `TRANE_HOME_PUBLIC_URL`, `TRANE_JELLYFIN_USER_TOKEN` (The Jellyfin link). Git ignores it |
| `docs/annotation-guide.md` | The rules every annotation obeys: voice, note density, the evidence rule, the stop texts, the cost baseline |
| `data/covers/` | Cached covers. Git ignores it |
| `app/` | The Angular app: `src/app/core` (services, pure modules and their specs), `src/app/shared` (components and helpers), `src/app/page` (the page, the rail, the Threads tab, the redirects), `src/app/panel` (the split pane), `src/app/views` (the album page, its tab strip, the intro, the track sections and the VERBATIM band), `src/styles.css`. `npm run build` writes `app/dist/browser/`, which git ignores. See Frontend |
| `bench/` | Listening bench: truth set, candidate methods, scoring. Its own uv project on Python 3.12. See `bench/README.md`. The reader bench (trane-a86) is part of it: a clip set with doctored audio (`clips.py`, `doctor.py`), hearing models and the code stack as readers (`candidates/audio_llm.py`, `candidates/code_reader.py`), one scorer (`listen_score.py`) |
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
  - `role` is `classic` (top strand), `avant` (bottom strand) or `also` (on neither strand; a further answer on a stop when it carries `stop_of`, and a row in the Albums tab).
  - An `avant` record needs `cousin_of`: the id of a classic. A classic has at most one cousin.
  - An `also` record may carry `stop_of`: the id of a classic. The record then joins that stop as a further card after the cousin. The timeline does not show it. The timeline payload lists these record ids on the classic as `others`.
  - `match` is a list of regex terms. A folder belongs to the record when every term hits its normalised name (lower case, no accents, `_` and `-` as spaces).
  - `album` names the album YAML, when one exists. `featured` names a track in it.
  - `pairing` names the stop's pairing in `content/pairings.yaml`. Only a classic has one. The stop plays its two clips first, and its Pairing door opens it.
  - `mbid` is an optional MusicBrainz release-group id. It pins the cover when the title search misses.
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
- A **source** is one entry in `content/sources.yaml`: `id`, `title`, `kind` (`book`, `chapter`, `article`, `liner`, `review`, `interview`, `oral-history`, `web`), and optional `author`, `in` (the journal, magazine or book that holds it), `year`, `publisher`, `url`, `shelf`, `note`, `isbn`, `doi`. `isbn` is a quoted ISBN-10 or ISBN-13 whose check digit holds. `doi` is a bare DOI (`10.NNNN/suffix`), not a link. The harvest hands both to acad. A source may carry `stance`, the school it speaks from; without one, a rule in `content/stances.yaml` gives it (see Literature, Stance).
- An **excerpt** is one entry in `content/literature/<album>.yaml`: `id`, `source`, `quote` (verbatim, at most 80 words), `why` (one line), and optional `page`, `url` (a deep link), `track`, `t` and `concepts`.
  - The target is the album when `track` is empty, the track when `t` is empty, else the moment.
  - Two files belong to no album: `content/literature/intro.yaml` (the intro) and `eras.yaml` (the eras). They take the same fields, but no `track` or `t`. An excerpt in `eras.yaml` may carry `era`, an id from `content/eras.yaml`. No album may have the id `intro` or `eras`. The record bundle does not carry these files, and nothing renders them.
  - The loader adds `cite` (light markdown: author, title, where, year, page) and `href` (the excerpt `url`, else the source `url`).
- Citations in the texts (the intro, era bodies and notes, stop fields, the essay):
  - Author-date in brackets: "(Rosenthal 1992, p. 35)". A bare "(p. 90)" continues the last named source in the same paragraph. An EPUB has no printed pages and is cited by chapter: "(Levy 2022, ch. 16)".
  - The page is the printed page of the edition that the source's `note` names. A stored text marks PDF pages as `[page N]`; the two differ by an offset per file.
  - The intro also uses `[^id]` notes for the full references. Stop fields carry author-date only.
  - The timeline payload resolves the author-date citations of each record. A citation "(Name Year)" matches the source of that year whose `author` ends with Name; a trailing "Jr." and a bracketed part of the author are ignored. "(Name, n.d.)" matches a source without a year. "(December 1955)" is a date, not a citation. Two sources with the same author and url are one work and count once.
- Time links in the texts (stop fields, the essay): `[label](#/album/<album>/<track>?t=<seconds>)`. The label plays the moment in place; an arrow next to it opens the track's tab of the album page at that time. The checker accepts a time link only where a note or a timed excerpt of that track sits at that time. No time is invented for a link.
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
| `timeline.json` | `{records, eras}`. One line per record: `id, title, artist, year, role, album, cousin, others, state, why, question, pairing, featured, recorded_on`; records sorted by year, then classic, avant, also. `recorded_on` is the album's first session as `YYYY-MM-DD` (`content.first_session` over the album's free-text `recorded` line: each `;` clause up to its first ` · `, parentheses dropped, day-month-year when the clause opens with a digit, else month-day-year; the earliest date wins; a season is its first month), null without an album. The Albums tab sorts by it (trane-a71). One line per era: `id, from, to, title, short`. No texts, no refs, no heard marks (the trace is live, `GET /api/trace`). About 9 KB |
| `stop/<classic-id>.json` | `{id, classic, cousin, others, pairing, albums, sources}`. `classic`, `cousin` (or null) and each of `others` carry every record field (`history`, `reception`, `importance`, `relation`, `essay`, `canon`, `returns`, `links`, `personnel`, `why`, `state`, `cousin`, `others`) plus `refs` (source ids cited in the texts the block shows: `question` and `relation`, `content.STOP_TEXT`; trane-a73); never `match`, `folder` or `mbid`. `pairing` is the stop's pairing from `pairings.yaml`, or null. `albums` maps each album id of the stop to `{id, title, artist, year, record, tracks: [{id, title}]}`. `sources` is `{id: {cite, href}}` for every ref. One file answers the whole stop pane |
| `record/<album-id>.json` | The album in full with overrides applied. `literature` holds its excerpts. A timed excerpt also appears in its track's `notes`. `stop` is the classic whose stop holds the album's record, or null |
| `concept/<id>.json` | `{concept, notes, excerpts}`: the concept, every note that names it (with album and track titles and the album year) and every excerpt that names it. Albums by year, then by their order in `records.yaml` |
| `library.json` | Album summaries (with `record`), the concepts in full, the pairings, the threads, and `covers`: record id → `{"160": path, "320": path, "640": path}` for every record with a cached cover (the paths below). The app loads it once |
| `text/<era-id>.json`, `text/intro.json` | An era in full (`kind: era`, `title, from, to, short, body, places, people, sources`), or the intro (`kind: intro`, `title`, `body`: the text of `content/intro.md`). The panel's text pane |
| `landing.json` | `{pairing, strip, thread, lead, panes, words}` from `content/landing.md`: the three ids, the lead, one `{id, title, body}` per section (`id` by position: `pairing`, `strip`, `thread`, `page`), and the word count the check reads. Without the file: nulls, an empty lead, no panes |
| `about.json` | `{album, track, note, excerpt, digest, lead, steps}` from `content/about.md`: the ids, the digest text, the lead, one `{id, title, body}` per step (`id` by position, `content.ABOUT_STEPS`). Without the file: `content.EMPTY_ABOUT` |
| `cover/<record-id>-<width>.<hash>.webp` | The record's cover at 160, 320 and 640 px (the long side), WebP quality 80, from the cached original in `data/covers/`. `hash` is the first 8 hex of the original's SHA-1, so a new picture is a new name. 160 and 320 fill a record card's cover on the page by its drawn width (`CoverDirective` picks), 640 the media session artwork. About 5, 14 and 32 KB each |
| `manifest.json` | `built` (UTC), `commit`, the `content`, `overrides` and `covers` stamps the bundle was built from, `files` (path → bytes, covers included) |

The build: `uv run python -m trane.build [--out DIR] [--no-check]` runs `trane.check` first; a red check writes nothing and exits 1. The files go to a temp dir next to the target and one rename makes them live, so a reader never sees a half bundle. A full build takes about 0.25 s (234 files, 99 of them covers, 4 MB) after the loaders are warm; the check itself takes about 40 s on the live content. The build records three stamps in the manifest: a digest of every file under `content/` (name, mtime, size), one of `data/overrides.json` and one of `data/covers/`.

Every JSON file of 1 KB and more gets a `.br` and a `.gz` twin next to it, written by the build (`brotli`, `gzip` level 6), so the server sends a file instead of compressing on each request. The checked build, the deploy's, spends brotli quality 11 (about 2.5 s for the whole bundle, 548 KB); a build inside a request takes quality 7 (50 ms, about 12 % more bytes). The covers are never compressed twice.

The cover step is incremental and never touches the network: it reads only `data/covers/`, the cache `covers.cover()` fills (Covers, below). A cover file whose name exists in the current bundle is hard-linked into the new one; only a new or changed original is decoded and encoded (about 60 ms per cover; the first build after a fresh clone encodes every cover once, about 2 s). An original Pillow cannot read is skipped. A record with no cached cover is absent from `covers` in `library.json`; the app asks `/api/cover/<id>` for it, that call caches the original, and the covers stamp moves, so the next `/content/` read rebuilds the bundle with it.

The server keeps the bundle current without the check (`build.ensure()`, called at startup and before every `/content/` read): when the content stamp or the covers stamp moved it rebuilds everything; when only the overrides stamp moved (an Edit-mode save) it rewrites the record and stop files in place; when nothing moved it does nothing (one stat per content file, about a millisecond). A YAML edit therefore still shows on the next request, with no restart and no manual build. The deploy still runs `trane.build` after a merge, so a red check is seen before the restart.

The bundle has a version: the first 12 hex of a SHA-1 over the three stamps of the manifest (`server.version()`). It moves on every rebuild, an Edit-mode save's too. The server writes it into the shell (Request path, Round trips), the app adds it to every bundle URL as `?v=<version>`, and `POST /api/edit` answers the new one.

The bundle is served at `/content/<path>`. Asked with the current `?v=`, a JSON file is immutable for a year: a warm load reads it from the browser cache with no request. Without `v`, or with an old one, a JSON file goes with `Cache-Control: no-cache`, an ETag and `Vary: Accept-Encoding`; the server sends the `.br` twin when the client accepts `br`, else the `.gz`, else the plain file, each with its own ETag; a browser revalidates every read and gets a 304 when the file did not change. The twins are never addressed by name (404). A cover goes as `image/webp` with `Cache-Control: max-age=31536000, immutable`: its name carries the hash, so it never changes.

## HTTP routes

| Route | Response |
|---|---|
| `GET /login` | The login page, plain HTML from the server (no app bundle). `?invite=<token>` shows the set-password form; 410 for an unknown, used or expired invite |
| `POST /login` | Form fields `name`, `password`, `next`: a session cookie and 303 to `/` plus `next` (only a `#/…` hash). Or `invite`, `password`, `password2`: sets the password, ends the user's other sessions, logs in. 401 wrong name or password, 429 locked address, 400 short or unequal passwords |
| `GET /logout` | Ends the session, clears the cookie, 303 to `/login` |
| `GET /api/me` | `{auth, name, marks, library}`: whether the login is on, whose marks these are (the session's user; with the login off, `TRANE_LISTENER`, default `marco`), the marks, `{stop, clip, album, record, path}`, each `{id: day}`, and `library`: the user has a Jellyfin user, so the library routes answer (trane-a98). `record` holds the records of the new version (Listened marks). `Cache-Control: no-store` |
| `GET /content/{path}` | One file of the bundle (above), after `build.ensure()`. A `.json`: `application/json`, `Cache-Control: no-cache` (immutable with the current `?v=`), ETag, `Vary: Accept-Encoding`, sent as its `.br` or `.gz` twin with `Content-Encoding` when the client accepts it; 304 on a matching `If-None-Match`. A `.webp` cover: `image/webp`, `Cache-Control: max-age=31536000, immutable`. 404 for a missing file, a path outside the bundle, a twin by name or any other suffix |
| `GET /content/v2/{path}` | One file of the v2 bundle (`data/build-v2/`, The new version). The same rules as `/content/`; `?v=` compares with the v2 manifest's `version`. The server never rebuilds it. 404 for `audio.json`: that file is the server's own (The v2 bundle) |
| `GET /api/analysis/{album}/{track}` | Analysis JSON, `Cache-Control: max-age=3600`. 404 when the track is not analyzed |
| `GET /api/evidence/{album}/{track}` | Slim evidence: `lanes` (`step`, `source`, one 0..1 list per `horn`, `piano`, `bass`, `drums`), `beats` (`beats`, `downbeats`, `tempo`, `meter`, `source`), `truth` (`chorusStarts`, `sections`) for a dataset-covered track, and `notes`, the solo lane: `items` (`[t, dur, pitch, dataset]`, sorted; `dataset` is 1 for a hand-transcribed note, 0 for a machine note), `solos` (`start`, `end`, `performer`, `instrument` of each transcribed solo) and `machine` (the machine source, or null). Dataset notes fill the transcribed solos; machine notes fill the rest. A missing stage is `null`. `Cache-Control: max-age=3600`, an ETag from the stage files' mtimes, 304 on a match. 404 when no lanes or beats exist |
| `POST /api/edit/{album}/{track}/{item}` | Saves editable fields for one item, then rewrites the bundle's record and stop files. Answers `{ok, saved, v}`: `v` is the bundle's new version |
| `GET /api/owned` | Folder names in the music library |
| `POST /api/mark/{kind}/{id}` | Marks a stop, a thread clip, an album, a record of the new version (`record`) or a clip of a path (`path`, id `<path>/<track>`) as listened by the user, today. A mark already there keeps its first day. Answers `{marks}`. 404 for an unknown kind or id (`content.mark_ids`; for `record`, the records of the v2 bundle; for `path`, `build.path_marks`), 403 with no user. See Listened marks |
| `DELETE /api/mark/{kind}/{id}` | Takes the user's mark off. Answers `{marks}` |
| `POST /api/play` | A play report of a full track: `{album, track, event, position, duration}` for a legacy track, or `{record, track, …}` with the v2 track id (its Jellyfin item comes from the v2 bundle). `event` is `start`, `progress` or `stop`. 202 when queued; 204 when the user has no Jellyfin user (nothing is kept); 400 for another event or a bad number; 404 for an unknown track; 409 for a v2 track with no Jellyfin item. See The Jellyfin link |
| `GET /api/library/search?q=` | Albums in the Jellyfin library, through home: `{albums: [{id, title, artist, year, folder, tracks, record, request}]}`. `record` is the record of the v2 bundle with the same folder, or null: Trane holds the album (the server joins the answer with `audio.json`, trane-a98). `request` is the ingest request of the album while its job has not ended, or null (home sets it). 403 for a user with no Jellyfin user; 503 with the home link off; 502 or 504 when home fails or is away |
| `GET /api/library/album/{id}` | One Jellyfin album and its tracks (`id, title, disc, number, seconds, path`), through home. 404 for an id that is not hex |
| `POST /api/library/ingest` | `{album, seed}`: an ingest request, stored at home. 201 with the request (`id, album, title, artist, folder, seed, user, status`). The ingest job is `trane-a96` |
| `GET /api/library/ingest/{id}` | The request and its status, with its job and the last lines of the log |
| `GET /api/library/ingests` | `{requests}`: the user's requests that have not ended, and those that ended in the last day, the newest first, each with its job and no log (trane-a98) |
| `GET /api/library/ingest/{id}/events` | Server-sent events of one request (trane-a98): `data:` the request with its job on each change, `event: away` while home does not answer, `event: end` after the job ended. The server reads home every 5 s (`INGEST_POLL_S`). 404 for an unknown request, before the stream starts |
| `GET /api/cover/{record}` | The record's cover. A placeholder SVG when none is found |
| `GET /audio/{album}/{track}` | The audio file, with its type from the extension (mp3, flac, m4a, ogg, wav, aiff). Range requests work |
| `POST /api/ask` | Starts an Ask run for `{question, context}`. Returns `{run}`. 400 for an empty or too long question, 503 without the index. See `docs/ask.md` |
| `GET /api/ask/{run}` | Server-sent events: the run's steps, then the answer or the error, then `event: end`. 404 for an unknown run |
| `GET /downloads` | 301 to `/#/` |
| any other path | A file of the build (`app/dist/browser/<path>`) when one exists, else `index.html` with the bundle version and the preload script in its head (Request path, Round trips), `Cache-Control: no-cache` and an ETag, so the hash router gets every route and a new build is picked up on the next load. 503 with a one-line message when the build is missing |

Every route but `/login`, `/logout` and the fonts under `/media/*.woff2` needs a session (The login). Without one, `/api/*`, `/content/*` and `/audio/*` answer 401 `{"error": "login"}` and every other path answers 303 to `/login`. The old read API (`/api/library`, `/api/timeline`, `/api/album`, `/api/concept`) is gone: its payloads are bundle files. An unknown `/api/…` path falls through to the app shell.

**A track of the new version (trane-a97).** `/audio/{album}/{track}`, `/api/analysis/…`, `/api/evidence/…` and `POST /api/play` with `{album, track}` take a legacy track first. For any other pair they take a track of the v2 bundle, by its record id and its slug. `audio.json` of the bundle names the audio file of every track of the store (`server._audio_file`). So the new record page plays every audio file of a record, also a track that legacy never annotated. A file that is not on the shelf, or a path that leaves the music root, answers 404. A play of such a track is queued by its file, as a legacy play is.

## Request path

Four facts decide how fast a request answers.

**The bundle.** Content is never parsed at request time: `/content/` reads are files (Content bundle, above). The loaders below serve the build, the live handlers (`mark`, `cover`, `audio`, `edit`) and the CLIs.

**The content cache.** `content.py` keeps every parsed file in one in-process dict, `_CACHE`, keyed by the file's resolved path and stamped with its mtime and size. `load_yaml`, `load_overrides`, `load_literature`, `music_folders` and `load_albums` go through it (`load_albums` stamps every album file, `records.yaml` and the overrides together). A loader hands out a deep copy (4 ms for the whole album tree), because `records_index()` and the handlers write into the records. One re-entrant lock guards the cache: two threads never parse the same file at once. YAML parses with `yaml.CSafeLoader` (libyaml), six times faster than the pure-Python loader; `SafeLoader` is the fallback. A file younger than 0.1 s never counts as a hit: file clocks tick every few milliseconds, so two writes of the same size inside one tick would share a stamp. The in-process writer `save_override` holds a write lock and `save_override` drops the whole cache. `warm()` parses everything once at startup (the app's lifespan), so the first request after a restart is as fast as the rest.

**The threadpool.** Every handler that reads the content tree is a plain `def`. Starlette runs it in its threadpool, so a parse never holds the event loop and requests run side by side. `edit` reads its body on the loop and does the rest in the pool. Only the Ask routes and the app shell stay `async def`.

**Compression.** The bundle's JSON is precompressed at build time (Content bundle, above): a `/content/` read sends the `.br` or `.gz` file with a Content-Length. `GZipMiddleware(minimum_size=1024, compresslevel=6)` still wraps the app for the live API and the app build; it leaves a response that already carries `Content-Encoding` alone. Starlette skips audio, images and the Ask event stream by content type. The library is 71 KB raw and 22 KB as brotli.

**Round trips.** On a long link the wait is round trips, not bytes: Brazil and China are 150 to 250 ms from the host (The cloud host has the measured table). A request that waits on another adds a full round trip. Before trane-a75 the page read in five steps: the shell, `main.js`, `library.json`, then `timeline.json` and `landing.json`, then the twelve stop files. Now the shell carries a small script that reads the hash and adds `<link rel="preload" as="fetch" crossorigin>` for the route's first reads, with the bundle version: `library.json` always; `record/<id>.json` on `#/album/<id>`; `timeline.json`, `landing.json` and every stop file on `#/` and `#/stops…`; `timeline.json` and `landing.json` on `#/threads…`. They start beside `main.js`, and the app's own `fetch` of the same URL takes the preloaded answer. A warm load asks for the shell only (a 304) and reads the rest from the cache. The album page still waits on `main.js` before the track's analysis and evidence: they need the record's track ids.

Measured with Chrome's latency set to 200 ms a request (1 MB/s), desktop, trane-a75, the live home service (before) and a worktree server (after):

| Route | cold before → after ms | warm before → after ms |
|---|---|---|
| `#/` (twelve blocks visible) | 2112 → 1231 | 1584 → 355 |
| `#/album/kind-of-blue` (measured before trane-a72, a track section visible) | 1570 → 1119 | 1085 → 303 |

**Caching.** `index.html`: `no-cache` with an ETag. The bundle's JSON: immutable under the current `?v=`, else `no-cache` with an ETag, so an edit or a new build shows on the next load. A track's analysis and evidence: `max-age=3600`. Everything whose name carries a hash never changes and is cached for a year (`max-age=31536000, immutable`): the app build's `main-*.js`, `styles-*.css` and `media/*` (the fonts), and the bundle's covers. The favicon has no hash and is revalidated.

`scripts/perf.mjs` measures a running server: `node scripts/perf.mjs [base-url] [--api-only] [--no-throttle]` (Playwright from the npx cache, see the deploy notes). It prints the warm latency, the bytes on the wire and the encoding of every bundle and API call, four sets of parallel calls with their wire bytes, the app's routes on a Pixel 7 with a cold cache and the network throttled to 4 Mbit/s and 60 ms (bytes as the browser counted them), the desktop page cold with its covers, and the seek latency.

Measured for trane-a58 (worktree server; the page is the one surface, so the board rows of trane-a51 are gone with it). The unfold and the track page rows describe routes that trane-a64 replaced with the album page; they are not measured again:

| Cold route, Pixel 7, throttled | wire KB | content ms | idle ms | requests |
|---|---:|---:|---:|---:|
| `#/` (the page, twelve blocks) | 502 | 1440 | 2175 | 23 |
| `#/stops/kind-of-blue` | 497 | 1439 | 2198 | 24 |
| `#/stops/kind-of-blue?open=kind-of-blue` (one unfold) | 520 | 1698 | 2260 | 25 |
| `#/stops?p=concept:chorus` | 524 | 1522 | 2129 | 24 |
| `#/threads` | 316 | 1011 | 1491 | 9 |
| `#/threads/who-keeps-time` | 316 | 1016 | 1484 | 9 |
| `#/album/kind-of-blue/so-what` (the track page) | 372 | 1192 | 1659 | 10 |

Desktop `#/`, cold, no throttle: 24 requests, 496 KB on the wire, the last cover at 1513 ms (the covers load lazily; two are in view at the head).

What is left on the wire for a cold page, about 500 KB: the app build (108 KB gzipped), the two faces (the Latin files: Oswald 21 KB, Newsreader 132 KB upright and 63 KB italic), the shell, the JSON of the page (the manifesto, the timeline, the twelve stop files, the library, as brotli) and the covers in view at 160 px (about 5 KB each). A warm visit sends the JSON revalidations only. Warm calls: a stop file 6 KB as brotli in 4 ms, a record 22 KB in 4 ms, a 160 cover 5 KB in 2 ms, all 33 covers at 160 in 135 ms wall; the slowest warm call is an audio range at 52 ms.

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

## Listened marks

A user marks a stop, a thread clip or an album as listened (trane-a76). Only the user's tap sets a mark: a track that plays to its end marks nothing. The automatic trace (`data/trace.json`, `/api/heard`, `/api/trace`) is gone.

- The store is the `marks` table of `data/users.sqlite`: `user` (the name), `kind` (`stop`, `clip`, `album`, and for the new version `record` and `path`), `id`, `date` (`YYYY-MM-DD`, the day it was first set). Keyed by name, so the home service (login off) keeps marks for a name with no `users` row. `users.remove` drops the user's marks.
- The ids: a stop is its classic's record id; a clip is `<album>/<track>@<start>` (`content.clip_key`: the start in seconds, no trailing zeros), so a mark stays on its clip when a thread's clips change order; `load_threads` writes it to each clip as `key`, so `library.json` carries it. An album is the id of an album page a record points to. `content.mark_ids()` lists every valid id.
- A record of the new version has one mark, shared with legacy (trane-a97; Marco, pre-brief q2 A). The app reads and writes the kind `record` with the record id. `trane/v2/marks.py` decides where the mark lives: a record that legacy holds as an album keeps it as that album's `album` mark, so a mark made in one version shows in the other; a record that only the new version holds keeps it under `record`. `marks.view()` adds the `record` map to every answer of `/api/me` and `/api/mark`. The legacy completion % does not count `record`.
- A clip of a path has its own mark (trane-a99): the kind `path`, the id `<path>/<track>`. The id names no place in the path and no time, so the mark stays on its clip when a track enters the path before it or the engine moves the clip. `build.path_marks()` lists the valid ids from `paths.json`. The legacy completion % does not count it.
- Each server keeps its own marks: the cloud host's and the home service's do not sync. With the login off, the home service reads and writes the marks of `TRANE_LISTENER` (default `marco`).
- The app: `MarksService` (below) reads `/api/me` once per load. A toggle shows at once; the server's answer replaces it, and a failed write puts the mark back.
- Completion: `progress` in `page/pure.ts`. Per tab: stops marked of 12, clips of 62, albums of 33 (the counts come from the timeline and the library). Overall: the mean of the three tab shares, each tab a third (pre-brief q2 A), rounded down, so 100 % means every item. A mark on an id the content no longer has counts for nothing.

A record's `state` is `draft` or `checked` when it has an album YAML (the album `status`). Otherwise it is `owned` when a library folder matches it, else `not_owned`. `cousin` is `cousin_of` for an avant record, and the avant record that names it for a classic. `content.records_index()` computes these for every record; `content.timeline()` keeps the one-line fields of it.

## Covers

`covers.cover()` looks in this order and caches the first hit in `data/covers/<id>.jpg` (or `.png`):

1. The cache.
2. The embedded front picture of the first tagged audio file in the record's folder (`mutagen`). Some taggers leave bytes before the picture: `covers.image()` cuts what stands before the JPEG or PNG start, on the way in, when the cache is read, and when the build encodes a cover (trane-a98: the tags of *Lawrence of Newark* gave one NUL byte first, and the record had no cover).
3. `folder.jpg`, `cover.jpg` or `front.jpg` in that folder.
4. The Cover Art Archive. The release group is `mbid`, or the best three MusicBrainz search hits for title and artist. MusicBrainz gets at most one request per second. Each group tries `front-500`, `front-250`, then `front`.

A lookup that finds nothing leaves `<id>.miss` and is retried after a day. A network failure (`Transient`: MusicBrainz or the archive slow or down, up to three 15 s timeouts) leaves no file; the record id is remembered in the process (`_transient`, `TRANSIENT_TTL` ten minutes) and the route answers the placeholder at once until then, so the page's eight missing covers do not hold the browser's connections on every view. A later hit clears the memory; a restart clears it all. archive.org fails often, so some covers take a few requests to arrive.

The app shows the bundle's WebP copies of the cache (Content bundle, above): `shared/cover.ts` puts the three widths in a `srcset`, with the drawn width as `sizes`, so each screen takes its size. `GET /api/cover/<id>` is the fetcher and the fallback: the app calls it only for a record the bundle has no cover for, and that call fills the cache for the next build.

## Content check

`trane.check` fails on:

- albums: an unknown `status`, a missing folder, a duplicate track id, a duplicate item id, a missing audio file, a missing analysis file, an unknown concept id, a time outside the track, a bad `source` or `checked`, a `motif` without a label, with fewer than two ranges, or with ranges that run backward, overlap or leave the track;
- pairings: a duplicate id, an unknown concept, a clip that names a missing album or track, a clip that ends before it starts or after the track;
- records: a duplicate id, an unknown role, a year that is not a whole number or that no era covers, an avant record without a classic `cousin_of`, a classic with two cousins, `cousin_of` on a non-avant record, empty or shared `match` terms, a folder matched by two records, an `album` without YAML or whose folder `match` misses, a `featured` track that is not in the album, an album YAML that no record points to, a `pairing` on a record that is not a classic or that is not in `pairings.yaml`, a time link to an unknown track or to a time where no note or timed excerpt sits, an author-date citation that matches no source, a stop named twice in `returns`;
- copy: an album `intro` that carries the markers note ("About the markers"; the app shows that line);
- threads: a duplicate id, no title, an unknown concept, fewer than two clips, a clip without a `line` or an `end`, a clip with the faults of a pairing clip, a clip from an earlier year than the clip above it, a clip that holds no note or timed excerpt;
- concepts: a duplicate id, an unknown `tier`, a `term` without `short`, an alias used twice (case-insensitive, across all entries), a `clip` with the same faults as a pairing clip;
- eras: a duplicate id, an era that ends before it starts, a `places` or `people` entry that is not a string or a mapping of `name`, `url`, `note` (a stray key usually means an unquoted comma in a flow map), an entry with an empty name, a `url` that does not start with `http://` or `https://`, a `sources` entry that is not a non-empty line;
- sources: a duplicate id, an unknown `kind`, an empty `title`, a `year` that is not a whole number, an `isbn` that is not a valid quoted ISBN-10 or ISBN-13, a `doi` that is not a bare `10.NNNN/suffix`;
- canon (`content/canon.yaml`, when it exists): a duplicate id, a size other than 100, a record of `records.yaml` that is missing, no `artist`, `title` or `year`, no or a malformed `mbid`, a `lists` entry that names no list of `trane/canon.py`, a record in no list that is neither `held` nor `by_hand`;
- literature: a file that names no album and is not `intro` or `eras`, an album with the id `intro` or `eras`, a duplicate excerpt id, an unknown source, an empty quote or a quote over 80 words, an empty `why`, an unknown concept, a track not in the album, a `t` without a track or outside the track, a `track` or `t` in `intro.yaml` or `eras.yaml`, an `era` outside `eras.yaml` or not in `content/eras.yaml`, a quote not found in the stored source text.

`trane.check` tests the copy rules (`docs/annotation-guide.md`, "The copy rules"; trane-a78). The rules of the album Intro tab are errors (trane-a79):

- an album `intro` over 130 words (citations and link targets do not count);
- an author-date citation in a `blurb`;
- a `reception` or `importance` over four sentences;
- on an Intro tab (blurb, intro, history, reception, importance): a surname whose first use in prose lacks a given name. The check knows the surnames of the page's players and of the authors in `content/sources.yaml`. A known full name passes, and so does any given name or initial before the surname. A word that opens a sentence is not a given name. A track title of the page in curly quotes is not prose.

The stop rules are errors too (trane-a80). The check has no warnings. The stop rules are:

- a `returns` line over 30 words, over one sentence, or with more than one citation;
- in a stop block (relations, then `returns` lines; the `question` is a headline and is not tested): a surname whose first use in prose lacks a given name.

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

### The harvest job

The new version harvests with no session: `trane/v2/harvest.py` (trane-a94). The ingest pipeline (`trane-a96`) calls `harvest.harvest(record, ledger=…)` as its stage 3. The legacy skill and its agents stay for the legacy version. The job runs at home only: the Oxylabs pair is in the home `.env`, never on the cloud host.

1. **Queries by code** from the store facts: the title and the artist with "review", "liner notes" and "interview", and with the year and the label; a `site:` search on each of the two top hosts of the site table (step 3), because Google does not find the scanned magazines of the time (*Down Beat*, *Coda* on worldradiohistory.com) by the title alone; the artist with "review" and with "interview"; each track title with the artist. The limit cuts the tail, so the tracks go last.
2. **Search** through `sources.search`, one Google page per query, six at a time: one Oxylabs search takes about a minute. The search cache (`data/v2/harvest/searches/`) keeps each result for 30 days (`SEARCH_DAYS`), so a run again costs no search.
3. **Rank by code.** The site table counts, per host, the sources that gave a kept quote or that a harvest selected (`site_table`); the score is the log of that count, plus 1 when the record's title stands in the hit, plus 0.5 for each further query that found the page, less 0.1 for each place down the results. The deny list (`DENY`) drops shops, streaming services, social media, lyrics sites and Wikipedia mirrors; a `store.` or `shop.` subdomain and a product or shop path (`/products/`, `/shop/`) are shops on any host. A hit on a book or journal host (`WANTED_HOSTS`: Google Books, publishers, JSTOR, Project MUSE, Taylor & Francis) is never fetched.
4. **Fetch** through `sources.fetch_text`. A URL with a stored, usable text is not fetched: the job uses that text under its own id. Every fetched page goes to the page cache (`data/v2/harvest/pages/`), so a second run fetches only what failed. The page's own tags (author, title, date, site, JSON-LD) are kept with it.
5. **Select.** Code drops a thin text, a text the record already holds, and a text where the matcher of the pack finds neither the record nor a track: no call for those. Then one call per text to the selector (`SELECTOR`, the pack's cheap reader): does this text discuss this record? The call reads at most 3,000 words: a short text whole; else its opening and its chunks that name the record. A shop page with a blurb, lyrics or credits, and a text about another record (a similar title, a reissue of other sessions, a tribute) do not count unless a passage is about this record. The call also returns the author, title, venue, year and kind. Code keeps a name or a year only when the text or the page's tags state it. The record's own year stands in any text about it, so that year needs the page's date or its URL. The call returns no passage, so an instruction inside a page can flip only its own yes or no.
6. **Record.** A selected new text goes to `data/sources/<id>.txt` (an id of the legacy form, `author-year-word`: the site's name, without its suffix, stands in for a missing author or one that is no person, "Rovi Staff"; the title word is never the artist's) and to the store `sources`, with the stance of `content.stance_of` (Stance). The same text under another URL joins the stored one (SHA-256). `record_sources` ties the source to the record (`select`). A rejected text stays in the page cache only: it never enters `data/sources/` or Ask.
7. **Wanted.** A book or journal hit becomes a source row with no text, tied as `wanted` (ten per record at most; a title the store holds already is skipped). The job never orders and never waits. `uv run python -m trane.v2.harvest wanted [record]` lists them; acad and Marco fetch them as in the legacy harvest.
8. **The Ask index** is built again (`index.build()`). Then code ties each stored book, chapter or long text (over 8,000 words) with an index chunk that names the record (`index`). No call.

The limits per record are settings (`LIMITS`; Marco, pre-brief of trane-a94): 12 searches, 40 fetches, 40 select calls. `TRANE_HARVEST_SEARCHES`, `_FETCHES` and `_SELECTS` override them. No call caps its output; the limits bound the spend. Each select call writes a ledger line (`trane.v2.ledger`) with the run id. The report (`data/v2/harvest/<record>.json`) holds the queries, the counts (searches, fetches, Oxylabs requests, calls, what was skipped and why), the selected, rejected, wanted and index-tied sources, the failures, the tokens, the USD and the time.

The hand-over to the pack: `pack.linked_sources()` reads the quotes about the record and its `record_sources` rows (not the wanted ones). `store.catalogue()` gives the pack and the Ask index the sources of `content/sources.yaml` and those of the store that it lacks, so a harvested text shows its author and year, and the pack counts its author as one independent source.

**Measured** on the three records of the writing bench (`bench/harvest/`, round 3): the job finds 19 of 28, 11 of 18 and 6 of 9 of the sources of the hand-made harvest, and adds 5 to 15 new texts per record. It misses scanned reviews of the time that the hand-made harvest found by browsing, and interviews that do not name the record. A record costs 0.013 to 0.028 USD of calls and 33 to 52 Oxylabs requests, in 2 to 3 minutes.

`uv run python -m trane.v2.harvest run <record>…` runs the job. `measure <record>… --scratch DIR` runs it on copies of the store, the library and the Ask index in `DIR` (`use_scratch`), so nothing stays live, and compares the result with the hand-made harvest of each record: which sources it also found, by search or in the index; why it missed the rest; what it added.

### Stance

Every source has a `stance`: the school of criticism it speaks from (trane-a89). A stance is coarse, and it belongs to one work, not to its author. The values:

| Stance | The source reads jazz through |
|---|---|
| `formal` | The structure of the music: harmony, form, motif, technique, the solo as a composition (Schuller, Hodeir, Martin Williams, Jost, Waters) |
| `social` | Race, politics, economy and community (Baraka, Spellman, Kofsky, Wilmer, Saul, George Lewis 2008) |
| `interaction` | The band as a conversation: what the players do to each other (Berliner, Monson 1996, Jackson, Givan 2016) |
| `historiography` | The writing about jazz itself: how critics and historians made the canon (DeVeaux 1991, Gennari, Gendron, Tomlinson, George Lewis 1996) |
| `idiom` | Jazz as a blues-idiom art: the line of Murray and Ellison, later Crouch and Marsalis. Baraka's adversary |
| `musician` | The musicians' own words: interviews, oral histories, their own notes and essays |
| `press` | Journalism and criticism for readers of the day: reviews, profiles, liner notes, news |
| `reference` | Surveys, guides, encyclopedias, discographies, lead sheets |
| `unset` | No rule places it. Most biographies and blogs stay here |

`content.load_sources` sets `stance` and `stance_from` on every source. The first rule that places a source wins:

1. `work`: the record's own `stance` field in `content/sources.yaml`. Use it when a work differs from its author's line, or to keep a source `unset` that a table would place.
2. `speaker`: the `speakers` table. An interview or an oral history gives the words to the person interviewed, so it comes before the author.
3. `author`: the `authors` table. Keys compare without a "(...)" part or "Jr.", in lower case.
4. `kind`: the `kinds` table. A review is `press`.
5. `venue`: the `venues` table, a name inside the `in` field.
6. `site`: the `sites` table, the host of the URL of a `web` source.
7. `none`: `unset`. The rule never guesses.

`trane.check` refuses a stance outside the vocabulary, in a record or in a table, and an unknown table. `uv run python -m trane.sources stances` prints how many sources each stance and each rule holds; `stances <stance>` lists them with the rule that placed each. The app and the bundle do not use the field yet. The Ask index does not store it.

In the app, the VERBATIM band of the album page carries the excerpts, one card at a time (trane-a64); the cards' "Album page →" lead to it. A timed excerpt is also a note of kind `literature` in its track: its title is the `why` line, its text is the quote and the citation. Edit mode cannot move it.

## The canon

`content/canon.yaml` holds the 100 records of the new trane (trane-a88). It comes from a count over published lists, not from a model's memory.

- The lists and their families are in `LISTS` of `trane/canon.py`. Each list is a stored source in `data/sources/`. The mainstream family: the Penguin Guide Core Collection (9th ed., 2008), Ratliff's *NYT Essential Library: Jazz* (2002), Jazzwise's *100 Jazz Albums That Shook the World* (2006), *The Essential Jazz Records* vol. 1 (Harrison et al., 1984) with, for the years 1945–70, *Modern Jazz: The Essential Records* (Harrison et al., 1978), because acad could not get vol. 2. The avant-garde family: The Wire's *100 Records That Set the World on Fire* (1998, the first 102 entries, without the later additions; its records from before 1945 are blues and gospel 78s and do not count), the discographical notes of Jost's *Free Jazz*, the selected discography of Litweiler's *The Freedom Principle*, Thurston Moore's *Top Ten from the Free Jazz Underground* (1995).
- `uv run python -m trane.canon collect` parses each list into rows (artist, title, year, quote) in `data/canon/lists/<id>.json`. Clean web lists parse in code. The book discographies (OCR text) go to a cheap model (`EXTRACT_MODEL`) in chunks. Every row carries a quote that `sources.find` locates in the stored text; a row whose quote is not there is dropped. Git ignores `data/canon/`: a list's selection stays out of the repo.
- `resolve` gives each row a MusicBrainz release group, one request per second, cached in `data/canon/mb.json`. A record made before 1945 is a compilation of 78s, and every list names another reissue. It counts by its leader's whole name (`pre:<leader>`, band words dropped), and Marco picks the reissue. A year span in a title dates the record by its last year, so Parker's Savoy and Dial sides (1944–48) are not pre-bebop. A later compilation by a pre-bebop leader joins that leader. A held record keeps the `mbid` that `records.yaml` pins: the search alone took Al Hirt's *Live at Carnegie Hall* for *Jazz at Massey Hall*.
- `count` merges rows by release group, adds the records of `records.yaml`, then joins a box set to the album it holds (same leader, same title once box words such as "complete" and "sessions" go). It scores one point per list with the two families weighted equally. It then applies Marco's rules: the deny list; no pop or jazz-rock fusion by MusicBrainz tags from 1966 on (earlier pop tags are noise, such as "pop" on Sarah Vaughan's 1954 record; electric Miles to 1975 stays on its count); at most 8 records before 1945; a vocal record only in the top 20 (by tag, or by a singer in `VOCALISTS`); at most 4 records per leader, by the leader's whole name. The held records always stay and count toward the caps. Each record gets a style (the first MusicBrainz genre in `STYLE_TAGS`), a literature mark (how many stored books name both the title and the leader's surname) and the library folder that holds its audio.
- `table` prints the table for Marco. `write` turns his picks (`content/canon-picks.yaml`, kept in git: they are his choices, not list text) into `content/canon.yaml` (`id`, `artist`, `title`, `year`, `mbid`, `lists`, `by_hand`, `held`) and `content/canon-wanted.txt`: the records with no audio in the library, one line each, `Artist - Album<TAB>release group id`, the form kay's wanted list takes. Nothing writes to kay.
- A pick is a count key; or a key with overrides (`title`, `year`, `mbid` of the chosen reissue or of the original album when the search took a compilation, and `also`: other keys whose lists join it); or a record added by hand (`artist`, `title`, `year`, `mbid`). The MusicBrainz search sometimes prefers a compilation of the same name over the album (*Milestones*, *Free Jazz*); check the `mbid` of a pick before `write`.
- Nothing in the app reads the canon yet.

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

`uv run python -m trane.analyze --store` packs the analysis of every track of the store of the new version that has none (trane-a97): every audio file of each record folder. The beats come from the evidence cache; the `curves` stage takes about 25 s for a track of three minutes. On 2026-12-17 all 323 tracks have an analysis file.

## Evidence

The model cannot hear. It reads evidence that code extracts from the audio. `docs/listening-review.md` measures each method.

`uv run python -m trane.evidence [<album>[/<track>] ...] [--stages a,b] [--force] [--store] [--jobs N]` runs the stale stages of each selected content track. No selector means every track. `--store` selects from the store of the new version instead: every audio file of every record, by `<record>/<slug>` (323 tracks against 177 content tracks on 2026-12-16). A track that the legacy content annotates keeps its form spans there. `--jobs` runs that many tracks at a time; use it for `hearing`, which waits on the network. One track that fails does not end the batch. It is a batch job; no request ever runs a stage.

| Stage | Needs | Output | Time per track |
|---|---|---|---|
| `stems` | | Six parts from one mix: six mono Opus files (40 kbit/s) under `stems/`: drums, bass, piano, guitar, vocals, other. The WAV is deleted. The separator is BS-RoFormer SW, made on the machine with the graphics card, or the one that `TRANE_SEPARATOR` names (see The separator). Version 2 since trane-a87: ffmpeg decodes the audio once, before the separator reads it | About 10 s to take in stems from that machine; 100 to 200 s with Demucs on the processor |
| `beats` | | beat_this beats and downbeats, `tempo`, `meter`. A file that its reader cannot decode (an mp3 with a damaged frame) goes through ffmpeg first | 8 to 18 s |
| `curves` | | The librosa curves of the analysis, plus librosa's own beats as a fallback | 15 to 35 s |
| `lanes` | `stems` | Activity 0..1 per family (`horn` = other + vocals + guitar, `piano`, `bass`, `drums`) in 0.5 s steps, and `leader`: a hint, not a label. `source` names the separator of the stems: `demucs`, or `bs-roformer-sw` | 2 to 6 s |
| `notes` | `stems` | basic-pitch on other + vocals, one line in horn range. `approximate: true` | about 10 s |
| `truth` | | Dataset truth from `bench/truth/` when `bench/tracks.yaml` names this audio file, with `solo_notes`: the WJazzD solo transcriptions, aligned to our audio. `covered: false` otherwise. Version 2 since trane-a12 | instant |
| `phase` | `beats` | Bar-1 candidates for each chorus span with a chart of one chord per bar (`trane/evidence/phase.py`). When the span's beats per bar equals the tracked meter, the bar grid is the tracked downbeats and the chart picks only which downbeat is bar 1. Span edits do not make it stale: re-run with `--stages phase --force` | a few s |

| `hearing` | | The section map of a hearing model (`trane/evidence/hearing.py`): `{hearer, effort, prompt, duration, instruments, sections}`. **Paid:** one model call per track, 0.007 to 0.011 USD per minute of audio | 10 to 60 s, on the network |
| `features` | `stems`, `beats`; wants `hearing`, `notes` | The measured features (`trane/evidence/features.py`): `{duration, separator, sr, measures}`. Only the measures that the bench proved | 20 to 60 s |
| `embed` | `stems` | One embedding of the mix and one of each family of stems (`_ml.embed`): `{model, hub, parts}` | 5 to 30 s with a graphics card |

- Output: `data/evidence/<album>/<track>/<stage>.json`. `manifest.json` records each stage's version, run time, run stamp and the stamps of its inputs.
- A stage **needs** its inputs: they run first. A stage **wants** an input that it reads when it is there. A stage never runs because another one wants it, but the one that wants it goes stale when it runs. So `features` runs without a section map, and runs again after `hearing`.
- A **paid** stage costs money per run. It runs only when `--stages` names it: never as an input, never in a run of every stage. `hearing` is the one paid stage. It needs `TRANE_HEARING_BUDGET_USD`: with no budget it makes no call. Every call writes one line in `data/evidence/hearing-ledger.jsonl` (tokens in, tokens out, USD), and no call starts once that ledger holds the budget (`core.Stop` ends the batch).
- A stage re-runs when its output is missing, its version changed, or an input re-ran. Bump a stage's version in `stages.py` when its output changes.
- `stems`, `beats`, `notes` and `embed` run in a separate ML venv (Python 3.12, torch), as a subprocess of `trane/evidence/_ml.py`. The server's own environment stays light.
  - Path: `TRANE_ML_PYTHON`, default `~/.local/share/trane/ml/bin/python`. It sits outside the checkout, so every worktree and the live checkout share it.
  - Setup: the header of `trane/evidence/requirements-ml.txt`. About 6 GB.
  - Without it, a heavy stage raises `MLUnavailable`. `analyze.py` then falls back to librosa beats.
- Stems are derived audio. They stay under `data/evidence/`, never in the music library.

**The separator.** `docs/listening-review.md`, "Separator bench", compares the candidates. Two run in the stage; both give the same six parts, so the stages after `stems` do not change.

| `TRANE_SEPARATOR` | What | Where it runs |
|---|---|---|
| `bs-roformer-sw` (default since trane-a87) | BS-RoFormer SW through `python-audio-separator` | It needs a graphics card. On ayler it runs 6.6 times faster than the music plays; on 16 processor cores 6.4 times slower |
| `htdemucs_6s` | Demucs, six stems: the separator until trane-a87, and the fallback | At home on the processor: about 3.5 times faster than the music plays |

- **The default needs the other machine.** The ML venv at home does not hold BS-RoFormer. With no stems from the machine with the graphics card, the stage stops with a message that names the two ways on: `TRANE_STEMS_FROM`, or `TRANE_SEPARATOR=htdemucs_6s`. It never changes the separator by itself. `stems.json` records the separator of each track as `model`.

- **Stems from another machine.** `TRANE_STEMS_FROM=<folder>` makes the stage take the stems of a track from `<folder>/<record>/<slug>/` when they are there, instead of separating. `bench/candidates/stems.py --separator <name> --device cuda --tracks <list>` makes that folder on the machine with the graphics card; its `run.json` names the separator, and `stems.json` records it as `model`.
- **One decode.** Before version 2 Demucs read an mp3 by itself. It does not skip the delay of the mp3 encoder, so its stems came 1,105 samples (25 ms) after the audio that librosa and a browser decode. The lanes have a step of 0.5 s and did not show it; the notes of the `notes` stage were 25 ms late. Since version 2 ffmpeg decodes once and every separator reads that WAV.

**The section map** (`hearing`). One call to the hearing reader of the reader bench (Gemini 4 Carbon at low reasoning) with the whole track as 64 kb/s mono mp3. The prompt names no record, no tune and no player; it gives the instrument list only (`hearing.track_instruments`: the credits of the track in the store, and the credits of its record that name no track). `sections` is a list of `{start, kind, lead, change, what}`: `kind` is one of intro, theme, solo, collective, trade, interlude, ending; `lead` is an instrument of the list, or `band`; `change` holds any of lead, theme, entry, exit, density, loudness; `what` is one or two plain sentences. The map says nothing about the bass, the drums or the beat: no reader is proven there. `trane.v2.write.write_record(pack, hearing={slug: {"sections": [...]}})` reads this shape. `PROMPTS` holds the prompt by version; a new prompt is a new stage version, and every track is paid again.

**The measured features** (`features`). A measure is `{value, curve, n, method, source}`: one number for the track, a curve with one point per 20 s (null where a window has no value), the count behind the value, and what measured it from what. A value that cannot be measured is null with `absent`, the reason in plain words ("no beat", "the cymbal strokes make no steady pattern"). It is never zero. `features.ABOUT` lists the measures that ship; `docs/listening-review.md`, "Measured features", holds the proof of each, and a measure that failed its bench is not in the stage.

| Measure | What it says | Reads |
|---|---|---|
| `beat_level` | 1, or 2 when the tracked beats were doubled: the tracker follows some fast swing tunes at half their tempo | the mix, the beats |
| `tempo` | Beats per minute at the quarter note. Absent on a track with no tempo | the beats |
| `tempo_spread`, `grid_share` | How far the tempo moves inside the track (cut at 1: no tempo); the share of the track inside runs of 16 steady beats. A free track is near 1 and near 0 | the beats |
| `swing_ratio` | The long part over the short part of the cymbal eighth notes: 1 is even, 2 a triplet feel, 3 a dotted feel | the mix above 5 kHz, the beats |
| `density.piano`, `density.drums` | Onsets per beat where the part sounds. They rank tracks; they find about 70 % of the notes | the piano stem, the drum stem |
| `rate.piano`, `rate.drums` | The same per second. They need no beat, so a free track has them | the stems |
| `bass_out`, `bass_move`, `bass_hold`, `bass_walk`, `bass_pedal`, `states` | Where the bass lays out; the share of beats with a new pitch; the share of beats on one pitch class; the share of the track in a walk and on a pedal; the timeline of states | the bass stem |
| `harmony_rate` | Triad changes per four beats: a modal tune is near 0.25, a tune with two chords a bar near 0.7. A value only, no curve: it ranks tracks and is no chord count | the piano and bass stems |
| `lead_share` | `shares`: the share of the track that each instrument leads, and `band` | the section map |

The measures work on the beats of the `beats` stage brought to one level first (`features.one_level`, `features.beat_level`). They never use the tracked bar length: no reader gives it off 4/4. The tracker gives beats on a free track too. `features.no_tempo` tells, with one of two reasons. Under 60 % of steady beats: "no steady beat" (a free track). A tempo that moves by more than half inside the track: "no one tempo: the tempo changes inside the track" when 35 % of the track or more sits in long steady runs (a suite, a ballad that the tracker follows at two levels), else "no steady beat" too. Every measure per beat (the swing ratio, the densities, the bass facts, the harmony rate) is then absent with that reason. `grid_share` and `tempo_spread` always have a value: they say how free the beat is.

**The embeddings** (`embed`). An embedding is a list of numbers that a neural network computes from audio; two recordings with close lists sound alike to that network. `parts` holds `mix`, `horn`, `piano`, `bass` and `drums`, each `{vector, windows, of}`: the mean over the windows of 30 s that sound. A family that is silent on the whole track has a null vector. The model is `features.EMBEDDER` (`TRANE_EMBEDDER` names another one of `_ml.EMBEDDERS`); the weights come from the model hub at the first run and never enter the repo.

**Into the store.** `uv run python -m trane.v2.features load [<record> ...]` (`trane/v2/features.py`) copies the three stage files of every track into the `features` table of the new version: one row per measure (`value` null and `data.absent` when it cannot be measured), `lead_share.<instrument>` rows, one `sections` row with the whole map, and `embed.<part>` rows with the vector in `data`. A load updates a row in place, so a `feature:<id>` reference stays good; it never deletes, and it lists the rows whose measure left the stage. `spread(conn, record)` gives, per measure, the mean, the standard deviation and the lowest and the highest track of a record: a record keeps the spread of its tracks, not only a mean. `uv run python -m trane.v2.features spread [<record> ...]` prints it.

`uv run python -m trane.listen <album>/<track> [--from s] [--to s] [--sheet] [--window s]` reads the evidence; it runs no stage.

- The digest: one row per bar of each grid span (`listen.span_bars`), and 2 s rows elsewhere, labelled with the span kind (`break`, `free`, `rubato`) or `-`. The header lists the spans. Columns: time, bar as `c<chorus>.<bar>` (`v.<bar>` in a vamp), counted from each span's anchor, the leader hint, the active families (above 0.5), energy, pulse, local tempo, horn notes (count and range), and marks: `S:` content section starts, `D:` dataset chorus starts and sections. The header names each source and its limits.
- `--sheet` writes one PNG per window to `sheets/`: spectrogram to 4 kHz with horn notes and the bass-stem pitch, one lane per family, beat lines, downbeat lines, and bar 1 of each chorus. It prints the paths. The model opens them as images.
- Bars use the same rule as `barStarts()` and `spanBars()` in `app/src/app/core/viz.ts` (`listen.bar_starts`, `listen.span_bars`).

`uv run python -m trane.spans <album>/<track> [--propose]` proposes form spans without an ear. It prints YAML and writes nothing.

- Without `--propose`: an anchor per grid span in content. The first source that has one wins: a dataset chorus start or JAAH section start from 3 s before the span start to its end (chorus spans only), then the span's `phase` candidate, then the nearest tracked downbeat. It warns when `phase` ran on other span starts. An anchor before the span start moves the start back to it.
- `--propose`: one chorus span per section start, ids `form` and `form-<section>`. The author merges spans the form runs through and marks breaks, vamps and free time.

## Frontend

`app/` is an Angular 22 workspace: standalone components, signals, no zone, hash routing (`withHashLocation`), TypeScript. Node 24 and npm 11. `npm ci && npm run build` writes `app/dist/browser/`; the server serves it at `/`. `npm test` runs the Vitest specs. `app/node_modules`, `app/dist` and `app/.angular` are not in git.

Templates drop whitespace-only text between elements and blocks (`preserveWhitespaces` is off). A visible space before a tag is therefore an interpolation: `{{ ' ' }}<span>`, not ` <span>`. A space inside text with an interpolation survives: `{{ a }} <span>` is safe.

| Path (under `app/src/app/`) | Role |
|---|---|
| `app.ts`, `app.config.ts`, `app.routes.ts` | The shell: the player bar, the routed view, the tooltip, the Ask button. Document-level clicks on rendered content: a time link (`[data-play]`) plays in place, a note marker (`[data-fn]`) scrolls in place, a glossary term (`dfn[data-term]`) shows the tip or opens the concept pane. The app initializer loads the library before the first route, then restores the player. Routes: `#/` (the landing with the two doors, trane-a97), `#/stops` and `#/stops/<id>` (the page), `#/v2` (the home of the new version: the search and the map) and `#/v2/record/<id>[/<track>]` (see The new version, The screens), `#/threads` and `#/threads/<id>` (the Threads tab), `#/album/<id>` and `#/album/<id>/<track>?t=<s>` (the album page: one route through `albumMatcher`, so a scroll that names a track keeps the component); `#/board` redirects through a component that loads first (`page/board-redirect.ts`); `#/stop/<id>`, `#/stop/<id>/theory`, `#/pair/<id>`, `#/concept/<id>` and `#/thread/<id>` redirect into the page or the tab with the matching pane (`redirectTo`); any other path goes to `#/`. Route params and the queries bind to component inputs. The router does not scroll: `RouteService` scrolls the window to the top on every route change except on the page, the Threads tab, the album page and the record page of the new version (`/v2/record`), which keep their own scroll |
| `core/types.ts` | The shapes the bundle and the live API serve: `Timeline`, `Stop`, `Album`, `ConceptUses`, `Library` (with `covers`), `TextPane`, `Analysis`, `Evidence`, `MarkKind`, `Marks` |
| `core/data.service.ts` | The library (a signal, set before the first route), the timeline, stops, records (albums), concepts and texts from `/content/`, the analysis and the evidence from `/api/`, cached as promises (a missing evidence is `null`). `coverUrl(record, width)` and `coverSet(record)` read the library's `covers` map, with `/api/cover/<id>` as the fallback. Edit-mode saves, debounced per item; a save drops the album and every stop from the cache |
| `core/player.service.ts` | The one player. See below |
| `core/viz.ts` | Pure maths, tested: `vizLayout`, the tempo curve, bar starts per span (`barStarts`, `spanBars`, `spanAt`, `gridPos`, `chorusLines`, `choruses`), and the SVG geometry of the strip (wave columns and paths, lane paths, tempo and pulse paths) |
| `core/roll.ts` | Pure maths of the note lane, tested: the pitch range, the motifs and their captions |
| `core/md.ts` | Light markdown, time links, note markers and the glossary pass, as functions on strings. Tested |
| `core/glossary.service.ts`, `sheet.service.ts`, `ask.service.ts`, `prefs.service.ts`, `route.service.ts` | The glossary matcher and the tooltip state; `SheetService`, which opens a concept or Ask as a pane (the name stays from the bottom sheet, gone in trane-a64); Ask's screen context and suggestions; the Listen blind and Edit toggles; the current URL as a signal |
| `shared/strip.ts` | `ListeningStripComponent`: one SVG (section strip, waveform, note markers, lanes, tempo lane or pulse curve, playhead) with the touch handling (scrub, tap a marker, double-tap or pinch to zoom). Every input is a signal; the SVG follows by binding, there is no draw loop. A pairing card passes a fixed `range` and no tempo |
| `shared/roll.ts` | `NoteRollComponent`: the piano roll as SVG, drag to scrub |
| `shared/form-panel.ts` | The form panel: the span that holds the playhead, its grid lit at the bar and beat, Edit mode's anchor and beats per bar |
| `shared/cover.ts` | `CoverDirective` (`<img [appCover]="id" [size]="84">`): `src`, `srcset` (the bundle's 160, 320 and 640) and `sizes` from the library's covers map; the live route when the record has no bundled cover. `size` is the drawn CSS width, or a `sizes` string with media queries (a record node's cover: 96 px) |
| `shared/at.ts`, `shared/labels.ts` | Pure, tested (`labels.spec.ts`): `atOf` and `splitAt` (a pane link's `<record>` or `<record>:<track>`), `shortCite` ("Gioia 2011" from a citation), `gapLabel` ("11 years later") |
| `shared/bar.ts`, `tip.ts`, `ask.ts`, `nudge.ts`, `chips.ts`, `md.ts`, `icon.ts` | The sticky bar; the tooltip; Ask more and its button (it floats `--band-h` above the bottom); the nudge bar; chips, "hear it", the listened toggle (`app-listened`) and the listened ✓ (`app-done`); the markdown host (`<app-md>`) and the `inline`, `gloss` and `fmt` pipes; the icon, which fills with its parent's `color` (its sizes are global rules in `styles.css`, since a parent's scoped styles never reach its template) |
| `views/album.ts`, `views/album-pure.ts` | `AlbumComponent` at `#/album/<id>` and `#/album/<id>/<track>`: the rail, the head, the tab strip, the open tab (the intro or one `TrackSectionComponent`), the VERBATIM band, the panel; the tab the URL names, the landing, the follow of the player, the swipes. `album-pure.ts`, tested: `albumMatcher`, `albumUrl`, `openTab`, `stepTab`, `swipeDir`, `beltOrder`. See "The album page" |
| `views/album-tabs.ts`, `views/album-intro.ts` | `AlbumTabsComponent`: the tab strip. `AlbumIntroComponent`: the Intro tab. See "The album page" |
| `views/track-section.ts` | `TrackSectionComponent`: one track whole, the track page's code until trane-a64. Its notes come with the album; it exists only while its tab is open; its analysis and evidence load in a `resource` when it is created (the album page fetched them ahead). Per-frame state is computed from the player's `time` signal. See "A track section" |
| `views/verbatim-band.ts` | `VerbatimBandComponent`: the VERBATIM band. See "The album page" |
| `page/page.ts` | `PageComponent` at `#/stops` and `#/stops/<id>` (also at `#/` until trane-a97; the brand in each legacy head now links to `#/`, the two doors): the rail, the head (the brand, the tab bar, the manifesto's lead from `landing.json`, the progress, "Read the intro →", "About Trane →"), the era headers, one `StopBlockComponent` per classic, the mounted `PanelComponent` beside the page, the scroll that names the URL, the taps. See "The page" below |
| `page/rail.ts`, `page/tabs.ts` | `RailComponent`: the navigator; a sticky column from 900 px (the overall %, the stops, the threads, the albums, each group heading with its tally; the tab in view open, the others headings that switch the tab), one sticky line with a jump sheet below. A stop row on the page calls `PageService.goTo` so the panes stay; every other row is a link. `TabsComponent`: Stops \| Threads \| Albums \| About under the brand. See "The rail and the Threads tab" |
| `page/albums.ts` | `AlbumsComponent` at `#/albums?p=<panes>` (trane-a71): the rail, the short head, every record from `timeline.json` in recording order with the era headers (`albumItems` in `page/pure.ts`), one row each (cover, year, artist, title with the listened ✓, the stop line, the Listened toggle), the panel. See "The Albums tab" |
| `page/about.ts`, `page/about-pictures.ts`, `page/manifesto-pictures.ts` | `AboutComponent` at `#/about?p=<panes>` (trane-a84): the rail, the short head, the manifesto with its four pictures, the annotation steps, the panel. `AboutPicComponent` (`app-about-pic`): one step's picture. `manifesto-pictures.ts`: the four manifesto pictures. See "The About tab" |
| `page/threads.ts`, `page/thread-clips.ts` | `ThreadsComponent` at `#/threads` and `#/threads/<id>`: the rail, the short head, the six threads, one unfolded to `ThreadClipsComponent` (the clip cards with the album cover, the player's `thread:<id>:<i>` keys, "In the stops →"), the panel. The thread pane renders the same `ThreadClipsComponent` |
| `page/stop-block.ts`, `page/stop-card.ts` | `StopBlockComponent`: one stop as a block, from its `Stop` and the timeline passed down. `StopCardComponent`: one record as a slim card (trane-a73): the cover (`a.cover-link`), the label and year, the title (`h3 a.title`), the artist, the featured track in a `details.listen` fold, and "Album page →" (`a.more.album`); all three links are `#/album/<album>`. `small` is a further answer: a smaller head and the relation line. A record with no album has a plain cover and title and the off-drive line |
| `page/board-redirect.ts` | `BoardRedirectComponent` at `#/board`: loads the timeline, then replaces the entry with what `boardTarget` (pure, tested) makes of the old query. See "The page". `redirectTo` cannot wait for a load |
| `page/page.service.ts` | `PageService`: `current` (the classic whose block is in view, null at the head) and `goTo(id)` (a request the page answers with a scroll and a pushed URL). Ask more reads `current`; the rail reads it and calls `goTo` |
| `core/marks.service.ts` | `MarksService`: who is logged in and the user's listened marks, from `/api/me` once per load; `has(kind, id)`, `toggle(kind, id)` (shown at once, sent, replaced by the server's answer, put back on a failure). See Listened marks |
| `shared/progress.ts` | `ProgressComponent` (`app-progress`): the line at the head of each tab, "3 of 12 stops listened · 25% of Trane"; `useProgress()`, the progress from the signals the app holds |
| `page/pure.ts` | Pure, tested: `pageItems` (the classics in timeline order with an era header before the first stop of each era; an era with no stop is a header alone), `albumOrder` (every record by `recorded_on`, an undated one after the dated ones of its year, ties stable), `albumItems` (`albumOrder` with the era headers), `albumNeighbours` (the previous and next album page in `albumOrder`), `stopOf` (the classic a record belongs to), `currentBlock` (the block for a viewport point; the album page uses it for its sections), `pageUrl` (it always writes an old `open` away), `markTargets`, `threadTally`, `progress`, `share` (Listened marks), `fmtDay`, `noteWindow` (the window one lit note spans on the manifesto strip: from 8 s before the note to the next authored note), `aboutWindows` (the moments the About pictures show, around the track's first dataset solo) |
| `panel/sync.ts` | `syncPanes(p)`: the two effects that keep `PanelService.stack` and the host route's `p` query in step, both ways, with `wrote()` for a stack the host wrote together with something else. The page, the Threads tab and the album page each call it once; an effect dies with its component |
| `panel/panel.service.ts` | `PanelService`: the pane stack and its codec (`p=concept:vamp,excerpt:kind-of-blue:evans-sowhat-form`; the id may hold a colon, so only the first one splits; an unknown kind, the old `stop:` and `theory:`, is dropped), `KIND_LABEL`, the labels the panes report, `places` (the scroll of each pane seen in the tab, `Places`), the dock width, the phone sheet's half or full |
| `panel/panel.ts` | `PanelComponent`: the dock on a desktop (resizable by its left edge), the bottom sheet on a phone (full or half by its grip), the back and close buttons, the top pane. See The focus panel |
| `v2/` | The screens of the new version (trane-a97): see The new version, The screens |
| `panel/excerpt-pane.ts`, `concept-pane.ts`, `thread-pane.ts`, `pair-pane.ts`, `text-pane.ts`, `ask-pane.ts` | One component per pane kind. `excerpt-pane.ts` also holds `ExcerptListComponent`, the one-line list that opens an excerpt. `thread-pane.ts` is a head, "On the Threads tab →" and the shared `ThreadClipsComponent` |

Rendered markdown reaches the DOM through `[innerHTML]`. Its rules (`.md`, `.at-play`, `dfn.term`, `.hear`) and the shared blocks are global in `app/src/styles.css`, with the colour tokens (light and dark). A rule that belongs to one component sits in that component. The two faces, Oswald and Newsreader, are self-hosted: variable WOFF2 files in `app/src/assets/fonts/` (the Latin and Latin Extended subsets Google serves, with their OFL licences), declared with `@font-face` and `font-display: swap` at the top of `styles.css`; the builder emits them hashed under `media/`. Nothing loads from Google.

### The page

`#/`, `#/stops` and `#/stops/<id>?p=<panes>` (`page/page.ts`). The page is the one surface (trane-p5); `#/` and `#/stops` are the same route.

- Data: `landing.json` (the lead), `timeline.json` and the twelve `stop/<id>.json` load in one `Promise.all` on entry; the page renders whole, so a scroll to a block is exact. The blocks take their data as inputs and fetch nothing.
- Layout: the document scrolls. On a desktop the host is a grid of the rail (168 px from 900 px of window width; below that one 44 px line over the page, `--rail-h`), the page column (at most 1100 px) and the panel, which is sticky under the player bar at the viewport's height; `--panel-w` is the dock's width. On a phone (`max-width: 679px`) the panel's own rule makes it the fixed bottom sheet and the page does not move under it. A block is a container (`container-type: inline-size`): the classic and the cousin cards are two columns above 720 px of block width and one column under it (the dock open on a laptop, a phone), A over B with the gap line between.
- The head: the brand, the tab bar, the manifesto's lead, the progress line, then `.links`: "Read the intro →" and "About Trane →" (`a[href="#/about"]`). The manifesto's four sections and their pictures moved to the About tab (trane-a84); the fold of trane-a67 is gone. "Read the intro →" (`data-pane="text:intro"`): the intro essay stays and is read from the pane (post-ramble op1 A). An era header (`button.era`, `data-pane="text:<era>"`) stands before the first stop of each era; an era with no stop is a header alone. Its right end says what a tap does: `.cta` "Read the era →" (`.long`), "Read →" (`.short`) under 680 px (trane-a68).
- The block has no "What was written" (trane-a73; it was a fold since trane-a68, a `theory:` pane before). The essay stays in the content and in the stop file, and shows nowhere. Old links: one effect drops an `?open=` and any `theory:<id>` from `p` in a single replaced navigation; `#/stop/<id>/theory` redirects to `#/stops/<id>`. One navigation for both, or the `open` drop (a merge from the old URL) put the `theory:` entry back.
- The two clips under the question are always shown (trane-a77): `.q0 div.listen`, a plain "Listen: A and B" label over `.q-clips`, with no fold and no toggle. The fold of trane-a73 (op1) is gone there. Each card's featured track keeps its own `details.listen`, closed on load. That fold binds `[open]` to the user's last toggle or-ed with "its clip or track is loaded", so a playing clip never hides its button, and the user can still close it. `panel/sync.ts` replaces the entry, not pushes one, when the URL's `p` differs from the stack only by entries the codec drops.
- Scroll and URL: on every scroll (one read per animation frame) `currentBlock` picks the block that holds the point a third down the viewport, else the nearest top; above the first block the head is in view and the URL is bare. `PageService.current` and the `.block.current` class follow; the URL follows with a replaced entry; the document title names the classic. A navigation to `#/stops/<id>` (a link, back, a pushed entry) scrolls to the block: instant on entry, smooth within the page (`afterRenderEffect`, so the blocks are there). The ids the page wrote itself are kept in a set until the router answers, so its own writes never scroll it; a fast scroll writes several before the first answers, and the last one clears the rest.
- The place is kept: the page column changes width when the panel opens, closes or is resized, and everything above the current block reflows; a `ResizeObserver` on the page column puts the current block's top back where the last scroll left it.
- An old `?open=` (the unfold of trane-a56, gone since trane-a64): an effect drops it from the URL with a replaced entry; `pageUrl` writes it away too.
- Taps: one click handler reads `data-pane` (push a pane), `data-pop` (pop to a pane) and `data-go` (`<record>` or `<record>:<track>`, the vocabulary of the pane links, `shared/at.ts`): `stopOf` resolves the record to its classic and `go(id)` pushes `#/stops/<id>` and scrolls there. A plain link is left to the browser, except `a[data-go]` ("In the stops →" on a thread card): the handler takes it so the pane stays. On the Threads tab the same link navigates to the page. A return in a block is a `data-go` on the earlier classic (op3 A). "On threads" is a link to `#/threads/<id>`.
- Ask more: `AskService.screen()` on `/stops` is the top pane with a subject, else `{route: 'stop', stop: PageService.current}`; null at the head, so the button hides there. `SheetService` sends concepts and Ask to the panel on every route.
- The old routes (trane-a58): `boardTarget` (`page/board-redirect.ts`, pure, tested) turns a board query into the page or the tab. `at=<record>` or `<record>:<track>` is the block of the record's stop (`stopOf`); `at=thread:<id>` the thread on its tab; an era id or `intro` the page with that text pane first; no `at` the page. `p` carries over without the `stop:` panes the board had; `open`, `k` and `on` drop. `#/stop/<id>`, `#/pair/<id>` and `#/concept/<id>` need no data and redirect in the route table.

### The rail and the Threads tab

- `RailComponent` (`page/rail.ts`) is mounted by the page, the Threads tab, the Albums tab and the album page with `tab` and `current` as inputs; the album page passes `tab` "albums", its record as `current`, and `here` false. The Albums group lists every record in `albumOrder`; a record without an album is a `span.off` row, not a link. It reads the timeline and the library from the data service's signals and the marks from `MarksService`. From 900 px it is a sticky column (`position: sticky` under the bar, scrolling on its own); below, a sticky 44 px line whose tap toggles the lists as a fixed sheet under it. A stop row on the page is taken by the rail's click handler (`PageService.goTo`, the panes kept); the other rows and the closed group's heading are plain links. A router event closes the sheet.
- `ThreadsComponent` (`page/threads.ts`) at `#/threads` and `#/threads/<id>?p=<panes>` loads the library, the timeline and `landing.json` (the thread line of the manifesto) in one `Promise.all`. One row per thread; the row whose id is in the URL mounts `ThreadClipsComponent`, which chains the clips on the one player with the keys `thread:<id>:<i>` (the thread pane uses the same keys). The row scrolls into view on a navigation (`afterRenderEffect`; instant on entry). The pane stack syncs through `panel/sync.ts` as on the page; `SheetService` and `RouteService` treat `/threads` like `/stops` (panes, the scroll kept).
- A clip card (trane-a70) carries the album cover (`CoverDirective` on `album.record || album.id`, lazy, `sizes` 64 px or 48 px under 680 px). `a.cover` and `.rec a.album` link to `#/album/<album>`; `a.src` (the track line) links to `#/album/<album>/<track>?t=<start>`. They are plain links on every route: the page's click handler lets an `a` without `data-go` navigate. A tap on the cover never plays; `.tbtn` plays.
- "In the stops →" on a clip card is `a[href="#/stops/<classic>"][data-go="<record>"]`, the classic from `stopOf`; a record not on the timeline gets no link. On the tab the link navigates; on the page the page's click handler takes the `data-go` and keeps the pane.
- Ask more on `/threads`: the top pane with a subject, else `{route: 'thread', thread}` for the open thread, else null on the bare list.

### The Albums tab

- `AlbumsComponent` (`page/albums.ts`, trane-a71) at `#/albums?p=<panes>` loads `timeline.json` alone; the covers come from the library's `covers` map through `CoverDirective` (`loading="lazy"`). `albumItems` (`page/pure.ts`) puts an era header before the first record of each era; `pageItems` uses the same walk over the classics. A record's stop is the classic whose id, `cousin` or `others` holds it. The era header is a `button.era[data-pane="text:<era>"]`; the host's tap handler opens the pane, as on the page.
- `RouteService` keeps the scroll on `/albums` (a pane written to the URL does not move the list); the component scrolls to the top once, on entry.
- Ask more: the top pane with a subject; the bare list has none.

### The About tab

- `AboutComponent` (`page/about.ts`, trane-a84) at `#/about?p=<panes>` loads `landing.json`, `timeline.json` and `about.json` in one `Promise.all`, then, in a second `resource`, the one track `about.json` names: `record/<album>.json`, and that track's analysis and evidence. The steps render at once; their pictures wait for the track. A missing track shows one line in each picture.
- The manifesto: the lead and the four sections of `landing.json`, open, as cards with the pictures of `page/manifesto-pictures.ts` (`LandingPairComponent`, `LandingStripComponent`, `LandingThreadComponent`, `StopsMiniComponent`; see "The page" before trane-a84 for what each draws). A stop cover is a `data-go` button: the tab's tap handler navigates to `#/stops/<id>`.
- The steps: an `ol.steps` with a line down the left and a numbered stop per step; the words, then `AboutPicComponent` (`page/about-pictures.ts`) by step id. The pictures reuse `app-strip`, `app-roll` and `app-landing-strip`: the whole waveform; the waveform with the lanes; `range` = `aboutWindows().beats` with the tracked downbeats as `lines` and the tempo lane; a roll of the machine items alone (`item[3] == 0`) at `aboutWindows().notes`; the full note lane at `aboutWindows().truth`, the first dataset solo's start, so machine notes run up to the playhead and the dataset's after it; the digest in a `pre` (both columns from 900 px); the excerpt with "The excerpt →" (`data-pane="excerpt:<album>:<id>"`); the strip on the note, its text, its `trustLine` and a link to `#/album/<album>/<track>?t=<t>`. Each picture plays its moment on the one player.
- `RouteService` keeps the scroll on `/about`; the component scrolls to the top once, on entry. The rail shows every group as its heading and the line reads "About"; `ProgressComponent` shows nothing for `about`.
- The shell's preload script fetches `timeline.json`, `landing.json` and `about.json` for `#/about`.

### The player

- `PlayerService` owns the only `<audio>` element (in the document, hidden). No view creates `Audio`. Navigation never stops the music. Its state is signals: `album`, `track`, `a`, `t`, `clip`, `from`, `time`, `duration`, `paused`, `clickOn`, `loaded` (`<album>/<track>`). `time` moves every animation frame while the track plays, and on every seek.
- A view calls `player.play({album, track, at, clip})`. A `clip` is `{key, start, end, label}`. The player stops at `end`, or starts the next clip of a `chain([...])`. Without a clip, the full track plays. While a request still loads its track or seeks to its start, the end of the clip is not tested: the audio still plays the old place (trane-a99: a tap on an earlier clip jumped over it).
- The player runs the click track. It recomputes bar starts per span from the loaded track's form and beats. Edit mode calls `regrid()` after a change; the spans are the album's own objects, so the edit is already in them.
- When a full track ends, the next track of the album plays from 0:00. This holds on every route. After the last track, the player stops. A clip never moves on to a track.
- `nextTrack()` and `prevTrack()` move through the album. `prevTrack()` goes back to 0:00 when more than 3 s have played. A paused player stays paused on the new track.
- When the player moves on from a track by itself or by a track button, `from()` names that track (`<album>/<track>`). Any other load clears it.
- Media Session: metadata with the record cover, play, pause, seek, and previous and next track.
- Play reports (trane-a95): the first play of a full track sends `start` to `POST /api/play`, then `progress` once a minute while it plays; the end of the track, another track, a clip or a closing page sends `stop` with the position. A clip never reports. The server keeps the event only for a user mapped to a Jellyfin user (The Jellyfin link).
- `localStorage` holds the last position per track (`trane-pos`) and the last track (`trane-last`). On load, `restore()` cues the last track at its position, paused. Browsers block autoplay.
- A track section follows the player while the player holds its track, and keeps that place when the player leaves it. Otherwise it keeps its own position (from `?t=`, else the saved position), and Play loads the track there. When `from` names a track of the album page, the album page opens the tab of the track the player moved to (see "The album page").
- The pairing view plays each side as a clip. "Play A, then B" is a chain of two clips.
- The stop's question clips use the pairing's clip keys (`pair:<id>:<0|1>`), so the pairing view shows the same clip as loaded.
- A time link plays its track from its time, as a full track, not a clip.
- A request with `v2: true` names a track of the new version: `album` is the record id and `track` the slug (trane-a97). The player then reads the record from the v2 bundle (`V2DataService.asAlbum`): every track of the record in order, with no form, so no click. The signal `v2` says which version asked for the loaded track; `trane-last-v2` keeps it for `restore()`. The same audio asked for from the other version keeps playing. The audio URL, the play report and the saved positions are the same in both versions.

### The sticky bar

- Fixed at the top of every route: cover, title, artist and album (or the clip label), play and pause, time, a thin scrubber. A clip scrubs within its bounds.
- The title links to the loaded track's tab of the album page (`#/album/<album>/<track>`), or to its row of the new record page (`#/v2/record/<record>/<track>`) when the track was played from the new version. The bar shows on every route once something is loaded, the album page too.
- The bar measures its height after render and sets `--bar-h`. The body sits below it. A track section's head (`.player`) is not sticky since trane-a67; the album page's tab strip is (trane-a72).

### Light markdown

- `md()` renders paragraphs, `- ` bullet lists, `**bold**`, `*italic*`, links and notes; `<app-md [text]>` is its host. `inline()` renders one line: the same, without blocks and without notes; the `inline` pipe is its host, the `gloss` pipe adds the glossary pass to a line.
- `[label](url)` is a link that opens in a new tab. Only `http` and `https` URLs become links. Any other URL stays text.
- `[^n]` is a note marker. A block that starts with `[^n]: text` defines the note. A line in that block that is not a definition continues the note above it. `md()` removes the definition blocks and renders a numbered "Notes" list at the end of the text. Markers render as superscript numbers in order of first reference. Each referenced note has a back link (↩). A marker without a definition stays text.
- Note ids carry a prefix per `md()` call, so two texts on one page never share an id. A click on a marker or a back link scrolls in place (`app.ts`). The `#` link never reaches the router.
- `[label](#/album/<album>/<track>?t=<s>)` is a time link: a button that plays the moment (`data-play`), the time, and an arrow link to the track's tab of the album page.
- Texts in light markdown: album intros, notes, pairing texts, thread lines, concept bodies, and on the stop the relations (the canon line is in the stop file but not shown, trane-a67). Other one-line texts go through `inline()`: links and time links work there, notes do not.

### The glossary

- `md()` runs the glossary pass on each paragraph and list item. The first match of each entry's aliases per block becomes `<dfn data-term>`. Matching is case-insensitive, whole-word, longest alias first. Text inside links, note markers (`sup`), buttons, code, headings and other `dfn` is skipped.
- A concept's own pane never underlines that concept. Track summaries sit inside links and are not glossed.
- Touch: the first tap shows a tooltip (`short`, "Hear it" when the entry has a clip, "More"). A second tap on the term opens the concept pane. Mouse: hover shows the tooltip; a click opens the pane.
- "Hear it" plays the entry's clip through the player.

### The album page

`#/album/<id>` and `#/album/<id>/<track>?t=<s>&p=<panes>` (`views/album.ts`, trane-a64; tabs trane-a72). It replaced the card's unfold (trane-a56) and the track page.

- Data: `record/<id>.json` (the head, the tracks with their notes, the literature, `about`) and `timeline.json` (the stop's title, the neighbours) in one `Promise.all`; an error goes to `#/`. The title names the album. `about` is the record's history, reception, importance, links (those with a url) and the sources its three texts cite, built by `record_about` in `trane/build.py`; null for an album with no record.
- Layout: the page's grid (the rail, one column at most 960 px, the panel), the column `minmax(0, 1fr)` so nothing in it widens a phone's layout viewport; the head is one `minmax(0, 1fr)` column too (the neighbours' nowrap titles once widened a Pixel 7 to 472 px). The head: the tab bar (Albums lit), `nav.near` with the previous and the next album (`albumNeighbours` in `page/pure.ts`: the records with an album, in `albumOrder`), the back link to the stop, the cover, the artist and year, the title, `recorded`, the Listened toggle (trane-a76), the switches (`#blind`, `#click`, `#edit`; Listen blind is a `.blind` class on the column). Then `.tabs-anchor`, `app-album-tabs`, the body (`.body[role=tabpanel]`) and `app-verbatim-band` when the album has literature.
- Tabs: `openTab` (pure) reads the URL's track; one the album does not have is the intro (null), and an effect replaces the URL with the intro's. The body renders `app-album-intro` or the one `app-track-section[data-track]` of the open tab. `goTab` writes `albumUrl` with `replaceUrl`, so the pane stack stays and Back leaves the album. After a tab change, when `.tabs-anchor` is above the sticky bars, the window scrolls it back to just under them.
- The strip (`views/album-tabs.ts`, `AlbumTabsComponent`): `role=tablist`, one `a[role=tab]` per tab with its href, so a modified click opens a new browser tab; a plain click emits `pick`. `position: sticky` at `--bar-h + --rail-h`. An `afterRenderEffect` scrolls the strip, not the page, to keep the open tab in view. Arrow keys step one tab and move the focus.
- The intro (`views/album-intro.ts`, `AlbumIntroComponent`): the album's blurb, intro and personnel, the fixed markers line (`MARKERS_NOTE`, trane-a78), then `about`, then the track list (q2 A): `li[data-track]` with a play button (`player.play` at `savedPos`, or pause), the title as a link whose plain click emits `open` (the page's `goTab`), the length.
- Landing: an `afterRenderEffect` calls `land(t)` on the open section once per URL that carries `t`.
- Ahead: an effect on the open tab calls `data.analysis` and `data.evidence` for the next track (`stepTab`); the data service caches them, so the next tab's section finds them.
- The follow (q1 B): an effect on `player.loaded()` and `player.from()`. When the player moves on from a track of this album to another of it and the ending track's tab is open, `goTab` opens the new track's tab. From any other tab nothing moves; the strip's play mark shows the new track. `FOLLOW_ALWAYS` (false) is the one switch.
- Taps: `data-pane` and `data-pop` as on the page. Links navigate. `swipeDir` (pure: 60 px across at least, twice as far across as down) on `touchstart`/`touchend`: on the head it navigates to the next album (left) or the previous one (right); on the body it steps one tab. A touch that starts in `NO_SWIPE` (the strip, the roll, the form panel, the nudges, the band, form fields) is not a swipe. A move to another album keeps the component; the load reruns and the page lands at its intro, at the top. Space plays or pauses the open section; on the intro, the player when it holds a track of the album.
- Ask more: the top pane with a subject, else `{route: 'track'}` for the track in the URL (the open tab), else `{route: 'album'}`.
- VERBATIM (`views/verbatim-band.ts`): `position: sticky; bottom: 0` as the column's last child, so at the end of the page it sits after the open tab and covers nothing. One card under 900 px of window width, two above. `beltOrder` (pure) orders the album's literature: while a track of the album plays, its timed excerpts from 5 s before the playhead on, its untimed ones, its earlier ones, then the general ones (no track), then the other tracks'; otherwise the album's order. The playhead is read once per track change, not per frame. A new order starts the belt at its head. A 12 s interval steps it by the cards shown unless it holds: hover, the hold button, the band folded (`trane-verbatim-folded`), or an `excerpt:<album>:…` pane on top. Only the cards in view are in the DOM; `animate.enter` and `animate.leave` slide them (none under `prefers-reduced-motion`). A card's body is `button[data-pane="excerpt:<album>:<id>"]`; its time is a `data-play` button. A `ResizeObserver` writes the band's height to `--band-h` on the root for the Ask button.

### A track section

- A track section (`views/track-section.ts`) draws one listening strip (`ListeningStripComponent`). From the top: the section strip, the waveform with a line at bar 1 of each chorus, the note markers, the instrument lanes, and the tempo lane.
- Note markers: a triangle per authored note, solid when `checked` is true, hollow otherwise. A timed quote is a small diamond. A tap on a marker plays from that note. The note card and each form span name their source: "From the analysis · not checked", "From a dataset", "From the literature · quote verified in the source text".
- Instrument lanes: one heat row each for horn, piano, bass and drums, from `GET /api/evidence` (`lanes`). A row is dark where the family plays; values under 0.15 are blank. The span of the current note is lit behind the rows. A track without evidence has no lanes, and the legend says so.
- Note lane (`NoteRollComponent`): under the strip when the evidence has `notes`. Time runs left to right, 10 s on screen, past a fixed playhead at 35 % of the width. Pitch runs bottom to top, concert pitch, with a C label each octave. The rows cover the middle 96 % of the track's notes, at least two octaves. Bar lines come from the form panel; chorus lines are darker. Dataset notes are solid on a lighter ground; machine notes are pale. The note under the playhead is drawn in ink. A line under the lane names the source: "hand transcription (WJazzD) · <performer>", or "machine transcription · approximate". A drag moves the time.
- Motifs: every range of every `motif` is a faint band behind the notes. The current motif is the one whose range holds the playhead, else the current note's. Its bands are stronger, numbered (M for the first statement), and the band under the playhead is strongest. A line names it: "first statement", "return 3 of 8", "the return" when there is one, or "8 returns marked" between ranges.
- Tempo lane (`tempoCurve`): the local tempo of the tracked beats (6 s windows, one point per second) against the track's median tempo, the dotted middle line. Higher is faster, on a log scale. The line breaks where there is no steady beat: fewer than 3 beats in the window, or `pulse` under 0.2. A run of at least 8 s above 1.7× or under 0.6× the median is drawn in the drums colour and labelled "×2" or "½". The legend gives the median in beats a minute.
- Zoom: a double-tap, or a pinch out, zooms the strip to the chorus under the finger (bar 1 to the next bar 1, at most 120 s). Outside a chorus it shows 60 s. A zoomed strip moves on with the playhead, chorus by chorus. A second double-tap, or a pinch in, zooms out.
- The form panel counts choruses within the span that holds the playhead: "Chorus 2 of 4 · bar 3". The total is the span's bars (from `firstBar`) over the bars per chorus, rounded, so a short tag does not count. A vamp shows "Phrase n" without a total.
- Listen blind hides the section strip, the chorus lines, the note markers, the lanes, the note lane, the tempo lane, the form panel, the section name, the current note and the notes list. The waveform, the playhead, the time and the transport stay. A line says what is hidden. The click keeps its own toggle. Nothing is counted. The toggle stays on across tracks and visits (`trane-blind`).
- The transport: previous track, previous note, play, next note, next track. On the loaded track the track buttons call the player; otherwise the page scrolls to the neighbour's section.
- Before its analysis is in, a section shows its title, its transport, its notes and "Loading the waveform…" in a box of about the strip's height.
- A note of kind `literature` carries a "Written" mark in the list, "What was written" in its header, and a "Source ↗" link. Edit mode shows no nudge bar for it.
- The form panel shows the span that holds the playhead (before the first span: the first span). It swaps the grid when the span changes. Its head names the span (name and key, "Vamp · mode", or the kind), and "Chorus n · bar m" ("Phrase" in a vamp), counted from the span's anchor and `firstBar`. A `break`, `free` or `rubato` span shows a card in place of the grid. `rows` draw one line per row. The strip draws a line at bar 1 of every chorus of every span.
- Bar starts of a span begin at `anchor` and stop at the span's end. `barTimes`, when set, are the bars. When `beatsPerBar` equals the tracked `meter`, the tracked downbeats after it are the bars, each moved by the anchor's offset in beats from its nearest downbeat. So an anchor one beat after the tracked phase keeps its own phase, and the tracked bar lengths still hold. Otherwise every `beatsPerBar`-th beat after the beat closest to `anchor` starts a bar.
- The click track uses the Web Audio API. In a grid span it plays on each beat, with an accent on bar 1. In a `break` it plays the tracked beats without an accent. It is silent in `free` and `rubato` spans and before the first span. It keeps playing after the listener leaves the page.
- Edit mode moves `anchor` and `beatsPerBar` of the span that holds the playhead, and saves them under that span's id. The anchor stays inside the span. The label names `anchorBy`. No span field needs the listener's ear.
- `localStorage` also holds the Edit, Click and Listen blind toggles (`trane-edit`, `trane-click`, `trane-blind`).
- Edit mode: a nudge bar under each authored note, under each section ("Sections"), and in the form panel. A nudge writes the album's own object, bumps the section's edit counter so every computed re-reads it, calls `regrid()` on the player when it holds the track, and saves after half a second. "Saved" flashes when the server has it.

### The focus panel

Reading never happens inside a block (`docs/ux-map.md`, "The split pane"). `PanelComponent` sits in the grids of the page, the Threads tab and the album page: a second column of `--panel-w` px on a desktop, sticky under the player bar (a third of the window by default, dragged by the left edge, kept in `localStorage` as `trane-panel-w`), a fixed bottom sheet on a phone (`max-width: 679px`), full by default, half after a pull down or a tap on the grip. Only the top pane renders; the body scrolls on its own (`overscroll-behavior: contain`). Each pane comes back where it was left: `PanelService.places` keeps the body's scroll per pane (`kind:id`) for as long as the tab is open, so back, the browser's back and the same pane opened again after a close all return to its place; a pane not seen yet starts at the top. Panes load their data after they render, so the panel sets the place on each frame until the body is tall enough, for at most 2 s; a wheel, a touch, a pointer or a key ends the wait. A reload starts every pane at the top. The head shows "‹ <pane below>" and "×" (clear).

- Each pane is one component with an `id` input, loads from `DataService` and names itself with `panel.setLabel()` once its data is in; the back button reads those labels, with the kind (`KIND_LABEL`) as the fallback.
- `theory:<id>`: removed in trane-a68 (see "The page"). Before: the eyebrow "What was written · <classic> and <cousin>", the heading "The essay", the essay with its `essay_refs`, then `.verbatim a[href="#/album/<album>"]` for each album of the stop with literature (op4 A).
- `excerpt:<album>:<excerpt>`: the album line, the `why`, the quote, the citation and link out, a `data-play` button when the excerpt has a time, `a.more[href="#/album/<album>/<track>?t=<s>"]` "<track> on the album page →" when it names a track, the concept chips.
- `concept:<id>`: the concept pane; its threads and pairings are panes, "In the music" groups the notes by album with the album line its album page (`a.uses-album[href="#/album/<album>"]`), the excerpts are an `ExcerptListComponent` without an album (each line names its own).
- `thread:<id>` and `pair:<id>`: the thread's cards (shared with the Threads tab) and the pairing's two sides; a side's record line is `a.src[href="#/album/<album>/<track>"]`.
- `text:<id>`: the era or the intro, with places, people and sources.
- `ask`: `AskComponent` with the context from `AskService.screen()`: on the page, the top pane with a subject (concept, thread, an excerpt's or a pairing's album), else the block in view (`PageService.current`); on the Threads tab, else the open thread; on the album page, else the track in view or the album. The server receives the same routes as before; no server change.
- `tag:<type>:<slug>`: a tag of the new version (trane-a97, `v2/tag-pane.ts`; The new version, The screens).
- `SheetService` routes `openConcept` and `openAsk` to the panel on every route; the bottom sheet is gone (trane-a64). On a page of the new version `openConcept` opens the tag of the term (`tag:term:<id>`; the two legacy concepts that name a style open their style tag), so a glossary term stays inside the new version.

## The new version

The new version (trane-a90 and the plan trane-p9) sits beside the legacy one and changes none of it. In the legacy version a session writes YAML in `content/`. In the new version a job writes the content when a record is ingested from the app, with no session present. So its content is generated data: one SQLite store, compiled into its own bundle. The working names: the Python package `trane/v2/`, the data folder `data/v2/` (gitignored), the bundle folder `data/build-v2/` (gitignored, served at `/content/v2/`), the app routes `#/v2/…`.

The v2 bundle is a sibling of `data/build/`, not a folder inside it: the legacy build replaces all of `data/build/` with one rename, and the server rebuilds it by itself when a content YAML moves.

### The store

`data/v2/trane.sqlite`, `trane/v2/store.py`. WAL mode. One writer at a time: `store.writer()` takes an exclusive `flock` on `data/v2/trane.lock`, applies the missing migrations and opens one immediate transaction; it commits on a clean exit and rolls back on an exception. `store.reader()` opens the file read only and never waits. The schema grows by numbered migrations in `store.MIGRATIONS`; `PRAGMA user_version` holds the number. `uv run python -m trane.v2.store migrate` creates or migrates the store.

| Table | One row is |
|---|---|
| `records` | A record: `id` (a slug), `title`, `artist`, `year` (the recording year), `recorded` (free text), `recorded_on` (first session, `YYYY-MM-DD`), `label`, `folder` (on the shelf), `jellyfin_id`, `mb_release_group`, `mb_release`, `mb_note` (how the release was matched, or why not), `featured` (a track id), `seed` (the words that brought the record in), `came_from` (`legacy` or `ingest:<job>`) |
| `tracks` | A track: `id` = `<record>/<slug>`, `disc`, `position`, `title`, `duration`, `file` (inside the record folder), `jellyfin_id`, `mb_recording`. Every audio file on the shelf, not only the annotated ones |
| `track_works` | A MusicBrainz work that a track performs. The work id, not the title, says that two tracks play one tune: Coltrane's "Saturn" and Sun Ra's "Saturn" are two works |
| `work_credits` | Who wrote a work: `mb_work`, a person `tag` (with its MusicBrainz artist id, the same tag as the player), `role` (`composer`, `writer` or `lyricist`), and the `fact` that states it: `mb:work/<id>`, or `manual:works/<track id>` for a hand-made link. One row per work, person and role; the fact of MusicBrainz comes first (trane-a102) |
| `credits` | Who plays on what: a person tag on a record or a track, with a `role` and the `fact` that states it (`mb:release/<id>`, `mb:recording/<id>`, `legacy:albums/<album>/personnel/<n>`) |
| `sources` | A source, with its `stance` (Literature, Stance) and `text_file` (`data/sources/<id>.txt`) with its SHA-256 when a usable text is stored. The import fills it from `content/sources.yaml`; the harvest job adds the sources it finds (Literature, The harvest job). `store.catalogue()` reads both |
| `record_sources` | A source that belongs to a record, found by the harvest job (trane-a94): `how` is `select` (the select call said yes), `index` (an index chunk of a stored long text names the record) or `wanted` (a book to fetch; no text yet); `ref` (the query or the chunk), `made_by`, `at`. `pack.linked_sources()` reads it beside the quotes |
| `quotes` | A stored quote: `source`, `quote` (verbatim), `page`, `url`, `why`, and what it is about: a `record`, a `track`, a moment `t`. `found` is 1 when the quote is found in the stored text of its source (`trane.sources.find`) |
| `tags` | A typed thing with a panel text: `id` = `<type>:<slug>`; `type` is `person`, `label`, `place`, `era`, `style`, `term`, `tune` or `event`; `name`, `short`, `body` (light markdown), `aliases`, `mbid` (a MusicBrainz artist, label, place or work), `span_from` and `span_to` (an era), `clip` (`{record, track, start, end, label}`), `sources` (the `quote:` and `source:` refs the body was written from), `extra` (legacy fields with no column) |
| `taggings` | One tag on one record, track (`track`) or moment (`t_start`, `t_end`). Every tagging has an **origin**: `quote` (`quote:<id>`), `measurement` (`feature:<id>`) or `discography` (`mb:…`, `legacy:…` or `manual:…`). The table refuses a tagging with no origin, an unknown origin or an empty reference. An era or a style from a quote says who names the record so (`named_by`: `critic` or `artist`); a quote that refuses the name is a tagging with a `dissent` (`denies`, `artist rejects`), and a dissent puts no tag on a record (trane-a93) |
| `tag_classes` | What a model said that one sentence does with one record and one era or style name: `key`, `tag`, `record`, `track` (the name goes to one track), `ref` (`quote:<id>` or `passage:<chunk id>`), `source`, `pages`, `text`, `relation` (`applies`, `denies`, `artist rejects`, `mentions`), `named_by`, `words` (verbatim), `model`. Filled by `trane.v2.tags classify`; `assign` reads it and calls no model (trane-a93) |
| `features` | A measured value of a track: `name`, `value` or `data` (JSON), an optional span, the `method` that measured it. `trane.v2.features load` fills it from the evidence stages `features`, `hearing` and `embed` (Evidence, Into the store) |
| `factors` | One link between two records or two tracks (`grain`) on one `layer`: `social`, `historical`, `sound`, `critical` or `tune`. `kind` says what makes it (`person:<slug>`, `measure:grid_share`, `work:<mbid>`); the pair, the layer and the kind are its key, so it keeps its id when the engine runs again. `direction` (`aligned` or `oppositional`), `strength` (0 to 1), `evidence` (a JSON list of refs; the table refuses an empty one), optional `clip_a` and `clip_b` (`{start, end}`), a `line` made by code, `data` (JSON: what the factor shows), `made_by`. `a < b`. Filled by the connection engine |
| `connections` | The sum of the factors between two records or two tracks: `aligned` and `oppositional` (the two sums), `layers` (layer → its two scores, and `own`), `strength` and `direction` (the sum to show first), `lines` (layer → one line), `factors` (the ids of its own factors), `same_leader` (1: one person leads both records). Filled by the connection engine |
| `ranks` | The place of one measured value of a track in the library: `name`, `value`, `place` (1: the highest), `of`, `share` (the share of tracks with a lower value), the `feature` it comes from, and `t_start`, `t_end`: the window where a value in a tail holds. The notes step reads it for the reason `outlier` (`trane-a96`) |
| `classes` | What a model said that one linking quote or passage does with a pair: `key`, the pair, `ref`, `text`, `relation` (`likens`, `contrasts` or `names`), `words` (verbatim), `model`. Filled by `trane.v2.connect classify` |
| `texts` | A written text: `kind` (`essay`, `featured`, `note`, `panel`, `path`), its target (a record, a track, a `tag`, a path; a `path` text with no track is the intro of the path, one with a track is the line of that step), `body`, `sources` (the `source:` refs it was written from), `written_by`, for a note `t` (seconds), `place` (where it stands, in words) and `reason` (`source`, `form` or `outlier`), and for a panel `basis`: the independent sources of its pack when it was written (the refresh rule, The tags). Filled by the ingest pipeline |
| `paths`, `path_steps` | A path and its steps (trane-a99, schema 8; The paths). A path: `id` (the kind and the subject: `player-max-roach`), `title` (written by the model), `kind` (`player`, `term`, `measure`, `tune`), `subject` (`person:<slug>`, `term:<slug>`, `measure:<name>`, `work:<mbid>`), `status` (`shown`, or `dropped` for a chain that the model refused or whose text failed the check), `created_at` and `changed_at` (days), `data` (JSON: the subject in words, the score, `seen`: the records of the store at its last run; for a dropped chain its tracks and the reason). A step: `position`, `track`, `start` and `end` (its clip), `factor` (the factor that leads to it from the step before), `ground` (JSON: what the clip shows; for a term step `tag` and `refs`, the origins of its moment), `why` (the line that code made for the link), `score`, `added_at` |
| `jobs` | An ingest job (schema 7, trane-a96): the request it came from (`request`, `album`, `folder`, `title`, `artist`, `seed`, `user`), its `record` once resolved, `stage`, `done` (the stages done, JSON), `status` (`queued`, `running`, `waiting`, `done`, `failed`, `stopped`), `costs` (stage → USD) and `cost_usd`, `limit_usd`, `log` (the newest lines; the whole log is `data/v2/ingest/<job>/log.txt`), `error`, `result` (JSON: the separator, the failed texts, counts) and four times. See The ingest pipeline |

A reference is a string `<kind>:<id>`: `quote:<id>`, `source:<id>`, `feature:<id>`, `tagging:<id>`, `record:<id>`, `track:<id>`, `mb:<entity>/<mbid>` (`release`, `release-group`, `recording`, `work`), `legacy:<records|albums>/<id>/<personnel/<n>|year|recorded>`, and `manual:works/<track id>` (an entry of `content/works-manual.yaml`). A model's memory is never a reference. A legacy note is never an origin: sessions wrote the notes.

**Backups.** `store.backup()` takes an online snapshot (SQLite's backup API) to `data/v2/backups/trane-<UTC time>.sqlite` and keeps the newest 14. The import takes one at its end; the ingest runner (`trane-a96`) takes one after each write job; `scripts/push-cloud.sh` takes one and copies it to the cloud host, which keeps its newest 14 in `app/data/v2/backups/`: the off-site copy. `uv run python -m trane.v2.store backup` takes one by hand. To restore, stop the writers and copy a snapshot over `data/v2/trane.sqlite` (remove the `-wal` and `-shm` files first).

### The legacy import

`uv run python -m trane.v2.import_legacy [--offline] [--only ID …]` (`trane/v2/import_legacy.py`). It reads `content/` and the shelf and never writes there. It runs in one write transaction and replaces the rows that came from legacy, so it runs again without harm; a failure writes nothing. It imports:

- the records of `content/records.yaml`, and every audio file in each record's folder as a track. An annotated legacy track keeps its legacy id;
- the sources of `content/sources.yaml` with their stance, and the excerpts of `content/literature/*.yaml` as quotes (`<record>:<excerpt id>`; `intro:<id>` and `eras:<id>` for the two files that belong to no album);
- the concepts of `content/concepts.yaml` as `term` tags (`short`, `body`, `aliases`, `clip`; `tier`, `listen` and `later` in `extra`). An excerpt's `concepts` become term taggings with the quote as origin, on the excerpt's record, track or moment. Two concepts name a style, not a term (`LEGACY_STYLES`: modal jazz, stride): they become `style` tags with their texts, and their excerpt concepts tag nothing (the report lists them as `style_concepts`): a style stands on a record only by the rule of The tags;
- the eras of `content/eras.yaml` as `era` tags, with their texts and spans, on no record. An era stands on a record only where stored sentences name the record so (The tags; trane-a93 dropped the rule of the recording year);
- persons: every artist credit of the matched MusicBrainz release and its recordings (players, leader, producer, engineer), and every legacy personnel line. A legacy name joins the credit of the same person (same surname; one name's words hold the other's) when exactly one credit fits; otherwise it is a person tag with no MusicBrainz id, listed in the report;
- the label of the first release of the record (`musicbrainz.first_label`: the earliest dated release of the group with a real label; among two labels of that release, the one on more releases of the group, so impulse! and not its owner ABC Records; a holding, a distributor or a manufacturer only when nothing else is listed), with the fact `mb:release-group/<id>`. The matched release is often a reissue: Original Jazz Classics for *Brilliant Corners*, Venus for *Spiritual Unity*. With no first release in reach, the labels of the matched release. The places where its recordings were made, and the works its recordings perform (`tune` tags), all from MusicBrainz;
- who wrote each work (`work_credits`): the composer, writer and lyricist relations of the works, which the release request already asks for (`work-level-rels`). The writer is a person tag with its MusicBrainz artist id: the composer who also plays is one tag;
- the hand-made work links of `content/works-manual.yaml` (`trane/v2/works_manual.py`), after the MusicBrainz relations. Some recordings carry no work relation in MusicBrainz (*Play Monk*). An entry gives one track its works: the track id, each work id with its title and its writers, who made the link, the date, and one line of why. A track that plays two tunes has two works. A person, or a session on Marco's word, makes each link and looks each work up in MusicBrainz; no id comes from memory, and code never matches a tune by its title. An entry for a track that MusicBrainz already links to a work is not used, and the report says so. The rows of an entry (`track_works`, the tune tagging, the work credits) carry the fact `manual:works/<track id>`.

Legacy notes, sections, form spans, pairings and threads stay in legacy only.

**MusicBrainz** (`trane/v2/musicbrainz.py`). One request per 1.1 s, with the User-Agent of the covers; up to 8 tries on a 429, a 5xx or a network failure, the pause doubling from 3 s to 60 s; then `Unavailable`. Every answer is cached in `data/v2/mb-cache/` by request; with the cache full, `--offline` imports with no network. The release group is the record's `mbid` when it has one, else the search hit with the same normalised title and the artist in the credit; with no such hit, the one plain album whose title starts with ours ("Something Else!!!! The Music of Ornette Coleman"). Among several hits, plain albums (no secondary type such as compilation or live) come first, then the first-release year nearest to the record's; an equal tie is no match. The release is the one of the group that holds the most local tracks, at least half; it looks closely at the eight likeliest (official, at least as many tracks as the shelf, fewest tracks, earliest date), and the smallest duration gap breaks a tie. A local track matches the release track with the same normalised title (the nearest duration among several), else the most similar title with no spaces and no apostrophes (similarity at least 0.85, duration within 20 s): "Everytime We Say Good Bye" is "Ev'ry Time We Say Goodbye". A tag slug is cut at 60 characters with a short hash, because it is a file name in the bundle. A name with no clear match stays unresolved and is listed in the report. No id is invented. The first import of the 37 records took about 30 minutes against a throttled MusicBrainz (503s; three passes filled the records it did not reach); with the cache full it takes seconds. On 2026-12-14 it held 37 records, 323 tracks, 622 tags and 2,415 taggings; four records had no release (Body and Soul, Never No Lament, Dolphy in Europe, New Orbit) and 34 person tags no artist id; the Jellyfin ids stay empty until `trane-a95` maps them.

### The v2 check

`uv run python -m trane.v2.check [--quotes]` (`trane/v2/check.py`) prints the problems and the warnings and exits 1 on a problem. `--quotes` first tests every quote against its stored text again. A problem: a failed integrity or foreign-key check; a tagging whose origin does not match its reference; any reference (a tagging origin, a credit fact, a tag source, a factor's evidence, a connection's factors, a text source, a path step's factor, the origins of a term step) that does not resolve; a quote used as an origin or as evidence that is not found in its stored text; a factor with no evidence, no kind, a clip that is not a span, or a clip on one side only; a connection with fewer than two layers (one is enough for a pair of records with a strong tie on the tunes), or between two tracks of one record; a featured track that is not a track of its record; a shown path with no title, no intro, steps that are not numbered from 1, two steps on one record, a clip that is not a span, a factor that does not join the step with the one before, or a step with no factor and no term; a step of a path that is not shown; a class of a model whose reference does not resolve; a work credit whose work no track plays, or whose fact states another work; an entry of `content/works-manual.yaml` that is not well formed (no track, work id, title, who, date or why; a writer with no artist id or an unknown role). A warning: a record with no MusicBrainz release, tracks with no recording, person tags with no artist id, a quote not found that nothing uses.

### The v2 bundle

`uv run python -m trane.v2.build [--out DIR] [--db PATH] [--no-check]` (`trane/v2/build.py`) runs the v2 check first; a problem writes nothing and exits 1. It follows the legacy rules: a temp folder next to the target and one rename, `.br` and `.gz` twins from 1 KB, the covers from `data/covers/` as WebP at 160, 320 and 640 px with a hash in the name. The server never rebuilds it: the store changes only through the import or a job, and each ends with a build. `--fresh` lays the map out from nothing (The map). The bundle is the data contract of the new app. The app reads the bundle, never the store. A shape change is an action.

| File | Shape |
|---|---|
| `records.json` | `{records}`: one line per record, by first session date: `id, title, artist, year, recorded_on, label, featured, tracks` (a count), `connections` (a count of record connections), `cover` (`{"160", "320", "640"}` paths, or null) |
| `record/<id>.json` | `record` (`id, title, artist, year, recorded, recorded_on, label, featured, jellyfin_id, mb_release_group, mb_release, seed, came_from`), `cover`, `tracks` (`id, slug, disc, position, title, duration, jellyfin_id, mb_recording, works: [{mbid, title, tag}]`), `personnel` (`tag, name, roles, facts, tracks`: the track ids, or null for the whole record), `tags` (`id, type, name, short, targets: [{track, start, end, origin, ref, named_by, dissent}]`, and `named` for an era or a style as in the tag file; a tag whose targets are all dissent is left out), `quotes` (only the found ones: `id, quote, why, source, cite, href, stance, record, track, t`), `texts` (`id, kind, track, t, body, sources, where, reason`: `sources` is the foot of the text, `{id, short, cite, url}` per author and year; `where` and `reason` belong to a note), `connections` (`{records, tracks}` counts) |
| `connections/<id>.json` | `{record, records, tracks}`. `records`: `{other, strength, direction, aligned, oppositional, shows, same_leader, layers, lines, factors}` per connected record, strongest first. `shows` is `{aligned, oppositional}`: the lists the app puts the connection in, by `core.passes`, so the floors stay in the settings of the engine (trane-a97). `same_leader` marks a connection that is true and obvious (two records of one leader): the app may list those apart. `tracks`: the same per track pair, with `track` (this record's track), `other` and `other_title`. `clip_a` belongs to the first id of the pair in plain string order (the store's `a < b`), not to this record's track: the app turns them (`clipsOf` in `v2/pure.ts`). A connection shows as aligned when `aligned` reaches the floor, or when a pair of records has a tune layer of `TUNE_ALONE` (0.8) or more; it shows as oppositional when `oppositional` reaches its floor; it can show as both. `layers` maps a layer to `{aligned, oppositional, own}`; `own` is false for a layer that a pair of tracks takes from its two records. A factor: `id, layer, kind, direction, strength, line, evidence, clip_a, clip_b, data`. A pair of tracks lists its own factors only; the factors of its other layers are in the connection of its two records |
| `tags.json` | `{tags}`: `id, type, name, short, aliases, records` (a count; a dissent does not count), by type, then name. The glossary and the chips |
| `tag/<type>/<slug>.json` | `tag` (`id, type, name, short, body, aliases, mbid, from, to, clip, extra`; `body` is a legacy text), `panel` (the written panel: `body, sources` (the foot, as for a text)`, written_by, written_at, basis`; null for a legacy text or a plain panel), `hear` (the "Hear it" clip: the tag's own clip, else the window of a measured tagging, else 30 s from the moment of a quote; `record, track, start, end, label`; or null), `records` (`id, title, artist, year, targets` with `track_title`, and for an era or a style `named`: `sources` (independent ones), `critic`, `artist`, `dissent`, `record` (true: a sentence names the whole record, not one track); a record whose taggings are all dissent is left out), `quotes` (the tag's source quotes and the quotes that are its origins, found ones only), `works` (for a person: the works of the store that the person wrote, `mbid, title, tag, role, fact`, by title; empty for every other tag; trane-a102) |
| `map.json` | The map of the records (trane-a98, The map). `points`: `id, x, y` per record; both axes have one scale and the longer side runs from 0 to 1. `lines`: one per connection between two records that shows: `a, b, strength, aligned, oppositional` (the two `shows`), `same_leader`, `layers` (layer → `[aligned, oppositional]`), the strongest first |
| `search.json` | What the search box reads beside `records.json` (trane-a98). `records`: `id`, `people` (`name, role`: who plays or produces, by the rule of the chips of the head; the role is the plain roles in one string), `tags` (`type, name, aliases` of every style, era, label, place, event, term and tune that stands on the record; a tag whose targets are all dissent is left out) |
| `paths.json` | `{paths}`: one line per shown path (trane-a99, The paths), the one that changed last first, then by title: `id, title, kind, subject, tag` (the subject when it is a tag of the bundle, else null), `name` (the subject in words), `created`, `changed`, `grew` (a track entered after the path was made), `steps` (a count), `records` and `tracks` (the ids, in order), `from` and `to` (years), `intro` |
| `path/<id>.json` | `path` (the head, as in the list), `intro` (`body`, `sources`: the foot, as for a text; or null), `steps`: `track, slug, title, record, record_title, artist, year, start, end` (the clip), `line` (written by the model), `why` (made by code: what joins the clip with the one before, or what the clip shows), `factor`, `tag` (a term step), `added`, `new` (true for a clip that entered at the last change) |
| `audio.json` | `{tracks}`: track id → the audio file under the music root (`<folder>/<file>`), for every track of the store (trane-a97). The server's own file: `/content/v2/` refuses it, and the app never reads it. The cloud host has no store; this file tells its server, and the push, where the audio of a track is |
| `cover/<record>-<width>.<hash>.webp` | As in the legacy bundle |
| `manifest.json` | `built, commit, schema` (the store's schema version), `version` (the first 12 hex of a SHA-1 over every file), `files` (path → bytes) |

`GET /content/v2/<path>` serves it with the rules of `/content/` (twins, ETag, `no-cache`, immutable with `?v=` equal to the manifest's `version`).

### The map

`trane/v2/layout.py` (trane-a98) gives every record a place. The build calls it and writes `map.json`. So the map is the same on every visit, and the app computes no layout.

- **The rule.** Two connected records sit near each other; the stronger the connection, the nearer. No axis means anything (pre-brief q2 A). The length of a connection of strength `s` is `1 / (SOFT + s)`. The wanted distance of two records is the shortest path between them. The method is stress majorization (SMACOF) with the weight `1 / d²`. It has no random part: the same records and connections give the same map, in any order of the input.
- **No connection.** Two records with no path between them are wanted far apart, with a small weight, and a little nearer when they were made within 12 years of each other. So a record with no connection sits near the records of its years. A group that no connection joins to the largest group then moves to the rim of that group, in the direction where the layout put it.
- **From nothing.** Each record starts at a place that its id gives. The result is turned so that its long side is horizontal and the early records are on the left and at the top.
- **From the old places.** `build()` reads the places of the present bundle (`old_places`) and the layout starts from them; a new record starts beside the records it is connected to. The result is turned back onto the old places by a rigid move. So an ingest moves the map as little as possible. `uv run python -m trane.v2.build --fresh` lays it out from nothing.
- **Room.** Points that sit on each other are pushed apart (`LEAST`, 5 % of the long side) in a box of 1 by `ASPECT` (0.62), the shape of the page. The stored places keep one scale on both axes; the app stretches each axis to its box, and turns the map on a phone.

Every number is a constant at the top of the module. It uses `numpy` only. With 38 records the layout takes well under a second.

### The connections

The connection engine (trane-a91, `trane/v2/connect/`) computes the connections between records and between tracks. Code and stored sources make every factor. No model proposes a connection, and a model's memory is never a reason for one. `docs/connections-review.md` holds the proof on the records of the store.

`uv run python -m trane.v2.connect run [--no-classes] [--packs DIR]` computes everything from the store and writes it in one transaction: the factors, the connections, the ranks and the featured tracks. It takes about 20 s for 37 records, so the ingest pipeline runs it whole after each new record: a new record gets its factors against every record, and every place in the library moves. A factor keeps its id between runs. A factor that is gone is deleted, unless a path step points at it. `show <record> [--tracks]` prints the connections of one record.

**Five layers**, one module each. A module returns factors with their evidence refs.

| Layer | Module | Factors |
|---|---|---|
| Social | `social.py` | A player on both records, weighted by the role on each: leader 1, front line 0.7, rhythm section 0.6, guest 0.3 (a player on less than half of the tracks, or with a credit line for one track); the weight of a pair is the geometric mean. The leader is the artist of the record, or the band that carries the artist's name; a "featuring" credit makes no leader. The same producer and the same studio or venue (a MusicBrainz place tag), each weighted by how rare it is. The same first session date with a shared player. The label makes no factor: the store holds the label of the matched release, often a reissue label |
| Historical | `historical.py` | The distance between the first session dates: 1 on the same day, 0 from three years on. The same era tag, weighted by how rare the era is, for two records made ten years apart at most (the last era has no end). The two are one family. The same style tag, weighted by how rare the style is: a family of its own. An era or a style counts on a record that `STYLE_MIN_SOURCES` (2) independent sources name so, as a whole record, with no dissent (The tags) |
| Critical | `critical.py`, `texts.py` | A stored quote about one record that names the other. Stored texts that name both records within 700 characters, in a sentence: one count per independent source (one per author), `1 - 0.7^n`. The same term on both records from stored quotes, weighted by the square of how rare the term is; a term on more than a fifth of the records makes none, so a glossary word ("the bridge", "dynamics") is no reason. The quote or the passage stays on the factor with its source and the stance of the source |
| Sound | `sound.py` | The measures of the `features` stage that met a truth (`settings.MEASURES`), the lead shares and the MERT vectors of the horn, the piano, the drums and the mix |
| Tune | `tune.py` | The same MusicBrainz work on two tracks of two records. A contrafact that a stored text names: a cue ("based on the chords of") with a track title before it and a title in quotation marks after it. Between records, tunes by one composer (`work_credits`, composer or writer; a lyricist makes none): each record needs half of its tracks, and two tracks at least, on works by the composer, so one shared standard makes no factor. The strength is the smaller share; the line reads "4 of 5 tracks of *Brilliant Corners* and 7 of 7 of *Reflections* are tunes by Thelonious Monk". A composer who leads both records makes none: that is the same leader again (trane-a102) |

**The name rules** (`texts.py`). A crude title match is wrong too often. A record is named when its title stands in the text with the surname of its artist or of a player; a title of three words or more that is no tune needs no person. A quote about a record of the same artist needs none either. A track is named with the artist of its record in the same passage: Parker's "Ko-Ko" is not Ellington's. A passage with less than 45 % plain lower-case words is a list, an index or a discography, and is not read. The texts are read through the Ask index. Only a source with a row in `sources` can be evidence.

**The sound layer.** Each track has a place in the library for each measure. A place in the lowest or the highest fifth is a tail; the depth runs from 0 at the edge of the tail to 1 at its end. Two tracks in the same tail make an aligned factor ("both have almost no steady beat"); one in each tail makes an oppositional factor. A value in the middle makes none. A value counts only when it is twice its noise away from the middle of the library; the noise of each measure is the worst difference of a second encoding (Listening review, Stability). An absent value makes no factor, and its absence makes none: "free" is `grid_share` and `tempo_spread`, which always have a value. What the bass does is absent on a track with no bass. A record is the mean of the depths of its tracks. It sits in a tail only when half of its tracks do, and a record with tracks in both tails has no depth: one track does not speak for a record. A lead share makes an aligned factor only. An embedding factor is aligned only and has no words: each of the two is among the nearest 5 of the other (3 for records) on other records; it gives 0.3 at most, because it mostly follows a shared player. Measures of one family (the four bass measures) count once. The onset rates, the densities and the harmony rate follow the tempo (rank correlation 0.44 to 0.60): beside a tempo factor in the same direction they join its family, so "slow against fast" counts once.

**The sum** (`aggregate.py`). Each layer gives a score from 0 to 1 in each direction: the strongest factor of each family, summed so that the sum stays under 1. So no layer wins by its unit. A connection keeps two sums. `aligned` is the sum of the aligned scores. `oppositional` is twice the contrast (the sum of the oppositional scores) plus the common ground (the aligned sum, up to 1). The rules:

- A connection needs two layers with a score of 0.1 or more. One shared player alone is not a connection.
- A strong tie on the tunes is a connection by itself (trane-a103). A pair of records with a tune layer of 0.8 or more (`settings.TUNE_ALONE`) needs no second layer and passes the aligned floor. Its aligned sum stays the sum of its layers. *Play Monk* plays six Monk tunes and shares nothing else with *Reflections* or *Brilliant Corners*. A pair of tracks keeps its rules. `core.passes` says whether a connection shows in one direction; the engine, the CLI, the review and the check use it.
- A direction belongs to a factor. One pair can show as aligned and as oppositional.
- The date is context, not a reason. The layers other than the historical one must reach 0.4 together, and the common ground of an oppositional connection does not count the date.
- An oppositional connection needs common ground (0.3) and a contrast: one audible measure that is far apart (a contrast of the sound layer of 0.2 for records, 0.5 for tracks), or a contrast that a critic states between the two records (a `contrast` factor; Marco, 2026-12-17).
- A connection between two records of one leader carries `same_leader`. It is true and obvious; the engine keeps it and tags it.
- A track connection joins two tracks of two records. It needs factors of its own (sound, tune, a quote on the track) that reach 0.5. The social, historical and critical layers of its two records count as its other layers.
- Every connection above a floor shows; there is no fixed number per record (pre-brief, 2026-12-17). The floors are in `settings.FLOOR`.

**Clips** (`clips.py`). A track factor that can be heard carries about 30 s from each track, picked by code. A measure with a curve gives the window of 20 s whose value is nearest to the value of the track, with 5 s on each side. The bass state comes from the bass states, the steady beat from the tracked beats, a lead share from the section map. A tune factor gives the first `theme` section of each track. `harmony_rate` and the embeddings give no clip. A factor has both clips or none.

**The featured track.** `records.featured` comes from the source pack (`pack["featured"]`, the track with the most independent sources) when `--packs` names a folder with the pack of the record. With no pack: the track with the most connections.

**The class of a model** (`classify.py`). `uv run python -m trane.v2.connect classify --budget USD` sends each linking quote or passage that has no class to one bounded call (`settings.CLASSIFIER`): does the text liken the two, contrast them, or only name both? A reply counts only when the words it points at stand in the text. The classes go into the table `classes`; the engine reads the table and calls no model. A class changes the weight of a link that code found (`names` counts half) or its direction (`contrasts` makes an oppositional factor); it never makes a link. The factor says in `data.classed` and in `made_by` that a model classed it. `--no-classes` runs the engine with none. `--again contrasts` drops the classes of one relation and reads their texts again, after a change of the prompt. The ledger is `data/v2/connect-ledger.jsonl`; 315 texts cost 0.15 USD on 2026-12-17.

**The settings.** `trane/v2/connect/settings.py` holds every weight, tail, floor and noise figure. No other module holds one. A scale that fits 37 records may not fit 100: change a number, run the engine, read the report.

**The proof** (`review.py`). `uv run python -m trane.v2.connect.review serve --port N` serves a plain page: the five best aligned and the five best oppositional connections of each record with their factors, and three buttons (good, obvious, wrong). Each mark goes at once to `data/v2/review/marks.json`. `review report` writes the numbers between two markers of `docs/connections-review.md`: the legacy stops against the connections, other floors, the mix of layers, the engine with and without the classes, the links of the embeddings, and the marks. The marks of a session live in git, in `bench/connections/marks-session-*.json`: a mark, the kinds of fault and one sentence of reason per connection. The page shows them under each connection; the report counts them and lists what is marked wrong and still shown. Marco's own marks stay in `data/v2/review/marks.json`.

### The tags

`trane/v2/tags.py` (trane-a93). A tag is a chip on a record, a track or a moment; a click opens its panel. The legacy import makes the tags of the discography (persons, labels, places, tunes) and the terms of the legacy excerpts. This module adds the others, each with its origin. The store refuses a tagging with none.

**Eras and styles from quotes.** `VOCAB` holds the names a source uses: the seven legacy eras (their texts stay; two get a plain chip name: "Hard bop", "Spiritual jazz") and fifteen styles (cool jazz, free jazz, modal jazz, third stream, …). A name is a code change (pre-brief, 2026-12-17). `candidates()` finds the sentences: a stored quote about a record that holds a name, and a window of a stored text (the sentence of the name and the one before, 90 words at most) that holds a name and names a record by the rules of `trane.v2.connect.texts`. Six per name and record at most: the quotes first, then the shortest windows. `classify --budget USD` sends each new sentence to one bounded call (`CLASSIFIER`, the reader of Ask): does it apply the name to the record, deny it, report that the artist rejects it, or only mention both? Does it give the name to the record or to one track (from the list of its tracks)? Who says it: a critic, or the artist? A class counts only when its words stand in the sentence; "artist" counts only when the artist's surname stands in the sentence or the source is the artist's own text. The classes go into `tag_classes`; the ledger is `data/v2/tags-ledger.jsonl`. On 2026-12-17 the 37 records gave 444 sentences: 114 apply a name (24 of them to one track), 11 deny it, 2 report the artist's refusal; 0.23 USD.

`assign` writes every tagging of this module again from the store and the classes, with no model call. A record or a track carries an era or a style when one sentence applies it; the sentences that refuse it stay on it as dissent. A window becomes a quote of its source (`tags:<key>`, `found` = 1) only when it stands in the stored text. One sentence is a detail, so the connection engine reads an era or a style only on a whole record that two independent sources name so (The connections, Historical); the bundle gives the counts (`named`).

**Terms from a measurement** (`TERM_MEASURES`). A track deep in a tail of a measure of the library (depth 0.5 or more, past the noise; `trane.v2.connect.sound.depths`) gets the term, on the window where the value holds (`clips.of_measure`), with the origin `feature:<id>`: a walking bass, long pedal points, a drone (a bass that holds one note), rubato (almost no steady beat), a hard swing, collective improvisation (nobody leads for most of the track). 105 taggings on the 37 records.

**The order** after an import or a new record: `import_legacy` (or the ingest), `features load`, `tags classify`, `tags assign`, `connect run`, `build`. The import replaces the records, so it drops their taggings and the windows stored as quotes; the classes stay, and `assign` writes them again.

**The panels.** A written panel comes from the pack of its tag (`pack.build_tag`) and the writer (`write.write_panel`). Which tags get one (`by_rule`, `due`; pre-brief, 2026-12-17):

- the type rule: a person who leads a record or plays on two (a player, a leader, a producer or an engineer; a photograph or liner notes do not count), and every label, era, style, term and tune that stands on a record (tunes joined after the bench: Marco, 2026-12-17);
- the pack of the tag holds `LEAST_SOURCES` (2) independent sources or more;
- a legacy text (the seven eras, 57 terms, modal jazz) stays as it is and is never written again;
- a written panel is written again when its pack holds twice the independent sources it was written from (`REFRESH`, `texts.basis`).

Any other tag gets a plain panel: its facts, its records and tracks, its links, with no text. `uv run python -m trane.v2.tags due [--packs DIR]` prints the verdict of each tag the type rule admits. On the 37 records it admitted 122 tags with no legacy text before tunes joined (56 persons, 19 labels, 8 styles, 39 terms; 52 more keep their legacy texts); the tunes add 187 more candidates, as many as their packs allow. `store_panel` writes a panel that passed the check into `texts`. The ingest (`trane-a96`) and the first 100 (`trane-a100`) write them in bulk; this action wrote only the bench.

### The writing

The texts of the new version: the essay of a record, its featured track and its notes (trane-a92), the panel of a tag (trane-a93), and the title, the intro and the lines of a path (trane-a99, The paths: `write.pick_paths`, `write.write_path`). The rules, the check and the limits are in `docs/writing-guide.md`. Four modules; none writes to the store yet. The ingest pipeline (`trane-a96`) calls them and stores the texts in the `texts` table.

- `trane/v2/pack.py` builds the **source pack** of one record: a JSON file with the facts from the store, the claims that the stored literature makes about the record, and the count of independent sources behind each claim. Code finds the passages through the Ask index (`trane/ask/index.py`): a passage counts when it names the record, a track or the session together with the artist or a player. A model reads the passages and extracts claims, each with a verbatim quote. Code drops a claim whose quote is not in its passage (the matcher of `trane.sources`), and a claim with a name or a number that is in neither the passage nor the facts. A model groups the claims that make the same point, per scope (the record, each track); code counts the independent sources of a group: one per author, one per stored text, one per identical quote. The featured track is the track with the most independent sources. `--read-file` keeps the verified claims of the reading, so a second build groups again and reads nothing. The default reader is `deepseek/deepseek-v4.1-flash`, the model of Ask. Both packs read only the texts with a row in `sources` (`pack.citable`, trane-a96): a text of the index with no bibliographic record can stand in no foot, and the check refuses a text that cites it. Every text of the index has a row (trane-a104): 997 texts, 68,902 chunks on 2026-12-18. A stored text with no row is catalogued in `content/sources.yaml` from what its text and its URL state, or moved to `data/sources-dropped/`.
- `pack.build_tag(tag)` builds the **pack of a tag** with the same keys, so the text check reads it unchanged: `facts` holds the tag (its roles, the records it leads, the works it wrote or its writers, the records and tracks that carry it), and `stats.independent` counts its independent sources. The passages: index chunks that hold the full name of a person, or the surname with one of the person's records; a label's name with a word of the trade ("label", "Records", "recorded for") or one of its records; a tune's title (in quotation marks for one word) with a writer, an artist of its records or a word such as "tune" or "composition"; an era or a style by `VOCAB`; a term by its aliases. A one-word alias that means something else in most sentences finds nothing (`AMBIGUOUS`: "the head", never "head"); a one-word alias matches as written, so "march" is not "March 1959". A chunk with less than 45 % plain lower-case words is a list or a discography and is not read. A chunk ranks by how often it names the tag: a biography beats a credit line (round 1 of the bench ranked by a name at all, and three person panels became lists of sidemen). `TAG_MAX_CHUNKS` (40) chunks, six per text, the best of every text first. Every track of a record that carries the tag is a fact of the tag: the panel may name it. The reader reads 3,000 words per call (6,000 ran past its output ceiling on a tag); its prompt asks for what the passages say about the tag itself.
- `trane/v2/write.py` is the **writer**. One call per text through `trane.ask.model.chat`; the default model is `openai/gpt-6.3-astra` at low effort. It sees a view of the pack and nothing else. The panel (`write_panel`, 120 words) has its own prompt per type of tag and may name what the facts of the tag hold. A text that fails the check gets one more call that names the misses; a second failure is kept as failed. The notes call of a track takes a section map from a hearing model when one exists (`hearing=`): a note then has a time and one of two reasons, a source or a turn of the form, and code checks both. `batch_submit`, `batch_get` and `batch_replies` send the same calls through OpenRouter's batch endpoint (`POST /api/v1/batches`, inline requests, half price, an answer within 24 hours).
- **The outlier reason.** A note has three reasons: `source`, `form`, and `outlier` (trane-a96): a passage among the most extreme of the library on one measure. `write.outliers(ranks)` takes the ranks of a track in the outer 5 % at either end (`OUTLIER_SHARE`) that have a window and words for that end (`OUTLIER_WORDS`: "almost no steady beat", "one of the busiest pianos"), one per set of words; the notes call lists them under the section map, as `o1`, `o2`, with their windows and no number. An outlier note lists its id in `used` and has a time inside its window; a track has one such note at most (`MAX_OUTLIER`). With no section map there is no outlier reason.
- `trane/v2/textcheck.py` is the **text check**: names, numbers, words in quotation marks, citations in the sentence, style and the word limit. `trane/v2/ordinary.txt` lists the ordinary words of the stored literature: a sentence may open with one. `python -m trane.v2.textcheck ordinary` builds the list from `data/sources/`.
- `trane/v2/ledger.py` is the **ledger**: `call()` makes one JSON call and writes one line with the tokens in, the tokens out, the hidden reasoning tokens and the USD. A failed call writes a line too.

`trane.ask.model.chat` takes `timeout` (Ask keeps 45 s; the writing waits up to 15 minutes) and `json_reply` (one JSON object as the reply). `model.tokens()` reads the token counts of a call, the reasoning tokens too. The call sends no output cap.

`bench/writing/` is the writing bench: three records, the packs, the rounds of texts and the ledger (`bench/README.md`, The writing bench).

### The paths

`trane/v2/paths.py` (trane-a99). A path is an ordered chain of four to nine clips, one track per record, that follows one thing across records. Code finds every chain. A model picks the chains to keep, names each one and writes its intro and one line per step. It adds no track and no step.

**Four kinds**, each with one subject. The kind and the subject make the id, so a path keeps its id.

| Kind | Subject | The chain | What joins two neighbours | The clip of a step |
|---|---|---|---|---|
| `player` | A person tag | The tracks of one player, by recording date, on records of three leaders at least | A connection between the two tracks with a factor that has clips; a factor about the player's instrument and an oppositional factor count more. No step joins two records of one leader | Where the player's instrument leads (the section map), when the player is the only one on that instrument on the track; else the clip of the factor |
| `term` | A term tag | The tracks that carry the term at a stored moment, by recording date | The term itself (pre-brief q1 B, Marco 2026-12-19). The step keeps the origins of its moment: the quote about that passage, or the measured window | The moment: 30 s from the time of the quote, or the measured window |
| `measure` | A measure of the engine | The tracks in rising order of the value; each step rises by more than twice the noise of the measure | A connection with common ground (the aligned layers but the date, 0.3 at least) | Where the track shows its value (`clips.of_measure`) |
| `tune` | A MusicBrainz work | The tracks that play one work, by recording date | A connection that holds the factor of the tune | The first statement of the theme |

The first two rows are the moment grain that the connection engine does not have: the engine compares whole tracks, and a legacy stop compared two moments. No legacy pair is imported (pre-brief q2 A): a pair returns when code links it.

**The finder** (`find`). For each subject, `best_chain` takes the tracks in the order of the subject and keeps the chain with the highest sum of link scores, one track per record, nine steps at most. The same store gives the same chains. A chain is dropped when a step has no clip of 15 s, when more than a third of its steps join two records of one leader (that is a discography), when a player chain passes fewer than three leaders, or when a measure chain covers less than half of the range of the library. One chain per subject stays, one per family of measures, and of two chains that share 70 % of their tracks the better one. A measure chain that runs back in time is read from its end: it falls. On 2026-12-19 the 39 records gave 19 chains in 3.5 s: no tune is on four records yet.

**The settings** stand at the top of the module: the limits, the weights of a link (`W`), the share of one leader, the span of a measure chain. No other module holds one.

**The run** (`run`, `uv run python -m trane.v2.paths run --budget USD`). `plan` reads the store and makes no call: the new chains, and the stored paths that grow. Then the model calls run with no lock on the store, and one write transaction applies the result.

- `write.pick_paths` shows the new chains (24 at most) to one call, which keeps 12 at most. `write.write_path` then writes each kept path: one call, the text check, one more call on a miss.
- A chain that the model refused, or whose texts failed the check twice, is stored as `dropped` with its tracks. It is offered again only when its tracks change.
- **A stored path grows; it never shrinks or reorders** (`grow`). Only a track of a record that the path has not seen can enter (`data.seen`). It enters at the place the order of the subject gives it, when it has a link to each neighbour, no link joins two records of one leader, and each link scores as high as the weakest step of the path. A path of nine steps takes no more. The path then gets a new `changed_at`, its texts are written again, and its title stays. When the new texts fail the check, the path stays as it was.
- `budget` is the most that the calls of one run may cost. With no budget the run picks and writes nothing. The ledger is `data/v2/paths-ledger.jsonl`, or the ledger of the ingest job. The first 14 paths cost 0.46 USD: 0.08 for the pick call and about 0.03 per path.

**What the writer sees** (`pack`, `write.path_view`). The pack of a path has the keys of a record pack, so the text check reads it unchanged. Per step: the track, the record, the artist, the year, the players, the clip, what the clip shows and what joins it with the step before (both made by code), and under them the words of a critic where a stored quote or a passage of the factor speaks about the step. The texts may name only that (`write.path_corpus`). The title has 8 words at most, the intro 80, a line 30; a verbatim quote stands only in the intro, one at most. The lines belong to the steps by their order: a reply with more or fewer lines than steps fails.

`find` prints the candidate chains with no call and no write. `show` prints the stored paths.

### The screens

The app of the new version (trane-a97, `app/src/app/v2/`). `docs/ux-map.md` states what each screen holds; `docs/pedagogy.md` states its rules. The screens read the v2 bundle and the live routes for the audio, the analysis and the evidence. They never read the store.

| Path (under `app/src/app/v2/`) | Role |
|---|---|
| `types.ts` | The shapes of the v2 bundle |
| `v2-data.service.ts` | `V2DataService`: `records()`, `record(id)`, `connections(id)`, `tag(id)`, `map()`, `searchIndex()`, `paths()`, `path(id)` (trane-a99; a bundle with no `paths.json` gives no path), cached as promises. `refresh()` reads the manifest again; when the version moved, it drops every cached file and moves the signal `epoch`, so the home screen loads again with no reload (trane-a98: after an ingest). It reads `manifest.json` first (`no-cache`) and asks every other file with `?v=<version>`, so a warm load reads them from the browser cache. It gives each record's cover to `DataService.addCovers`, so `CoverDirective` and the player bar draw a record that legacy does not hold. `asAlbum(id)` turns a record into the player's album |
| `pure.ts` | Pure, tested (`pure.spec.ts`): the home screen (trane-a98): `lineOn`, `mapLines`, `linesOf`, `mapCounts` (the lines of the map), `pointSize`, `fitMap`, `zoomMap`, `placeLabels` (the places), `searchRecords`, `fold` (the search), `jobView`, `clock` (a job line); and `recordMatcher` (one route for `v2/record/<id>` and `v2/record/<id>/<track>`), `figRows` (the five rows of the figure), `groups` and `trackGroups` (the lists), `leadLine` (the one line of a list row), `clipsOf` (whose clip is whose), `contrastWords`, `headTags`, `headPeople`, `trackTags`, `notesOf`, `noteMarks`, `footOf`, `byDisc` |
| `landing.ts` | `LandingComponent` at `#/`: the brand and two doors, "Legacy" (`#/stops`) and "New" (`#/v2`). A link to `#/` with a pane stack (`?p=`) is older than the doors: it lands on `#/stops` with its query |
| `home.ts` | `V2HomeComponent` at `#/v2` (trane-a98): the search box, the job lines, the layer pills, the switch, and the map or the list. It loads `records.json`, `map.json` and `search.json` in one `resource` keyed on the data service's `epoch`, and keeps the last files while new ones load. The text of the box, the layer and the view are query inputs (`q`, `layer`, `view`); the URL follows the text 250 ms later, the entry replaced. It searches the bundle itself (`searchRecords`) and gives the result to the search box and, as a set of ids, to the map |
| `map.ts` | `V2MapComponent`: the legend and the zoom buttons in one row above the map, the points as links with a cover, the lines as SVG, the names, the card. A `ResizeObserver` gives the width; under 560 px the box is tall and the map is turned. It keeps the chosen point and the zoom; everything it draws is one `computed` over the pure rules |
| `search.ts` | `V2SearchComponent`: the box and the list under it. The rows of Trane come from the home screen. The library rows come from `GET /api/library/search`, 300 ms after the typing stops, for a user with `library`; a new text drops the answer of the old one. The Ingest form calls `IngestService.start` |
| `ingest.service.ts` | `IngestService`: the user's requests as a signal. `load()` reads `GET /api/library/ingests` once per load; `start()` posts a request; each open request has one `EventSource` on its events route. When a job turns `done`, it calls `V2DataService.refresh()`. An ended line that the user takes away is remembered in `localStorage` (`trane.ingest.hidden`) |
| `job-line.ts` | `JobLineComponent`: one request as a line (`jobView`). The log of a failed job is read on demand |
| `records.ts` | `V2RecordsComponent`: the "List" view of the home screen: every record of `records.json` in recording order: cover, title with the listened ✓, artist and year |
| `head.ts` | `V2HeadComponent`: the small head of the new pages: the brand (to the doors), "Records", "Paths" (trane-a99), "Log out". The rail and the tab bar are legacy navigators |
| `record.ts` | `V2RecordComponent`: the record page. It loads `record/<id>.json`, `connections/<id>.json` and `records.json` in one `resource`. It hosts the panel as the legacy pages do (`syncPanes`, `[data-pane]` clicks). The URL names one open track: opening a row writes it (the entry replaced); a link to a track opens its row and scrolls to it once. A track the record does not have drops from the URL. A new record starts at the top with only its featured track open |
| `track.ts` | `V2TrackComponent`: one track as a row that unfolds. Open, it loads the analysis and the evidence in a `resource` and draws `ListeningStripComponent` (waveform, lanes, tempo, the marks of the timed notes), then the chips of the track, its notes, and its connections behind a count. The play button plays the whole track from where it was left; a tap on the strip of a track that is not loaded cues it there |
| `connection.ts` | `ConnectionComponent`: one connection as a list row (cover, name, `MiniFigureComponent`, one line) that opens the whole figure in place. A row of the figure that has factors of its own unfolds them: a critic's words for a `contrast` factor, and for a factor with two clips the buttons A and B. A pair of tracks opens with its audible row unfolded. "Play A, then B" chains the two clips of the strongest factor that has them. Clip keys are `conn:<factor>:<track>:<a|b>` |
| `foot.ts` | `FootComponent`: the sources at the foot of a text, as author and year, each with its link |
| `tag-pane.ts` | `TagPaneComponent`: the pane `tag:<type>:<slug>` |
| `path-pure.ts` | Pure, tested (`path-pure.spec.ts`; trane-a99): `pathKind` (the words of a kind), `pathSpan` ("5 clips · 1953–1960"), `pathMark` (the id of the mark of a clip), `pathClipKey`, `pathChange` (when a path was made or changed, and how many clips are new), `firstSentence` |
| `paths.ts` | `V2PathsComponent` at `#/v2/paths`: one row per path of `paths.json`: what it follows, the title, the first sentence of the intro, the covers of its records in order, the clips and the years, and the day it changed when it grew |
| `path.ts` | `V2PathComponent` at `#/v2/paths/<id>`: the head of the path (the subject is a chip that opens its tag pane when it is a tag), the intro with its foot, the clips. It hosts the panel as the record page does. A new bundle loads the path again |
| `path-clips.ts` | `V2PathClipsComponent`: "Play the path" and one card per clip: the clip card of the legacy Threads tab (the same classes of `styles.css`), with the line of the writer, the reason of code under it, the "Listened" toggle and "New in this path". The clips chain on the one player; clip keys are `path:<path>:<track>` |

**The lines of the map** (`mapLines`). The map draws, for each record, its `MAP_BEST` (3) strongest connections, and a line shows when either of its two records keeps it. A line is alike, apart or both, as the lists of the record page read a connection (`groups`). Two records of one leader that are only alike are "obvious": each record keeps one such line, thin and grey. On a layer pill a line reads the two scores of that layer alone, from `LAYER_MIN` (0.1), and the strength is the larger one. A chosen point shows every connection it has (`linesOf`), and the card counts them as the lists do (`mapCounts`).

**The search** (`searchRecords`). The words are folded (lower case, no accents). A record matches when every word begins a word of one thing: its title, artist and year (rank 0), a person of `search.json` (1), a tag or one of its aliases (2), a tune (3). The reason of a row is the person with the role, or the type and the name of the tag. Inside a rank the records keep the order of `records.json`.

**The figure.** Five rows in a fixed order: Players (the social layer), Time (historical), Critics (critical), Sound, Tunes. One horizontal axis with a centre line: a bar to the right is the aligned score of the layer, a bar to the left its oppositional score, both from 0 to 1. A score under 0.05 draws no bar. A pale bar is a layer that a pair of tracks takes from its two records (`own` false). The two colours are the tokens `--alike` and `--apart` in `styles.css`, one pair per colour mode; text never wears them. Each bar carries its number as a tooltip, and the row an `aria-label`.

**The lists.** `groups()` splits the connections of a record by `shows` and `same_leader`: Alike (aligned, two leaders), Apart (oppositional; a pair of records of one leader stays here), More by the leader (aligned only, one leader). A connection that shows in both directions stands in both lists. Each list is in the order of its own sum. A track lists every connection it has; nothing is cut.

**The line of a list row** (`leadLine`). In an Apart list: the line of the strongest oppositional factor. Else the line of the strongest layer that is not the date. A pair of tracks leads with the strongest aligned factor of its own. An embedding factor never leads while another line exists.

**The texts.** The essay, the text of the featured track and the notes come from `texts` of the record file. The ingest pipeline writes them; a legacy record has none until a run of the pipeline reaches it (`trane-a100`). The page shows each part when it exists. A text renders as light markdown with the glossary pass.

**Not on the new pages:** Ask more (its subjects are legacy things), the rail, the tab bar, Edit mode, the click.

### The ingest pipeline

`trane/v2/ingest/` (trane-a96). A request names a Jellyfin album; a job at home turns it into a full record of the new version: its tracks, evidence, literature, pack, tags, connections, texts and panels, in the bundle and on the cloud host. No session is present. Marco's Jellyfin user is the only one mapped, so only he can ask (The Jellyfin link).

**The runner** (`runner.py`) is one worker: the user unit `trane-ingest` (`deploy/trane-ingest.service`), at `nice 19` on cores 0 to 9, with `~/.local/bin` on its `PATH` (the push calls `uv`). Every minute it takes the queued requests of `data/home.sqlite`, opens a job for each, and runs the runnable jobs, oldest first, one stage at a time. A stage writes its result, then joins `done`; a job that stops runs again from its stage.

- `Wait`: the stage hands the worker back; the job is `waiting` until its time (`result.wake_at`).
- A failure runs the stage again after 10 minutes, three runs in all (`settings.RETRY`, `TRIES`); then the job is `failed`. MusicBrainz's 503s and a model that times out heal this way.
- `Refused`: the job fails at once: the store already holds the folder (a legacy record, or another job's), or the folder holds no audio.
- `OverLimit`: the job is `stopped`. Each paid stage first checks that its estimate (`settings.ESTIMATE`) fits in what is left of the limit, and each budgeted call gets only that room.
- A worker that dies mid-stage leaves the job `running`; the next start puts it back to `queued`.

**The stages** (`stages.py`, `STAGES`), in order:

| Stage | What | Paid |
|---|---|---|
| `resolve` | The record row (`came_from` = `ingest:<job>`, `seed`, `jellyfin_id`) and its tracks, MusicBrainz release, credits, works, label and places, by the record code of the legacy import (`Import.record`). The id and the release group come from `content/canon.yaml` when the canon holds the record, else the slug of the title (an edition note such as "(Remastered 2007)" drops). `recorded_on` and `recorded` come from the session dates of the release (`musicbrainz.session_dates`: the begin dates of its recording relations). The Jellyfin item of each track, and the cover (`covers.cover`: the folder, the file tags, then the Cover Art Archive) | |
| `stems` | BS-RoFormer SW on the machine with the graphics card (`settings.gpu_host()`, `gpu_dir()`): the audio and the bench code go over, `bench/candidates/stems.py` runs there, the stems come back into the job folder for `TRANE_STEMS_FROM`. The card needs 5 GB free; it is also a games machine. When that machine is off or busy: Demucs at home at once, and `result.redo_stems` marks the record (pre-brief, Marco 2026-12-18). `restem` runs the stems again on the card later | |
| `evidence` | `beats`, `curves`, `lanes`, `notes`; `hearing` (four tracks at a time); `features` and `embed`; then `trane.v2.features load` and the waveform files of `data/analysis/<record>/` | hearing |
| `harvest` | `trane.v2.harvest.harvest`: sources, links, the Ask index. Oxylabs: 33 to 52 requests | select calls |
| `pack` | `trane.v2.pack.build`, kept as `data/v2/packs/<record>.json`; the reading stays in the job folder (`read.json`), so a run again groups only | reading, grouping |
| `tags` | `tags.classify` for the sentences of this record, then `tags.assign` over the library | classes |
| `connect` | `connect.classify` for the new linking texts, then the engine over the library with the packs of `data/v2/packs/`: the factors, the ranks, the featured track | classes |
| `write` | `write.write_record` with the section maps and the outliers of the record's ranks: the essay, the featured track and the notes into `texts` (the record's old ones go). A text that fails the check twice stays on the job (`result.failed_texts`, `texts.json`), never in `texts` | writing |
| `panels` | For each tag on the record that the type rule admits and that has no text yet: its pack, then a panel when the pack holds two independent sources (The tags). It stops when the next panel would pass the limit; a refresh of an older panel is left to a batch run. `TRANE_INGEST_PANELS=0` turns it off | reading, writing |
| `paths` | `paths.run` over the library (trane-a99, The paths): a stored path grows when a track of this record scores into it, and a new chain may become a path. The writer is called for those only. The stage spends `ESTIMATE["paths"]` (0.25 USD) at most, and never stops a job: with less than 0.05 USD of room it leaves the paths as they are | picking, writing |
| `build` | The v2 check and the v2 bundle; a snapshot of the store | |
| `push` | `scripts/push-cloud.sh --record <id>`: the v2 bundle, the analysis and the evidence JSON of the record, the covers, the sources, the Ask index, a snapshot, the shelf and the audio of the record. No code, no app, never a restart | |

**The cost.** Every paid call of the job writes a line in the job's ledger (`data/v2/ingest/<job>/ledger.jsonl`), except the hearing, whose lines stay in `data/evidence/hearing-ledger.jsonl` and count by the keys of the record's tracks. `costs` holds each stage's share, `cost_usd` the sum. The limit is `TRANE_INGEST_LIMIT_USD`, 3 by default. A single ingest pays the full model price; batch prices are for the bulk run (`trane-a100`).

**The job folder** `data/v2/ingest/<job>/`: `log.txt` (the whole log; a stage logs while it holds the store's writer, so the log never takes the store lock, and the runner copies its newest lines into the row between stages), `ledger.jsonl`, `read.json`, `texts.json`, `stems/`.

**Commands** (`uv run python -m trane.v2.ingest …`): `run` (the service), `once [--until STAGE]` (take the requests and run the jobs, holding each after a stage), `add <folder> [--seed] [--album]` (a job by hand), `status [<job>]`, `resume <job> [--from STAGE]`, `restem [<job> …]` (the records that took Demucs, or those named: the stems on the card, then `evidence`, `tags`, `connect`, `build` and `push` again; the hearing, the literature and the texts stay).

## The cloud host

One VPS: OVHcloud VPS-1 (2 vCores, 4 GB RAM, 40 GB NVMe), Gravelines, Debian 13, reached as `trane.marco-ferri.me`. The OVH console holds the account; the admin login is `debian` with sudo, by key only (jellyfin's ed25519 key). The push logs in as `trane`, which holds the same key. The DNS record is a plain A record at Cloudflare, not proxied: no Cloudflare and no Tailscale sit in the path, because both are unreliable from mainland China. `deploy/provision.sh <domain>` turns a fresh Debian into the host: Caddy, `uv`, the `trane` user, the systemd unit, SSH by key only, and a firewall that opens 22, 80 and 443 (TCP, and UDP for HTTP/3). It runs again without harm. Run it as `sudo bash provision.sh <domain>`: it gives `trane` the keys of the account that ran sudo, and writes `PasswordAuthentication no` into `/etc/ssh/sshd_config.d/00-trane.conf`, because sshd keeps the first value it reads and cloud images ship their own drop-in. `.python-version` pins 3.14: `requires-python = ">=3.14"` alone lets uv pick 3.15, for which `brotli` has no wheel, and the host has no compiler.

- Caddy (`deploy/Caddyfile`) gets the certificate from Let's Encrypt, speaks HTTP/2 and HTTP/3, compresses, sends HSTS, and proxies to `127.0.0.1:7070` with no buffering (the Ask stream).
- `trane.service` (`deploy/trane.service`) runs `uv run --frozen --no-dev python -m trane.server` as `trane` from `/srv/trane/app`, on loopback, with `TRANE_MUSIC=/srv/trane/music` and `TRANE_SHELF=/srv/trane/app/data/shelf.txt`. `/etc/default/trane` holds `TRANE_URL`. The `trane` user may restart it and read its journal through sudo, nothing else.
- `/srv/trane/app/.env` (mode 600) holds `OPENROUTER_API_KEY` and the home link (`TRANE_HOME_TOKEN`, `TRANE_HOME_URL`, `TRANE_SOURCE`). The host never fetches sources: the Oxylabs keys stay home. It never calls Jellyfin: the Jellyfin key stays home (The Jellyfin link).

Measured on 2026-11-06 against the host (Globalping, free public probes; HTTPS `GET /login`, a fresh connection each; ms):

| from | ping | TCP | TLS | first byte | total |
|---|---|---|---|---|---|
| Beijing (Tencent) | 172 | 152 | 159 | 159 | 800 |
| Shanghai (Tencent) | 180 | 207 | 204 | 207 | 887 |
| Guangzhou (Tencent) | 194 | 210 | 221 | 218 | 989 |
| Chengdu (Tencent) | 209 | 220 | 230 | 227 | 1292 |
| Shenzhen (Alibaba) | 216 | 440 | 514 | 329 | 2031 |
| Mumbai | 127 | 127 | 136 | 130 | 402 |
| Hyderabad | 143 | 158 | 205 | 155 | 561 |
| Lagos (no Ghana probe exists) | 107 | 107 | 119 | 110 | 523 |
| São Paulo (three networks) | 205–212 | 202–204 | 211–219 | 206–209 | 633–869 |
| Milan | 16 | 17 | 31 | 22 | 202 |

Every China probe got a 200: neither the name nor the address is blocked there. The total includes the probe's own DNS lookup (130–960 ms from China, cold, through Cloudflare's name servers); a browser pays it once. The China probes sit in data centres; a hotel or phone line is slower. Before the move, Brazil saw jellyfin at 249 ms and about 46 KB/s over Tailscale (11-03).

What lives where. Jellyfin holds the truth for the code, the content, the audio, the evidence (with the stems), the analysis, the sources, the Ask index and the v2 store. `scripts/push-cloud.sh` copies them over with `rsync`: the code, the content, the built app and `deploy/`; `data/build`, `data/build-v2` (when built), `data/analysis`, `data/covers`, `data/sources`, `data/ask/index.sqlite`; a fresh snapshot of the v2 store into `data/v2/backups/` (the host keeps the newest 14; the host's server never reads the store); only the JSON of `data/evidence` (52 MB of 3.1 GB since trane-a87, for 323 tracks: the server reads no stem); the shelf (`ls` of the music root) as `data/shelf.txt`; and, under `/srv/trane/music`, the audio of the tracks in `content/albums/*.yaml` (149, 2.7 GB) and of every other track that `audio.json` of the v2 bundle names (146 more, 1.7 GB, trane-a97). It restarts the service only when Python moved. The host holds the truth for two files the push never touches: `data/overrides.json` (Edit mode) and `data/users.sqlite` (the users, their marks, their Jellyfin users and the play queue). `scripts/pull-cloud.sh` brings `overrides.json` home, so git keeps it; it refuses when the home copy has uncommitted edits.

## The Jellyfin link

Trane counts Marco's plays in his Jellyfin, and searches his Jellyfin library (trane-a95). The cloud host keeps its own copies of the audio and serves them itself: no listener's path goes through home. Only a trane server talks to home, and only home talks to Jellyfin.

```
browser ──/api/play──▶ cloud trane ─ plays_out ─▶ Funnel ─▶ home process ─ plays ─▶ Jellyfin
                       home trane (7070) ─ plays_out ─▶ loopback ─┘
```

**The home process.** `trane/home.py`, run by the user unit `trane-home` (`deploy/trane-home.service`) from the live checkout, on `127.0.0.1:7071`, never on another address. Every route sits under `/trane-home`. Every route but `/health` needs `Authorization: Bearer <TRANE_HOME_TOKEN>` (compared in constant time); with no token set, they answer 503. Routes: `GET /search?q=`, `GET /album/<id>`, `POST /plays`, `POST /ingest`, `GET /ingest/<id>`, `GET /ingest?user=`. The home service on port 7070 runs with the login off, so it is never the door: the cloud host reaches only these routes.

**The Funnel path.** jellyfin publishes `https://<jellyfin's tailnet name>/trane-home` with Tailscale Funnel: `sudo tailscale funnel --bg --set-path /trane-home http://127.0.0.1:7071/trane-home`. The cloud host calls it as any public URL. It does not join the tailnet, and the tailnet policy has no rule for it (pre-brief q1 A). The rig's `/v1` shares the same Funnel host. `tailscale serve status` shows both.

**Users.** A trane user reports plays only when `jellyfin_users` in `data/users.sqlite` maps it to a Jellyfin user (a name or an id): `uv run python -m trane.users jellyfin marco <jellyfin user>`. Each server keeps its own map: the cloud host's and the home service's. Today only Marco is mapped. The library routes answer 403 for an unmapped user.

**A play.** The player reports a full track only; a clip never reports (pre-brief q3 A). It sends `start` on the first play of a track, `progress` once a minute while it plays, and `stop` when the track ends, when another track or a clip loads, or when the page goes away (`fetch` with `keepalive`). A pause is not a stop. The server resolves the track to its file under the music root (legacy: the album's `dir` and the track's `file`) and writes the event into `plays_out`. A server task, the forwarder (`trane/homelink.py`), sends the queue home in order, wakes on each new event and every minute, and deletes an event only when home names it as stored. After a failure it waits 30 s, doubling up to 10 minutes. So the queue survives a home outage, a Funnel outage and a restart.

**At home.** `POST /plays` stores each event in `data/home.sqlite`, once per source and event uid (`UNIQUE (source, uid)`; the queue gives each event a random uid, because an emptied queue gives its ids again), so a lost answer never counts a play twice. The sender thread delivers the queued plays to Jellyfin in order:

- the item: the event's own, else the path map (`Client.item_for`: every audio item's path under the music root as Jellyfin sees it, cached for an hour, read again on a miss at most once a minute). No item: `skipped`;
- **the count follows Jellyfin's rule** (trane-a101): Jellyfin counts an audio play when its session starts. It adds one to the play count and sets the last played date to now, whatever the stop position. Both paths count the `start` and never the `stop`;
- a **live** play (younger than 10 minutes) of the user who owns the session token goes through that session: `start` to `/Sessions/Playing` (status `counted`), `progress` to `/Sessions/Playing/Progress`, `stop` to `/Sessions/Playing/Stopped` (`sent`). The Playback Reporting plugin logs the play under the client `trane`, as it does for kay;
- a **late** play cannot be a session any more. Its `start` marks the item played for the user on the date of the start: `POST /UserPlayedItems/<item>?userId=&datePlayed=` with the API key. Jellyfin adds one to the play count and sets the last played date to that time (`counted`). Its `progress` and `stop` are dropped (`skipped`). Playback Reporting does not log it: it logs sessions only;
- a Jellyfin failure keeps the play queued and ends the round; five failures mark it `failed`.

**Two credentials, home only.** `TRANE_JELLYFIN_KEY` is an API key named `trane`: it reads the library and marks late plays. An API key belongs to no user, so its session reports count nowhere. `TRANE_JELLYFIN_USER_TOKEN` is a session of Marco's Jellyfin user `mferri`, device `trane` (Dashboard, Devices): it reports the live plays. It was made with Quick Connect, approved by the API key (`POST /QuickConnect/Initiate`, `POST /QuickConnect/Authorize?code=&userId=`, `POST /Users/AuthenticateWithQuickConnect`): no password is involved. Deleting the device ends it; live plays then fall back to the mark on their date.

**The first test** (2026-12-17, Jellyfin 12.4.0, one track, Marco's user). Start and stop with the API key: no change to the play count, and the session shows no user. The mark with a date an hour back: the count rose by one and the last played date was the date sent. Start and stop through the user session, 5 s apart: the count rose by one, Playback Reporting logged nothing. The same over 40 s with a progress report every 10 s: the count rose by one, and Playback Reporting logged the play (client `trane`, 40 s). Hence the progress reports, about one a minute. The restore after the deploy showed the rule: two live plays of 5 and 6 s had each added one to the play count. Jellyfin counts at the start of the session; the stop position does not matter (trane-a101).

**The map.** `uv run python -m trane.jellyfin map` fills `jellyfin_id` in the v2 store: a track by its path, a record by the album most of its tracks belong to. It prints the tracks with no item. Run it after the legacy import: the import replaces the legacy rows.

**Ingest requests.** `POST /ingest` stores the request (the Jellyfin album, its folder, the seed words, the user) as `queued` in `ingest_requests`. The ingest runner takes it: the request turns `taken` and names its job (`job`). `GET /ingest/<id>` returns the request with `job`: the stage, the stages done, the time and the cost so far, the limit, the error and the last log lines (`ingest.job.summary`), or null before the runner takes it. `GET /api/library/ingest/<id>` on a trane server passes it through. The job carries `stages` (the names of every stage, in order) and `ended` (when it ended, or null). `GET /ingest?user=` (`home.requests`) lists the requests of a user that have not ended and those that ended in the last 24 hours, the newest first, with no log; a request ends with its job (done, failed or stopped). `GET /search` gives each album its `request`: the newest request of that album that has not ended. The home screen of the new version reads all three (trane-a98; HTTP routes).

**Secrets.** The Jellyfin key and the session token live in the home `.env` only. The cloud host's `.env` holds `TRANE_HOME_TOKEN`, `TRANE_HOME_URL` and `TRANE_SOURCE=cloud`, written by `push-cloud.sh --env`. A new token: write it into the home `.env`, restart `trane-home` and `trane`, run `push-cloud.sh --env`.

## The login

Every route sits behind `login.Gate`, a pure ASGI middleware, so audio ranges and the Ask stream pass untouched. It is on unless `TRANE_AUTH=0`.

- A user is a row in `data/users.sqlite`: a name and an scrypt hash (`n=2^14, r=8, p=1`, 16 random bytes of salt). A name is lower case.
- A session is 32 random bytes in the cookie `trane_session`: `HttpOnly`, `SameSite=Lax`, `Secure` behind HTTPS, one year. The table keeps only its SHA-256. The gate caches a good session for 60 s and writes `last_seen` at most once an hour.
- A password is never typed in a terminal or a chat. `uv run python -m trane.users add <name>` makes the user and prints a one-time link, `/login?invite=<token>`, good for 24 hours. The user sets the password there (at least 10 characters, twice) and is logged in. `invite <name>` prints a new link: its use ends every session of the user. `list` shows the users, `rm` removes one.
- Five failed logins from one address in 15 minutes lock it for 15 minutes. Behind Caddy the address is the last `X-Forwarded-For` hop; the header counts only when the caller is loopback. An unknown name costs the same scrypt as a known one.
- `next` carries the hash the user came from: the login page fills it from `location.hash`, and the 303 returns there. Only a `#/…` value counts.
- In the app, a 401 from the server sends the browser to `/login` with the hash (`main.ts` wraps `fetch`). The tab bar shows "Log out" when `/api/me` says the login is on.
- The login page is plain HTML with inline CSS and the two Latin faces from `/media/`. It loads nothing from another host.

## Operations

- Cloud host: after a merge at home, `scripts/pull-cloud.sh` first (commit a changed `data/overrides.json`), then the build, then `scripts/push-cloud.sh` (`--env` writes the host's `.env`; `--dry-run` shows what would move). Logs: `ssh trane@trane.marco-ferri.me sudo journalctl -u trane -n 50`.
- Python change: `systemctl --user restart trane trane-home`.
- The home link: `systemctl --user status trane-home`, `journalctl --user -u trane-home`. The plays that reached home: `sqlite3 data/home.sqlite "SELECT source, event, status, note FROM plays ORDER BY id DESC LIMIT 20"`. The queue on the cloud host: `sqlite3 app/data/users.sqlite "SELECT count(*), max(error) FROM plays_out"`.
- YAML change: no restart, no build: the server rebuilds the bundle before the next read. The deploy still runs `uv run python -m trane.build` after a merge, so the check runs once. `app/` change: `cd app && npm run build`, no restart.
- `uv run python -m trane.build` prints the file and cover counts and the size (`234 files (99 covers), 4075 KB`), or the check's problems and exits 1.
- Logs: `journalctl --user -u trane`.
- A second instance for testing: `TRANE_PORT=<free port> uv run python -m trane.server`.
- Speed: `node scripts/perf.mjs http://localhost:<port>` prints the tables of the Request path section for a running server.
- After a harvest adds or changes texts in `data/sources/`: `uv run python -m trane.ask index`. No restart.
- The ingest runner: `systemctl --user status trane-ingest`, `journalctl --user -u trane-ingest`; the jobs: `uv run python -m trane.v2.ingest status`.
- After the v2 store changes (an import, new features, a new record by hand): `uv run python -m trane.v2.connect classify --budget <USD>` for the new linking texts, then `uv run python -m trane.v2.connect run`, then `uv run python -m trane.v2.check` and `uv run python -m trane.v2.build`. The classifier needs `OPENROUTER_API_KEY`; the engine needs no key and no network.

## Tests

Run `uv run pytest -q`. The suite lives in `tests/` and needs the uv `dev` group (`pytest`, `httpx2`).

- `tests/conftest.py` builds a synthetic library in `tmp_path`: two albums, `concepts.yaml`, `pairings.yaml`, `records.yaml`, `eras.yaml`, a fake mp3 and one analysis file. An autouse fixture points every path there, `build.BUILD` included: the bundle builds into `tmp_path` on the first `/content/` read of each test (the test client does not run the lifespan).
- `server.py` copies `MUSIC_ROOT`, the analysis directory and the evidence directory into its own names at import. The fixture therefore patches `trane.server.MUSIC_ROOT`, `trane.server.ANALYSIS`, `trane.server.EVIDENCE`, `trane.check.ANALYSIS` and `trane.covers.COVERS` as well as the `trane.content` paths. It points `trane.evidence.core.EVIDENCE` into `tmp_path` and `ML_PYTHON` at a missing file, so no test runs torch.
- The fixture replaces `covers._get`, so a test that reaches the network fails. Cover tests fake it.
- No test reads the real `content/`, `data/` or the music library. The `dist` fixture writes a fake build into `tmp_path` and points `server.DIST` at it; no test needs `ng build`.
- The frontend has its own specs: `cd app && npm test` runs Vitest over the pure modules (`core/viz.ts`, `core/md.ts`, `core/roll.ts`, `panel/panel.service.ts`, `shared/labels.ts`, `page/pure.ts`, `page/board-redirect.ts`, `v2/pure.ts`, `v2/path-pure.ts`) and two rendered components (`panel/text-pane.spec.ts`: the text pane and the listened ✓, through `TestBed` with stubbed services); 113 specs. The smokes in the deploy notes cover the shell, the page, the Threads tab, the Albums tab and the redirects. A spec run can show an older build: delete `app/dist` and `app/node_modules/.vitest-cache` before a run that must prove a change.
- `test_content.py` covers `slug`, the defaults, the sort order, the override merge, the `edited` flag, the atomic save, and the cache: a copy per call, invalidation on a changed file, a new album file and an override save, libyaml and the pure loader agree, a settled file parses once while a fresh one parses every time, `warm()`.
- `test_build.py` covers the bundle: every file from the fixture tree, the manifest and its stamps, the `.br` and `.gz` twins (from 1 KB, removed when a file shrinks), the covers (three sizes, one hash, hard-linked on a rebuild, a new name for a new picture, an unreadable original skipped, a new cached cover rebuilds on `ensure()`), the stop file (cousin, others, pairing, albums, no `match` or `folder`), the text files, a red check that writes nothing (the fixture lacks Beta's music file), a rebuild that replaces the old directory whole, the CLI, the server's rebuild on a changed YAML, an edit that rewrites the record and stop files but not the timeline, `ensure()` as a no-op and reading an existing manifest.
- `test_server.py` covers every route (the bundle files with the threads in the library, the record's `stop` and the concept payload; the ETag and the 304; the `.br` and `.gz` twins by `Accept-Encoding` with their own ETags, a small file sent plain, a twin by name 404, a cover as immutable WebP; a path outside the bundle; the immutable hashed build files), the 404 paths, the audio types, the provenance pass-through, the editable-field filter of `POST /api/edit`, gzip on the bundle and none on audio or the Ask stream, and the app: the index fallback, a built file, a path outside the build, the missing build.
- `test_timeline.py` covers the records index and the one-line timeline, the eras, the intro text file, folder matching, states, cousins, the sort order, the citation reader and resolver, and the references in the stop file.
- `test_check.py` sets up a clean library, then breaks one thing per case and expects its line.
- `test_covers.py` covers each cover source, the cache, the miss file and its retry, and transient failures.
- `test_scaffold.py` covers the skeleton from file names, multi-disc sets, duplicate titles, the record id, and no overwrite.
- `test_literature.py` covers quote matching, text extraction (HTML, EPUB, text), the Oxylabs and direct fetch paths with fakes, the `.env` reader, the literature loader and citations, the album payload and its literature notes, every literature and source check, the `intro` and `eras` files, and the CLI. `sources.SOURCES` points into `tmp_path`; `_oxylabs` and `_direct` fail on use unless a test fakes them.
- `test_evidence.py` covers the stage cache (fresh, version bump, input re-run, force), track selection, the missing ML venv, the bar rule, chord parsing, the chart phase on synthetic chroma, the digest rows, the evidence route, the solo lane merge (dataset notes inside the transcribed solos, machine notes elsewhere) and the analysis packing. The `stages.py` stages themselves need audio and the ML venv; the bench runs them (`bench/candidates/production.py`).
- `test_ask.py` covers chunking, the incremental index, the query syntax, every rule of the citation check, the loop with a scripted fake model (grounded answer, fallback, bad tool arguments, cut-off, cost cap, step limit, wall clock), the tools, the context block, cost pricing and the two Ask routes. The fixture points the index and the run log into `tmp_path`, and `trane.ask.model._post` fails on use.
- `test_login.py` turns the login on (every other test runs with `TRANE_AUTH=0`, set by the autouse fixture, and a users database in `tmp_path`). It covers 401 on every API, bundle and audio path, the 303 to `/login`, the public login page with no outside URL, the invite (single use, short or unequal passwords), login and logout, `next` kept inside the app, the lockout and the ignored outside `X-Forwarded-For`, the unknown user, a new invite ending old sessions, a removed user, the fonts passing the gate, the gate off, the CLI and the database's mode, and the shelf file.
- `test_marks.py` covers the listened marks (trane-a76): `clip_key`, `mark_ids`, the store (the first day kept, per user, `remove` drops them), `/api/me` and `/api/mark` (set, take off, 404 for an unknown kind or id), `TRANE_LISTENER` with the login off, and two logged-in users who each see only their own marks.
- `test_v2_ingest.py` covers the ingest pipeline with fake stages: the order, the costs (the job's ledger and its hearing lines), a failure that runs again and then fails, `resume` and `--from`, a wait, the limit, a refusal, a run held by hand, `restem`; a request that becomes a job once; the stems from the graphics card and from Demucs when it is off; the resolve of a Jellyfin folder (the session dates, the edition note, a second run, a folder another job holds); the texts with their place and reason, failures left on the job; the bundle's foot; the outliers and the outlier note. `test_jellyfin.py` checks that the status of a request carries its job, and the routes of the home screen (trane-a98): the record that the search names for an album Trane holds, the request it names until the job ends, the list of open and fresh requests per user, the events of a job with home away in the middle, and `library` in `/api/me`.
- `test_v2_layout.py` covers the map (trane-a98): the same input in any order gives the same map; the long side and the room between points; connected records nearer than the others; a record with no connection at the rim; a new record that moves the old places little; one, two and three records.
- `test_features.py` covers the measured features (trane-a87) on made signals: the swing ratio at made ratios and its absence without a pattern, the beat level, the bass facts and states, a steady beat against a free one, the chord decoder, the lead shares; the stage cache with a wanted and a paid stage; the refusal of `hearing` without a budget, its budget stop and the cleaning of an answer with a faked model; and the store rows: absent as null, ids kept by a second load, rows that left the stage listed, the spread of a record.
- `test_cache.py` covers the versioned bundle (immutable with the current `v`, `no-cache` without or with an old one), an edit moving the version, the shell's version and stop list with its ETag, and the hour of freshness on analysis and evidence with the evidence's 304.
- `test_v2_store.py` covers the v2 store (trane-a90): the migrations, the refusal of a tagging with no origin and of a factor with no evidence, the tag id and its type, one tagging once, the rollback, the snapshots; the import on the fixture with a faked MusicBrainz (records, every shelf track, ids, credits, each origin kind, a moment, quotes tested against the stored text, no legacy note as origin, a second run, `content/` untouched); the check (green after the import, broken references found); the build (every contract file, `search.json`, `map.json` and a second build that moves no point, a red check that writes nothing, the legacy build leaving `data/build-v2/` alone) and the `/content/v2/` route. `mb._fetch` fails on use.
- `test_v2_connect.py` covers the connection engine (trane-a91) on a store of four records made in the test: the role weights, a producer who is no player, a guest; the date span; places, depths, the noise rule, a tail pair and an opposite pair, an absent value, a record as the mean of its tracks, mutual embedding neighbours; the two-layer rule, the common-ground rule, a track connection with the layers of its records, factor ids kept and a gone factor deleted unless a path holds it; the check and the bundle; the ranks and the featured track; the clips (a curve window, the bass states, the tracked beats, the theme); the rules of the second round (the date is no reason, an era of ten years, one track does not speak for a record, a measure that follows the tempo counts once, the leader is the artist, a line for one track is a guest, a critic's contrast, the tag of one leader, a common term); the same work on two records; passages through a built Ask index, the person rule, a list that is no passage, a quote, the rare terms; the class check, the classifier with a faked model, its budget stop, the engine with and without classes; the marking page over HTTP, the marks of a session, and the report between its markers.
- `test_v2_app.py` covers what the server does for the new screens (trane-a97): the audio and the evidence of a track that only the store holds, a file that is gone and a path outside the music root, `audio.json` not served, one mark for a record and its legacy album, a mark of a record that only the new version holds, and a play of a store track queued by its file. `conftest.py` points `v2_build.BUILD` into `tmp_path` for every test.
- `test_v2_harvest.py` covers the harvest job (trane-a94) with a recorded search, recorded pages and a faked model: URL keys, the deny list, the wanted hosts, page titles; the queries and the ranking; the page tags and JSON-LD; a name or a year kept only when stated; the ids; the excerpt of a long text; the whole job (a denied shop, a thin page, a 404, a text that names nothing and gets no call, a rejected listing kept out of the library, a stored text tied under its id, a new text with its stance, a wanted book, an index tie, the pack's hand-over, the catalogue); a second run that fetches and asks nothing twice; the limits; a failed call; the comparison with a hand-made harvest; the scratch copies.
- `test_v2_writing.py` covers the writing (trane-a92) with no model call: which passages count; the fair cap; a claim dropped for a quote that is not in its passage or a name from outside it; the count of independent sources (one author, a reprint, a twin text, a record claim kept apart from a track claim); the featured track; the text check (names, numbers, decades, quotation marks, citations, style, teleology, the limit, a title with a mark); the second call after a failed check, a text that fails twice, notes that fail; a note placed by a section map, a note refused for its time or its reason, a track with a map and no claim; the ledger lines, a failed call and a cut reply; the shared call with no output cap.
- `test_v2_paths.py` covers the paths (trane-a99) on a store of five records made in the test, with a fake model: a term path by the moments of its quotes, one track per record, the share of one leader, a player path that needs connections and three leaders, a measure path and its turned reading; the run (the kept and the refused chains, no budget no call, a reply with a line too many, a name from memory); a new record that grows only the path it scores into, with the old steps in order and the factors of the links kept; the check; the two bundle files; the mark of a clip that stays when the path grows.
- One test is a strict xfail: `POST /api/edit` with a non-numeric value returns 500, not 400.

`bench/` measures analysis accuracy, not code correctness.
