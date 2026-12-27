# UX map

This is the one path through trane. Every screen is a place on this map. A new screen needs a row here first.
The rules behind the map are in `docs/pedagogy.md`. The numbers in brackets point to its principles.

The **Status** column describes the app as it is, with the action that built each part. "Built" means the route works today. "Not built" means the map binds it, and no code serves it yet. An action that changes a row updates it at handoff.

## The path

0. **The front address** (`#/`) opens the board of the new version (trane-a123; The new version, below). A small "Legacy" link in the head of every new page opens the page below, and the brand of each legacy head leads back. Marco: "I don't want to throw the existing version in the trash." Points 1 to 9 are the legacy version.
1. **The page** (`#/stops`, `#/stops/<id>`) is the one surface of legacy. It scrolls down. Its head is short: the manifesto's lead, the progress line, and two links: "Read the intro →" opens the intro essay in the pane, "About Trane →" opens the About tab. The manifesto's four sections live on the About tab (trane-a84). The twelve stops follow in recording order, one **block** each. An era header stands between the blocks where an era begins.
2. **A block** is a teaser, like a thread (trane-a73): it asks, plays, explains, and sends the reader to the album pages, where the detail lives. It reads top to bottom: the question and its two clips (always shown, no fold; trane-a77), then the relation ("The two tracks", right under the clips so the reader keeps both in mind, trane-a67), then the classic card and the cousin card side by side, slim, each a way into its album page, then the further answers as small cards ("Another answer"), the "Also asked" chips, the returns, "On threads", then the links out and the sources, both folded. On a phone the two cards stack inside the one framed block, A over B, the question above both. Never one block after the other.
3. **The album page** (`#/album/<id>`) is the one page under the page. A record card's "Album page →" opens it: the album's head, then every track whole, one after the other, then the VERBATIM band at the bottom. There is no track page: a track is a section of its album.
4. **The split pane** holds the long texts that are not one stop's: era, intro, excerpt, concept, Ask. The stop's essay reads in its block, folded (trane-a68). It is a right dock on a desktop, a bottom sheet on a phone, a stack in `?p=`.
5. **The rail** is a thin left column: one mark per stop and per thread. The current one is lit. It is the navigator. On a phone it is one sticky line that opens a jump list.
6. **Threads** are a second tab (`#/threads`, `#/threads/<id>`): the six threads as a list. One unfolds to its clips in order. Each clip links back to its stop block.
7. **Albums** are a third tab (`#/albums`, trane-a71): every record in recording order, one row each, with the era headers. A row opens its album page; its stop line opens its stop block. The album page lights this tab and steps to the previous and the next album in the same order. A tab bar at the page head, Stops | Threads | Albums | About, switches between the tabs; so does the rail.
8. **About** is a fourth tab (`#/about`, trane-a84): the manifesto, open, and how a track is annotated, step by step, with pictures from one real track.
9. **Returns** link to the earlier stop: the page scrolls up to its block. **Threads** in a block link to the Threads tab at that thread.

Every route, scroll position, unfolded thread and pane stack is an entry (8). The sticky player and the glossary work everywhere.

The page, the block (trane-a55), the rail and the Threads tab (trane-a57) are built, the Albums tab (trane-a71) and the About tab (trane-a84); `#/stops` is the page; `#/` was the page too from the cut-over (trane-a58) until trane-a97; it now opens the new version (trane-a123). The album page is built (trane-a64): it replaced the card's unfold (trane-a56) and the track page. The old board and the old landing are gone: every old URL redirects into the page or the tab.

## Routes

