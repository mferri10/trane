# UX map

> **Target map for trane-p3.** Since trane-a44 the Angular app serves `/`; each row carries its own Status until trane-a48, which removes this line. The old map is in git history (`a88a4a7`).

This is the one path through trane. Every screen is a place on this map. A new screen needs a row here first.
The rules behind the map are in `docs/pedagogy.md`. The numbers in brackets point to its principles.

The **Status** column describes the app as it is. "Built" means the route works today. "Not built" means the map binds it, and no code serves it yet. Each action of trane-p3 updates its rows at handoff.

## The path

1. **The landing** (`#/`) is the manifesto: what the app does, the pairing, the annotations, the threads, the board. Dry language, at most 120 words. One button opens the board. It shows on every visit.
2. **The board** (`#/board`) is the one surface. Time runs along x. Classics sit on the top strand in recording order. Each avant cousin sits under its classic; each further answer sits beside it. Eras are bands between the stops. The intro is the cell at t=0. Threads are lines across the stops.
3. **Zoom is semantic.** Four levels: decade, stop, record, track. Each level is its own cell template, not a bigger picture of the last. A cell holds at most one line of text. Nothing expands inside a cell.
4. **Focus** is one node at a time. Anything longer than one line opens in the focus panel. The panel never leaves the board.
5. **The focus panel** stacks panes: a stop, then its theory, then an excerpt, then an Ask answer. Back pops one pane.
6. **The focus line** names where the listener is. It is the only breadcrumb.
7. **Threads and concepts** cross the stops. Threads are lines on the board. Concepts live in the glossary sheet and in the panel (3, 4).

Every route and every focus state is an entry (8). The sticky player and the glossary work everywhere.

Status of the map after trane-a47: the landing, the board, the panel and the focus line are built; the album and track pages stay as pages until trane-a48.

## Routes

| Route | Name | Data | Player | Status |
|---|---|---|---|---|
| `#/` | Landing | `content/landing.md` as `landing.json` in the bundle: a lead and four `## ` sections, at most 120 words in all (`trane.check` enforces it); its front matter names the pairing, the track and note, and the thread the pictures use. `timeline.json` for the board miniature | The four pictures play, with the board's clip keys | Built (trane-a47). Shows on every visit of `#/`; a link into `#/board…` does not pass through it. The pictures: the pairing's two covers and clips, one strip on the window of one lit note, the thread as a row of covers with a knot per clip, and the whole board at the decade zoom as one SVG from the board's own geometry (a tap on a cell opens the board on that record). One button, "Open the board". No Ask button |
| `#/board?z=<level>&at=<id>&p=<panes>` | Board | The content bundle (trane-a50, shapes in `docs/architecture.md`): `timeline.json` for the whole board; `stop/<id>.json`, `record/<id>.json`, the evidence and the analysis on focus only | Keeps playing across every zoom and pan | Built (trane-a45 the surface, the four zoom levels, the threads, the focus line; trane-a46 the focus panel and its panes). `at` is a record id, `<record>:<track>`, an era id or `intro`; `p` is the pane stack, below |
| `#/album/<id>` | Album | `record/<id>.json` (with its `literature` and `stop`), `GET /api/trace` | Keeps playing | Built in Angular (trane-a44). The same component as the board's record zoom. Heard tracks carry a dot. "Around this record" links its stop, pairings and threads (4). "What was written" lists the album's excerpts, each with its citation and a link out (7, 8) |
| `#/album/<id>/<track>?t=<s>` | Track | `record/<id>.json`, `GET /api/analysis/<album>/<track>` | Follows the player when it holds this track; else Play loads the track at `t` | Built in Angular (trane-a44): the strip and the note roll are SVG. The same component as the board's track zoom. A time link opens this page. The sticky bar hides here while this track is loaded. The note lane shows the solo line and lights each return of a marked motif (5, 7) |
| `#/pair/<id>` | Pairing | `content/pairings.yaml` via `library.json` | Clip A or clip B, with start and end bounds, through the one player | Redirects (trane-a46) to `#/board?p=pair:<id>`: the pairing is a pane. For pairings that belong to no stop, and for links in content. A stop's own pairing has no door: its clips are the stop pane's layer 0 |
| `#/thread/<id>` | Thread | `content/threads.yaml` via `library.json` | Plays the thread's clips in order, or from any clip on | Redirects (trane-a46) to `#/board?p=thread:<id>`: the thread is a pane. One clip per card with its line: what changed since the clip before (3, 4). The board draws the same thread as a line, with the same clip keys |
| `#/concept/<id>` | Concept | `concept/<id>.json` | The concept's clip on tap; every note plays its moment in place | Redirects (trane-a46) to `#/board?p=concept:<id>`: the concept is a pane |
| `#/stop/<id>` | Stop | `stop/<id>.json` | — | Redirects (trane-a46) to `#/board?z=stop&at=<id>&p=stop:<id>` |
| `#/stop/<id>/theory` | Theory | `stop/<id>.json` | — | Redirects (trane-a46) to `#/board?z=stop&at=<id>&p=stop:<id>,theory:<id>` |

