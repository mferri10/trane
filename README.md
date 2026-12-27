# Trane

A self-hosted listening app for working backwards from free jazz to what came before it:
bebop, hard bop and modal jazz. It plays albums from the local music library and shows what
to listen for as the music plays: the form grid, a click track, who is playing, how steady
the beat is, and listening notes linked to short concept explanations. **Pairings** set a
1950s clip against a free-jazz clip that answers it.

How the app teaches, and the one path through it: `docs/pedagogy.md` (the learning charter) and
`docs/ux-map.md` (routes and the stop template).

Served at **https://trane.marco-ferri.me**, a small VPS in Europe (OVHcloud VPS-1, Gravelines, France), behind its own login.
Jellyfin, at home, does the heavy work (the analysis; the stems come from a machine with a graphics card) and pushes the results there. The home service on the
tailnet, on port 7070, runs without the login as a fallback. No Docker.
Designed for the phone first.

## Running it

```sh
systemctl --user status trane      # systemd user service, starts at boot
systemctl --user restart trane     # after changing Python code
journalctl --user -u trane -f      # logs
```

Content (YAML) is re-read on every request, so editing annotations doesn't need a restart.
Frontend files are static, so a browser reload is enough.

To run by hand: `uv run python -m trane.server` (env: `TRANE_PORT`, default 7070;
`TRANE_HOST`, default 0.0.0.0; `TRANE_MUSIC`, default `/mnt/media1/Music`; `TRANE_AUTH=0` turns the login off).

### The cloud host and the login

```sh
scripts/pull-cloud.sh                 # bring the host's Edit-mode overrides home (commit them)
scripts/push-cloud.sh                 # code, app, bundle, data and the 149 MP3s to the host
uv run python -m trane.users add ann  # on the host: a new user and a one-time link to set the password
```

Every route needs a session, except `/login`. A password is never typed in a terminal: `add` and `invite`
print a link, and the user sets the password on that page. `docs/architecture.md`, The cloud host and The login,
has the rest.

## Layout

```
trane/
  server.py       Starlette app: JSON API, audio streaming (range requests), static files
  content.py      loads content/*.yaml and merges in browser edits (data/overrides.json)
  analyze.py      precomputes per-track audio analysis → data/analysis/<album>/<track>.json
  scaffold.py     album YAML skeleton from a library folder and its tags
  check.py        validates content against itself and the library
  covers.py       record covers: embedded art, folder image, Cover Art Archive
  sources.py      literature harvest: search, fetch, ingest, quote verification
content/
  records.yaml    every record on the page, owned or not: role, cousin, match terms
  eras.yaml       spans of jazz history between the stops
  albums/*.yaml   one file per album: tracks, form, sections, listening notes
  concepts.yaml   concept cards and glossary terms: aliases to underline, a clip to hear
  pairings.yaml   A/B clip comparisons across albums
  threads.yaml    one concept followed across the albums, clip after clip
  sources.yaml    bibliographic records of the literature
  literature/*.yaml  per album: short verified quotes, each with a source and a target
  intro.md        optional: the text before the first stop
  landing.md      the manifesto, on the About tab: a front matter with three ids the check proves, a lead, four sections, 120 words at most
  about.md        how a track is annotated, on the About tab: one track's ids, a digest, a lead, eight steps
data/
  analysis/       generated, gitignored. Rebuild with `uv run python -m trane.analyze`
  overrides.json  timings nudged in Edit mode (committed; this is hand-checked data)
  covers/         cached covers, gitignored
  users.sqlite    users, sessions and listened marks, gitignored
  sources/        source texts the quotes are verified against, gitignored
app/
  src/app/core/      services (data, player, marks, glossary, Ask, route, sheet) and pure modules (viz, roll, md), with their tests
  src/app/shared/    the strip, the note roll, the form panel, the player bar, the sheet, markdown, the pane-link and label helpers
  src/app/page/      the page (the head, the blocks, the cards), the rail, the tab bar, the Threads tab, the redirects
  src/app/panel/     the split pane and its panes (excerpt, concept, thread, pair, text, Ask)
  src/app/views/     the album page: its tab strip, the intro, the track sections, the VERBATIM band
  dist/browser/      the build (`npm run build`), gitignored; the server serves it at `/`
```

Music lives in `/mnt/media1/Music`, one folder per album named `Artist__Year__Album`, mixed
in with plenty of non-jazz. Albums only appear in the app once they have a YAML file in
`content/albums/`. The folder year is often a reissue year; YAML years are recording years.

Adding an album: run the skill `/annotate-album <folder>` (rules in `docs/annotation-guide.md`). By hand:

```sh
uv run python -m trane.scaffold <folder>   # writes content/albums/<id>.yaml (never overwrites)
uv run python -m trane.analyze             # analysis for the new tracks
uv run python -m trane.check               # one line per problem, exit 1 if any
```

Then point the record in `content/records.yaml` at it (`album: <id>`, `featured: <track>`).

### Routes

The page is trane-p5. The Status column of `docs/ux-map.md` says which rows are built today.