| Route | Name | Data | Player | Status |
|---|---|---|---|---|
| `#/` | — | — | Keeps playing | Redirects to `#/v2` (trane-a123), the query kept. An old link `#/?p=<panes>` means the legacy page: it lands on `#/stops?p=<panes>`. Neither leaves an entry in the history |
| `#/v2?q=<text>&view=<view>&sel=<record>` | The home of the new version: the board of the records under the search box, the job lines | `content/v2/records.json`, `content/v2/map.json`, `content/v2/search.json`, `content/v2/connections/<id>.json` (the sheet), `GET /api/me` (the marks, and who may use the library); for that user `GET /api/library/search`, `GET /api/library/cover/<id>`, `GET /api/library/ingests`, `POST /api/library/ingest` and the events of each open job | Keeps playing | Built (trane-a98, trane-a109), below. `view` is `board` (the constellation), `years` or `list`; with none, a wide window shows the board and a phone shows the list. `sel` is the record in focus on the board. The text, the view and the record in focus are in the URL, the entry replaced |
| `#/v2/record/<id>?p=<panes>` | The record page of the new version | `content/v2/record/<id>.json`, `content/v2/strips/<id>.json`, `content/v2/connections/<id>.json`, `content/v2/records.json`; `GET /api/me` | A track's play button plays the whole track; a click on a strip or a note plays from there; a connection's A and B play clips | Built (trane-a97, trane-a110), below. The document title names the record. An unknown record says so |
| `#/v2/record/<id>/<track>?p=<panes>` | A track on the record page | As above | As above | Built (trane-a97, trane-a110). The page lands on `<track>`, and its number stands on cyan. A track the record does not have drops from the URL |
| `#/v2/paths?kind=<kind>&p=<panes>` | The paths of the new version, on one line of years | `content/v2/paths.json`, `content/v2/records.json` (the covers, the years) | Keeps playing | Built (trane-a99, trane-a111), below. `kind` is `player`, `measure`, `term` or `tune`; a filter replaces the entry |
| `#/v2/paths/<id>?kind=<kind>&p=<panes>` | The same page with one path open under the line | As above, plus `content/v2/path/<id>.json`; per step `content/v2/strips/<record>.json` and `content/v2/record/<record>.json`; `GET /api/me` (the marks of its clips) | "Play the path" runs its steps, as clips or as whole tracks; a step plays from its place on; a click on a strip plays from there | Built (trane-a99, trane-a111), below. A link lands on the open path. The document title names the path. An unknown path says so |
| `#/v2/eras` | The second mode of Paths: the eras on one line of years | `content/v2/eras.json`, `content/v2/records.json` (the covers, the years); `GET /api/me` (the marks) | Keeps playing | Built (trane-a122), below. The document title is "Eras" |
| `#/v2/eras/<id>` | The same page with one era open in its row | As above, plus `content/v2/record/<record>.json` of the tracks to hear (their titles) | "Hear it" plays its tracks whole, one after the other, then stops | Built (trane-a122), below. A link lands on the open era. The document title names the era. An unknown era says so |
| `#/v2/players?p=<panes>` | The players of the new version | `content/v2/people.json`, `content/v2/records.json` (the covers) | Keeps playing | Built (trane-a112), below. The document title is "Players". The family and the order are not in the URL |
| `#/v2/glossary?p=<panes>` | The glossary of the new version | `content/v2/tags.json` | Keeps playing; the pane of a word plays its clip | Built (trane-a112), below. The document title is "Glossary". The text in the box is not in the URL |
| `#/v2/about?p=<panes>` | The About page of the new version | `content/v2/about.json`, `content/v2/records.json`, `content/v2/map.json`; for its pictures the record, strips and connections files of the examples that `about.json` names | Keeps playing; a click on its strip plays that track from there | Built (trane-a114), below. The document title is "About" |
| `#/stops` | The page | `landing.json` (the manifesto's lead), `timeline.json` (the records, their order, the eras), one `stop/<id>.json` per stop, `library.json`, `GET /api/me` (the marks) | Keeps playing across every scroll, unfold and pane | Built (trane-a55; also at `#/` from trane-a58 until trane-a97). The brand in the head links to `#/`, the new version. The head: the brand, the tab bar (Stops | Threads | Albums | About, trane-a57, trane-a71, trane-a84), the manifesto's lead, the progress line, then "Read the intro →" (`p=text:intro`) and "About Trane →" (`#/about`) on one line. The manifesto's four sections moved to the About tab (trane-a84) |
| `#/stops/<id>?p=<panes>` | A stop on the page | As `#/stops` | Keeps playing | Built (trane-a55). The page scrolled to the block of stop `<id>`. The URL follows the scroll: the block that holds the point a third down the viewport names it, and the entry is replaced. `p` is the pane stack, below. An old `open=` (the unfold of trane-a56) drops on entry, the entry replaced. The document title names the stop. The pane opens, closes or is resized: the current block stays where it was on screen |
| `#/threads` | The Threads tab | `library.json` (the threads), `timeline.json`, `landing.json` (the thread line), `GET /api/me` (the marks) | Keeps playing | Built (trane-a57). A short head: the brand, the tab bar on Threads, the manifesto's thread line (pre-brief q1 B). Then the progress line, then the six threads as a list: title with the listened ✓, concept chip, clip count, intro. The rail and the panel dock beside it as on the page. Ask more is hidden here |
| `#/threads/<id>?p=<panes>` | A thread, unfolded | As `#/threads` | Plays the thread's clips in order, or from any clip on | Built (trane-a57). The thread unfolds in place to its clips, the others fold; the row scrolls into view; a tap on its head folds it (`#/threads`), and back folds it too. One card per clip, with the album cover and its line: what changed since the clip before (3, 4). The cover and the album title open the album page at its head, `#/album/<album>` (trane-a70). "In the stops →" on each card is `#/stops/<classic>`. The document title is the thread's. Ask more's subject is the open thread, or the top pane with one |
| `#/albums?p=<panes>` | The Albums tab | `timeline.json` (the records, each album's first session, the eras), `library.json` (the covers), `GET /api/me` (the marks) | Keeps playing | Built (trane-a71), below. A short head: the brand, the tab bar on Albums, one line. Then every record in recording order with the era headers; a tap on a header opens the era in the pane, and the list keeps its scroll. No fetch per album. The document title is "Albums". Ask more's subject is the top pane with one; the bare list has none |
| `#/about?p=<panes>` | The About tab | `landing.json` (the manifesto: a lead and four sections, 120 words at most), `about.json` (how a track is annotated: a lead, eight steps, the track, note and excerpt its pictures use, the digest), `timeline.json`; for the pictures `record/<album>.json`, `GET /api/analysis/<album>/<track>` and `GET /api/evidence/<album>/<track>` of the one track `about.json` names | Keeps playing; each picture plays its moment | Built (trane-a84), below. The document title is "About". Ask more's subject is the top pane with one |
| `#/album/<id>?p=<panes>` | The album page | `record/<id>.json` (the head, the tracks with their notes, the literature, the record's `about`), `timeline.json` (the stop's title); per track `GET /api/analysis/<album>/<track>` and `GET /api/evidence/<album>/<track>`, loaded when its tab opens, the next tab's ahead | The open track's tab follows the player while it holds that track; else its Play loads the track at the tab's own place | Built (trane-a64; tabs trane-a72), below. "Album page →" on a record card opens it at its head. The rail and the tab bar show, Albums lit (trane-a71); the panel docks beside it as on the page. The document title names the album. An unknown album lands on `#/` |
| `#/album/<id>/<track>?t=<s>&p=<panes>` | A track on the album page | As `#/album/<id>` | As `#/album/<id>` | Built (trane-a64, q2 A; a tab trane-a72). The album page with the tab of `<track>` open; `t` sets the track's place (and seeks when the player holds the track). A tab change writes the URL, the entry replaced, `t` dropped; the intro is `#/album/<id>`. A track the album does not have lands on the intro. Every time link, pane link, thread clip and Ask answer that named the track page lands here. The track page (trane-a44) is gone |
| `#/stop/<id>` | Stop | — | — | Redirects to `#/stops/<id>` (trane-a58). `#/stop/<id>/theory` lands on the block too; an old `?p=theory:<id>` drops from the URL (trane-a73: the fold is gone) |
| `#/pair/<id>` | Pairing | `content/pairings.yaml` via `library.json` | Clip A or clip B, with start and end bounds, through the one player | Redirects to `#/stops?p=pair:<id>`: the pairing is a pane (trane-p5). A stop's own pairing has no door: its clips open the block |
| `#/thread/<id>` | Thread | — | — | Redirects to `#/threads/<id>` (trane-a57) |
| `#/concept/<id>` | Concept | `concept/<id>.json` | The concept's clip on tap; every note plays its moment in place | Redirects to `#/stops?p=concept:<id>`: the concept is a pane (trane-p5) |
| `#/board?at=…&open=…&p=…` | Board | — | — | Redirects (trane-a58): `at=<record>` or `<record>:<track>` to `#/stops/<classic of the record>`; `at=thread:<id>` to `#/threads/<id>`; `at=<era>` to `#/stops?p=text:<era>`; `at=intro` to `#/stops?p=text:intro`; no `at` to `#/stops`. `p` carries over without stop panes; `open`, `k` and `on` drop (trane-a64). The board (trane-a45 to a53) is gone |

Any other path opens the board, `#/v2`.

## The block

One block per stop, from `stop/<id>.json`. It reads top to bottom. Nothing is locked (1). The block is framed; the eye never slides from one stop into the next.

| Layer | Content | Fields | Status |
|---|---|---|---|
| 0. Question | The years and the user's "Listened" toggle for the stop on one line; the stop question; under it "Listen: A and B", a plain label over the two clips of its pairing as two play buttons. The clips always show: no fold, nothing hides them (trane-a77; the fold of trane-a73 is gone). One tap plays | `question`, `pairing` | Built (trane-a55; the toggle trane-a76; always open trane-a77) |
| 1. The two tracks | "The two tracks": the relation, right under the question (trane-a67). It says what the stop asks, what to hear in clip A and in clip B, what the pair shows, and where the question goes next: a thread, another stop (trane-a74) | `relation` (on the cousin) | Built (trane-a55; renamed from "The two records" in trane-a73; rewritten as prose in trane-a74) |
| 1b. Classic | A slim card: cover, label and year, title with the ✓ when the user marked its album, artist. "Featured · <track>", a fold closed on load, holds the track's play button; it stays open while the track is loaded. "Album page →". The cover and the title also open `#/album/<album>`. History, personnel, "At the time" and "Why it matters" are on the album page's Intro tab, not here (trane-a73). A record with no album YAML has a plain cover and title and the off-drive line | `featured` | Built (trane-a55); the link trane-a64; slim trane-a73 |
| 2. Avant cousin | The mirror card for the avant record, beside the classic. The gap in years under both | as layer 1b, plus `cousin_of` | Built (trane-a55); "Also hear" removed in trane-a73 (op2) |
| 2b. Another answer | Optional. A small card per further record that answers the same question: cover, year, title, artist, one relation line (about 60 words, with a thread link; trane-a74), the featured fold. In a row under the two cards. Cover, title and "Album page →" open its album page | as layer 1b, plus `stop_of`, `relation` | Built (trane-a55; links trane-a73) |
| 3. What was written | Removed in trane-a73 (Marco: "repetition"). The `essay` stays in the content and shows nowhere | — | Removed |
| 4. Also asked | One chip per other pairing of these albums. A chip pushes its `pair` pane | `content/pairings.yaml` | Built (trane-a55) |
| 5. Returns | "Heard before": one line per earlier stop where this stop's concepts first appeared, with its why line (4). The link scrolls the page up to that block and pushes `#/stops/<id>`; the rail brings the listener back | `returns` | Built (trane-a55) |
| 6. On threads | One link per thread through these albums, to `#/threads/<id>` (3) | `content/threads.yaml` | Built (trane-a55; the link to the Threads tab trane-a57) |
| 7. Links | "Find more", folded: Discogs, archive.org, interviews, books (8). The sources, folded: the ones the question and the relations cite (trane-a73). The canon line is not shown since trane-a67 (Marco: it repeated the block); `canon` stays in the content | `links` | Built (trane-a55; folds trane-a67) |

On a desktop the classic and the cousin are two columns. On a phone they stack inside the one frame, A over B, with the gap line between (10).

## The album page

`#/album/<id>` (trane-a64; tabs trane-a72). A head, then one tab at a time: the **Intro**, or one track. Marco: "a carousel-like experience, or rather, nested carousels". The outer carousel is the Albums tab (trane-a71), the inner one the album's tabs.

| Part | Content | Status |
|---|---|---|
| Head | The tab bar, Albums lit; "← <previous album>" and "<next album> →" in the Albums tab's order, none at either end; on a phone a horizontal swipe on the head does the same (60 px across at least, twice as far across as down); "← The stop · <stop>" back to the record's block; the cover, the artist and year, the title, `recorded`, the user's "Listened" toggle for the album (trane-a76); the page-wide switches: Listen blind, Click on beats, Edit | Built (trane-a64; previous, next and the swipe trane-a71; the blurb, the intro and the personnel moved to the Intro tab in trane-a72) |
| The tab strip | Intro, then one tab per track: the number and the title (cut with an ellipsis). The open tab is lit; the tab of the track the player holds carries a play mark. It sticks under the player bar (and under the rail line on a narrow window). On a phone it scrolls sideways and keeps the open tab in view. The left and right arrow keys step one tab | Built (trane-a72) |
| Intro tab | The `blurb` as a lede (one or two sentences, no citation); the album `intro` whole (about 100 words, 130 at most: what the page holds and one thing to listen for); one fixed line about the markers, the same for every album, from the app and not from the content (trane-a78); the personnel; then the record's own story: its history ("The record"), "At the time" (`reception`), "Why it matters" (`importance`), "Find more" (its links, folded) and the sources its texts cite (folded); last, the tracks (pre-brief q2 A): one line each, a play button that plays or pauses the track from where it was left, the number, the title (a tap opens its tab), the length. These are the record's fields, never a stop's: an album can be the cousin of one stop and the answer to another. "Also hear" is not here (op2), nor the stop's essay ("What was written": Marco calls it repetition). An empty field hides its section | Built (trane-a72; the markers line trane-a78) |
| A track tab | One track whole (op3: "there are no more individual track pages"). The number and title, the section now playing; the listening strip (waveform, lanes, note marks, tempo), the note roll with the motif line, the transport (previous and next track, previous and next note, play); the form panel with its grid; the note now with what was written under it; the listening notes, a tap plays from each; in Edit, the nudges and the sections. The strip, the roll and the grid load when the tab opens; the next tab's load ahead. A track with no analysis says so. A neighbour's track button opens its tab; while the track plays it moves the player on | Built (trane-a64; a tab in trane-a72) |
| VERBATIM | A band stuck to the bottom of the page: what was written about the record, one card at a time (two from 900 px of window width). A card: the quote (four lines at most), the short citation, "more →", the track and a play button at the time when it has one. The card swaps every 12 s. While a track of the album plays, its excerpts come first, from the playhead on, then the album's general ones, then the rest (op5 A); "<track> first" says so. Prev, hold and next step by hand; the band folds to its label line (kept in the browser). A tap on a card opens its `excerpt` pane; the belt holds while that pane is open and while the pointer is over the band. Reduced motion: a plain swap. Only the cards in view are rendered | Built (trane-a64) |

- The URL names the open tab: `#/album/<id>` is the intro, `#/album/<id>/<track>` a track, `?t=<s>` sets the track's position on a landing. A tab change replaces the entry, and keeps the pane stack. A link to a track the album does not have lands on the intro.
- A tab change from far down the page brings the page back to the top of the new tab, under the strip.
- On a phone a horizontal swipe on the body steps one tab (the same 60 px rule). A swipe that starts on the waveform, the roll, the grid, the nudges or the band is theirs: they take touch to seek.
- The player moves on by itself (the track ended, or a track button): when the ending track's tab is open, the next track's tab opens; from any other tab (the intro, another track) the page stays and the strip marks the new track (pre-brief q1 B). The last track ends: the page stays on it.
- Space plays or pauses the open tab's track. On the intro it plays or pauses the player, when the player holds a track of this album.
- Ask more's subject is the top pane with one, else the open track, else the album.

## The split pane

The pane serves the page, the Threads tab and the album page. It is docked on the right on a desktop, a third of the width, resizable by its left edge (the width is kept in the browser). The page takes the rest; the dock is sticky under the player bar, and the block in view stays where it was on screen when the dock opens, closes or changes width. On a phone it is a bottom sheet: it opens full; a pull down on its grip, or a tap, makes it half, so the page shows above it. Only the top pane shows; "‹" pops one, "×" closes the pane. Nothing leaves the page: every link in a pane is a pane, a place on the page or a link out.

| Pane (`p`) | Content | Opens from | Status |
|---|---|---|---|
| `theory:<id>` | Gone (trane-a68): the essay is the block's "What was written" fold. An old `theory:<id>` in `p` opens that fold and drops from the URL (a replaced entry). Its per-album VERBATIM links went with it; the cards' "Album page →" lead there | — | Removed in trane-a68 |
| `excerpt:<album>:<id>` | One quote, its why line, its citation, its link out, a play button when it has a time, "<track> on the album page →" when it names a track (7, 8) | A VERBATIM card, a line in a concept pane | Built (trane-a46); on the page trane-a55; the album page link trane-a64 |
| `concept:<id>` | The concept: definition, clip, listen for, where it goes next, its threads and pairings, every note and excerpt that names it | A tap on a glossary term (the second tap on a phone), or the `#/concept/<id>` redirect | Built (trane-a46); on the page trane-a55 |
| `thread:<id>` | The thread: one card per clip, play from any clip; the same cards as the Threads tab (3), and "On the Threads tab →" | The concept pane, the pair pane | Built (trane-a46); on the page trane-a55; the shared cards trane-a57. "In the stops →" on a card scrolls the page to the block and keeps the pane |
| `pair:<id>` | A pairing: two cards with their strips, A then B | An "Also asked" chip, the concept pane, or the `#/pair/<id>` redirect | Built (trane-a46); on the page trane-a55 |
| `text:<id>` | An era or the intro, from `text/<id>.json`, with its places, people and sources | An era header (its "Read the era →" CTA, "Read →" on a phone, trane-a68), "Read the intro →" in the head | Built (trane-a46); on the page trane-a55 |
| `tag:<type>:<slug>` | A tag of the new version: the type and the name, the short line, "Hear it" when a clip exists, the text (a written panel with its sources at the foot, else a legacy text), what the books say about it (trane-a107: eight claims, the disputed and the repeated ones first, each with its words and its source; the rest on a tap, under one head per kind of claim), what a person wrote, the records and the tracks that carry the tag (a link each; a moment plays from its time), for an era or a style how many sources name each record so and how many refuse the name, the sources (folded). A tag with no text shows its facts only | A chip on the record page or on a track; a glossary term on a page of the new version; a chip in another tag pane | Built (trane-a97) |
| `ask` | Ask more: chips, the stream, the cites, about the pane under it, the current block, the open thread or the track in view | The Ask button | Built (trane-a46); on the page trane-a55; on the album page trane-a64 |

- The stack is in the URL: `p=concept:vamp,excerpt:kind-of-blue:evans-sowhat-form`. Back pops one pane. Every stack is an entry (8).
- Each pane keeps the time links: a label plays in place, the arrow opens the track's tab of the album page (6, 7).
- A link in a pane to a record is its album page, `#/album/<album>` (the concept pane's album lines, a thread card's cover and album title); to a track, `#/album/<album>/<track>` (the pair pane's sides, the excerpt pane). "In the stops →" on a thread card stays a page link.

## The rail

A sticky column on the left of the page, about 180 px on a desktop. It is the navigator: it says where the listener is and jumps anywhere. There is no breadcrumb line: the pane's own head is enough for the stack.

| Part | Content | Status |
|---|---|---|
| Head | One line: "Listened: 25% of Trane", the user's overall % (Listened marks, below). Each group heading carries its tab's tally: "Stops 3/12", "Threads 9/62", "Albums 5/33" | Built (trane-a57; the % trane-a76, it replaced "Last heard") |
| Stops | Twelve rows, year and title, in recording order. The row of the block in view is lit. A stop the user marked carries a ✓. A tap goes to `#/stops/<id>` and the page scrolls to the block; the pane stack stays. On the album page a row is a plain link | Built (trane-a57; the album page trane-a64) |
| Threads | Six rows, title. The open thread is lit. A thread shows its clips marked ("2/7"), and a ✓ once all are. A tap goes to `#/threads/<id>` | Built (trane-a57) |
| Albums | One row per record, year and title, in the Albums tab's order. On the album page the album's row is lit. A record whose album the user marked carries a ✓. A tap goes to `#/album/<album>`; a record without an album page is a row without a link | Built (trane-a71) |

- The tab in view decides which group is open; the others show as their headings only ("Stops →", "Threads →", "Albums →"), and a tap on a heading switches the tab (pre-brief q2 A). The album page opens the Albums group. On the About tab every group shows as its heading; About has no marks and no tally (trane-a84). The tab bar under the brand, Stops | Threads | Albums | About, is the second switch for the same move.
- No streak, no score, no "next" (11). The % counts only the user's own marks.
- Under 900 px of window width (a phone, or a laptop with the panel docked) the rail is one sticky line of 44 px under the player bar: "1956 · Saxophone Colossus ▾", the thread's title, "1956 · Saxophone Colossus" on the album page, or the tab's name at the head ("About" on the About tab). A tap opens the jump list as a sheet: the % line in its head, then the open group and the other's heading; a row closes it and jumps. The sticky era headers and the block scroll margin sit under the line.

## The Threads tab

`#/threads` lists the six threads: title, concept chip, clip count, intro. The head says what a thread is, in the manifesto's words. `#/threads/<id>` unfolds one thread in place; the others fold.

| Part | Content | Status |
|---|---|---|
| The list | One row per thread: title with a ✓ once every clip is marked, concept chip, clip count ("3 of 22 clips listened" once one is marked), intro. The head carries the progress line | Built (trane-a57; marks trane-a76) |
| The unfolded thread | "Play the thread", then one card per clip: the year and the time span; the album cover (64 px, 48 px on a phone), the clip's label, the artist and the album title, the track line, the play button; what changed since the clip before (3). The cover and the album title link to the album page at its head; the track line links to the track's tab at the clip's start | Built (trane-a57; the cover and the album links trane-a70) |
| In the stops → | On each clip card, a link to `#/stops/<classic>` of the clip's record (4). A record not on the timeline has none | Built (trane-a57) |
| Listened | On each clip card, left of "In the stops →" (clear of the floating Ask more), the user's toggle for the clip | Built (trane-a76) |

A thread is a re-ordering of the same clips the blocks hold (3). The thread plays in order through the one player; the playing clip's card is lit.

## The Albums tab

`#/albums` lists every record with an album page, and the records without one, in recording order (trane-a71). It is the outer level of the album pages: each album page steps to its neighbours in this order.

| Part | Content | Status |
|---|---|---|
| The head | The brand, the tab bar on Albums, one line: every record has its own page | Built (trane-a71) |
| Era headers | One before the first record of each era, as on the page; a tap opens the era in the pane | Built (trane-a71) |
| A row | The cover (64 px, 48 px on a phone), the year and the artist, the title with a ✓ when the user marked the album, the stop line and the user's "Listened" toggle (trane-a76): "The stop →" for a classic, "The cousin in <stop> →", "Also in <stop> →". The cover and the title open `#/album/<album>`; the stop line opens `#/stops/<stop>`. A record without an album page has no link and says why: not on the drive, or no album page yet | Built (trane-a71) |

The order is true recording order (pre-brief q1 B): by each album's first session, `recorded_on` in `timeline.json`, which the build reads from the album's `recorded` line. 1956 reads Saxophone Colossus (June), Jazz Advance (September), Brilliant Corners (October). A record without an album comes after the dated records of its year. The year on the row stays the record's year: Hot Fives & Sevens shows 1928 and sorts by its first session, February 1926. The stops keep the timeline's order.

## The About tab

`#/about` says what Trane is for and how its notes are made (trane-a84). Marco: "an ABOUT tab next to ALBUMS that will from now on house the manifesto PLUS a detailed but visual explanation on how we annotate tracks".

| Part | Content | Status |
|---|---|---|
| The head | The brand, the tab bar on About, one line. No progress line: About has no marks | Built (trane-a84) |
| The manifesto | The lead of `content/landing.md`, then its four sections open, as cards, two by two (one column on a phone): a picture, the heading, the words. The pictures: the pairing (two covers, A and B, a play button each, the question), the strip on one note lit (a tap plays the moment), the thread as a row of covers on a line (a tap plays the thread from there), the stops in miniature (the twelve covers under their era labels; a tap opens `#/stops/<id>`). The fold of trane-a67 is gone | Built (trane-a84; the cards trane-a48, trane-a61) |
| How a track is annotated | The lead of `content/about.md`, then its eight steps as a route: a numbered stop on a line down the left, the heading and the words, the picture beside them (under them below 900 px). Every picture draws the one track the file names, from its real evidence: (1) the recording: the waveform, a tap plays there; (2) six parts: the waveform with the four instrument lanes and their key; (3) beats, bars and tempo: 24 s around the first dataset solo, the tracked bar lines and the tempo line; (4) machine notes: the note roll in the theme, machine notes only; (5) hand-made truth: the note roll at the solo's start, machine notes before it, the Weimar transcription after it on its ground; (6) the reading: the `trane.listen` rows of the file, across both columns on a wide window; (7) every quote is found: the excerpt the file names, its citation, "The excerpt →" (`p=excerpt:…`); (8) the note: the strip on the note the file names, its text, its trust line, "On the album page →". Each roll, the digest and the excerpt carry a play button for their moment | Built (trane-a84) |

The steps' text lives in `content/about.md`, not in the code. `trane.check` holds it to eight steps, at most 80 words and five sentences each, a lead of at most 60 words, the names rule, a digest, and a track, note and excerpt that exist.

## The new version

The new version sits beside legacy and changes none of it (plan `trane-p9`). Its content comes from a job, not from a session. Its screens read the v2 bundle (`docs/architecture.md`, The new version). Built: the record page with its tags and connections (trane-a97); the home screen with the search, the map and the ingest (trane-a98); the paths (trane-a99); the look and the board (trane-a109); the stems and the notes of every track in sight (trane-a110); the paths on one line of years, as clips or whole tracks (trane-a111); the players and the glossary (trane-a112); the About page (trane-a114).

**The look** (trane-a109). The new version has one look, after the Serpent's Tail cover of Wilmer's book: cream paper, black ink, and one cyan overlay. Marco: "Look at the clever use of color in Wilmer's book. We can use those blue overlays to represent states." The overlay is a state, not a decoration. A cover under the overlay is out of focus, not matched by the search, or still ahead in a path. A cover in full colour is in focus, a neighbour, or matched. Nothing else carries colour but the four stems. Corners are square, outlines are ink, and nothing is half transparent. The new version has one colour mode, paper, on a dark device too (pre-brief q3 B). Legacy keeps its two modes.

### The way between the two versions

Marco: "we now land directly on the "new" and keep, somewhere, a subtle link that brings us to "legacy"" (trane-a123). `#/` opens the board. "Legacy" stands at the right end of the head bar, in the small muted type of "Log out". It opens `#/stops`. The brand of each legacy head opens the board. No legacy route moved: every old link opens the place it opened before, and only a bookmark of `#/` itself changed.

### The home screen

`#/v2` (trane-a98, trane-a109). Marco: "Essentially, we have a map of records. We search for a record, the record gets found. We enter into it." And: "The landing page with graph should always be full bleed depending on the screen. It is fine to have a central column for records and the likes, but search bar and the board are our centerpiece and should take up the maximum real estate available for maximum effect."

The head bar of every new page: the brand and "Board" (to this screen), "Paths" (trane-a99), "Players" and "Glossary" (trane-a112), "About" (trane-a114), then at the right end "Legacy" (trane-a123) and "Log out". On a phone the five links have a row of their own under the brand; that row scrolls sideways when it has no room.

The screen is the board, under a head that stays in place: the head bar and the search box. The board fills the rest of the window. The board draws the curated lists only, so the head has no layer pills (trane-a113 pre-brief q3 B, Marco 2026-12-23).

| Part | Content | Status |
|---|---|---|
| The search box | One box: "A record, an artist, a player, a tag". While it holds text and the focus, a list drops under it. Escape or a press outside folds the list; the text stays. Escape with the list folded empties the box. Enter puts the first record in focus on the board | Built (trane-a98, trane-a109) |
| In Trane | The records that match, as a list (Marco: "i still need the results visualized in the \"classic\" way, including jellyfin-only records, not just highliting stuff on the board"): by title, artist and year first, then by a player, then by a tag, then by a tune. Every word must begin a word of one thing. A row has the cover under the overlay, the title, the artist and the year, and says why it matched ("Elvin Jones, drums", "Style: Modal jazz"). A row has two actions: "On the board" folds the list and puts the record in focus; "Open →", or the row itself, opens the record. Five rows show; "Show all n" shows the rest. The board lights the same records behind the list | Built (trane-a98, trane-a109) |
| In your Jellyfin library | Only for the user who has a Jellyfin user (today Marco). The albums of the library that Trane does not hold, from home, each with its cover from Jellyfin (an empty frame when Jellyfin has none). An album whose job runs says "Ingesting". When home is away: "The library at home is not reachable now. The records in Trane are above." | Built (trane-a98, trane-a109) |
| Ingest | The button of an album opens one small form: "What brings this record in? A line you read, a thing you heard. You can leave it empty." (trane-a98 pre-brief q3 A), then "Start" and "Cancel", and one line on the time and the cost. Start sends the request and folds the list | Built (trane-a98) |
| A job line | Under the box, one per request of the user that runs or ended in the last day: "Waiting", "Ingesting", "Ingested", "Failed" or "Stopped" on a cyan plate; the title and the artist; the time and the cost so far with the limit; the stages, the done ones ticked. It comes back after a reload. A job that is done shows "Open the record →"; nothing moves by itself (trane-a98 pre-brief q4 A). A job that failed or stopped says why, with the last lines of its log behind one line. × takes an ended line away; the browser remembers | Built (trane-a98) |
| The arrangement | A switch in the lower right corner: "Constellation", "By year", "List", and "Whole board" while the board shows. A wide window opens on the constellation. A phone opens on the list, and the board is one tap away (pre-brief q1 B). The cards travel from one arrangement to the other, and the lines follow them | Built (trane-a109) |
| The board | One layer that fills the window under the head. The ground is paper with a faint dot grid that moves and zooms with the camera. Code places every card when the bundle is built; the app computes no layout. In the constellation two connected records stand near each other, and no axis means anything (trane-a98 pre-brief q2 A); a record with no connection stands at the rim. The board opens on all of it when a cover then stays readable; else it opens at a readable size over its dense middle. "Whole board" shows all of it, however small | Built (trane-a109) |
| A card | A record: white, an ink outline, the cover, and a plate with the title, the artist and the year. From far away the plate shows the title only. Marco: "nothing stops us from having a white background, outlines, rectangle attavhed to each record cover that already has artist and title" | Built (trane-a109) |
| A line | A pair of records that one of the two keeps in its curated lists. It hangs as a curve from the edge of one card to the edge of the other, with a dot at each end. Alike is solid cyan; apart is dotted ink; a pair that one record keeps as alike and the other as apart draws both. A pair that stands on the model's memory alone is a hollow line: no stored source joins the two records. The legend at the lower left names the three: "Alike", "Apart", "From memory alone". The engine's other connections draw no line | Built (trane-a98, trane-a109, trane-a113) |
| The camera | A drag moves the board. The wheel, or two fingers, zooms about the pointer. The arrow keys travel: from the record in focus to its nearest neighbour in that direction; with no record in focus, to the nearest record from the middle of the window. `Esc` goes back: first out of the record in focus, then out of the search. The legend names the keys on a wide window | Built (trane-a109) |
| The small map | In the lower right corner, over the switch: every card as a mark, and the window as a frame. A mark is ink for the record in focus, cyan for a lit record, pale for one under the overlay. A press or a drag on it moves the camera there | Built (trane-a109) |
| A record in focus | A click on a card flies to it and its neighbours and opens the sheet. The board then lights the lines of the record's own lists, the ones its sheet shows. The record and those neighbours stay in full colour; every other cover goes under the overlay, and the other lines turn pale. A line carries no word: the sheet says what joins the two. A click with ctrl, shift or cmd opens the record as a link | Built (trane-a109, trane-a113) |
| The sheet | One place, always the same: at the right of a wide window. Marco: "The details of the record are ugli and open at random." It holds the cover in full colour, the title, the artist, the year, the label and the number of tracks; one row of three actions: "Featured track" (it plays, or pauses while the track plays), the user's "Listened" toggle for the record (trane-a119), "Open the record →"; then the curated lists of the record: "Alike", five at most, and "Apart", two at most, in the curator's order. A row leads with the head of the story, then the cover, the title, the artist and the year. A connection that stands on memory alone wears the plate "Proposed from memory". At the right end of a row a small circle marks its record as listened; a tap on it moves nothing else (trane-a119). Under the lists: "n more by the leader →" and "n also computed, on the page of the record →". A pointer on a connection leaves only its line lit. A click on a connection shows the two records together; a second click puts the other record in focus. "Close ✕" or `Esc` puts the sheet away | Built (trane-a109, trane-a113, trane-a119) |
| By year | The second arrangement: one column per year, from the first year with a record to the last, under a ruler of years that moves with the camera. A year with no record is narrow. A decade is bold on the ruler and has a line down the board. A card keeps the height it has in the constellation, as far as its column has room | Built (trane-a109) |
| List | The third arrangement: every record in recording order, in one central column: the cover, the title with a ✓ when the user marked the record, the artist and the year (trane-a97). While the search holds text, a record it did not find wears the overlay. An old link with `view=list` opens it | Built (trane-a98, trane-a109) |

- **A phone** (under 720 px). The screen opens on the list. The head has three rows: the brand with "Legacy" and "Log out", the five links, and the box. On the board the constellation is turned, its long side down (pre-brief q2 A), so the whole board shows bigger. The sheet rises from the bottom in two steps: first the cover, the title and the three actions, so that the board stays in sight above it; a tap on "Connections" opens it higher. A tap on a connection folds the sheet back and shows the two records. The search list fills the window under the box, and "See them on the board ↓" folds it and shows the matches on the board. The switch hides while the sheet is up. The legend does not show.
- **The cut corner** (trane-a119). Marco: "we need a way to mark listened records on the board, on the panes that open on the board, and the connections on album pages." A record that the user marked as listened has the top right corner of its cover cut, with a line of ink along the cut. He chose it over two others on a mock-up. It shows on a card of the board (the cut goes through the card, so the ground shows), on the cover and the rows of the sheet, on both covers of a connection card, on the rows of connections, and on the cover of the record page. It reads in full colour and under the overlay: the overlay says "out of focus", the cut says "listened".
- A card of the board has no toggle: a click puts the record in focus, and the sheet holds the toggle. The card of a listened record says "listened" to a screen reader. Only a tap sets a mark, and the board shows no count and no "next" (11). The list keeps the ✓.
- With no user, no toggle shows.
- Another user sees the board and the search of Trane. That user never sees the Jellyfin rows, the Ingest button, a job line or a cost.
- A bundle from before trane-a109 has no places for the board: the screen then shows the list only, with no switch.

### The record page

`#/v2/record/<id>` (trane-a97, trane-a110). One page with no tabs (Marco: "We can do away with a tab based track separation"). Every track shows its stems and its notes at once. Marco: "Stems should be visible by default on all tracks on the album page. That's the most visually striking thing we have, it should not be buried." And: "the notes, they need to be there visible by default for the tracks, it's not like we have ton, no sense to hide them by default".

| Part | Content | Status |
|---|---|---|
| Head | A cyan plate over the full width: the cover, large; the year, the label and the number of tracks; the title as a poster line, smaller for a long title; the artist; `recorded`; the players; the tags; the user's "Listened" toggle for the record (one mark with the legacy album, below) and "Listen blind" | Built (trane-a97, trane-a110) |
| The players | A card per person who plays or produces: the portrait under the overlay, or the initials when there is none (trane-a112), the name, the instruments. The leader stands first, then by how many tracks they play on (a person who only engineered, wrote notes or made the art has no card). Every player shows (trane-a125); with more than ten the tiles are small. A card opens the tag pane of the person | Built (trane-a110, trane-a112, trane-a125) |
| The tags | One row under the players (trane-a110 pre-brief q2 A): the styles and eras, the label, the place, then every term that stands on the whole record. A tag opens its tag pane | Built (trane-a97, trane-a110, trane-a125) |
| The essay | The essay of the record as plain paragraphs, with its sources at the foot as author and year, each with its link. It stands beside the tracks on a wide page. With no essay the tracks take the full width | Built (trane-a97, trane-a110) |
| The tracks | In the order of the record, under one legend: Horns, Piano, Bass, Drums, and the tempo line. All horns share one stem, so the legend never names one of them. A record with several discs names each disc | Built (trane-a110) |
| A track | A play button (the whole track, from where it was left), the number, the title, the length, the tags, the strip, the text of the featured track, the notes, the connections. Nothing stands behind a control (trane-a125). Marco: "there just is not reason to hide anything" | Built (trane-a97, trane-a110, trane-a125) |
| The tags of a track | Under its title: the terms, styles and eras that stand on it or on a moment of it, then its tunes. A tag opens its tag pane. A tag with a time shows it, and also plays from there | Built (trane-a97, trane-a125) |
| The strip | The four stems of the track as four lanes, each mirrored around its own line, in the four stem colours. A click plays from there. A drag moves the play head, and the release plays from there; there is no zoom (trane-a125): the file holds 360 points a lane, too few for one chorus. A line follows the play head, and stays where the track was left. A lane whose instrument does not play is a flat line. A track with no stems yet draws flat lines and says so | Built (trane-a110, trane-a125) |
| The tempo | A band of its own under the lanes, on the same time axis, with one thin line. The dotted middle is the track's own tempo; higher is faster. The line stands only where a steady beat runs (16 steady beats or more); elsewhere it has a gap. A track with no steady beat draws no line and says "No steady beat" | Built (trane-a125) |
| The featured track | The one track with the most literature. It keeps its place in the record. It has a "Featured" plate, and its own text and sources under the strip | Built (trane-a97, trane-a110) |
| The notes | All in sight under the strip, in the order of their times: the number, the time, the text (60 words at most), its sources at the foot. The same number stands on the strip at the time of the note; numbers that would cover each other stand in rows. A note and its number light each other. A click on either plays from that time. A note with no time says "Whole track" and has no number. Five notes a track at most | Built (trane-a97, trane-a110); two records have notes today, the canon batch (`trane-a100`) writes the rest |
| Connections of a track | Under its notes, five alike and two apart at most, as the curator's code keeps them (`trane-a108`). One line each: "Alike" or "Apart", the small cover (with the cut corner), the other track with its record and year, the reason, and the clips A and B of that reason. The reason is the strongest one that can be heard; with none, the strongest one, with no clips. A tap on the line opens the whole figure of the pair in place | Built (trane-a97, trane-a113, trane-a125) |
| Listen blind | Each track shows one grey shape with its play head: no stems, no tempo, no tags, no numbers, no notes, no connections, no text of the featured track (trane-a110 pre-brief q1 A). The head and the essay stay | Built (trane-a97, trane-a110) |
| Connections of the record | The curated lists (`trane-a108`): "Alike", five at most, then "Apart", two at most, in the curator's order. Each kept connection is a card with its text and its ground, and every card is open (trane-a113 pre-brief q1 A); see A connection. Under each of its two covers stands the user's "Listened" toggle for that record (trane-a119). A kept record of the same leader stays in its list. Under the cards: "More by <leader>", the engine's connections to other records of the leader, as rows; and "Also computed", the engine's other connections, as rows with their figure, all in sight (trane-a125). A record that the curator has not reached shows the engine's lists as rows, cut at five and two, with no text. A record with no connection says so | Built (trane-a97, trane-a113) |

- **A narrow page.** The page answers to its own width, so an open panel narrows it too. Under 1,100 px the first paragraph of the essay stands above the tracks, with "Read on" (trane-a110 pre-brief q3 A), so the strips stay near the top. Under 720 px the cover fills the width, the players are one row that scrolls sideways, and the notes are one column.
- The legacy pages draw every lane as the evidence holds it, also a lane of an instrument that does not play.

### The paths

`#/v2/paths` and `#/v2/paths/<id>` (trane-a99). Marco: "We still, however, want some interesting paths, sort of like threads now, with individual tracks, that get updated (and also new ones can be found) at every additional individual ingestion. These can have a little llm intro, and can have a little more freestyle into them."

A path is a chain of four to nine clips of about 30 seconds, one track per record, that follows one thing: one player on records of several leaders, one term at one moment of each track, one measure of the sound that rises or falls, one tune across the years. Code finds the chains and picks every clip. A model picks the chains to keep, names each one and writes its intro and one line per clip; it adds no track (`docs/architecture.md`, The paths).

Marco, on the first list: "We need filters/visual separation between player-driven, stem-driven, concept-driven paths. And a better way of visualizing the years we hit." And: "We need a way to switch between playing just the featured snippet and playing the full track within the interface. Stems should be visualized like on the individual track thingy." The line and the open path are one page, so the line stays in sight above the path (trane-a111).

| Part | Content | Status |
|---|---|---|
| The filter | One pill per kind with its count: All, Players, Sound, Ideas, Tunes. A kind with no path has no pill and no group | Built (trane-a111) |
| The groups | "A player", "The sound", "An idea", "A tune", each with one line on what such a path follows. In a group the path that starts earliest stands first, then by title | Built (trane-a111) |
| The line of years | One axis for the whole library, from its first year to its last. A year is as wide as the most covers one path has in it; an empty year takes next to nothing; a year with a record that no path plays has a small grey label (pre-brief q1 A). So every cover stands at its true year and none covers another. The axis stays at the top while the rows scroll | Built (trane-a111) |
| A row | The title, "5 clips · 1953–1960", "changed on <day>" when a track entered after the path was made; then the covers of its records at their years, joined by a line, each with its number in the order of the path. A path that follows a sound runs by value, so its numbers go back and forth. The row of the open path stands on the cyan wash with its covers in full colour; the cover of the step that plays has its number on cyan. A click opens the path and goes to it | Built (trane-a111) |
| A narrow page | Under 1,050 px, also with a pane open, there is no axis: a row shows its covers from the earliest to the latest, with the year under each (pre-brief q2 A) | Built (trane-a111) |
| The head of a path | What it follows, with the subject as a chip that opens its tag pane when it is a tag (a player, a term); the title; "5 clips · 1953–1960 · made on <day>", or "changed on <day>: 1 new clip". On a wide page the head, the intro and the controls stay beside the steps | Built (trane-a99, trane-a111) |
| The intro | 80 words at most: what to follow through the clips. Its sources stand at the foot as author and year, as under an essay. A path with no critic's words has no foot | Built (trane-a99) |
| Play the path | One button: the steps in order through the one player. It then reads "Pause", or "Go on" | Built (trane-a99, trane-a111) |
| Clips or Whole tracks | One switch, remembered on the device. Clips: a step plays its window, then the next one starts. Whole tracks: a step plays the whole track from its start, then the next one starts; the window stays marked. After the last step the music stops: it never goes on into the album. To Whole tracks during a clip: the music runs on. Back to Clips: the music goes to the clip, unless it is inside it. A paused path stays paused | Built (trane-a111) |
| A step | The play button with the number of the step; the cover, under the overlay while the step is ahead, in full colour once it was reached or marked; the year, the track (opens it on its record page), the record; the line of the writer (30 words at most: what to listen for, against the clip before); the light strip of the whole track with the window of the clip in a frame; "Clip 0:24–0:54 of 5:37" and the reason that code has for the clip; the user's "Listened" toggle. The page follows the music to the next step while the listener looks at the step before it | Built (trane-a99, trane-a111) |
| A click on the strip | Plays from that point. In Clips, a click inside the window stops at its end; a click outside plays the track to its end. Then the next step starts | Built (trane-a111) |
| The player bar | While a path plays, the bar names it, leads back to it, and has two buttons for the step before and the next step. The lock screen moves by step too | Built (trane-a111) |
| Listen blind | The strips are grey, and a pill turns it off. The words stay | Built (trane-a111) |
| A new clip | A step that entered at the last change has the plate "New in this path" | Built (trane-a99, trane-a111) |

- A whole track of a path counts as a play in Jellyfin, as any play of a track does. A clip counts nothing; a clip that gives way to its whole track counts from then on.
- A path changes only when a track of a newly ingested record enters it. The old clips keep their order, and the path keeps its address and its title.
- A "Listened" mark belongs to one clip of one path, by the path and the track. It stays when the path changes around the clip.
- The line shows no mark and no count of what is left (11). The order of the rows is the year, not a recommendation.
- The legacy threads stay in legacy. No legacy pairing and no legacy thread is a path (pre-brief q2 A, 2026-12-19).

### The eras

`#/v2/eras` and `#/v2/eras/<id>` (trane-a122), the second mode of Paths. Marco: "i want record-based listening paths based on classic periodization (which we will need to problematize via the literature), where we have main eras, [a] description of the era [...], and then the records." The mock-up is his "perfect" of 2026-12-27. The data and the texts are of `docs/architecture.md`, The eras.

| Part | Content | Status |
|---|---|---|
| The switch | At the head of Paths, on both modes: "One thing followed" (`#/v2/paths`) and "Eras". Two links. "Paths" in the head bar opens the first one (pre-brief q1 A). A bundle with no `eras.json` shows no switch | Built (trane-a122) |
| The line of eras | One axis from the first year of an era or a record to the last; every year is as wide as any other. One row per era, by its years: the name, "6 records, 2 listened", a bar over its years with the years in words, and one small box per record at its year, filled when the user marked the record. The records of one year stand under each other. A home goes by style, so a box can stand beside the bar | Built (trane-a122) |
| An open era | A click on a row opens the era in it, and a second click closes it. One is open at a time (pre-brief q2 A), and the row stays where the listener clicked it. The years of the axis stay at the top while the rows scroll, but not over an open text | Built (trane-a122) |
| The usual story | The prose, then the turn to the disputes. A sentence from memory wears the dotted line, and one line of legend says what it means | Built (trane-a122) |
| A dispute | The question as a heading and the prose. "Read the n passages" opens the longer passages, each with who says it and where (a link when the source is on the web), the words that the prose lifts from it marked | Built (trane-a122) |
| Hear it | Beside a dispute, on a narrow page under its prose: the covers, each with a play button and the title of its track (opens the track on its record page), then the line on what to listen for. The tracks play whole, from their start, one after the other; then the music stops. The player bar names the era and the question, and leads back | Built (trane-a122) |
| The records | By first session: the cover (the cut corner when listened), the title, the artist, the year, "Critics also say ..." with the other names that stored critics give it (those that speak of single tracks only are named so), and the "Listened" circle. "Why here" opens the reason for its home, dotted when it rests on memory. A click opens the record page | Built (trane-a122) |
| A narrow page | Under 1,050 px there is no axis: the years stand in words and the boxes in a row | Built (trane-a122) |

- The count and the boxes are a place in the material (11): no bar fills up, nothing says what comes next, nothing praises.
- The mark of a record is one mark everywhere: set here, it shows on the board, its sheet and the record page.
- An era with no text shows its records alone. Records with no home are counted in one line under the eras.

### The players

`#/v2/players` (trane-a112). Marco: "This is a private app, so we can use player portraits, and why not, also have a player section for the players for which we have bios and profiles". It is one of two ways in beside the board: by the people. The profile of a player is the tag pane; no player has a page.

| Part | Content | Status |
|---|---|---|
| The wall | One tile per person who leads a record or plays on two. A producer and an engineer have no tile (pre-brief q2 A). A band named after a player of its record gives its lead to that player; another band has a tile under "Other" (q1 A) | Built (trane-a112) |
| A tile | The portrait under the overlay, 4 by 5; the photograph shows under the pointer, and while the pane of the person is open. The name on a plate. Under it: the main instrument ("leader" or "band" with none), the count of records with the first and the last year, and up to five covers, then "+ n". A person with no portrait shows the initials | Built (trane-a112) |
| "Profile" | A mark on the tile of a person with a written text | Built (trane-a112) |
| The families | All, Horns, Piano, Bass, Drums, Other, each with its count, in the colours of the stems. The family of a person is the family of the main instrument | Built (trane-a112) |
| The orders | Most records, First year, A to Z (by the last name) | Built (trane-a112) |

- A click on a tile opens the tag pane and starts a new pane stack: many faces looked at in a row are not many steps back. Inside the panel a chip goes one pane deeper, as everywhere.
- On a phone the wall has two columns. A phone has no pointer: the photograph shows in the pane.

### The glossary

`#/v2/glossary` (trane-a112). Marco: "players and glossary can probably be two separate pages, given that they are two different entry points". The way in by the words.

| Part | Content | Status |
|---|---|---|
| Styles and eras | A card per style, then per era, the most records first: the kind, the count of records, the name, the short text when there is one | Built (trane-a112) |
| Terms | By letter, in columns: the name, the count of records, the short text. "The" does not count; a term that starts with a number stands under "#" | Built (trane-a112) |
| The box | It keeps every tag where each word typed starts a word of the name, of another name or of the short text. It says how many: "3 of 99" | Built (trane-a112) |
| The rail | The letters. A letter with no term is pale. The box and the rail stay at the top of the window | Built (trane-a112) |

- Only a tag that stands on a record is here. A quote that refuses a name puts no tag on a record.
- A click opens the tag pane, with its "Hear it" clip when the tag has one. The terms inside a text open the same panes: this page is a second door and does not replace the first.

### The About page

`#/v2/about` (trane-a114). Marco: "We are missing an "about" page in the new version that explains methodology etc." It states the method of the new version in plain words. The About tab of the first version stays as it is; one line at the foot of this page leads to it.

Eight parts. Each has a number, a heading, a short text, and one picture made from real data. On a wide page the picture stands beside the text; on a phone, or beside an open panel, under it.

| Part | The text states | The picture | Status |
|---|---|---|---|
| 1. What this is | A way into jazz through records that connect, not a compendium | The board in small: every record at its place, one curve per kept connection, the two counts. It leads to the board | Built (trane-a114) |
| 2. How a record comes in | From the Jellyfin library, by a job at home with no person present; the line on what brings the record in; MusicBrainz for the players, the dates and the tunes | The newest three records that a job brought in (the line that came with each, when it has one), then the stages of an ingest in order. A stage that calls a model is cyan. One line counts the records by where they came from | Built (trane-a114) |
| 3. How the app hears | The stems and the four lanes; all horns share one lane, with the voice and the guitar; the measures, which rank tracks and transcribe nothing; the hearing model, and what it does not speak about | The light strip of one track, and beside each lane the people who sound in it. A click on the strip plays the track from there | Built (trane-a114) |
| 4. How it reads | The search for texts; the stance of a source; the reader, and the rule that a quote must stand in its stored text; one author is one voice | One stored quote with its source, the stance of the source in words, and the mark of the quote check | Built (trane-a114) |
| 5. How connections are made | The five layers as the scaffold; the curator's five alike and two apart; the writer's 80 words | The kept list of one record: the list, the cover, the head of each text, and under it the layers that carry the connection, or "outside the scaffold" | Built (trane-a114) |
| 6. What a model may say | The rule for names, dates and credits; what the curator may take from memory; the mark | One real text of a pair of records with its memory sentence under the dotted line, the legend, the foot of sources; in the text beside it, how many sentences carry the mark today | Built (trane-a114) |
| 7. More ways in | — | Paths, Eras (trane-a122; only when the bundle has them), Players, Glossary and Tags, one line each with its link. The Tags line carries one real chip that opens its tag pane | Built (trane-a114) |
| 8. Today | — | Five numbers: records, tracks, stored texts, kept connections, paths | Built (trane-a114) |

- **The text** has 600 words at most over the whole page, in the dry voice of `docs/writing-guide.md`. Marco read it before it shipped (pre-brief, 2026-12-23). It describes the present: an action that changes the method changes this text.
- **The names.** A model has the name of its role: the reader, the hearing model, the curator, the writer. The page names no product of a model and gives no cost. It names Jellyfin and MusicBrainz.
- **The examples** come from `about.json`. The build names them and picks another when the store no longer holds what a picture shows, so the picture of the memory mark always holds a marked sentence. An example that is missing leaves its picture out; the text stays.
- **The mark of memory** is the dotted line under a sentence, the same one as on a connection.
- The page keeps its scroll when the chip opens a pane, and starts at the top on entry.

### A connection

A connection that a record keeps is told: a short text over its ground (trane-a113). Marco: "In connections themselves, we need to make it evident what exactly is being said, first of all. Just referencing a mention is not going to carry us anywhere." The figure of the engine is the scaffold behind it (pre-brief q5 A of trane-a97; Marco: "we don't need 400 words of LLM slop to express something that can be expressed systematically").

| Part | Content | Status |
|---|---|---|
| The story card | On the record page, one card per kept connection, in three columns. Left: the two covers, each with its title, artist and year, and the user's "Listened" toggle for that record (trane-a119); the other one opens its record. Middle: the plate "Alike" or "Apart", the head (8 words at most), the text (80 words at most), its sources at the foot, "The measures" and "Open the record →". Right: the ground | Built (trane-a113) |
| The ground | What the text stands on, in parts; a part with nothing does not show. **What a critic says:** each text that the story uses, as one line, the verbatim words and who wrote them: a linking text, a claim of a book, a stored quote, a chapter that treats both records. The other texts behind the connection stand behind a count that is in sight: "2 more texts stand behind this connection" (pre-brief q2 A). **Who plays:** the shared players with their instruments; a credit that comes from a text shows the words of that text. **What you can hear:** each pair of tracks that the curator named, with its line and the buttons A, B and "A, then B" (A is the track of this record), then the audible measures in words. **The facts of the two records:** a date, a tune, and the stored facts of a record that a sentence stands on | Built (trane-a113) |
| The mark of memory | A sentence that stands on the model's memory, with no stored source behind it, wears a dotted underline. One line of legend stands under the text: "Dotted: from the model's memory, with no stored source behind it." A connection whose basis is memory wears the plate "Proposed from memory". The mark is always in sight; no click hides it. The same mark stands on the board (a hollow line) and in the sheet | Built (trane-a113) |
| A sentence and its ground | A pointer on a sentence lights the parts of the ground that carry it; a sentence on the stored facts of a record also lights the plate of that record under its cover. A pointer on a part lights its sentences. A tap holds a sentence on a touch screen; the keyboard focus does the same. A memory sentence lights no part: it lights the legend | Built (trane-a113) |
| The measures | One control on the card. It opens the figure of the engine for the pair. A connection that only a book or memory brought has no measures and no such control | Built (trane-a113) |
| The row | For a connection with no card: "More by the leader", "Also computed", a pair of tracks, and a record with no curated list. The cover of the other record, its title (or the other track's title with its record), the artist and the year, the small figure, one line. A tap opens the whole figure in place | Built (trane-a97) |
| The figure | Five rows, always in this order: Players, Time, Critics, Sound, Tunes. A bar to the right says the two are alike on that layer; a bar to the left says they are apart; the length is the strength. A row with no bar holds nothing and shows a dash. Each row carries the one line that code made for it. No other text. Above it, in a row of a list: the plates "Apart", "Alike", "Same leader", and "Open the record →" or "Open the track →" | Built (trane-a97) |
| A row, unfolded | A row with reasons of its own unfolds them, one line each. A contrast that a critic states shows the critic's words, the name and the year. A reason that can be heard has two buttons, A and B: about 30 s of each track, A the track of this page. A pale bar is a layer that a pair of tracks takes from its two records; it does not unfold | Built (trane-a97) |
| Play A, then B | On a pair of tracks with clips: the two clips of the strongest reason, one after the other, through the one player. A connection with no clip is a jump only | Built (trane-a97) |

- The line of a row in a list: the head of the story when the connection has one. With no story: in "Apart", what sets the two apart; else the strongest reason that is not the date. "Sound alike to the embedding network" never comes first while another line exists.
- Two texts may read alike. The app adds no text to tell them apart: a weak text goes back to the curator.
- Under 1,240 px of page the ground moves under the text. On a phone the covers are a small row above the text, the line of a row moves under its bar, and the clip buttons under their line.

## Everywhere

| Element | Behaviour | Status |
|---|---|---|
| Sticky player | One audio element for the whole app, fixed at the top. Cover, title, play, scrubber, "back to the music" link. It survives route changes, scrolls and panes (6) | Built (trane-a44). A track played from the new version leads back to its row of the record page (trane-a97). It shows on every route once a track is loaded, the album page too; "back to the music" lands on the playing track's tab (trane-a64; tabs trane-a72) |
| Glossary | A term in any text is underlined. Tap or hover shows the definition and a "hear it" clip. A second tap opens the concept pane (6) | Built (trane-a44, the pane trane-a46). On a page of the new version the second tap opens the tag pane of the term (trane-a97). The second tap opens the concept pane on every route; the bottom sheet of the track page is gone (trane-a64). A term without a fitting clip in the library has no "hear it" |
| Listen blind | One toggle hides the grid, the click and the section strip (5) | On the record page of the new version each track shows one grey shape: it hides the stems, the tempo, the tags, the notes with their numbers, and the connections of the tracks (trane-a97, trane-a110, trane-a125); the same switch, kept in the browser. Built (trane-a44); a page-wide switch in the album head since trane-a64. It hides the grid, the section strip, the lanes, the note lane and the notes of every section. The click keeps its own toggle. It stays on until the listener turns it off |
| Ask more | Not on the pages of the new version (trane-a97): its subjects are legacy things. One question about what is focused. A cheap model answers from the literature on this machine; code checks every quote and every time (7). Short, and it always names the source to read next (8). See `docs/ask.md` | Built (trane-a44, the pane trane-a46). The sticky button opens the `ask` pane; it floats above the VERBATIM band. The subject is the top pane (a concept, a stop's theory, a thread, a pairing, an excerpt's album), else the block in view on the page, the open thread on the Threads tab, or the track in view on the album page. Not on the bare Threads list; hidden in Listen blind (5). Suggested questions come from the subject. Nothing is counted (11). On the page: trane-a55 (the top pane with a subject, else the block in view; nothing at the head); on the Threads tab: trane-a57; on the Albums tab, the top pane alone: trane-a71 |
| Listened marks | Each user marks a stop, a thread clip, an album or a record of the new version as listened (a record and its legacy album share one mark, trane-a97: a mark made in one version shows in the other), with one toggle ("○ Listened" / "✓ Listened"): on the stop block, on each clip card, in the album page head and on each Albums row; in the new version in the head of the record page, on the sheet of the board and its rows, and on a connection card (trane-a119). Only the tap sets a mark; nothing marks itself. A marked title carries a ✓; in the new version the cover of a marked record has a cut corner (The home screen). Each tab's head says "3 of 12 stops listened · 25% of Trane"; the rail head says the overall %. The overall % is the mean of the three tabs, each a third (11) | Built (trane-a76). It replaced the trace of trane-a44: the heard dot on records and tracks, "Last heard" and the per-track dot on the album page are gone |

## The stop template

One entry per record. The classic carries the stop-level fields. Every text field obeys principle 7: a claim about a moment carries a time; a claim about history carries a citation.

| Field | On | Job | Limit |
|---|---|---|---|
| `question` | classic | The question the stop opens with. From the stop's pairing (1, 2) | One sentence, 20 words |
| `pairing` | classic | The pairing whose two clips layer 0 plays (2) | A pairing id |
| `history` | each record | The story: who made it, where, when, under what conditions, and the release. The album `intro` does not repeat it | One paragraph, about 150 words, 180 at most |
| `personnel` | each record | Who played, on what | List, from the session data |
| `reception` | each record | What critics and players said at the time. Cited | Three or four short sentences, one critic each |
| `importance` | each record | Why it matters, in its own terms (10). Cited | Three or four short sentences, one critic each |
| `featured` | each record | The one track the stop plays in full | A track id |
| `cousin_of` | avant | The classic it pairs with | A record id |
| `relation` | avant, `stop_of` | How the records answer the same question differently (10) | On the cousin: four paragraphs, no fixed length (trane-a74). On `stop_of`: one paragraph, about 60 words, a time link and a thread link (trane-a74), 120 at most |
| `stop_of` | also | The classic whose stop this record joins as a further card | A record id |
| `essay` | classic | What the literature says about both records, and where each sits in the history. Cited. Not shown since trane-a73 | 800 words |
| `canon` | classic | Why this stop is here and what it leaves out (9) | Two sentences |
| `returns` | classic | Earlier stops where this stop's concepts first appeared, each with one line (4) | List of `{id, why}`; each stop once; `why` is one sentence, 30 words and one citation at most |
| `links` | each record | Links out, each with a label and a kind (8) | List |

The copy rules for these fields (names, terms, dates, titles, no storage talk) are in `docs/annotation-guide.md`, "The copy rules".

No field holds a score, a quiz or a task for the listener (5, 11).

A claim about a moment carries a time link: `[label](#/album/<album>/<track>?t=<s>)`. The label plays the moment in place; the arrow opens the track's tab of the album page (6, 7). A time link sits only where a note or a timed excerpt already marks that moment.

## The principles on the page

| Principle | How the page keeps it |
|---|---|
| 1. Problem-posing | Every block opens on the question and its two clips. Nothing stands above them in the block |
| 2. The pairing is a codification | Layer 0 is the pairing. No door, no verdict |
| 3. Spiral | A thread is a re-ordering of the same clips on the Threads tab. It plays in order from any clip. A block names its threads |
| 4. Depth by return | A return is a link to the earlier block. The page scrolls up to it and pushes its URL; the rail brings the listener back. The Threads tab links each clip to its stop |
| 5. Scaffolding that fades | Unchanged. Listen blind works on the album page, on every section. Nothing scores, nothing asks for a tap |
| 6. Experience first | Unchanged. Every card, pane and clip keeps its play affordance. The player survives scroll, every route and every pane |
| 7. Verification | Unchanged. Time links and refs are as they were. An excerpt pane shows the quote, the citation and the link out |
| 8. Learning webs | Every scroll position, track in view and pane stack has a URL. Links out stay in the block |
| 9. The canon is a choice | The `canon` field stays in the content. The block does not show it since trane-a67: the question, the relation and the cards already say why the stop is here |
| 10. No teleology | The cousin sits beside the classic, not after it. On a phone the two stack inside one frame, A over B, the question above both; never one block after the other. The relation sits under the clips, above both cards, not an arrow |
| 11. No gamification | The user marks what they listened to, and the % counts those marks (Marco asked for it, trane-a76). No streak, no score, no badge, no "next": the app never marks anything on its own |
