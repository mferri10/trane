# Annotation guide

This guide fixes how trane annotates an album: the voice, the density and length of the notes, and the evidence rule.
The frame is `docs/pedagogy.md`. The stop template is in `docs/ux-map.md`. The procedure is the skill `/annotate-album`.

## Who writes, who reads

- The writer is a model. It cannot hear the audio. It reads the evidence: the `trane.listen` digest, the sheets, the analysis curves, dataset truth and the literature.
- The reader is one listener. Not a musicologist, not a player. The notes teach that listener; they never test the listener's ear (pedagogy 5).
- Nothing in a note asks the listener to tap, count, find or verify a moment. Nothing in the procedure asks Marco to listen either.

## The note

A note is one timed entry in `notes:` of a track.

- **Ask first, then say.** A note opens with what to listen for, then says what is there (pedagogy 1). Good: "Where is bar 1? The band agrees on it only every second chorus." Bad: "The theme is 22 bars long."
- **Title.** At most six words. A thing to hear, not a label: "Monk leaves a hole", not "Piano solo".
- **Text.** Two to four sentences. At most 70 words. Short sentences, present tense, active voice.
- **One idea.** One note, one thing to hear. A second idea is a second note at its own time.
- **Concepts.** Each note links one to three concept ids from `content/concepts.yaml`. A new idea that will come back on other records becomes a new concept card. A word that only needs a definition becomes a `tier: term` entry.
- **No verdicts.** Not "brilliant", not "the greatest". Not "led to", "paved the way" or "finally" without a source that says it (pedagogy 10).

### Density

- One note at every section change that a listener can hear: head, each soloist, a break, a tempo switch, the head out.
- One more note inside a long solo only when the evidence shows something in it: a double-time stretch, a drop-out, a quote the literature names.
- About one note per minute of music on a classic. On a long free or repetitive track, one note per change of texture, and never more than one per minute.
- Every track has a `summary`: one sentence, what to hear in it.

## The evidence rule

Every claim about the sound cites the evidence it rests on (pedagogy 7). An unverifiable claim is cut.

| Claim | Evidence it needs |
|---|---|
| Who plays at a moment | `active` and `lead` columns of the digest, over at least two rows. Stems bleed: a lone row is not enough |
| A section change | A change in `active` or `energy` that lasts, plus a section start from the literature or the session facts where one exists |
| The tempo, a tempo switch | The `tempo` column, and the beat source in the digest header. A halving or doubling of `tempo` is a double-time switch only when the literature or the form says so |
| A steady or a free beat | The `pulse` column (0 to 1). Above 0.8 is steady, below 0.4 is loose |
| The form, bar 1, a chorus count | A form span with an `anchorBy` other than a guess (`docs/architecture.md`, Content model) |
| Pitch, a motif, a quote | Horn notes in the digest are approximate (about 3 in 5). Name a pitch only with a source: the literature, a lead sheet, a dataset |
| History, a person, a date | A source in `content/sources.yaml` with its text in `data/sources/`, cited author-date |

- A note placed from the evidence is `source: analysis`, `checked: false`. A note placed at a dataset boundary is `source: dataset`. A note built on a quote is `source: literature`.
- `checked: true` comes only from a dataset or a cross-check by the checker agent against an independent source. Never from an ear.
- An approximate time carries `approx: true`. The text then says "about".
- A `motif` on a note marks a figure and its returns (`docs/architecture.md`, Content model). Find the returns in the solo lane, not by ear: an exact interval match of at least four intervals, with repeated pitches merged. A range in a stretch without dataset notes rests on machine notes. Name the figure's pitches only when a dataset range or the literature shows them. Say in the text how many returns the lane lights and where.
- A time link in a stop field (`[label](#/album/<album>/<track>?t=<s>)`) points only at a note or a timed excerpt that already marks that moment.

## The stop texts

The stop-writer fills the record fields of `docs/ux-map.md`. The template is the *Saxophone Colossus* stop in `content/records.yaml` (trane-a18).

