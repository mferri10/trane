# UX map

This is the one path through trane. Every screen is a place on this map. A new screen needs a row here first.
The rules behind the map are in `docs/pedagogy.md`. The numbers in brackets point to its principles.

The **Status** column describes the app as it is, with the action that built each part. "Built" means the route works today. "Not built" means the map binds it, and no code serves it yet. An action that changes a row updates it at handoff.

## The path

1. **The page** (`#/`, `#/stops/<id>`) is the one surface. It scrolls down. The 120-word manifesto is its head, four sections, each with a playing picture over its words, and one line, "Read the intro →", that opens the intro essay in the pane. The twelve stops follow in recording order, one **block** each. An era header stands between the blocks where an era begins.
2. **A block** reads top to bottom: the question and its two clips, then the classic card and the cousin card side by side, then the further answers as small cards, the relation, "Theory →", the "Also asked" chips, the returns, "On threads", the canon line and the links out. On a phone the two cards stack inside the one framed block, A over B, the question above both. Never one block after the other.
3. **Unfolding** is depth in place. A record card unfolds to the album's intro, its tracks and its sources. Nothing nested opens a new page. The track page stays a page.
4. **The split pane** holds every long text: theory, era, intro, excerpt, concept, Ask. It is a right dock on a desktop, a bottom sheet on a phone, a stack in `?p=`.
5. **The rail** is a thin left column: one mark per stop and per thread. The current one is lit. It is the navigator. On a phone it is one sticky line that opens a jump list.
6. **Threads** are a second tab (`#/threads`, `#/threads/<id>`): the six threads as a list. One unfolds to its clips in order. Each clip links back to its stop block. A two-tab bar at the page head, Stops | Threads, switches between the two; so does the rail.
7. **Returns** link to the earlier stop: the page scrolls up to its block. **Threads** in a block link to the Threads tab at that thread.

Every route, scroll position, unfold and pane stack is an entry (8). The sticky player and the glossary work everywhere.

The page, the block (trane-a55), the unfold (trane-a56), the rail and the Threads tab (trane-a57) are built; `#/` is the page since the cut-over (trane-a58). The track page is built. The album page, the board and the landing are gone: every old URL redirects into the page or the tab.

## Routes

| Route | Name | Data | Player | Status |
|---|---|---|---|---|
| `#/` | The page | `landing.json` (the manifesto: a lead and four sections, 120 words at most, `trane.check` enforces it), `timeline.json` (the records, their order, the eras), one `stop/<id>.json` per stop, `library.json`, `GET /api/trace` | Keeps playing across every scroll, unfold and pane | Built (trane-a55; at `#/` since trane-a58, `#/stops` is the same page). The head: the brand, the tab bar (Stops | Threads, trane-a57), the lead, the four sections as the landing's cards, two by two (one column on a phone): a picture, the heading, the words (trane-a61). The pictures: the pairing (two covers, A and B, a play button each, the question), the strip on one note lit (a tap plays the moment), the thread as a row of covers on a line (a tap plays the thread from there), the stops in miniature (the twelve covers under their era labels; a tap scrolls to the stop and pushes its URL). Then "Read the intro →" (`p=text:intro`) |
| `#/stops/<id>?open=<records>&p=<panes>` | A stop on the page | As `#/` | Keeps playing | Built (trane-a55). The page scrolled to the block of stop `<id>`. The URL follows the scroll: the block that holds the point a third down the viewport names it, and the entry is replaced. `open` lists the unfolded record cards (trane-a56); `p` the pane stack, below. The document title names the stop. The pane opens, closes or is resized: the current block stays where it was on screen |
| `#/threads` | The Threads tab | `library.json` (the threads), `timeline.json`, `landing.json` (the thread line), `GET /api/trace` | Keeps playing | Built (trane-a57). A short head: the brand, the tab bar on Threads, the manifesto's thread line (pre-brief q1 B). Then the six threads as a list: title with the heard dot, concept chip, clip count, intro. The rail and the panel dock beside it as on the page. Ask more is hidden here |
| `#/threads/<id>?p=<panes>` | A thread, unfolded | As `#/threads` | Plays the thread's clips in order, or from any clip on | Built (trane-a57). The thread unfolds in place to its clips, the others fold; the row scrolls into view; a tap on its head folds it (`#/threads`), and back folds it too. One card per clip, with its line: what changed since the clip before (3, 4). "In the stops →" on each card is `#/stops/<classic>`. The document title is the thread's. Ask more's subject is the open thread, or the top pane with one |
| `#/album/<id>/<track>?t=<s>` | Track | `record/<id>.json`, `GET /api/analysis/<album>/<track>` | Follows the player when it holds this track; else Play loads the track at `t` | Built (trane-a44): the strip and the note roll are SVG. A page of its own; the track row in an unfold and every time link open it. The sticky bar hides here while this track is loaded. The note lane shows the solo line and lights each return of a marked motif (5, 7) |
| `#/album/<id>` | Album | `record/<id>.json` | — | Redirects to `#/stops/<stop>?open=<record>`, replacing the entry: the album is the unfolded record card. Built (trane-a56); the album page it replaces is gone. An unknown album lands on `#/` |
| `#/stop/<id>` | Stop | — | — | Redirects to `#/stops/<id>` (trane-a58). `#/stop/<id>/theory` adds `?p=theory:<id>` |
| `#/pair/<id>` | Pairing | `content/pairings.yaml` via `library.json` | Clip A or clip B, with start and end bounds, through the one player | Redirects to `#/stops?p=pair:<id>`: the pairing is a pane (trane-p5). A stop's own pairing has no door: its clips open the block |
| `#/thread/<id>` | Thread | — | — | Redirects to `#/threads/<id>` (trane-a57) |
| `#/concept/<id>` | Concept | `concept/<id>.json` | The concept's clip on tap; every note plays its moment in place | Redirects to `#/stops?p=concept:<id>`: the concept is a pane (trane-p5) |
| `#/board?at=…&open=…&p=…` | Board | — | — | Redirects (trane-a58): `at=<record>` or `<record>:<track>` to `#/stops/<classic of the record>`; `at=thread:<id>` to `#/threads/<id>`; `at=<era>` to `#/stops?p=text:<era>`; `at=intro` to `#/stops?p=text:intro`; no `at` to `#/stops`. `open=<record>:tracks` or `:sources` becomes `?open=<record>`; `p` carries over; `k` and `on` drop. The board (trane-a45 to a53) is gone |