The old timeline (`#/`, strip and map modes) and its index of pairings, threads and concepts are gone. The board replaces them.

### The board

| Zoom (`z`) | Cell | One line of text | Status |
|---|---|---|---|
| `decade` | A cover with its year and its heard mark. Era bands | The era's `short` | Built (trane-a45) |
| `stop` | The classic's question and the two clip buttons of its pairing. The cousin under it, each further answer beside it | The record's `why`, one line each | Built (trane-a45) |
| `record` | Cover, title, personnel. The featured track as a listening strip (on the focused record). The track list | The track title | Built (trane-a45). `→` opens the album page for the long parts |
| `track` | The listening strip, the transport, the note roll and the form panel of the focused record's track; every other record shows its record cell | The current note | Built (trane-a45). The notes and Edit mode stay on the track page, `→` opens it |

- Pan and zoom by wheel, drag and pinch (d3-zoom). A plain wheel pans, ctrl + wheel (a trackpad pinch) zooms. The URL carries `z` and `at`, so every position is an entry (8): a tap pushes one, a pan or a pinch rewrites the current one with the level and the node under the centre.
- Time runs along x in rank order: one column per stop, in recording order. A gap of years widens the gutter, capped at two columns, and the gutter carries a tick per skipped year with the decades labelled. Records of no stop sit in a third row under the stop of their years.
- Each level's cell is laid out at that level's scale (1, 3, 5, 7) and follows the zoom between them; it never grows. On a phone a cell's content is no wider than the screen.
- A tap on a cell at `decade` zooms one step in; at `stop` the cousin and the answers zoom to `record`, the classic's "The stop →" opens the stop pane; at `record` a track line zooms to `track`. A tap on an era band or on the intro cell opens its text pane.
- A thread is a line along the top of the cells of its clips, in time order, with a knot per record. A tap on a knot plays the thread from that clip (3); at `decade` the knots are not tappable.
- A phone shows the same board. The panel docks under it as a bottom sheet.
- The board is DOM, not canvas. About 30 records and 12 eras.

### The focus panel

Built (trane-a46). The panel is docked on the right on a desktop, a third of the width, resizable by its left edge (the width is kept in the browser). The board takes the rest and re-centres the focused cell when the panel opens or closes. On a phone it is a bottom sheet: it opens full; a pull down on its grip, or a tap, makes it half, so the board shows above it. The board does not move when the panel scrolls. Only the top pane shows; "‹" pops one, "×" closes the panel. Nothing leaves the board: every link in a pane is a pane, a board position or a link out.

