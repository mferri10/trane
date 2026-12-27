# Writing guide: the texts of the new version

The new version (`trane/v2/`) writes three kinds of text for a record: the essay, the featured track and the notes. It writes a fourth for a tag: its panel. A job writes them when a record is ingested. No session reads them first. This guide states the rules, the tools that apply them, and what the bench measured. The charter is `docs/pedagogy.md`; its section "The texts of the new version" says which charter rule these rules replace.

The legacy texts in `content/` keep the rules of `docs/annotation-guide.md`.

## The rules

1. **The essay has at most 500 words.** It says what makes the record stand out: in sound, in culture, in society or in history.
2. **What matters is what independent sources repeat.** The pack counts it. A fact that one source states once is a detail. A first matters: the first record of a player with a band. A third does not. Every source repeats the discography (a date, a studio, a line-up, a label): such a fact is heavy and is still not what makes a record stand out. A text states it once, in passing, and never opens with it.
3. **The writer may narrate, paraphrase and infer.** No sentence carries its own citation. The sources stand at the foot of the text, as author and year: only the sources whose words the writer saw under the claims the text used, and the sources of the words it lifted.
4. **The language is dry.** Short declarative sentences, one idea each. No praise, no rhetoric, no figure of speech, no filler. A judgement is the judgement of the people who made it, never the writer's.
5. **A critic's sentence is lifted only when it is good.** It is always verbatim, it stands in quotation marks, and the sentence names the speaker. An essay lifts two at most; a featured track and the notes of a track lift one.
6. **The writer sees only the pack.** Code then checks every name, date and number of the text against the pack. One miss fails the text.
7. **The featured track gets the most text, and not a flood:** 200 words at most. It is the track with the most independent sources. The essay is about the record: it may say in one sentence why writers single the featured track out, and it does not describe what happens in it. The notes of the featured track are written after its text and do not say it again.
8. **A note exists for a reason.** Round 1 knew two: a source speaks about that passage, or a measured value there is an outlier in the library. Marco then found that some notes written from the stems were good and should stay (2026-12-15): the line runs between a note that has something to tell and one that has not, not between the literature and the stems. The rule since round 3, which Marco accepted ("i like it, let's go"):
   - **source:** a claim speaks about that passage. A section map from a hearing model says when, and what is heard there.
   - **form:** no claim speaks about it, but the form of the track turns there: the opening, the theme where it enters or returns, the first solo. A later solo, an instrument that drops out, a passage that gets louder: these turn nothing, and get a note only when a source speaks about them. A track has two such notes at most.
   - **outlier** (trane-a96): code measured that a passage is among the most extreme of the library on one measure (the outer 5 % at either end, with words for that end: "almost no steady beat", "one of the busiest pianos"). The note says in plain words what is heard there, with no number and no ranking. A track has one such note at most. It needs a section map, like the others: the time comes from the window of the measure.
   - No note says again what an earlier note of the track says. A note that only repeats the lanes is not written. A track has five notes at most (three in round 1), of 60 words at most.
9. **A hearing model's statement about the sound may enter a note.** Its statement about history or critics may not. The model hears the audio with no title, no tune and no player's name; it gets the list of instruments only. It speaks only of what the listening bench proved or left to the ear: who leads, the theme, and how the horns and the piano play. It does not say what the bass and the drums play, nor whether the beat is steady: no reader is proven on those (`docs/listening-review.md`).
10. **No teleology.** Charter rule 10 holds: no "led to", no "paved the way", no "finally", unless a quote of the pack says it.

## The source pack

`trane/v2/pack.py` builds one JSON file per record. It is all the writer sees.

```
uv run python -m trane.v2.pack <record> [--reader MODEL] [--out FILE] [--ledger FILE] [--read-file FILE] [--passages-only]
```