Any other path lands on `#/`.

## The block

One block per stop, from `stop/<id>.json`. It reads top to bottom. Nothing is locked (1). The block is framed; the eye never slides from one stop into the next.

| Layer | Content | Fields | Status |
|---|---|---|---|
| 0. Question | The stop question and the two clips of its pairing as two play buttons. Nothing else above them in the block | `question`, `pairing` | Built (trane-a55) |
| 1. Classic | A card: cover, title, year, personnel, heard mark. History, reception, importance. A play button for the featured track. "▸ Tracks and sources" unfolds it | `history`, `personnel`, `reception`, `importance`, `featured` | Built (trane-a55); the unfold trane-a56 |
| 2. Avant cousin | The mirror card for the avant record, beside the classic. The relation to the classic under both. The gap in years. "Also hear" | same fields as layer 1, plus `cousin_of`, `relation`, `also_hear` | Built (trane-a55) |
| 2b. Further answers | Optional. A small card per further record that answers the same question: cover, year, title, one relation line. In a row under the two cards. It unfolds like the others | same fields as layer 1, plus `stop_of`, `relation` | Built (trane-a55), with a play button for the featured track; the unfold (trane-a56) adds the album's personnel, which the small card does not show |
| 3. Theory | One line, "Theory →", that pushes the `theory` pane | `essay` | Built (trane-a55) |
| 4. Also asked | One chip per other pairing of these albums. A chip pushes its `pair` pane | `content/pairings.yaml` | Built (trane-a55) |
| 5. Returns | "Heard before": one line per earlier stop where this stop's concepts first appeared, with its why line (4). The link scrolls the page up to that block and pushes `#/stops/<id>`; the rail brings the listener back | `returns` | Built (trane-a55) |
| 6. On threads | One link per thread through these albums, to `#/threads/<id>` (3) | `content/threads.yaml` | Built (trane-a55; the link to the Threads tab trane-a57) |
| 7. Canon, links | The canon line: why this record is here, what it leaves out (9). "Find more": Discogs, archive.org, interviews, books (8). The sources, folded | `canon`, `links` | Built (trane-a55) |

On a desktop the classic and the cousin are two columns. On a phone they stack inside the one frame, A over B, with the gap line between (10).

### The unfold

A record card unfolds in place: "▸ Tracks and sources" opens it, "▾ Fold" closes it. Open cards are in the URL (`?open=<record>,<record>`); an entry restores them; a tap pushes one, so back folds the card. Cards are independent: a classic and its cousin can both be open. What unfolds, from `record/<album>.json`, loaded on the first unfold:

