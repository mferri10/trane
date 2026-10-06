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

## Components

| Path | Role |
|---|---|
| `trane/server.py` | HTTP routes: JSON API, audio streaming, static files |
| `trane/content.py` | Loads the YAML content. Merges browser edits from `data/overrides.json` |
| `trane/analyze.py` | Offline audio analysis with librosa. Writes one JSON file per track |
| `content/albums/*.yaml` | One file per album: tracks, form, sections, notes |
| `content/concepts.yaml` | Concept cards. Notes and pairings link to them by `id` |
| `content/pairings.yaml` | A/B clip comparisons across albums |
| `data/analysis/` | Generated analysis. Git ignores it |
| `data/overrides.json` | Timing edits saved from Edit mode. Committed data |
| `web/index.html`, `web/app.js`, `web/app.css` | The single-page app. Vanilla ES module, hash routing |
| `web/downloads.html` | Standalone checklist of records to get |
| `bench/` | Listening bench: truth set, candidate methods, scoring. Its own uv project on Python 3.12. See `bench/README.md` |
| `docs/pedagogy.md`, `docs/ux-map.md` | The learning charter, the route map and the stop template. Every screen obeys them |
| `docs/listening-review.md` | Measured accuracy of each way to map a track, and the recommended stack |

## Data flow

1. An author writes an album YAML file. The `dir` field names the album folder in the music library.
2. `uv run python -m trane.analyze` reads each track's audio. It writes `data/analysis/<album>/<track>.json`.
3. The server reads the YAML on every request. A content change needs no restart.
4. `content.load_albums()` applies `data/overrides.json` on top of the YAML. An overridden item carries `edited: true`.
5. The browser fetches the library, the album, and the track analysis. It draws the views from that JSON.
6. In Edit mode, the browser posts timing changes. The server writes them to `data/overrides.json`.

An album appears in the app only when it has a YAML file. Folders in the library without YAML stay hidden.

## Content model

- An **album** has metadata, an `intro` in light markdown, and a list of tracks. `companion: true` lists it under "Companions".
- A **track** has a `file` in the album folder and an `id`. The `id` defaults to a slug of the title.
- A **form** describes the chorus grid: bar count, beats per bar, `anchor` (time of bar 1), optional chords.
- A **section** is a coloured span. It ends where the next section starts. `kind` is one of `sax`, `piano`, `bass`, `drums`, `head`.
- A **note** is a timed listening note. It links to concept ids.
- A **pairing** sets clip `a` against clip `b`. Each clip names an album, a track, a start and an end.

Every form, section and note needs an `id`. Overrides use the key `<album>/<track>/<item>`.
Edit mode can change only `t`, `start`, `anchor` and `beatsPerBar`.

## HTTP routes

| Route | Response |
|---|---|
| `GET /api/library` | Album summaries, concepts, pairings |
| `GET /api/album/{album}` | Full album with overrides applied |
| `GET /api/analysis/{album}/{track}` | Analysis JSON. 404 when the track is not analyzed |
| `POST /api/edit/{album}/{track}/{item}` | Saves editable fields for one item |
| `GET /api/owned` | Folder names in the music library |
| `GET /audio/{album}/{track}` | The audio file. Range requests work |
| `GET /downloads` | `web/downloads.html` |
| `/static/*` | Files in `web/` |
| any other path | `web/index.html` |

The edit endpoint has no authentication. Access control is the tailnet.

## Audio analysis

`analyze.py` produces these fields per track:

| Field | Meaning |
|---|---|
| `duration`, `tempo` | Track length in seconds. Global tempo estimate |
| `peaks` | Waveform, 1600 bins, normalised to the loudest bin |
| `beats` | Beat times from the librosa beat tracker. The form grid and the click use them |
| `localTempo` | Tempo curve from 6 s windows |
| `pulse` | Beat steadiness, 0 to 1, over 12 s windows. Half and double time count as one tempo |
| `percussive` | Share of energy in the percussive layer. Drum solos rise here |
| `energy` | Normalised loudness |
| `boundaries` | Candidate section boundaries from MFCC and chroma novelty |

Curves have one point per 0.5 s (`curveStep`).

Without arguments, the analyzer processes only tracks with no output file.
An argument is a substring filter on `<album>/<track>`. A filtered run re-analyzes matching tracks.
One track takes about 15 s.

## Frontend

- `app.js` routes on the URL hash: home, `#/album/<id>`, `#/album/<id>/<track>?t=<s>`, `#/pair/<id>`.
- The track view draws one canvas: section strip, waveform, note markers, and the pulse curve.
- The form panel shows the bar grid. Bar starts come from the beat closest to `anchor`, then every `beatsPerBar` beats.
- The click track uses the Web Audio API. It plays on each tracked beat, with an accent on bar 1.
- Lock-screen controls use the Media Session API.
- Concept cards open in a bottom sheet.
- `localStorage` holds the Edit and Click toggles only.
- `downloads.html` holds its record list inline. It ticks a record when `/api/owned` has a matching folder.

## Operations

- Python change: `systemctl --user restart trane`.
- YAML or `web/` change: no restart.
- Logs: `journalctl --user -u trane`.
- A second instance for testing: `TRANE_PORT=<free port> uv run python -m trane.server`.

## Tests

Run `uv run pytest -q`. The suite lives in `tests/` and needs the uv `dev` group (`pytest`, `httpx2`).

- `tests/conftest.py` builds a synthetic library in `tmp_path`: two albums, `concepts.yaml`, `pairings.yaml`, a fake mp3 and one analysis file. An autouse fixture points every path there.
- `server.py` copies `MUSIC_ROOT` and the analysis directory into its own names at import. The fixture therefore patches `trane.server.MUSIC_ROOT` and `trane.server.ANALYSIS` as well as the `trane.content` paths.
- No test reads the real `content/`, `data/` or the music library. `/downloads`, `/` and `/static` read the real `web/` files.
- `test_content.py` covers `slug`, the defaults, the sort order, the override merge, the `edited` flag and the atomic save.
- `test_server.py` covers every route, the 404 paths and the editable-field filter of `POST /api/edit`.
- One test is a strict xfail: `POST /api/edit` with a non-numeric value returns 500, not 400.

`bench/` measures analysis accuracy, not code correctness.
