# Trane

A self-hosted listening app for working backwards from free jazz to what came before it:
bebop, hard bop and modal jazz. It plays albums from the local music library and shows what
to listen for as the music plays: the form grid, a click track, who is playing, how steady
the beat is, and listening notes linked to short concept explanations. **Pairings** set a
1950s clip against a free-jazz clip that answers it.

How the app teaches, and the one path through it: `docs/pedagogy.md` (the learning charter) and
`docs/ux-map.md` (routes and the stop template).

Served over the tailnet at **http://jellyfin:7070**. No Docker, no cloud.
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
`TRANE_HOST`, default 0.0.0.0; `TRANE_MUSIC`, default `/mnt/media1/Music`).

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
  records.yaml    every record on the timeline, owned or not: role, cousin, match terms
  eras.yaml       spans of jazz history between the stops
  albums/*.yaml   one file per album: tracks, form, sections, listening notes
  concepts.yaml   concept cards and glossary terms: aliases to underline, a clip to hear
  pairings.yaml   A/B clip comparisons across albums
  sources.yaml    bibliographic records of the literature
  literature/*.yaml  per album: short verified quotes, each with a source and a target
  intro.md        optional: the text before the first stop
data/
  analysis/       generated, gitignored. Rebuild with `uv run python -m trane.analyze`
  overrides.json  timings nudged in Edit mode (committed; this is hand-checked data)
  covers/         cached covers, gitignored
  trace.json      records heard (first date), gitignored
  sources/        source texts the quotes are verified against, gitignored
web/
  index.html, app.css           the app shell: sticky player bar, sheet
  router.js, player.js, …       vanilla ES modules, hash routing, no build step
  views/*.js                    one module per route
```

Music lives in `/mnt/media1/Music`, one folder per album named `Artist__Year__Album`, mixed
in with plenty of non-jazz. Albums only appear in the app once they have a YAML file in
`content/albums/`. The folder year is often a reissue year; YAML years are recording years.

Adding an album:

```sh
uv run python -m trane.scaffold <folder>   # writes content/albums/<id>.yaml (never overwrites)
uv run python -m trane.analyze             # analysis for the new tracks
uv run python -m trane.check               # one line per problem, exit 1 if any
```

Then point the record in `content/records.yaml` at it (`album: <id>`, `featured: <track>`).

### Routes

| Path | What |
|---|---|
| `/` | the timeline: classics on top, avant cousins below, eras between; overview toggle; index of pairings, companions, concepts |
| `/#/stop/<id>` | a stop: the question and its clips, the classic, its avant cousin, the doors to theory and the pairing, both albums |
| `/#/stop/<id>/theory` | the stop's essay, its sources, and what was written about both albums |
| `/#/album/<id>` | album page with intro, personnel, track list and "What was written" |
| `/#/album/<id>/<track>?t=90` | listening view, optionally starting at a time |
| `/#/pair/<id>` | pairing view |
| `/downloads` | redirects to `/` (records not on disk show grey on the timeline) |
| `/api/library`, `/api/album/<id>`, `/api/analysis/<album>/<track>` | JSON |
| `POST /api/edit/<album>/<track>/<item>` | saves `t` / `start` / `anchor` / `beatsPerBar` |
| `/api/owned` | folder names in the Music library |
| `/api/timeline` | records by year with state (`not_owned`, `owned`, `draft`, `checked`), cousin, heard date, the eras and the intro |
| `POST /api/heard/<album>` | marks the album's record as heard (the player calls it when a full track ends) |
| `/api/cover/<record>` | cover image, or a placeholder SVG |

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
  album: spiritual-unity  # album YAML id, when one exists
  featured: ghosts-first-variation
  match: [ayler, spiritual unity]   # regex terms, all must hit the folder name
  mbid: …                 # optional MusicBrainz release-group id for the cover
  also_hear: [our-man-in-jazz]      # ids, or {id, why}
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
    form:               # optional, enables the grid + click
      id: form
      name: 12-bar blues
      key: B♭
      bars: 12
      perRow: 4
      beatsPerBar: 4    # tracked beats per bar (use 2 if the tracker counted half notes)
      anchor: 0.5       # time of bar 1, chorus 1
      before: Drum intro   # label shown before the anchor
      chords: [B♭7, …]  # optional, one per bar
    sections:           # coloured strip; kind ∈ sax | piano | bass | drums | head
      - {id: piano, start: 173.8, label: Flanagan, kind: piano}
    notes:
      - {id: theme, t: 44.2, title: …, concepts: [thematic-improvisation], text: …}
```

A section ends where the next one starts. Every note, section and form needs an `id`,
because that's the key Edit mode saves against. The ids are unique within a track.

Notes, sections and forms take optional provenance: `source: analysis | dataset | literature`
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

- **Strode Rode** and **You Don't Know What Love Is** have no form grid. Their forms weren't
  verified.
- **Moritat's** grid assumes the tracker counted half notes (`beatsPerBar: 2`). Check it with
  the click.
- Edit mode and the click track haven't been exercised in a real browser yet. The save
  endpoint has been tested directly.
- Audio playback from the phone is untested. Lock-screen controls are wired up through the
  Media Session API.
- The beat grid snaps to the tracked beats. If the tracker drifts inside a section, the grid
  drifts with it. There's no per-section re-anchoring yet.

## Next steps

1. **Listen and correct.** Go through *Saxophone Colossus* with the click on. Fix anchors and
   markers in Edit mode, then commit `data/overrides.json`. This also shows how good the
   analysis-first approach really is.
2. **Brilliant Corners**, with *Ahmed: Play Monk* (already on the drive) as companion. Topics:
   the irregular-length theme, the double-tempo switch (the steadiness and tempo curves
   should show it clearly), Monk's use of space, and Rollins appearing again.
3. **Massey Hall + Never No Lament** as one unit. The free pairings are already on disk:
   "Cotton Tail" (1940) ↔ "Wee" (1953) on rhythm changes, and "Perdido" 1942 ↔ 1953.
   Main topics: playing the changes, contrafacts, swing → bebop.
4. **New downloads, in priority order:** *Our Man in Jazz*, *The Shape of Jazz to Come*,
   *Kind of Blue*, *Giant Steps*, *We Insist!*, *Jazz in Silhouette*. The timeline shows
   the full list; records not on disk are grey. Each needs a YAML file plus an analysis run.
5. **Features worth adding:**
   - Promote the band/texture scripts into `trane/tools/` and add an "instrument activity"
     lane (bass-only, cymbals, horn) to the timeline. It's the evidence the notes are based
     on, so it should be visible.
   - Per-section form overrides (re-anchor after a drum solo, change form mid-track).
   - Modal/vamp view for *Kind of Blue* and Coltrane, where a single scale or chord colours
     a whole section instead of a chord per bar.
   - A tempo view to show tempo switches (*Brilliant Corners*) and the tempo vanishing in
     free playing.
   - Concept "threads": follow one idea (the drummer's role, the bass's job) across albums
     in date order.
   - Cache the library on the phone for flaky connections.