| Part | Content | Status |
|---|---|---|
| Intro | `recorded`, the `blurb` as a lede, then the album `intro` whole (the longest is about 200 words; no pane, post-ramble q1 B). The album's personnel follow in a small card | Built (trane-a56) |
| Tracks | One row per track: a play button (the one player; the track resumes where it was left), number, title, heard dot, the form badge, the note count, the summary line; the row is the link to the track page | Built (trane-a56) |
| What was written | A closed `<details>` with the count, "What was written · N" (a record carries up to 118 excerpts; q2 B). Open: every excerpt whole, with its why line, quote, citation, link out, time link and concept chips (7, 8) | Built (trane-a56) |

The unfold is the old album page's content in the block. Nothing that page showed is lost; its "Around this record" list is the block itself (the stop, the "Also asked" chips, "On threads"). The one player keeps playing across a fold (6).

## The split pane

The pane is docked on the right on a desktop, a third of the width, resizable by its left edge (the width is kept in the browser). The page takes the rest; the dock is sticky under the player bar, and the block in view stays where it was on screen when the dock opens, closes or changes width. On a phone it is a bottom sheet: it opens full; a pull down on its grip, or a tap, makes it half, so the page shows above it. Only the top pane shows; "‹" pops one, "×" closes the pane. Nothing leaves the page: every link in a pane is a pane, a place on the page or a link out.

| Pane (`p`) | Content | Opens from | Status |
|---|---|---|---|
| `theory:<id>` | The classic's `essay` with its sources, then the `literature` of each album of the stop, one line per excerpt (7) | "Theory →" in the block | Built (trane-a46); on the page trane-a55 |
| `excerpt:<album>:<id>` | One quote, its why line, its citation, its link out, a play button when it has a time, the record on the page (7, 8) | A line in the theory pane or in a concept pane, a source in an unfold | Built (trane-a46); on the page trane-a55. Its record link scrolls to the block and unfolds the record; on the Threads tab it navigates there (trane-a58) |
| `concept:<id>` | The concept: definition, clip, listen for, where it goes next, its threads and pairings, every note and excerpt that names it | A tap on a glossary term (the second tap on a phone), or the `#/concept/<id>` redirect | Built (trane-a46); on the page trane-a55 |
| `thread:<id>` | The thread: one card per clip, play from any clip; the same cards as the Threads tab (3), and "On the Threads tab →" | The concept pane, the pair pane | Built (trane-a46); on the page trane-a55; the shared cards trane-a57. "In the stops →" on a card scrolls the page to the block and keeps the pane |
| `pair:<id>` | A pairing: two cards with their strips, A then B | An "Also asked" chip, the concept pane, or the `#/pair/<id>` redirect | Built (trane-a46); on the page trane-a55 |
| `text:<id>` | An era or the intro, from `text/<id>.json`, with its places, people and sources | An era header, "Read the intro →" in the head | Built (trane-a46); on the page trane-a55 |
| `ask` | Ask more: chips, the stream, the cites, about the pane under it, the current block or the open thread | The Ask button | Built (trane-a46); on the page trane-a55 |

- The stack is in the URL: `p=theory:kind-of-blue,excerpt:kind-of-blue:evans-sowhat-form`. Back pops one pane. Every stack is an entry (8).
- Each pane keeps the time links: a label plays in place, the arrow opens the track page (6, 7).
- A link in a pane to a record is `#/stops/<classic>?open=<record>`; to a track, the track page.

## The rail

A sticky column on the left of the page, about 180 px on a desktop. It is the navigator: it says where the listener is and jumps anywhere. There is no breadcrumb line: the pane's own head is enough for the stack.

