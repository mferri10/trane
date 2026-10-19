# UX map

This is the one path through trane. Every screen is a place on this map. A new screen needs a row here first.
The rules behind the map are in `docs/pedagogy.md`. The numbers in brackets point to its principles.

The **Status** column describes the app as it is, with the action that built each part. "Built" means the route works today. "Not built" means the map binds it, and no code serves it yet. An action that changes a row updates it at handoff.

## The path

1. **The landing** (`#/`) is the manifesto: what the app does, the pairing, the annotations, the threads, the board. Dry language, at most 120 words. One button opens the board. It shows on every visit.
2. **The board** (`#/board`) is the one surface, laid out like a design board: every record is a node, every relation a line, nothing nested. Twelve stop clusters in recording order read like a page, four to a row: the classic on top, the pairing on the spine, the avant cousin under it, each further answer beside the cousin. Eras are tints behind the clusters. The intro is the title strip; the threads stand on a shelf.
3. **Zoom is geometric.** One picture, one scale. A node shows more when it is large on screen (the record its personnel and featured track, a track its strip), never another template. An action on a node branches its deep information out as child nodes beside it, connected, with an animation; the neighbours move aside. The same action folds them back.
4. **Focus** is one node at a time. Text longer than a few lines opens in the focus panel. The panel never leaves the board.
5. **The focus panel** stacks panes: a stop, then its theory, then an excerpt, then an Ask answer. Back pops one pane.
6. **The focus line** names where the listener is. It is the only breadcrumb.
7. **Threads and concepts** cross the stops. A thread is a curve through its records, drawn from the shelf on a tap. Concepts live in the glossary sheet and in the panel (3, 4).

Every route and every focus state is an entry (8). The sticky player and the glossary work everywhere.

The landing, the board, the panel and the focus line are built. The album and the track are pages: the board's `→` opens them, and the track page holds the notes, Edit mode and Listen blind.

## Routes

| Route | Name | Data | Player | Status |
|---|---|---|---|---|
| `#/` | Landing | `content/landing.md` as `landing.json` in the bundle: a lead and four `## ` sections, at most 120 words in all (`trane.check` enforces it); its front matter names the pairing, the track and note, and the thread the pictures use. `timeline.json` for the board miniature | The four pictures play, with the board's clip keys | Built (trane-a47). Shows on every visit of `#/`; a link into `#/board…` does not pass through it. The pictures: the pairing's two covers and clips, one strip on the window of one lit note, the thread as a row of covers with a knot per clip, and the whole board at rest as one SVG from the board's own geometry (trane-a53: the grid; a tap on a record opens the board on it). One button, "Open the board". No Ask button |
| `#/board?at=<node>&k=<scale>&open=<branches>&on=<threads>&p=<panes>` | Board | The content bundle (trane-a50, shapes in `docs/architecture.md`): `timeline.json` and `library.json` for the whole board; `stop/<id>.json` on focus (the returns), `record/<id>.json` when a record is large on screen or its sources branch opens, the analysis when a track node is large | Keeps playing across every zoom and pan | Built (trane-a45 the surface; trane-a46 the focus panel and its panes; trane-a53 the board as a board: the grid of clusters, geometric zoom, branches, the thread shelf, the returns). `at` is a record id, `<record>:<track>`, `thread:<id>`, an era id or `intro`; `k` the scale; `open` the branches (`<record>:tracks`, `<record>:sources`); `on` the threads drawn; `p` the pane stack, below |
| `#/album/<id>` | Album | `record/<id>.json` (with its `literature` and `stop`), `GET /api/trace` | Keeps playing | Built (trane-a44). A page of its own; the board's track branch and "Page →" lead here. Heard tracks carry a dot. "Around this record" links its stop, pairings and threads (4). "What was written" lists the album's excerpts, each with its citation and a link out (7, 8) |
| `#/album/<id>/<track>?t=<s>` | Track | `record/<id>.json`, `GET /api/analysis/<album>/<track>` | Follows the player when it holds this track; else Play loads the track at `t` | Built (trane-a44): the strip and the note roll are SVG. A page of its own; a track node's "Page →" and every time link open it. The sticky bar hides here while this track is loaded. The note lane shows the solo line and lights each return of a marked motif (5, 7) |
| `#/pair/<id>` | Pairing | `content/pairings.yaml` via `library.json` | Clip A or clip B, with start and end bounds, through the one player | Redirects (trane-a46) to `#/board?p=pair:<id>`: the pairing is a pane. For pairings that belong to no stop, and for links in content. A stop's own pairing has no door: its clips are the stop pane's layer 0 |
| `#/thread/<id>` | Thread | `content/threads.yaml` via `library.json` | Plays the thread's clips in order, or from any clip on | Redirects (trane-a46) to `#/board?p=thread:<id>`: the thread is a pane. One clip per card with its line: what changed since the clip before (3, 4). The board draws the same thread as a line, with the same clip keys |
| `#/concept/<id>` | Concept | `concept/<id>.json` | The concept's clip on tap; every note plays its moment in place | Redirects (trane-a46) to `#/board?p=concept:<id>`: the concept is a pane |
| `#/stop/<id>` | Stop | `stop/<id>.json` | — | Redirects (trane-a46) to `#/board?at=<id>&p=stop:<id>` |
| `#/stop/<id>/theory` | Theory | `stop/<id>.json` | — | Redirects (trane-a46) to `#/board?at=<id>&p=stop:<id>,theory:<id>` |

