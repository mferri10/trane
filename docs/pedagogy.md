# Learning charter

Every trane screen and every trane text obeys these rules. Each rule names its source and what it changes in the app.
The route map and the stop template are in `docs/ux-map.md`.

The listener is one person: not a musicologist, not a player. The app teaches the listener; it never tests the listener's ear.

## 1. Problem-posing, not banking

*Source:* Paulo Freire, *Pedagogy of the Oppressed* (1968). "Banking" education deposits facts into a passive learner. Problem-posing education starts from a question the learner can work on.

- Every stop opens with a question, never with a fact.
- The app's own question runs backwards: "why does Ayler sound like that?". The page is the answer, told forwards.
- On every screen, the question and its clips come first. The text comes below them. Nothing is locked: the listener can read first.

## 2. The pairing is a codification

*Source:* Freire. A codification is a concrete situation that the learner decodes, in place of a lecture.

- The A/B pairing is the main device of the app. Two clips, one question, no verdict.
- The pairing's question is the question of its stop.

## 3. Spiral curriculum

*Source:* Jerome Bruner, *The Process of Education* (1960). A subject returns again and again, each time at a higher level.

- A concept comes back at each stop at a higher level. Example: chorus → irregular chorus → vamp → no chorus.
- Threads carry the spiral. A thread follows one concept across stops in time order.

## 4. Depth by return

*Source:* Bruner, as above. Depth comes from meeting an idea again, not from reading more about one record.

- The layers of a stop are not the depth. Return is.
- Each stop links back to the earlier stops where its concepts first appeared.

## 5. Scaffolding that fades

*Sources:* David Wood, Jerome Bruner and Gail Ross, "The Role of Tutoring in Problem Solving" (1976). Lev Vygotsky, *Mind in Society* (1978). A scaffold is support that the learner later does without.

- The form grid, the click track and the section strip are scaffolds.
- The app offers to remove them: "listen blind". The listener decides.
- The app never scores the listener. It never asks the listener to tap, count or verify a beat.

## 6. Experience first

*Sources:* John Dewey, *Experience and Education* (1938). Christopher Small, *Musicking* (1998). David Elliott, *Music Matters* (1995). Music is an activity, not an object.

- No text block without a play affordance inside it.
- A glossary entry is a definition plus a clip.
- One player keeps playing while the listener reads.

## 7. Verification, not authority

*Source:* Jacques Rancière, *The Ignorant Schoolmaster* (1987). The learners check for themselves; they do not take the master's word.

- The author of the notes cannot hear. The listener can.
- Every claim about the music carries a timestamp the listener can play. Every claim about history carries a citation the listener can check.
- An unverifiable claim is cut.
- Ask more obeys this in code, not in the model: a quote the code cannot find in its source, or a time where the model read nothing, drops with its sentence. With nothing checked left, Ask says the literature does not answer, and shows no guess. The sentences between the checked marks are the model's words, and the sheet says so (`docs/ask.md`).

## 8. Learning webs

*Sources:* Ivan Illich, *Deschooling Society* (1971). Lucy Green, *How Popular Musicians Learn* (2002).

- "Find more" means links out: Discogs, archive.org, interviews, books. More in-app prose is not more learning.
- Out-of-order listening is allowed. Every route works as an entry. Every scroll position, track in view and pane stack on the page and the album page has a URL.
- Ask more answers in at most 400 words and ends on the sources: each quote carries its citation and its link out. It answers one question and keeps no chat. Its answer never becomes a note.

## 9. The canon is a choice

*Sources:* Scott DeVeaux, "Constructing the Jazz Tradition" (1991). Paul Berliner, *Thinking in Jazz* (1994).

- Each stop records why its record is here and what it leaves out (`canon`). The block does not show that line since trane-a67: Marco found it repeated the question, the relation and the cards.
- Jazz is also a musicians' oral tradition. In this app it reads: listen, compare, return.

## 10. No teleology

*Source:* DeVeaux, as above. Teleology is the idea that history moves toward a goal.

- The classic is complete on its own terms. It is not a step toward its avant cousin.
- The avant record is not the answer to the classic. It is another answer to the question.
- No text says "led to", "paved the way" or "finally" without a source that says it.

## 11. No gamification

*Source:* the rules above. A score replaces the learner's question with the app's.

- No streaks, scores, badges or "next up" engines.
- The listener marks what they listened to, with their own tap. The app never marks anything on its own.
- The completion % counts only those marks (Marco asked for it, trane-a76). It is a place in the material, not a score: nothing rewards it, nothing ranks listeners by it.
- Nothing from the "learning solutions" school: no engagement metrics, no nudges, no notifications.