| Part | Content | Status |
|---|---|---|
| Head | One line: "Last heard: <record>, <date>", the latest record in the trace (post-ramble op2 B). A memory, never a count (11). Nothing when the trace is empty | Built (trane-a57) |
| Stops | Twelve rows, year and title, in recording order. The row of the block in view is lit. A heard stop carries the plain dot. A tap goes to `#/stops/<id>` and the page scrolls to the block; the pane stack stays | Built (trane-a57) |
| Threads | Six rows, title. The open thread is lit. A heard thread (any clip's track heard) carries the dot. A tap goes to `#/threads/<id>` | Built (trane-a57) |

- The tab in view decides which group is open; the other shows as its heading only ("Threads →", "Stops →"), and a tap on that heading switches the tab (pre-brief q2 A). The tab bar under the brand, Stops | Threads, is the second switch for the same move.
- No fill, no count, no percentage, no "next" (11). The dot is a mark.
- Under 900 px of window width (a phone, or a laptop with the panel docked) the rail is one sticky line of 44 px under the player bar: "1956 · Saxophone Colossus ▾", the thread's title, or the tab's name at the head. A tap opens the jump list as a sheet: the "Last heard" line in its head, then the open group and the other's heading; a row closes it and jumps. The sticky era headers and the block scroll margin sit under the line.

## The Threads tab

`#/threads` lists the six threads: title, concept chip, clip count, intro. The head says what a thread is, in the manifesto's words. `#/threads/<id>` unfolds one thread in place; the others fold.

| Part | Content | Status |
|---|---|---|
| The list | One row per thread: title with the heard dot, concept chip, clip count, intro | Built (trane-a57) |
| The unfolded thread | "Play the thread", then one card per clip: the year, the time span, the play button, the record and track line (a link to the track page), what changed since the clip before (3) | Built (trane-a57) |
| In the stops → | On each clip card, a link to `#/stops/<classic>` of the clip's record (4). A record not on the timeline has none | Built (trane-a57) |

A thread is a re-ordering of the same clips the blocks hold (3). The thread plays in order through the one player; the playing clip's card is lit.

## Everywhere

| Element | Behaviour | Status |
|---|---|---|
| Sticky player | One audio element for the whole app, fixed at the top. Cover, title, play, scrubber, "back to the music" link. It survives route changes, scrolls, unfolds and panes (6) | Built (trane-a44) |
| Glossary | A term in any text is underlined. Tap or hover shows the definition and a "hear it" clip. A second tap opens the concept pane (6) | Built (trane-a44, the pane trane-a46). On the page and the Threads tab the second tap opens the concept pane; on the track page it opens the bottom sheet, whose "Open the page" leads to the pane. A term without a fitting clip in the library has no "hear it" |
| Listen blind | One toggle hides the grid, the click and the section strip (5) | Built (trane-a44) on the track view. It hides the grid, the section strip, the lanes, the note lane and the notes. The click keeps its own toggle. It stays on until the listener turns it off |
| Ask more | One question about what is focused. A cheap model answers from the literature on this machine; code checks every quote and every time (7). Short, and it always names the source to read next (8). See `docs/ask.md` | Built (trane-a44, the pane trane-a46). The sticky button opens the `ask` pane. The subject is the top pane (a concept, a stop's theory, a thread, a pairing, an excerpt's album), else the block in view on the page or the open thread on the Threads tab. On the track page it opens the sheet. Not on the bare Threads list; hidden in Listen blind (5). Suggested questions come from the subject. Nothing is counted (11). On the page: trane-a55 (the top pane with a subject, else the block in view; nothing at the head); on the Threads tab: trane-a57 |
| Trace | A heard stop or track shows a plain mark. Nothing counted (11) | Built (trane-a44). A full track played to its end marks the track and its record. Records carry the mark on their cards and in the rail; tracks in every track list and on the track view. The trace reloads after every full track heard (trane-a55; one `TraceService` for the page, the rail and the Threads tab since trane-a57). The rail head names the latest record heard, and a heard thread carries the dot in the rail and on the tab (trane-a57) |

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

## The principles on the page

| Principle | How the page keeps it |
|---|---|
| 1. Problem-posing | Every block opens on the question and its two clips. Nothing stands above them in the block |
| 2. The pairing is a codification | Layer 0 is the pairing. No door, no verdict |
| 3. Spiral | A thread is a re-ordering of the same clips on the Threads tab. It plays in order from any clip. A block names its threads |
| 4. Depth by return | A return is a link to the earlier block. The page scrolls up to it and pushes its URL; the rail brings the listener back. The Threads tab links each clip to its stop |
| 5. Scaffolding that fades | Unchanged. Listen blind works on the track page. Nothing scores, nothing asks for a tap |
| 6. Experience first | Unchanged. Every card, pane and clip keeps its play affordance. The player survives scroll, unfold and every pane |
| 7. Verification | Unchanged. Time links and refs are as they were. An excerpt pane shows the quote, the citation and the link out |
| 8. Learning webs | Every scroll position, unfold and pane stack has a URL. Links out stay in the block |
| 9. The canon is a choice | The canon line stays in the block |
| 10. No teleology | The cousin sits beside the classic, not after it. On a phone the two stack inside one frame, A over B, the question above both; never one block after the other. The relation is one line under both, not an arrow |
| 11. No gamification | The rail shows where you are, never how far you got. Heard marks are dots. "Last heard" is one line of memory: a record and a date, no count, no streak, no "next" |