- `question` opens the stop. It is the question of the stop's pairing. One sentence, at most 20 words. A real question with no answer in it.
- `history` ("The record") carries the story: the session, the people, the release. One paragraph, about 150 words, 180 at most (trane-a79): it takes the session facts that the album `intro` no longer tells. Every sentence that claims a fact carries an author-date citation.
- `reception` ("At the time") and `importance` ("Why it matters"): three or four short sentences each, four at most. One critic per sentence. Each sentence carries its citation.
- `relation` sits on the cousin, and on any record with `stop_of`. How the records answer the same question differently. The later record is not the goal of the earlier one.
  - On the cousin it is "The two tracks" (trane-a74): plain, didactic prose with no fixed length, about 300 words today. It makes four moves, each in its own paragraph. It says what the stop asks, in new words: the first paragraph does not repeat the `question`. No sentence states the charter ("complete on its own terms"); the pair shows it. One image for each stop, not one for each paragraph. It says what to hear in clip A, then in clip B, with a time link on each moment it names. It says what the pair shows, and points across to a thread, an earlier stop or a later one (`#/threads/<id>`, `#/stops/<id>`). Few quotes, more connecting prose. Every quote is verbatim from an excerpt in `content/literature/`.
  - On a `stop_of` record it is the line on the small "Another answer" card: one paragraph, about 60 words of prose (trane-a74). What this record does with the question, one or two time links to hear it, and a link to a thread it sits on. At most 120 words.
- `returns` ("Heard before"): one sentence for each earlier stop, 30 words at most, one citation at most. A stop appears once in the list.
- `essay`, `canon`, `links`: see `/harvest-literature` (essay mode) and `docs/ux-map.md`.
- A direct quote in a stop field is also an excerpt in the album's literature file, so `trane.sources verify` tests it.

## The album texts

The album YAML carries two texts. Both show on the album page's Intro tab, above the record's `history`, `reception` and `importance`.

- `blurb`: one or two sentences, no citation. A claim in the blurb comes back, cited, in the record's `history`.
- `intro`: about 100 words, 130 at most. It says what this page holds. It ends on one thing to listen for. It does not tell the session story: `history` does.
- The intro says nothing about the markers. The app shows one fixed line about them on every Intro tab (`album-intro.ts`).

## The copy rules

These rules bind every album text and every stop text (trane-a78). A page is one album's Intro tab, or one stop block.

- **Names.** On each page, the first mention of a person in prose is the full name plus a role: "the critic Ekkehard Jost", "the producer Bob Thiele". Later mentions use the surname. A player in the page's personnel list needs the full name only. A name inside a citation does not count as a mention.
- **Terms.** A term that a concept card or a `tier: term` entry defines is explained or linked at its first use on the page.
- **No storage or app talk.** The copy never says "the folder", "the files", "on hand" or "the app". It talks about the music.
- **Dates.** Day, month, year, with no comma: "9 December 1964". A month and a year: "December 1964".
- **Titles.** An album title is in italics: `*A Love Supreme*`. A track title is in curly double quotes: “Acknowledgement”. A citation keeps its author-date form.

`trane.check` tests what a program can test: the intro length, the markers note, a citation in a blurb, the sentence count of `reception` and `importance`, the length, sentence count, citation count and duplicates of `returns`, and the given name at the first use of a surname. It knows the surnames of the page's players and of the authors in `content/sources.yaml`. Any given name or initial before the surname passes ("Charlie Parker"); a word that opens a sentence does not ("For Jost"). A track title of the page in curly quotes is not prose. It cannot test the role, the terms, the dates or the titles: the writer does. Every rule is an error. The rules of the album Intro tab (trane-a79): the intro length, a citation in a blurb, the sentence count of `reception` and `importance`, the names on the Intro tab. The stop rules (trane-a80): the `returns` lines, the names in a stop block. The stop's `question` is a headline: the name test skips it, and the first paragraph of "The two tracks" gives the full names.

## "Listen first"

The skill ends with five moments worth hearing on the stop, as invitations. Each is a time link and one sentence that asks something. They are not a task and not a test. They go in the hand-off report, not into content.

## Album status

An album that the procedure writes stays `status: draft`. Only an action that checks it against a dataset or the literature sets `checked`.

## Cost

The pilot run on *Brilliant Corners*, *Reflections* and *Ahmed: Play Monk* (trane-a6, 9 October 2026) is the baseline: 3 albums, 18 tracks, 3.6 hours of audio.