1. **The facts** come from the store: title, artist, dates, label, tracks, players. A credit for the liner notes, the design or the production is kept apart (`staff`): it is a fact, but it finds no passage.
2. **Code finds the passages.** It searches every stored text through the Ask index. A passage counts when it names the record with the surname of the artist or of a player; a track with the artist (a one-word title only in quotation marks, because "Love" is a word); or the month and year of the session with the artist and a player. A title alone never counts.
3. **A short text is read whole.** A text of 8,000 words or less is read whole when it is about the record: the record's title stands in its own title, half of its passages count, or the store links it to the record. Every other text gives only its passages that count: 12 at most per text and 240 per record, the best passage of every text first. A linked long text that names neither the record nor a track gives its passages with the artist and a player.
4. **A model reads the passages** in batches of about 6,000 words and extracts claims. A claim is one plain sentence with a verbatim quote of 4 to 60 words. It says what it is about (the record, a track, a moment of a track), its topic, whether it is a fact or a judgement, and whether the quote is good enough to lift.
5. **Code verifies each claim.** The quote must stand in the passage. Every name and number of the claim must stand in the passage or in the facts: the reader adds nothing from memory. A claim that fails is dropped and counted.
6. **A model groups the claims that make the same point,** one call for the record and one per track. Code then counts the independent sources of each group: its `weight`. Two sources are one when they hold the same text, when they have the same author, or when they print the same words (a reprint, a citation). Code keeps a record claim and a track claim apart, whatever the model says.
7. **The featured track** is the track with the most independent sources. A tie goes to the track with more claims, then to the earlier one.

The pack reads no legacy excerpt from `content/literature/`. It reads only which sources the store links to the record. For a new record the harvest (`trane-a94`) makes those links.

## The writer

`trane/v2/write.py`. One call per text: the essay, the featured track, and the notes of each track that has a claim. A track with no claim gets no call and no note.

```
uv run python -m trane.v2.write <pack.json> --out <texts.json> [--model M] [--effort E] [--ledger FILE]
```

- The model is a setting. The default is `openai/gpt-6.3-astra` at low reasoning effort.
- The essay call sees the facts, the record claims (the 140 heaviest) and the track claims of weight 2 or more. A track call sees the facts and the claims of that track. The notes call of the featured track also sees the text of that track.
- Under each claim stand two quotes at most, from different sources, a liftable one first, with the author, the year, the kind and the stance of the source.
- The rules above are the system prompt (`write.RULES`). Each kind of text adds its task (`write.KINDS`).
- **The notes with a section map.** `write_record(..., hearing={track: {"sections": [...]}})` gives the notes call of a track its section map: per section the start, the kind, who leads, the pulse, what changes at its start, and one or two sentences on what is heard. The call then uses the task `write.KINDS["heard"]`. A note carries `t` (a time of the map, a time that a claim prints, or none), `reason` (`source` or `form`) and `where`. Code refuses a time that is in neither the map nor a claim, a `source` note that uses no claim of the track, a `form` note on a section where nothing turns (`write.turns`), and a third `form` note of one track (`write.MAX_FORM`). The times and the words of the map join the pack for the check of that call, so "at 0:26" passes only when the map or a claim holds 0:26. A track with a map and no claim still gets its call. The writer names a player for an instrument only when the facts list one player of it on the track: two tenors stay "one tenor" and "the other".
- **The batch form.** A bulk run sends the same calls to `POST /api/v1/batches` at half the price (`write.batch_submit`, `batch_get`, `batch_replies`). The requests go inline in one JSON body with the plain model id; the answer comes within 24 hours. The id `openai/gpt-6.3-astra:batch` names the price row only: the chat endpoint refuses it. Proved with one request on 2026-12-15: accepted, done in under 30 minutes, billed 0.00032 USD against 0.00064 for the same call on the chat endpoint. Each result row carries its tokens (`response.body.usage`); the USD stands once, on the batch (`usage.cost`).
- **The batch form on OpenAI's own key** (`trane.v2.openai_batch`, trane-a100) is the route of the canon batch: `OPENAI_API_KEY`, the calls as a file, `POST /v1/batches`, half the price. Every answer stays on disk, so a run that stops pays for nothing twice. Architecture, The batch.

## The panel of a tag

A tag is a chip: `hard bop`, `vamp`, `thelonious monk`. A click opens its panel (trane-a93). The rules of the texts above hold, with these changes:

