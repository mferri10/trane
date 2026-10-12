# UX map

This is the one path through trane. Every screen is a place on this map. A new screen needs a row here first.
The rules behind the map are in `docs/pedagogy.md`. The numbers in brackets point to its principles.

The **Status** column describes the app as it is. "Built" means the route works today. "Not built" means the map binds it, and no code serves it yet.

## The path

1. **The timeline** is the single entry. It opens on the free-jazz end, on the app's question (1). Classics run on the top strand in recording order. Each avant cousin sits under its classic.
2. **The intro** sits at t=0, before the first stop. It bridges the start of jazz to the first record.
3. **Era paragraphs** sit between stops. One line, which expands in place.
4. **A stop** is one classic and its avant cousin. It goes as deep as the listener wants.
5. **Albums and tracks** are the deepest layer of a stop.
6. **Threads and concepts** cross the stops. They are how depth returns (3, 4).

Every route is also an entry (8). The sticky player and the glossary work on every route.

## Routes

| Route | Name | Data | Player | Status |
|---|---|---|---|---|
| `#/` | Timeline | `GET /api/timeline` (records, eras, `content/intro.md`) | Keeps playing | Built. Strip mode on a phone, overview on a desktop. A plain index of pairings, companions, threads and concepts sits under it |
| `#/stop/<classic-id>` | Stop | `GET /api/timeline` (record fields, `refs`, `sources`), `GET /api/album/<id>` for both albums | Question clips and the featured tracks play through the one player | Built. Layers 0 to 4, canon line, returns, links out, sources. A stop without texts shows the reduced cards |
| `#/stop/<classic-id>/theory` | Theory | Stop `essay` and `essay_refs`, `literature` of both albums from `GET /api/album/<id>` | Keeps playing | Built. Back opens the stop at its branch |
| `#/pair/<id>` | Pairing | `content/pairings.yaml` via `GET /api/library` | Clip A or clip B, with start and end bounds, through the one player | Built |
| `#/album/<id>` | Album | `GET /api/album/<id>` (with its `literature` and `stop`), `GET /api/trace` | Keeps playing | Built. Heard tracks carry a dot. "Around this record" links its stop, pairings and threads (4). "What was written" lists the album's excerpts, each with its citation and a link out (7, 8) |
| `#/album/<id>/<track>?t=<s>` | Track | `GET /api/album/<id>`, `GET /api/analysis/<album>/<track>` | Follows the player when it holds this track; else Play loads the track at `t` | Built. The sticky bar hides here while this track is loaded. The note lane shows the solo line and lights each return of a marked motif (5, 7) |
| `#/thread/<id>` | Thread | `content/threads.yaml` via `GET /api/library` | Plays the thread's clips in order, or from any clip on | Built. One clip per card with its line: what changed since the clip before (3, 4) |
| `#/concept/<id>` | Concept | `GET /api/concept/<id>` (every note and excerpt that names it), the library for its threads and pairings | The concept's clip on tap; every note plays its moment in place | Built. The bottom sheet stays for quick looks and links to the page |

### On every route

| Element | Behaviour | Status |
|---|---|---|
| Sticky player | One audio element for the whole app, fixed at the top. Cover, title, play, scrubber, "back to the music" link. It survives route changes (6) | Built |
| Glossary | A term in any text is underlined. Tap or hover shows the definition and a "hear it" clip. A second tap opens the concept (6) | Built. The concept opens in the bottom sheet, which links to `#/concept/<id>`. A term without a fitting clip in the library has no "hear it" |
| Listen blind | One toggle hides the grid, the click and the section strip (5) | Built on the track view. It hides the grid, the section strip, the lanes, the note lane and the notes. The click keeps its own toggle. It stays on until the listener turns it off |
| Ask more | One question about what is on screen. A cheap model answers from the literature on this machine; code checks every quote and every time (7). Short, and it always names the source to read next (8). See `docs/ask.md` | Built. A button at the bottom right of the album, track, stop, theory, thread and concept routes, and a link in the concept sheet. Not on the timeline; hidden in Listen blind (5). Suggested questions come from the context. Nothing is counted (11) |
| Trace | A heard stop or track shows a plain mark. Nothing counted (11) | Built. A full track played to its end marks the track and its record. Records carry the mark on the timeline and the stop; tracks in every track list and on the track view |

## The stop

A stop is one screen. It reads top to bottom. Nothing is locked (1).

| Layer | Content | Fields |
|---|---|---|
| 0. Question | The stop question and the two clips of its pairing as two play buttons. Nothing else above the fold | `question`, `pairing` |
| 1. Classic | Cover, title, year, personnel. History, reception, importance. The featured track as an embedded listening strip | `history`, `personnel`, `reception`, `importance`, `featured` |
| 2. Avant cousin | The mirror card for the avant record. The relation to the classic. The gap in years. "Also hear" | same fields as layer 1, plus `cousin_of`, `relation`, `also_hear` |
| 2b. Another answer | Optional. A further record that answers the same question, for example a present-day record. Same card, its gap in years, its relation | same fields as layer 1, plus `stop_of`, `relation` |
| 3. Branch | Two doors side by side. *Theory* opens `#/stop/<id>/theory`. *Pairing* opens `#/pair/<id>` | `essay` |
| 4. Albums | Both albums in full, every track annotated: the album and track routes | album YAML |

Under the cards:
- **Canon line.** Why this record is here, and what it leaves out (9).
- **Returns.** Links back to the earlier stops where this stop's concepts first appeared (4).
- **Links out.** Discogs, archive.org, interviews, books (8).

## The stop template

One entry per record. The classic carries the stop-level fields. Every text field obeys principle 7: a claim about a moment carries a time; a claim about history carries a citation.

| Field | On | Job | Limit |
|---|---|---|---|
| `question` | classic | The question the stop opens with. From the stop's pairing (1, 2) | One sentence, 20 words |
| `pairing` | classic | The pairing whose two clips layer 0 plays, and which the Pairing door opens (2) | A pairing id |
| `history` | each record | Who made it, where, when, under what conditions | One paragraph, 120 words |
| `personnel` | each record | Who played, on what | List, from the session data |
| `reception` | each record | What critics and players said at the time. Cited | Two sentences |
| `importance` | each record | Why it matters, in its own terms (10). Cited | Two sentences |
| `featured` | each record | The one track the stop plays in full | A track id |
| `cousin_of` | avant | The classic it pairs with | A record id |
| `relation` | avant, `stop_of` | How the records answer the same question differently (10) | One paragraph, 120 words |
| `stop_of` | also | The classic whose stop this record joins as a further card | A record id |
| `essay` | classic | What the literature says about both records, and where each sits in the history. Cited | 800 words |
| `also_hear` | classic | Further records, each with one line on why | List |
| `canon` | classic | Why this stop is here and what it leaves out (9) | Two sentences |
| `returns` | classic | Earlier stops where this stop's concepts first appeared, each with one line (4) | List of stop ids |
| `links` | each record | Links out, each with a label and a kind (8) | List |

No field holds a score, a quiz or a task for the listener (5, 11).

A claim about a moment carries a time link: `[label](#/album/<album>/<track>?t=<s>)`. The label plays the moment in place; the arrow opens the track (6, 7). A time link sits only where a note or a timed excerpt already marks that moment.