## The texts of the new version

The new version (`trane/v2/`) writes its texts by a job, with no session present (trane-a92). Marco found the legacy texts a collage: each sentence carried its own citation, and no section flowed. The new texts obey this charter with one rule replaced.

- **Rule 7 changes for a claim about history.** A legacy text gives each such claim a citation the listener can check. A new text gives none inside the sentence. In its place: the writer sees only a pack of claims taken from the stored literature, each with a verbatim quote that code found in its source. Code then checks every name, date and number of the text against that pack, and one miss fails the text. The sources stand at the foot of the text. The listener still checks: the foot names where to read.
- **The other half of rule 7 holds.** An unverifiable claim is cut: here, by code.
- **What a text says is decided by a count.** What independent sources repeat gets the room. A fact that one source states once is a detail.
- **The language is dry.** No praise, no rhetoric, no figure of speech. A judgement is the judgement of the people who made it. A critic's sentence is lifted only when it is good, and always verbatim.
- **A note exists for a reason.** A source speaks about that passage, or the form of the track turns there: the opening, the theme, the first solo. A hearing model gives the time and what is heard; it names no tune and no player. A note that only describes the stems is not written. A third reason waits for the connection engine: a measured value that is an outlier in the library.
- **Rule 10 holds, and code checks it.** No "led to", no "paved the way", no "finally", unless a quote of the pack says it.
- **Rule 8 holds.** More in-app prose is not more learning: the essay has 500 words at most.

The rules in full, the tools and the measured cost: `docs/writing-guide.md`. The legacy texts keep rule 7 as written.

## The screens of the new version

The new version has no stops and no fixed way through the records (trane-a97). The listener enters a record, listens, and jumps along its connections. The charter binds its screens with these readings.

