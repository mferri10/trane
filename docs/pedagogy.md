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