1. **A panel has at most 120 words.** It says what the tag is. A person: who the musician is, the instrument, with whom they worked, what writers single out. A label: who ran it, when, what it recorded. An era or a style: what the name covers, who used it, what the music sounds like, where writers disagree. A term: what it means and how one hears it. A tune: who wrote it, how it is built, who recorded it first.
2. **The panel has its own pack** (`pack.build_tag`): the passages about the tag itself from every stored text, read and counted like the pack of a record (Architecture, The writing). The claims that the books make about the tag (Architecture, Claims; the 60 strongest points) join the claims of its passages, and the grouping counts the two together. Such a claim is what a source holds: a text that uses a disputed one says who holds it. The writer reads these claims first, in a list of their own that marks who was first, who broke with what and what is disputed, and builds the panel on two or three of them (`write.PANEL_STORY`): by weight alone the plain facts buried them. A biography comes from that pack, never from a model's memory; the text check applies unchanged. The facts of the tag (its roles, the records it leads, the works it wrote, the records and tracks that carry it) join the pack.
3. **The panel does not list the records that carry the tag.** Code lists them under it, with a "Hear it" clip where one exists. The panel names a record only where a claim about it explains the tag.
4. **Not every tag gets a written panel** (pre-brief, 2026-12-17): a person who leads a record or plays on two, and every label, era, style, term and tune, when the pack holds two independent sources or more. Tunes joined after the bench, where the two tune panels were the strongest. Any other tag gets a plain panel: its facts, its records, its links. A tag with a legacy text (the seven eras, 57 terms, modal jazz) is due too, also when no record carries it (Marco, 2026-12-23). Its old text shows until a panel passes the check; a pack with fewer than five independent sources (`LEAST_FOR_OLD`) or a second failure keeps the old text. All 65 were read beside the new ones (trane-a100): 55 are new, 10 keep the old text, one of them by name (`KEEPS_OLD`).
5. **A panel is written when its tag first qualifies, and again when its pack has doubled:** twice the independent sources it was written from.

`write.write_panel(pack)`: one call, the check, one more call on a miss. The system prompt is `write.PANEL_RULES` (the rules above with the opening of a panel); the task is `write.KINDS["panel"]`.

## The texts of a path

A path is a chain of clips that code found (trane-a99; Architecture, The paths). The rules of the texts above hold, with these changes:

1. **A path has three texts:** a title of 8 words at most, in sentence case; an intro of 80 words at most; one line per clip of 30 words at most. The intro says what to follow through the clips and does not list the tracks. A line says what to listen for in its clip, from the second clip on against the clip before.
2. **The writer sees the chain and nothing else:** per step the track, the record, the artist, the year, the players, the clip, what the clip shows and what joins it with the step before, both made by code; and the words of a critic where a stored quote or a passage speaks about the step. The text check applies unchanged: a name or a number from outside fails the text.
3. **The writer has more room than in an essay.** It may say in its own words what ties the clips together. It never mentions code, a measurement, a score or a ranking: it says what is heard.
4. **The writer adds no track and moves none.** The lines belong to the steps by their order. A reply with more or fewer lines than steps fails.
5. **A verbatim quote stands only in the intro,** one at most.
6. **A model also picks.** One call sees every new chain and keeps the ones worth a listener's time. It judges the chains as they stand. A refused chain is offered again only when its tracks change.
7. **A path that grows keeps its title.** Its intro and its lines are written again.

`write.pick_paths(packs)` and `write.write_path(pack)`: the system prompt is `write.PATH_RULES`; the tasks are `write.KINDS["pick"]` and `write.KINDS["path"]`. On 2026-12-19 the first run on 39 records showed 19 chains to the pick call, which kept 12; all 12 passed the check, one on the second call. The two player chains passed after a change of their clips. 14 paths cost 0.46 USD.

## The text check

`trane/v2/textcheck.py`. Code decides; no model checks a model. A text fails on:

| Kind | What fails |
|---|---|
| `name` | A capitalised word that the pack does not hold: a person, a place, a label, a month. The pack is the facts, the claims, their quotes and the bibliographic lines of the sources |
| `number` | A year, a date or a number that the pack does not hold. Number words from "two" on count ("four players" needs a 4). "The 1960s" needs one year of that decade |
| `quote` | Words in quotation marks that are not verbatim inside a quote of the pack. A title passes: of the record, of a track in the facts, or a title that a claim or a quote of the pack prints in quotation marks (`textcheck.pack_titles`). Case, a curly apostrophe and a comma at the end do not count (“My Favorite Things,”) |
| `citation` | A citation in the sentence: "(Porter 1998, p. 265)" |
| `style` | Praise, filler, figures, "not just X but Y", a question mark, an exclamation mark (`textcheck.STYLE`); teleology that no quote of the pack states |
| `limit` | More words than the limit |