| Pane (`p`) | Content | Opens from |
|---|---|---|
| `stop:<id>` | The stop pane, below | A stop cell's "The stop →", a return in another stop pane |
| `theory:<id>` | The classic's `essay` with its sources, then the `literature` of each album of the stop, one line per excerpt (7) | The stop pane |
| `excerpt:<album>:<id>` | One quote, its why line, its citation, its link out, a play button when it has a time, the track on the board (7, 8) | A line in the theory pane or in a concept pane |
| `concept:<id>` | The concept: definition, clip, listen for, where it goes next, its threads and pairings, every note and excerpt that names it | A tap on a glossary term (the second tap on a phone), or the `#/concept/<id>` redirect |
| `thread:<id>` | The thread: one card per clip, play from any clip; the same clips and keys as the line on the board (3) | The stop pane, the concept pane, or the `#/thread/<id>` redirect |
| `pair:<id>` | A pairing that belongs to no stop: two cards with their strips, A then B | The stop pane, the concept pane, or the `#/pair/<id>` redirect |
| `text:<id>` | An era or the intro, from `text/<id>.json`, with its places, people and sources | An era band, the intro cell |
| `ask` | Ask more: chips, the stream, the cites, about the pane under it or the focused node | The Ask button |

- The stack is in the URL: `p=stop:kind-of-blue,theory:kind-of-blue,excerpt:kind-of-blue:evans-sowhat-form`. Every pane carries its id, so a stack can hold two stops (a return). Back pops one pane. Every stack is an entry (8).
- Each pane keeps the time links: a label plays in place, the arrow opens the track page (6, 7).

### The focus line

Built (trane-a46). One sticky line above the board and the panel. It reads the board position and then the panel stack: "1959 · Kind of Blue · The stop · Theory · Evans 1959". A board segment refocuses the board; a pane segment pops the stack back to it. A stop pane on the focused record reads "The stop"; a stop pane on another record names it. It replaces breadcrumbs and every back link.

### Everywhere