- **Rule 1 reads: the record first, then what is said about it.** A record page has no question of its own. The listener brings the question. Nothing is locked, and every part has a play affordance before or inside it.
- **Rule 2 reads: a pair of tracks with two clips is the codification.** One reason, clip A, clip B, no verdict. Code picks the clips where the reason can be heard. No text explains the pair beyond the one line of the reason.
- **A connection is shown, and a kept one is told in 80 words.** One fixed figure says on which layers two records are alike or apart, and how strongly. Each layer carries one line that code made. That is the scaffold, and it tells no story (Marco, 2026-12-22: "This is a series of observations we are stringing together mathematically"). So a record keeps five connections alike and two apart, at most, and each kept pair of records has one text: a head of 8 words and a body of 80, at most (trane-a108; `docs/architecture.md`, The curator). The text says what joins the two records or what divides them, and what a listener hears of it. It is no essay. Marco, 2026-12-17: "we don't need 400 words of LLM slop to express something that can be expressed systematically." A pair of tracks gets no text: it is the two clips under the text of its records.
- **Rule 7 holds for every line.** A line comes from a factor, and a factor has evidence: a credit, a date, a stored quote, a measured value. A contrast that a critic states shows the critic's own words with the name and the year. A reason that can be heard has its two clips: the listener checks it by ear. A model's memory is never a reason for a factor (`docs/architecture.md`, The connections).
- **Rule 7 reads, for the text of a connection: a sentence has its grounds, or it is marked.** A model chooses the kept connections and may propose one that the store does not hold; it may frame a story with what it knows (Marco, 2026-12-22: "a sense of narration and history that is and can be accepted as common knowledge"). Every name, date, credit and number of the text stands in the store. A sentence that rests on the model's memory alone carries no reference, and the page shows that mark. A connection that rests on memory alone is marked too. The reader always sees which part the sources carry.
- **An era opens with the usual story, and that story may go further than the store** (Marco, 2026-12-27; trane-a121). Everybody tells it, so a sentence of it may rest on memory and may name people, places and dates that the store lacks. It always wears the mark. This exception holds for the usual story of an era and for nothing else: the disputes under it rest on passages that the reader can open.
- **An era text is made of disputes** (Marco, 2026-12-27). A dispute is two voices at least that disagree about one thing, from two sources by two authors. The text says who speaks, when, and what is at stake, and it does not decide who wins. A quotation stands inside the argument and never alone; the longer passage stands under it, so that the reader sees what comes before and after. Each dispute ends on one or two tracks where the question can be tested by ear (rules 1 and 2). An era whose sources carry fewer than two disputes has no text.
- **How the page keeps it** (trane-a113). The text of a connection stands beside its ground: the verbatim words of each critic with the name and the year, the shared players, the two clips of each named pair of tracks. A pointer on a sentence lights the part that carries it, so the reader checks one sentence at a time: by reading the source's own words, or by ear. A memory sentence wears a dotted underline, with its legend under the text, and it lights no part. A connection that no source carries wears the plate "Proposed from memory", and its line on the board is hollow. None of these marks is behind a click. The engine's measures stay one control away, and the connections that the curator did not keep stay reachable: the reader can always see what was left out.
- **Rule 10 holds: alike and apart stand side by side.** Neither is the answer to the other. A record that is apart from this one is not what came next.
- **Rule 11 holds: the lists do not recommend.** The order of an engine list is the strength of the connection, which is a fact about two records. The order of a curated list is the judgement of which story is the stronger. Neither is a path for the listener. No "next up", no "because you listened". The length of a bar is never a score of the listener.
- **The obvious sits apart.** Two records of one leader are connected, truly and obviously. They have their own list, so that the other lists hold what is news. A curated list takes two records of the same leader at most, and only with a story beyond the leader (Marco, 2026-12-23).
- **Rule 5 holds.** The scaffold is in sight from the start: the stems, the tempo, the tags and the notes of every track (trane-a110, trane-a125). "Listen blind" takes it away: each track is one grey shape with none of them. The essay stays: it is not a scaffold over the sound.
- **A strip shows only what plays** (trane-a110). A lane whose instrument does not play is a flat line. The separation leaks a little sound into every stem, and a lane that draws the leak names a player who is not there.
- **Rule 6 holds.** Every track has a play button, and its strip plays from any point. A note with a time plays from its time. A tag pane has "Hear it" when a clip exists; a tag with no clip has none, as a legacy term without a fitting clip.
- **Rule 8 holds.** The track with its detail open and the pane stack are in the URL. More in-app prose is not more learning: a tag pane holds one short text, a note 60 words, and a track five notes at most.
- **The featured track is evident, not an avalanche.** It keeps its place in the record, with a plate (trane-a110). It has the most text of any track: one text of 200 words at most, and its notes.
- **A tag is a door, not a lesson.** A chip shows one word. The text opens only on a tap. Marco: "when i am listening to something, i will see stuff like `hard bop`, `vamp`, `thelonious monk`, and i will click and a panel will appear with the text."
- **The board shows; it does not push** (trane-a98, trane-a109). A place on the board is a fact about the connections of a record, never a step on a way. The constellation has no axis: nothing runs from early to late, so nothing reads as progress (rule 10). By year is a second arrangement, not a way through: it orders the records by their date, which is a fact, and it marks no record as the next one. The board marks no record as listened: a board of what is left to hear is a score (rule 11). A line has a kind, alike or apart, and no verdict.
- **The overlay is a state, never a mark of the listener** (trane-a109). Cyan over a cover says where the attention is now: out of focus, not matched by the search, or still ahead in a path. Full colour says: in focus, a neighbour, matched. It never says "heard" or "not heard": that would be a score (rule 11). The ✓ of a record the listener marked stays a small mark in the list.
- **A record in focus keeps its play affordance in sight** (rule 6, trane-a109). The sheet has "Play the featured track" before the connections. The sheet lists at most five records alike and two apart, the strongest first; it gives no reason to take one before another (rule 11).
- **A path is an offer, not a course** (trane-a99). The new version has no fixed way through the records; a path is a short chain that the listener may take or leave. Rule 2 reads: each clip is the codification, about 30 seconds where the thing can be heard, with one line of what to listen for. Rule 7 holds twice: code makes every step from a connection or from a term at a stored moment, and shows its reason under the line; the model names and frames, and code checks every name and number of its words. A model's memory adds no track. Rule 10 holds: a measure that rises is not progress, and the intro may not say that one clip leads to the next unless a source does. Rule 11 holds: the list shows no mark, no count of what is left and no "next"; its order is the date of the last change. A path grows when a new record comes in, says when it changed, and never drops a clip that the listener marked.
- **The search finds; it does not suggest.** It answers the words the listener typed, in a fixed order: the title and the artist, a player, a tag, a tune. It says why each record matched. It ranks nothing by what the listener played.
- **A record comes in by the listener's own reason** (rule 1). Marco: the discovery must come from "a feeling coming from listening, or something the user reads, *outside* of the app". The ingest form asks for those words and takes an empty answer. The app proposes no album to ingest.