A word that opens a sentence passes when it is an ordinary word: `trane/v2/ordinary.txt` lists the words that the stored literature writes at least five times more often without a capital than with one. "Reviewers" is ordinary. "Bird" is not. `uv run python -m trane.v2.textcheck ordinary` builds the list again from `data/sources/`.

A failed text gets one more call that names each miss. A text that fails twice is kept with `ok: false` and its misses: it is reported, not hidden. A note that fails twice is not a note; it stays under `failed`.

Limits of the check. It tests words, not statements: a false sentence made only of names that the pack holds passes. Two known names can make an unknown person ("Pat" and "Wright"). The check keeps memory out; it does not prove a text true. The weight of the claims and the reading of the bench do the rest.

## The ledger

`trane/v2/ledger.py`. Every call of the pack and of the writer writes one JSON line: the model, the tokens in, the tokens out, the hidden reasoning tokens inside the output, the cost in USD (as OpenRouter reports it, or from `openai_batch.PRICES` for OpenAI's own key), and what the call was for. A failed call writes a line too. `uv run python -m trane.v2.ledger <file> [--by what|record|model]` sums it. No call caps its output tokens (standing rule 34).

## The bench

`bench/writing/` holds the three records of the bench, the packs, each round of texts with the prompts that wrote it, and the ledger. `bench/README.md` gives the commands. Marco judges by reading: each round has one page per record, the new texts beside the present ones.

The records: *Meditations* (heavy literature: 27 linked sources, 12 of them books), *Out to Lunch!* (medium: 16, mostly short texts) and *Play Monk* (thin: 9 reviews and interviews, no book).

### What round 1 measured (2026-12-15)

Reader `deepseek/deepseek-v4.1-flash`, writer `openai/gpt-6.3-astra` at low effort, through OpenRouter at the plain price. One clean build per pack, one writing per text; second calls after a failed check are in.

| Record | Passages read | Reading: tokens in / out | Reading USD | Writing: tokens in / out | Writing USD | Record USD | Words written (present) | Notes (present) |
|---|---|---|---|---|---|---|---|---|
| Meditations | 244 (106,162 words, 94 sources) | 204,205 / 306,346 | 0.20 | 25,926 / 1,332 | 0.23 | 0.42 | 758 (2,583) | 9 (39) |
| Out to Lunch! | 182 (94,900 words, 66 sources) | 192,562 / 433,046 | 0.21 | 53,458 / 2,332 | 0.52 | 0.74 | 943 (2,793) | 14 (51) |
| Play Monk | 17 (24,378 words, 16 sources) | 46,782 / 94,137 | 0.06 | 21,270 / 1,392 | 0.22 | 0.28 | 552 (3,582) | 8 (62) |

- **One record costs 0.28 to 0.74 USD: 0.48 on average.** The estimate before the bench was 77,000 tokens in and 8,000 out per record. The writing alone takes 21,000 to 53,000 tokens in and 1,300 to 2,300 out. The reading takes far more tokens (148,000 in and 278,000 out on average) and costs less, because the reader is cheap.
- **Astra spends no hidden reasoning at low effort:** 0 reasoning tokens in every writing call. The cheap reader spends most of its output on reasoning (84% of its output tokens), at 0.48 USD per million.
- **The batch form halves the writing:** about 0.16 USD per record in place of 0.32. A hundred records then cost about 32 USD, 48 at the plain price.
- **The check passed 19 of 22 first calls.** The three second calls all followed a false miss of the style check ("in short bursts" read as the filler "in short"), since corrected. No text failed twice. No name, date or number from outside a pack reached a text.
- **The writing is fast:** one record in 8 to 15 seconds, its calls in parallel. The cheap reader takes 3 to 15 minutes per record.

### The readers

Both readers of the brief read the same passages. Three cheaper or mid-price models read *Play Monk* too.

| Record | Reader | Claims kept | Dropped by code | Points after grouping | Repeated by independent sources | On a track | On a moment | USD |
|---|---|---|---|---|---|---|---|---|
| Out to Lunch! | flash | 604 | 67 | 303 | 82 | 138 | 57 | 0.21 |
| Out to Lunch! | astra | 1,089 | 45 | 662 | 162 | 332 | 189 | 6.38 |
| Play Monk | flash | 89 | 1 | 54 | 23 | 19 | 6 | 0.06 |
| Play Monk | astra | 149 | 1 | 111 | 24 | 44 | 25 | 1.05 |
| Play Monk | `openai/gpt-6-luna` | 79 | 0 | 54 | 14 | 21 | 1 | 0.01 |
| Play Monk | `openai/gpt-6.1-terra` | 67 | 1 | 50 | 10 | 20 | 8 | 0.10 |
| Play Monk | `anthropic/claude-haiku-5.5` | 36 | 1 | 21 | 9 | 9 | 2 | 0.01 |
| Meditations | flash | 264 | 61 | 168 | 33 | 39 | 2 | 0.20 |

- **Astra finds about twice the claims, and three to four times the claims about a moment of a track.** It costs 17 to 30 times more: the cost is its output, one claim after the other, not the passages it reads.
- **Astra was not run on Meditations.** It would have cost about 6 USD of the 15 USD budget.
- **The cheap reader is the best of the cheap ones** by claims kept. It is slow, and it changes a quote now and then: code drops those claims (7% of its claims on the two large records).
- **What the dearer reader buys shows in the notes, not in the essay.** The essays of the two packs say the same things. The round `1-astra` holds the texts of *Out to Lunch!* and *Play Monk* written from Astra's packs, to read beside round 1.
- By the two records measured (1.05 and 6.38 USD), a reading of the hundred records with Astra costs about 370 USD at the plain price and about 185 in batch. With the cheap reader it costs about 16 USD.

### Round 2: notes with a section map (2026-12-15)

`bench/writing/hear.py` sent each of the 16 tracks once to the hearing reader of `trane-a86` (Gemini 4 Carbon, low reasoning) and kept the section maps in `bench/writing/hearing/`. Round 2 keeps the essays and the featured tracks of round 1 and writes the notes again with the maps.

| Record | Audio | Hearing: tokens in / out | Hearing USD | Notes: tokens in / out | Notes USD | Notes round 2 (round 1, present) | From a source, placed by the map | From the form alone |
|---|---|---|---|---|---|---|---|---|
| Meditations | 40.5 min | 71,419 / 2,243 | 0.33 | 12,454 / 1,340 | 0.18 | 20 (9, 39) | 13 | 7 |
| Out to Lunch! | 42.3 min | 75,562 / 3,089 | 0.36 | 23,265 / 1,902 | 0.31 | 25 (14, 51) | 20 | 5 |
| Play Monk | 129.3 min | 210,759 / 4,373 | 0.93 | 13,672 / 1,750 | 0.21 | 27 (8, 62) | 10 | 17 |

- **The hearing costs 0.007 to 0.009 USD per minute of audio,** as `trane-a86` measured. It adds 0.33 to 0.93 USD to a record: more than the reading and the writing together on a long record.
- **All 16 calls passed the check at once.** No note has a time from outside its map or its claims.
- **The rule selects too little.** The hearing model marks 97 of its 115 sections as a turn of the form, so almost every section may carry a note, and 10 of the 16 tracks reach the limit of five. The limit selects, not the rule. Two notes of "Round Midnight" (16:08 and 18:14) say the same thing about a two-note phrase.
- **The map says more than the listening bench proved.** `trane-a86` proved the hearing reader on who leads, where the leader changes, and the form. It proved no reader on what the bass does. The maps say "the bass walks" and "a steady pulse", and such words reached notes ("Davis keeps a steady walking beat" on "Hat and Beard"). Nobody checked them.
- **A long track gets coarse sections.** "Round Midnight" (25 minutes) has 10 sections; its opening is one section of 2:15, so the note cannot say "at 0:05" and "at 0:26" as the legacy note does.
- **A fact about the tune does not reach a note** when the pack holds none: the passages about Monk's tune name other recordings, and the reader skips them. The tune's own panel (`trane-a93`) is the place for it.

### Round 3: a narrower rule (2026-12-15)

Marco approved four changes after round 2. A turn of the form is now the opening, the theme where it enters or returns, and the first solo. A track has two notes from the audio alone at most. The hearing prompt (version 2, `bench/writing/hearing/2/`) says nothing about the bass, the drums or the pulse, and asks for finer sections in the first two minutes. One change went further than the recommendation: the pulse is no turn of the form, because no reader is proven on it and version 1 called the pulse of *Meditations* steady.

| Record | Sections (turns) | Notes round 3 (round 2, round 1, present) | From a source, placed by the map | From the form alone | Hearing USD | Notes USD |
|---|---|---|---|---|---|---|
| Meditations | 26 (14) | 16 (20, 9, 39) | 13 | 3 | 0.32 | 0.17 |
| Out to Lunch! | 36 (18) | 22 (25, 14, 51) | 19 | 3 | 0.35 | 0.30 |
| Play Monk | 80 (22) | 20 (27, 8, 62) | 10 | 10 | 0.95 | 0.21 |

- **The rule now selects:** 54 of 142 sections are turns (97 of 115 in round 2), and 4 of 16 tracks reach five notes (10 in round 2). The notes from the form alone fall from 29 to 16.
- **A record with hearing costs 0.85 to 1.34 USD** at the plain price (1.11 on average): reading 0.06 to 0.21, hearing 0.32 to 0.95, writing 0.33 to 0.57. The hearing is the largest part on a long record.
- **The model did not split the first two minutes** where asked: the opening of "Round Midnight" is still one section of 2:15.
- **Two hearings of one track differ.** On "Round Midnight" version 1 has an alto solo from 12:25; version 2 has the piano in the lead from 12:29. The prompts differ too, so this is no clean repeat test; `trane-a86` measured the repeats.
- One second call in 16, after a false miss of the style check ("in short, sharp phrases"), since corrected.

### Limits found

- **Without a section map a note has a place in words, not in seconds** (round 1): `where` is the source's own term ("Tyner's solo", "the opening"), and a time only when the source prints one. The section map of round 2 gives the time. In the pipeline the map comes from the `features` stage (`trane-a87`).
- **The essay of one pack changes from one writing to the next.** The same pack gave an essay with and without "Ali's first recording with Coltrane" until the rules said to state every first.
- **The cheap reader finds few moments on a record whose literature sits in books** (2 on *Meditations*): its notes there lean on one source, Liebman's analysis.

## The panel bench

`bench/panels/` (trane-a93, 2026-12-17): the packs and panels of 25 tags (8 persons, 4 labels, 5 styles, 6 terms, 2 tunes), written with Astra at the plain price, read by the session. `round-1.md` holds them; `first-ranking/` keeps the three person panels of the first passage ranking.

- **All 25 passed the check,** 23 at the first or second call. Every pack held 6 independent sources or more (impulse! 6, the median about 25), so the two-source gate refused none of them.
- **Persons:** the first ranking took any passage that names the person, and three panels became lists of sidemen (Monk, Elvin Jones, Jimmy Garrison). Ranked by how often a passage names the person, with lists and discographies left out, the same three tell how the musician plays: Monk's adjacent keys and silences, Jones's displaced accents, Garrison's phrasing "rather than to walk".
- **Labels** are thin where the literature speaks of records, not of the label: impulse! got 49 words. A short text from a thin pack is right.
- **Tunes** were the strongest panels: who wrote it, how it is built, who first recorded it. Marco added tunes to the written panels.
- **Two failures in round 1 were titles** in quotation marks that the facts did not hold ("Chasin' the Trane"). The check now takes the titles that the pack prints, and the facts of a tag hold every track of its records.
- **The reader's output ceiling:** a batch of 6,000 words, and now and then one of 3,000, ran out of output in hidden reasoning. A failed batch is now read again once, in two halves.
- **Cost per written panel,** plain price: reading and grouping about 0.05 USD (median; Monk 0.27), writing 0.054 USD (mean). About 0.10 to 0.13 USD a panel; batch halves the writing part. On 37 records the type rule adds about three written panels per new record (2.7 over the last 20 in recording order), about 0.35 USD per record. The bench spent 3.64 USD of 5, with the classes of eras and styles (0.39).

## The text of an era

Each era has one text of about 400 words (trane-a121; Architecture, The texts of the eras). The rules of the texts above hold, with these changes:

1. **The usual story,** four or five sentences: who, where, what changed in the sound, and against what. It may rest on memory; such a sentence is marked, and it may name what the store does not hold. It quotes nobody. One or two sentences then turn to the disputes. 130 words at most together.
2. **Two or three disputes,** 55 to 125 words each. Two voices that disagree about one thing, from two sources by two authors; the best case is a direct answer. The question is the heading, 9 words at most.
3. **The weight of a dispute.** First whether the music is jazz, a break or a continuation, and whether the players accept its name. Then whose music it is: race, money, the public. Then what the players wanted with it. A quarrel about scales, or about the lineage of one player, comes last.
4. **The text says who speaks and when.** A book that quotes a player is not the player: the text names the one who holds the opinion. A book is one source, whoever speaks in it.
5. **A quotation stands inside a sentence of the argument.** The passage under the dispute shows 8 to 110 words around it, copied exactly. A quotation whose sense changes with the words around it is not used.
6. **What is at stake** closes the paragraph in plain words: if the one is right, the records are this; if the other is right, they are that. The text does not decide.
7. **One or two tracks to hear,** 60 words at most. A time comes from the section map or a note. An instrument comes from the credits or a note: a map names instruments by ear and can be wrong.
8. **A dispute may be older than its era** when a record of the era takes a side in it or can be heard as an answer (Marco, pre-brief of trane-a121, 2026-12-27).

The prompts are `trane/v2/era_finder_prompt.md` and `trane/v2/era_writer_prompt.md`. The texts that Marco read and accepted stand in `trane/v2/era_texts_first.yaml`; the writer gets them as examples, never the one of the era itself. Read every new text before it ships: code checks the words, the names, the dates and the times, and not whether a paraphrase is fair.

## The text of a connection

A record keeps five connections alike and two apart, at most, and each kept pair of records has one text (trane-a108; Architecture, The curator). The rules of the texts above hold, with these changes:

1. **A pair has two texts:** a head of 8 words at most, in sentence case, with no record title; a body of 80 words at most. The text stands on the pages of both records and reads the same from each. It names both records, each title between asterisks, and never says "this record".
2. **The writer is the last mile.** An interpreter chose the connection and stated its story as points. The writer sees the facts of the two records, the points with the words of their grounds, and the pairs of tracks under the text, and nothing else. It adds no point, no reason and no fact. It need not use every point.
3. **The body is one paragraph that joins the points by their reasons** (`told`): because, while, yet, so. One sentence may state two or three points. This replaces the rule of one idea per sentence, for this text only (Marco, pre-brief of trane-a108, 2026-12-23, after the bench showed both manners).
4. **Each sentence names its points.** The reply holds the body sentence by sentence, each with the ids of the points it states. Code reads each sentence against the facts of the two records and its own points: a name or a number from another point fails the text.
5. **A memory point makes a marked sentence.** A point marked MEMORY rests on the interpreter's knowledge of the history of jazz. The writer states it as plainly as any other, in a sentence of its own. Code marks every sentence that states such a point, and the page shows the mark. A memory sentence names a track only when the store holds that track on one of the two records.
6. **A title between asterisks is the record; a title in quotation marks is the track.** Where the two share a title (*Body and Soul* and "Body and Soul"), a sentence keeps the quotation marks of its point, or says "the title track".
7. **One verbatim quote at most,** from the words of a ground, with the speaker named. The words of a chapter excerpt are not lifted.
8. **Never the engine.** No measurement, no score, no "the library": the text says what is heard.

`write.write_connection(story)`: one call, the check, one more call on a miss. The system prompt is `write.CONNECTION_RULES`; the task is `write.KINDS["connection"]`. A text that fails twice is not shown: the connection leaves its list.

**Measured** on the bench (`bench/connections/curator/`, 2026-12-23): 28 texts, 28 passed the check, 2 on the second call; 67 words on average; about 0.023 USD each.