- Wall time: about 2 h 20 min from the first scaffold to the last check. Evidence set the pace: 1 h 54 min in two parallel processes, Demucs at about 2 to 3.4 times real time on CPU under load.
- Subagent tokens: 5.9 M in 47 agent runs. Agent time is the sum over agents; up to eight ran at once.
- The session's own tokens (orchestration, YAML writes, fixes) are not counted here.

| Stage | Runs | Tokens | Agent time | Note |
|---|---|---|---|---|
| Evidence (stems, beats, lanes, notes, analysis) | 2 processes | 0 | 114 min wall | CPU only |
| Literature scouts | 4 | 0.50 M | 24 min | 146 excerpts kept, 28 new sources |
| Session research | 3 | 0.39 M | 15 min | |
| Literature checkers (excerpts, essay) | 3 | 0.35 M | 10 min | |
| Form analysis | 13 | 1.42 M | 71 min | One track per agent; 4 to 8 minutes each |
| Notes | 12 | 1.20 M | 30 min | |
| Form and notes in one agent | 5 | 0.79 M | 42 min | Faster per track than two agents; used for the last tracks |
| Stop texts and essay | 2 | 0.35 M | 10 min | |
| Checker | 5 | 0.92 M | 30 min | About one fix in three notes; no note dropped |

Lessons from the pilot:

- Start the evidence first and run the literature and session research while it runs.
- Brief every agent on the album's traps. On *Reflections*, Demucs filed the piano under the horn stems; on *Play Monk*, the beat tracker read half and double counts.
- A long free track needs few notes but a long form analysis: the form analyst measures cycles from the piano stem's chroma.
- The checker finds the same faults each time: times a few seconds off, claims of who plays from one row, pitch claims from approximate notes, and history without a citation. Brief the note-writer on them.

## Checker rejections against confidence

The first wave (trane-a10, 12 October 2026) gave every note a `confidence` (high, mid, low) from the writer, then ran the checker over all notes. The first three albums checked, *Never No Lament*, *Jazz at Massey Hall* and *Something Else!!!!*, hold 234 notes on 31 tracks. The checker fixed 61 of them (26%) and dropped none.

| Writer's label | Notes | Fixed | Share |
|---|---|---|---|
| high | 54 | 12 | 22% |
| mid | 77 | 16 | 21% |
| low | 5 | 1 | 20% |
| none (briefs before the label) | 98 | 32 | 33% |
| `source: analysis` | 160 | 46 | 29% |
| `source: literature` | 62 | 11 | 18% |
| `source: dataset` | 12 | 4 | 33% |

The label does not predict a fix: a "high" note fails as often as a "mid" one. Asking for the label still helped, since notes written without it failed more often. So the checker reads every note, not only the low ones. A literature note fails less often than one built on the digest alone.

Over the whole wave (eleven albums, 619 notes) the checker fixed 175 notes (28%). By label: high 51 of 158 (32%), mid 55 of 221 (25%), low 11 of 30 (37%), no label 58 of 210 (28%). The label still does not predict a fix.

The 61 fixes on the first three albums fall into five kinds. A fix can have more than one kind.

| Fault | About | Example |
|---|---|---|
| Five sentences or more | 15 | Most of the *Never No Lament* fixes |
| The beat or tempo overstated | 14 | "The beat holds at 188" when the `tempo` column reads 200 in places, or "steady" over rows where `pulse` drops below 0.4 |
| Who plays, read from bleeding stems | 12 | "All four groups" when the bass lane carries the drums; "the bass is faint" when `active` shows bass in every row |
| A source misread or misplaced | 15 | A quintet remark cited for a trio track; a page off by the book's offset; a word the source does not use |
| A time or a length off | 5 | "Two and a half choruses" for two and a third |

Lessons for the next waves:

- The writer counts sentences before returning. Four is the limit, and a fifth sentence is the most common fault.
- A claim about the beat covers every row it spans. One steady stretch is not "the beat holds". Quote the `tempo` value the column shows, not the header's.
- A claim that a stem is silent or loud needs the `active` column over the whole stretch, read against the album's known stem traps (a drum kit in the bass lane, piano in the horn lane).
- A citation names the passage that says the claim, about this track and this take, at the printed page.
- A stop text's link label says no more than the note it points to. If the note leaves the soloist open, so does the label.