The old timeline (`#/`, strip and map modes) and its index of pairings, threads and concepts are gone. The board replaces them.

### The board

Built (trane-a53). One surface, every piece of information with a place in time or a relation to a record is a node on it, every relation a line.

| Node | Count | Shows | Tap |
|---|---|---|---|
| Record | 33 | Cover, year, role, title, artist, heard mark. The avant cousin carries the blue bar. A further answer is a small node. Large on screen: the personnel line and the featured track's play button | Fits its cluster and shows its actions |
| Pairing | 12 (+2 chips) | The stop's question and the A and B play buttons, on the spine between the classic and its cousin. Another question the same two records ask is a chip on it | A or B plays; the node fits the cluster; a chip opens the pair pane |
| Thread | 6 | Title, clip count, concept, on a shelf right of the grid | Draws the thread through its records and fits it; a second tap folds it |
| Start here | 1 | The brand, the app's question, one line: a title strip across the top | Opens the intro text pane |
| Era | 7 | A tint behind the clusters of the era in each row, with a label; an era with no stop is a label under the grid | The label opens the era text pane |

| Line | Between | When |
|---|---|---|
| Spine | The classic, its pairing, its cousin | Always |
| Another answer | The classic and each further answer | Always, thin |
| Another question | Two records of different stops that another pairing joins, dashed, with a `+ Q` pill per question that opens its pair pane | Always |
| Thread | The records of a thread, in clip order, a knot per record; a knot plays the thread from there (3) | While the thread is on. Any number can be on |
| Heard before | The focused stop and the earlier stops it returns to, dotted (4) | While the stop is focused. The why line of each return is in the stop pane |
| Branch | A record and the children an action opened | While the branch is open |

| Action on the focused record | What appears | Where |
|---|---|---|
| Tracks | One node per track: number, title, play, heard mark, "Page →". A track node large on screen shows its listening strip; the note roll, the form panel, the notes and Edit mode stay on the track page | A column beside the record, an elbow each |
| The stop | The stop pane | Panel |
| Theory | The stop pane, then the theory pane | Panel |
| Sources | One node per cited source with its excerpt count; a tap opens its first excerpt | A column beside the record |
| Threads | The threads through this record switch on (off, when all are on) | Lines |

- Children are real nodes: pan and zoom include them, the URL carries them (`open`), an entry restores them. When a branch opens, the layout makes room: the clusters to the right in that row move aside, a tall branch pushes the rows under it down, with a 400 ms animation. Nothing overlaps.
- Zoom is geometric (d3-zoom): pan and zoom by wheel, drag and pinch; a plain wheel pans, ctrl + wheel (a trackpad pinch) zooms. Labels never counter-scale. A tap on a node fits it (a record with its cluster and its open branches, a child alone), 500 ms. "Fit" in the focus line fits the whole board. The URL carries `at`, `k`, `open` and `on`, so every position is an entry (8): a tap pushes one, a pan or a pinch rewrites the current one with the scale and the node nearest the centre.
- Time reads like a page: the twelve stops in recording order, four to a row, the eras as tints. No year axis, no gutters.
- A phone shows the same board as a map; a tap on a cluster fits it. The panel docks under it as a bottom sheet.
- The board is DOM, not canvas: about 60 nodes at rest, plus the children of the open branches.

### The focus panel

Built (trane-a46). The panel is docked on the right on a desktop, a third of the width, resizable by its left edge (the width is kept in the browser). The board takes the rest and re-centres the focused cell when the panel opens or closes. On a phone it is a bottom sheet: it opens full; a pull down on its grip, or a tap, makes it half, so the board shows above it. The board does not move when the panel scrolls. Only the top pane shows; "‹" pops one, "×" closes the panel. Nothing leaves the board: every link in a pane is a pane, a board position or a link out.