| Path | What |
|---|---|
| `/#/` | opens the new version, `/#/v2`: the board of the records; "Legacy" in its head opens `/#/stops` |
| `/#/stops` | the page of the first version: a short head (the manifesto's lead), then the twelve stops in recording order as blocks, era headers between them |
| `/#/stops/<id>?p=<panes>` | the page scrolled to one stop; `p` the pane stack (excerpt, concept, thread, pair, text, ask) |
| `/#/threads`, `/#/threads/<id>` | the Threads tab: the six threads; one unfolds to its clips in order, each linking to its stop |
| `/#/albums` | the Albums tab: every record in recording order |
| `/#/about` | the About tab: the manifesto, and how a track is annotated, step by step, with pictures from one track |
| `/#/album/<id>` | the album page: its head, every track whole, the VERBATIM band of excerpts at the bottom |
| `/#/album/<id>/<track>?t=90` | the album page scrolled to that track, optionally at a time |
| `/#/stop/<id>`, `/#/pair/<id>`, `/#/thread/<id>`, `/#/concept/<id>`, `/#/board` | redirect into the page or the Threads tab (`docs/ux-map.md`, Routes) |
| `/downloads` | redirects to `/` |
| `/login`, `/logout`, `/api/me` | the login page (and `?invite=` to set a password), the logout, who is logged in and their listened marks |
| `/content/<file>` | the content bundle (`docs/architecture.md`): `timeline.json`, `library.json`, `stop/<id>.json`, `record/<id>.json`, `concept/<id>.json`, `text/<id>.json`, `landing.json`, covers |
| `/api/analysis/<album>/<track>`, `/api/evidence/<album>/<track>` | JSON: the track's analysis; the evidence behind it |
| `POST /api/edit/<album>/<track>/<item>` | saves `t` / `start` / `anchor` / `beatsPerBar` |
| `/api/owned` | folder names in the Music library |
| `POST`/`DELETE /api/mark/<kind>/<id>` | sets or takes off the user's listened mark on a `stop`, a thread `clip` or an `album` |
| `/api/cover/<record>` | cover image, or a placeholder SVG |
| `POST /api/ask`, `/api/ask/<run>` | Ask more: start a question; stream its answer (`docs/ask.md`) |
| `/audio/<album>/<track>` | the audio stream (range requests) |

Any other path answers the app shell.

## Audio analysis

`analyze.py` uses librosa to produce, per track:

- **peaks**: the waveform.
- **beats**: the beat tracker's output. This drives the form grid and the click.
- **pulse** ("steadiness of beat"): how stable the dominant tempo is over a 12 s window, with
  half and double time treated as the same tempo. Calibrated on this library:
  Rollins swinging sits around 0.95–1.0, Ayler's trio around 0.1–0.4, and drum solos that
  play across the beat dip in between. An earlier autocorrelation-sharpness version was
  dropped: it scored dense, steady swing lower than it should and couldn't separate it from
  free playing.
- **percussive / energy / boundaries**: texture curves and candidate section boundaries.

Run `uv run python -m trane.analyze` after adding an album (it only does missing tracks), or
`… -m trane.analyze blue-7` to force one. It takes about 15 s per track.

**How annotations get placed.** The model can't hear the audio. Section and note times were
placed by reading the analysis: energy per frequency band shows when it's bass alone, when
the cymbals vanish, or when a drum solo starts. Chorus boundaries come from the beat grid.
Where these cross-check, they agree to about a second. Anything else is approximate and
meant to be nudged in Edit mode. The scratch scripts used for this (`bands.py`, `peek.py`)
lived in the session scratchpad. They're worth promoting to `trane/tools/` before writing the
next album.

## Content schema (records.yaml)

```yaml
- id: spiritual-unity
  title: Spiritual Unity
  artist: Albert Ayler Trio
  year: 1964              # recording year
  role: avant             # classic | avant (needs cousin_of) | also (neither strand)
  cousin_of: saxophone-colossus
  # stop_of: <classic id>  # role: also only: the record joins that stop as a further card
  album: spiritual-unity  # album YAML id, when one exists
  featured: ghosts-first-variation
  match: [ayler, spiritual unity]   # regex terms, all must hit the folder name
  mbid: …                 # optional MusicBrainz release-group id for the cover
  why: Same tenor saxophone …       # why to get it
  # stop fields (docs/ux-map.md): question, pairing, history, personnel, reception, importance,
  # relation, essay, canon, returns, links
```

`content/eras.yaml`: `id`, `from`, `to` (empty = open), `title`, `short`, `body`, `places`,
`people`, `sources`.

## Content schema (album YAML)

```yaml
title: Saxophone Colossus
artist: Sonny Rollins
year: 1956
dir: Sonny_Rollins__1956__Saxophone_Colossus   # folder in the Music library
status: draft           # draft | checked (set only by an action that verifies the album)
companion: false        # old key; records.yaml role: avant now makes an album a companion
blurb / recorded / personnel / intro            # intro is light markdown (**b**, *i*, - lists)
tracks:
  - title: Blue 7       # list only the tracks you annotate
    file: "05 blue 7.mp3"
    id: blue-7          # optional, defaults to a slug of the title
    disc: 1             # optional, for multi-disc sets
    summary: …
    form:               # optional: an ordered list of form spans; enables the grid + click
      - id: form        # the first span keeps the id `form` (old Edit-mode saves still move it)
        kind: chorus    # chorus (default) | vamp | break | free | rubato
        start: 0.5      # where the span begins; it ends where the next span starts
        anchor: 0.5     # time of bar `firstBar` (default 1); defaults to start
        anchorBy: dataset   # dataset | chart | downbeat | repeat (see trane.spans)
        source: dataset
        name: 12-bar blues
        key: B♭
        bars: 12
        perRow: 4       # or rows: [12, 12, 4, 12] for an uneven form
        beatsPerBar: 4  # tracked beats per bar (8 if the tracker counts a double-time feel)
        before: Drum intro   # label shown before the first span
        chords: [B♭7, …]  # optional, one per bar
        barTimes: [0.5, 2.38, …]  # optional explicit bar starts where the tracker fails
      - {id: form-drums, start: 238.6}   # re-anchors; takes name, bars, chords … from the span before
      - {id: form-coda, kind: rubato, start: 640}
    sections:           # coloured strip; kind ∈ sax | piano | bass | drums | head
      - {id: piano, start: 173.8, label: Flanagan, kind: piano}
    notes:
      - {id: theme, t: 44.2, title: …, concepts: [thematic-improvisation], text: …}
```

A section ends where the next one starts. Every note, section and form span needs an `id`,
because that's the key Edit mode saves against. The ids are unique within a track.
The old single `form:` mapping still loads, as a list of one span.

`uv run python -m trane.spans <album>/<track>` proposes bar-1 anchors for the spans in content,
without an ear: a dataset chorus start, else the chord-chart chroma (`phase` stage), else the
nearest tracked downbeat. `--propose` drafts a span list from the section starts. It prints
YAML and writes nothing.

Notes, sections and form spans take optional provenance: `source: analysis | dataset | literature`
and `checked: true | false`.

## Content schema (literature)

`content/sources.yaml`, one record per source:

```yaml
- id: schuller-1958-rollins
  author: Gunther Schuller
  title: Sonny Rollins and the Challenge of Thematic Improvisation
  in: The Jazz Review       # journal, magazine or book that holds it
  year: 1958
  kind: article             # book | chapter | article | liner | review | interview | oral-history | web
  url: …                    # link out, when one exists
  publisher / shelf / note  # optional
  isbn: "9780684831909"     # optional, quoted; ISBN-10 or ISBN-13
  doi: 10.2307/779339       # optional, bare DOI
```

`content/literature/<album>.yaml`, one entry per excerpt:

```yaml
- id: schuller-motif
  source: schuller-1958-rollins
  page: "p. 6"
  quote: "short and verbatim"   # at most 80 words; "..." marks a cut
  why: One line on why it matters.
  track: blue-7                 # optional
  t: 70                         # optional, needs track
  concepts: [thematic-improvisation]
```

Every quote must be found in `data/sources/<source>.txt`. Harvest with `uv run python -m trane.sources` (`search`, `fetch`,
`ingest`, `find`, `verify`, `wanted`). The Oxylabs pair (`OXYLABS_USERNAME`,
`OXYLABS_PASSWORD`) comes from the environment or a gitignored `.env`.

## Known gaps

- **Strode Rode**: the anchors after about 255 s are not re-checked; the repeat no longer fits
  whole choruses there. The head out may be partial.
- **Moritat**: the head is 31 bars from its anchor to the first solo; the solo re-anchor absorbs it.
- Audio playback from the phone is untested. Lock-screen controls are wired up through the
  Media Session API.
- Between two span anchors the grid follows the tracked beats. If the tracker drifts inside a
  span, the grid drifts with it until the next span.

## Next steps

1. **Massey Hall + Never No Lament** as one unit. The free pairings are already on disk:
   "Cotton Tail" (1940) ↔ "Wee" (1953) on rhythm changes, and "Perdido" 1942 ↔ 1953.
   Main topics: playing the changes, contrafacts, swing → bebop.
2. **New downloads, in priority order:** *Our Man in Jazz*, *The Shape of Jazz to Come*,
   *Kind of Blue*, *Giant Steps*, *We Insist!*, *Jazz in Silhouette*. Records not on disk
   show grey. Each needs a YAML file plus an analysis run.
3. **Features worth adding:**
   - Promote the band/texture scripts into `trane/tools/` and add an "instrument activity"
     lane (bass-only, cymbals, horn) to the timeline. It's the evidence the notes are based
     on, so it should be visible.
   - A tempo view to show tempo switches (*Brilliant Corners*) and the tempo vanishing in
     free playing.
   - Concept "threads": follow one idea (the drummer's role, the bass's job) across albums
     in date order.
   - Cache the library on the phone for flaky connections.

## Licence

MIT. See `LICENSE`.