| Element | Behaviour | Status |
|---|---|---|
| Sticky player | One audio element for the whole app, fixed at the top. Cover, title, play, scrubber, "back to the music" link. It survives route changes, zoom and pan (6) | Built in Angular (trane-a44) |
| Glossary | A term in any text is underlined. Tap or hover shows the definition and a "hear it" clip. A second tap opens the concept pane (6) | Built (trane-a44, the pane trane-a46). On the board the second tap opens the concept pane; on the album and track pages it opens the bottom sheet, whose "Open the page" leads to the pane. A term without a fitting clip in the library has no "hear it" |
| Listen blind | One toggle hides the grid, the click and the section strip (5) | Built in Angular (trane-a44) on the track view. It hides the grid, the section strip, the lanes, the note lane and the notes. The click keeps its own toggle. It stays on until the listener turns it off |
| Ask more | One question about what is focused. A cheap model answers from the literature on this machine; code checks every quote and every time (7). Short, and it always names the source to read next (8). See `docs/ask.md` | Built (trane-a44, the pane trane-a46). On the board the button opens the `ask` pane when a node is focused or a pane with a subject is open; the subject is the top pane (a concept, a stop, its theory, a thread, an excerpt's album) or else the focused node at its level. On the album and track pages it opens the sheet. Not on the landing, not on the bare board; hidden in Listen blind (5). Suggested questions come from the subject. Nothing is counted (11) |
| Trace | A heard stop or track shows a plain mark. Nothing counted (11) | Built in Angular (trane-a44). A full track played to its end marks the track and its record. Records carry the mark in the index; tracks in every track list and on the track view |

## The stop pane

A stop is one pane. It reads top to bottom. Nothing is locked (1).

| Layer | Content | Fields |
|---|---|---|
| 0. Question | The stop question and the two clips of its pairing as two play buttons. Nothing else above the fold | `question`, `pairing` |
| 1. Classic | Cover, title, year, personnel. History, reception, importance. A play button for the featured track; the strip is the board's `record` zoom, one tap away ("The record on the board →") | `history`, `personnel`, `reception`, `importance`, `featured` |
| 2. Avant cousin | The mirror card for the avant record. The relation to the classic. The gap in years. "Also hear" | same fields as layer 1, plus `cousin_of`, `relation`, `also_hear` |
| 2b. Another answer | Optional. A further record that answers the same question, for example a present-day record. Same card, its gap in years, its relation | same fields as layer 1, plus `stop_of`, `relation` |
| 3. Go deeper | One line that pushes the `theory` pane. The other pairings of these albums and the threads through them list under it, each a pane | `essay` |

Under the cards:
- **Canon line.** Why this record is here, and what it leaves out (9).
- **Returns.** Links back to the earlier stops where this stop's concepts first appeared (4). Each one refocuses the board on that stop and pushes its pane; the stack keeps this one, so Back comes back.
- **Links out.** Discogs, archive.org, interviews, books (8).

The albums in full are the board's `record` zoom and the album route. The two doors of the old stop are gone: theory is a pane, and the stop's pairing is layer 0.

## The stop template

One entry per record. The classic carries the stop-level fields. Every text field obeys principle 7: a claim about a moment carries a time; a claim about history carries a citation.

| Field | On | Job | Limit |
|---|---|---|---|
| `question` | classic | The question the stop opens with. From the stop's pairing (1, 2) | One sentence, 20 words |
| `pairing` | classic | The pairing whose two clips layer 0 plays (2) | A pairing id |
| `history` | each record | Who made it, where, when, under what conditions | One paragraph, 120 words |
| `personnel` | each record | Who played, on what | List, from the session data |
| `reception` | each record | What critics and players said at the time. Cited | Two sentences |
| `importance` | each record | Why it matters, in its own terms (10). Cited | Two sentences |
| `featured` | each record | The one track the stop plays in full | A track id |
| `cousin_of` | avant | The classic it pairs with | A record id |
| `relation` | avant, `stop_of` | How the records answer the same question differently (10) | One paragraph, 120 words |
| `stop_of` | also | The classic whose stop this record joins as a further card | A record id |
| `essay` | classic | What the literature says about both records, and where each sits in the history. Cited. The theory pane | 800 words |
| `also_hear` | classic | Further records, each with one line on why | List |
| `canon` | classic | Why this stop is here and what it leaves out (9) | Two sentences |
| `returns` | classic | Earlier stops where this stop's concepts first appeared, each with one line (4) | List of stop ids |
| `links` | each record | Links out, each with a label and a kind (8) | List |

No field holds a score, a quiz or a task for the listener (5, 11).

A claim about a moment carries a time link: `[label](#/album/<album>/<track>?t=<s>)`. The label plays the moment in place; the arrow opens the track page (6, 7). A time link sits only where a note or a timed excerpt already marks that moment.

## The principles on the board

| Principle | How the board keeps it |
|---|---|
| 1. Problem-posing | The stop pane opens on the question and its two clips. The stop cell shows nothing else |
| 2. The pairing is a codification | Layer 0 is the pairing. No door, no verdict |
| 3. Spiral | A thread is a line across the stops in time order. A tap plays it from any clip |
| 4. Depth by return | Returns in the stop pane refocus the board on the earlier stop. The panel stacks, so the listener comes back |
| 5. Scaffolding that fades | Listen blind works at the track zoom and on the track page. Nothing scores, nothing asks for a tap |
| 6. Experience first | Every pane keeps its play affordances. The player survives zoom, pan and every pane |
| 7. Verification | Time links and refs are unchanged. An excerpt pane shows the quote, the citation and the link out |
| 8. Learning webs | Every route and every focus state has a URL. Links out stay in the stop pane |
| 9. The canon is a choice | The canon line stays in the stop pane |
| 10. No teleology | The cousin sits under the classic, not after it. The relation is one line, not an arrow |
| 11. No gamification | The heard mark is a mark. No progress along the x axis, no "next stop" |