| Pane (`p`) | Content | Opens from |
|---|---|---|
| `stop:<id>` | The stop pane, below | The focused record's "The stop", a return in another stop pane |
| `theory:<id>` | The classic's `essay` with its sources, then the `literature` of each album of the stop, one line per excerpt (7) | The stop pane, the focused record's "Theory" |
| `excerpt:<album>:<id>` | One quote, its why line, its citation, its link out, a play button when it has a time, the track on the board (7, 8) | A line in the theory pane or in a concept pane, a source node on the board |
| `concept:<id>` | The concept: definition, clip, listen for, where it goes next, its threads and pairings, every note and excerpt that names it | A tap on a glossary term (the second tap on a phone), or the `#/concept/<id>` redirect |
| `thread:<id>` | The thread: one card per clip, play from any clip; the same clips and keys as the line on the board (3) | The stop pane, the concept pane, or the `#/thread/<id>` redirect |
| `pair:<id>` | A pairing that belongs to no stop: two cards with their strips, A then B | The stop pane, the concept pane, or the `#/pair/<id>` redirect |
| `text:<id>` | An era or the intro, from `text/<id>.json`, with its places, people and sources | An era label, the title strip |
| `ask` | Ask more: chips, the stream, the cites, about the pane under it or the focused node | The Ask button |

- The stack is in the URL: `p=stop:kind-of-blue,theory:kind-of-blue,excerpt:kind-of-blue:evans-sowhat-form`. Every pane carries its id, so a stack can hold two stops (a return). Back pops one pane. Every stack is an entry (8).
- Each pane keeps the time links: a label plays in place, the arrow opens the track page (6, 7).

### The focus line

Built (trane-a46). One sticky line above the board and the panel. It reads the board position and then the panel stack: "1959 · Kind of Blue · The stop · Theory · Evans 1959". A board segment refocuses the board; a pane segment pops the stack back to it. A stop pane on the focused record reads "The stop"; a stop pane on another record names it. It replaces breadcrumbs and every back link.

### Everywhere

| Element | Behaviour | Status |
|---|---|---|
| Sticky player | One audio element for the whole app, fixed at the top. Cover, title, play, scrubber, "back to the music" link. It survives route changes, zoom and pan (6) | Built (trane-a44) |
| Glossary | A term in any text is underlined. Tap or hover shows the definition and a "hear it" clip. A second tap opens the concept pane (6) | Built (trane-a44, the pane trane-a46). On the board the second tap opens the concept pane; on the album and track pages it opens the bottom sheet, whose "Open the page" leads to the pane. A term without a fitting clip in the library has no "hear it" |
| Listen blind | One toggle hides the grid, the click and the section strip (5) | Built (trane-a44) on the track view. It hides the grid, the section strip, the lanes, the note lane and the notes. The click keeps its own toggle. It stays on until the listener turns it off |
| Ask more | One question about what is focused. A cheap model answers from the literature on this machine; code checks every quote and every time (7). Short, and it always names the source to read next (8). See `docs/ask.md` | Built (trane-a44, the pane trane-a46). On the board the button opens the `ask` pane when a node is focused or a pane with a subject is open; the subject is the top pane (a concept, a stop, its theory, a thread, an excerpt's album) or else the focused node (a track, a classic's stop, an album). On the album and track pages it opens the sheet. Not on the landing, not on the bare board; hidden in Listen blind (5). Suggested questions come from the subject. Nothing is counted (11) |
| Trace | A heard stop or track shows a plain mark. Nothing counted (11) | Built (trane-a44). A full track played to its end marks the track and its record. Records carry the mark in the index; tracks in every track list and on the track view |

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
| 1. Problem-posing | The pairing node on the spine shows the question and its two clips; the stop pane opens on the same |
| 2. The pairing is a codification | Layer 0 is the pairing. No door, no verdict |
| 3. Spiral | A thread is a curve through its records in clip order, drawn from the shelf. A knot plays it from any clip |
| 4. Depth by return | A focused stop draws its returns as lines back to the earlier stops; the returns in the stop pane refocus the board there. The panel stacks, so the listener comes back |
| 5. Scaffolding that fades | Listen blind works on the track page. Nothing scores, nothing asks for a tap |
| 6. Experience first | Every pane keeps its play affordances. The player survives zoom, pan and every pane |
| 7. Verification | Time links and refs are unchanged. An excerpt pane shows the quote, the citation and the link out |
| 8. Learning webs | Every route and every focus state has a URL. Links out stay in the stop pane |
| 9. The canon is a choice | The canon line stays in the stop pane |
| 10. No teleology | The cousin sits under the classic, not after it; the spine joins them through the question. The relation is one line, not an arrow |
| 11. No gamification | The heard mark is a mark. No progress along the x axis, no "next stop" |
