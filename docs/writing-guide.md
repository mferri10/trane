# Writing guide: the texts of the new version

The new version (`trane/v2/`) writes three kinds of text for a record: the essay, the featured track and the notes. A job writes them when a record is ingested. No session reads them first. This guide states the rules, the tools that apply them, and what the bench measured. The charter is `docs/pedagogy.md`; its section "The texts of the new version" says which charter rule these rules replace.

The legacy texts in `content/` keep the rules of `docs/annotation-guide.md`.

## The rules

1. **The essay has at most 500 words.** It says what makes the record stand out: in sound, in culture, in society or in history.
2. **What matters is what independent sources repeat.** The pack counts it. A fact that one source states once is a detail. A first matters: the first record of a player with a band. A third does not.
3. **The writer may narrate, paraphrase and infer.** No sentence carries its own citation. The sources stand at the foot of the text: only those the text draws on, as author and year.
4. **The language is dry.** Short declarative sentences, one idea each. No praise, no rhetoric, no figure of speech, no filler. A judgement is the judgement of the people who made it, never the writer's.
5. **A critic's sentence is lifted only when it is good.** It is always verbatim, it stands in quotation marks, and the sentence names the speaker. An essay lifts two at most; a featured track and the notes of a track lift one.
6. **The writer sees only the pack.** Code then checks every name, date and number of the text against the pack. One miss fails the text.
7. **The featured track gets the most text, and not a flood:** 200 words at most. It is the track with the most independent sources.
8. **A note exists for one of two reasons.** A source speaks about that passage, or a measured value there is an outlier in the library. A note that only repeats the lanes is not written. A track has three notes at most, of 60 words at most. Most tracks have fewer. Many have none.
9. **A hearing model's statement about the sound may enter a note.** Its statement about history or critics may not.
10. **No teleology.** Charter rule 10 holds: no "led to", no "paved the way", no "finally", unless a quote of the pack says it.

The outlier reason of rule 8 waits for the connection engine (`trane-a91`). Until then a note has the literature reason only.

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
- The essay call sees the facts, the record claims (the 140 heaviest) and the track claims of weight 2 or more. A track call sees the facts and the claims of that track.
- Under each claim stand two quotes at most, from different sources, a liftable one first, with the author, the year, the kind and the stance of the source.
- The rules above are the system prompt (`write.RULES`). Each kind of text adds its task (`write.KINDS`).
- **The batch form.** A bulk run sends the same calls to `POST /api/v1/batches` at half the price (`write.batch_submit`, `batch_get`, `batch_replies`). The requests go inline in one JSON body with the plain model id; the answer comes within 24 hours. The id `openai/gpt-6.3-astra:batch` names the price row only: the chat endpoint refuses it. Proved with one request on 2026-12-15: accepted, done in under 30 minutes, billed 0.00032 USD against 0.00064 for the same call on the chat endpoint. Each result row carries its tokens (`response.body.usage`); the USD stands once, on the batch (`usage.cost`).

## The text check

`trane/v2/textcheck.py`. Code decides; no model checks a model. A text fails on:

| Kind | What fails |
|---|---|
| `name` | A capitalised word that the pack does not hold: a person, a place, a label, a month. The pack is the facts, the claims, their quotes and the bibliographic lines of the sources |
| `number` | A year, a date or a number that the pack does not hold. Number words from "two" on count ("four players" needs a 4). "The 1960s" needs one year of that decade |
| `quote` | Words in quotation marks that are not verbatim inside a quote of the pack. A track title passes |
| `citation` | A citation in the sentence: "(Porter 1998, p. 265)" |
| `style` | Praise, filler, figures, "not just X but Y", a question mark, an exclamation mark (`textcheck.STYLE`); teleology that no quote of the pack states |
| `limit` | More words than the limit |

A word that opens a sentence passes when it is an ordinary word: `trane/v2/ordinary.txt` lists the words that the stored literature writes at least five times more often without a capital than with one. "Reviewers" is ordinary. "Bird" is not. `uv run python -m trane.v2.textcheck ordinary` builds the list again from `data/sources/`.

A failed text gets one more call that names each miss. A text that fails twice is kept with `ok: false` and its misses: it is reported, not hidden. A note that fails twice is not a note; it stays under `failed`.

Limits of the check. It tests words, not statements: a false sentence made only of names that the pack holds passes. Two known names can make an unknown person ("Pat" and "Wright"). The check keeps memory out; it does not prove a text true. The weight of the claims and the reading of the bench do the rest.

## The ledger

`trane/v2/ledger.py`. Every call of the pack and of the writer writes one JSON line: the model, the tokens in, the tokens out, the hidden reasoning tokens inside the output, the cost in USD that OpenRouter reports, and what the call was for. A failed call writes a line too. `uv run python -m trane.v2.ledger <file> [--by what|record|model]` sums it. No call caps its output tokens (standing rule 34).

## The bench

`bench/writing/` holds the three records of the bench, the packs, each round of texts with the prompts that wrote it, and the ledger. `bench/README.md` gives the commands.
