# Ask more

Ask more answers one question about what is on screen. A cheap model runs a short tool loop over the literature on this machine. Code checks every quote and every time in its answer. An answer without a checked citation becomes a fixed line that names the best place to read.

## The index

- `uv run python -m trane.ask index` cuts every text in `data/sources/` into chunks of 400 words. Each chunk overlaps the one before by 50 words.
- A chunk keeps its source id and its printed pages (the `[page N]` marks). Its id is `<source-id>#<n>`.
- SQLite FTS5 (full-text search with BM25 ranking, in the standard library) indexes the chunk text and the source's author and title. The tokenizer stems English words and ignores accents.
- The index is `data/ask/index.sqlite`. Git ignores it. On 2026-12-22 it holds 1,007 texts and 68,944 chunks. A full marking of the chapters takes about 1 minute in one process; run it with `nice -n 19 taskset -c 0-9`.
- **Chapters** (trane-a106, `trane/ask/chapters.py`). A chunk of a long text (more than 12 chunks) has a `chapter` (a number from 1) and a `chapter_title`. The number is 0 before the first chapter. The chapter that holds the middle word of a chunk is the chapter of the chunk.
  - Four signs are read in this order, and the first one that holds wins: the contents page, whose entries must stand in the text in the same order; the lines "Chapter 7"; the titles at the top of the pages; the headings of a text with one paragraph per line. A sign holds when it gives 3 to 150 chapters, they cover 60% of the text, no chapter is longer than 45% of it, and the median chapter has 250 words or more.
  - A text where no sign holds has an empty `chapter_title` and no `chapter`. `index.chapters()` then gives windows of 12 chunks (about 4,250 words), half overlapped.
  - On 2026-12-22, 408 texts are long: 101 have chapters from the contents page, 15 from headings, 7 from chapter lines, 1 from page titles, and 284 have windows. Most of the 284 are articles and scans with no clear chapters. The chapters of ten books agree with their contents pages by hand (Wilmer, Jost, Baraka, Gioia, Berliner, Litweiler, Giddins, Williams, Porter, Rosenthal).
  - `uv run python -m trane.ask chapters` lists each long source and the sign that gave its chapters. `chapters <source>` prints the chapters of one source.
  - Raise `chapters.VERSION` when a rule changes: the next `index` marks every text again and keeps the chunks, their ids and their rowids.
- `index` is incremental. It adds new and changed texts, drops removed ones, and keeps unchanged ones. Run it after every harvest. `POST /api/ask` returns 503 while no index exists.
- A query keeps "quoted phrases" and joins the other words with OR. Stop words drop out. Two sources with the same text show one hit.
- `uv run python -m trane.ask search <query>` prints the hits as the model sees them.

## The loop

The browser sends the route and the player. `trane/ask/context.py` turns them into a short block: the track, the album, the stop, the thread or the concept, the player's time, the current section and note. The model sees this block and the question. It never sees the whole app.

| Tool | Returns |
|---|---|
| `search(query, k, source)` | BM25 hits: chunk id, author-date tag, pages, snippet |
| `read(chunk_id)` | The chunk and its two neighbours, with the full citation |
| `excerpts(album, track)` | The checked quotes in `content/literature/` |
| `notes(album, track)` | The track's form spans, sections and notes, with their times |
| `listen(album, track, start, end)` | The evidence digest of `trane.listen` for at most 90 s. "No evidence" when the track has none |

A bad argument returns an error line that names the valid ids. The model reads it and tries again.

One model call is one step. A reply without a tool call is the answer.

| Cap | Value | On reaching it |
|---|---|---|
| Steps | 6 | The last step asks for the answer with no tools |
| Wall clock | 60 s | After 60% of it, the next step asks for the answer. At 60 s the run stops with an error |
| Tokens | 150,000 per question | At 70%, the next step asks for the answer. Past 100%, the run stops |
| Cost | 1 USD per question | The run stops. There is no monthly cap (Marco, 2026-10-12) |
| Answer | 400 words, plus the citation lines | Sentences past the cap drop |

A reply cut off by the model's token limit is an error. It never shows as a complete answer.

OpenRouter reports the cost of each call. A call without a reported cost is priced from OpenRouter's public model list. A call that neither prices is an error. An unpriced call never counts as free. A provider 502, 503 or 504 gets one retry.

## The check

The model writes two kinds of marks:

- `[[q <chunk-id or source-id> | <verbatim quote>]]` for a claim from the literature.
- `[[t <album>/<track> <seconds>]]` for a claim about a moment.

`trane/ask/agent.py` checks each mark in code. A model never checks its own answer.

- **Quote.** The model saw the source through a tool. The quote has 3 to 45 words, or 2 words and 15 characters. It sits in the named chunk, a neighbour, or elsewhere in the same source (the matcher of `trane.sources`). The citation gives the pages of the chunk that holds it.
- **Time.** It sits within 1.5 s of a note, a section edge, a form span or a timed excerpt the model read, or inside a `listen` window the model read.
- **Unmarked claims.** A sentence without a mark drops when it names a time ("at 2:30") that the model did not read, or attributes words to a writer ("X wrote", "X argues", "X notes that"). The player's own position is allowed.

A sentence with a failed mark drops whole. A source id left in the prose reads as its author-date tag.

A checked quote renders as “quote” with a footnote number. A checked time renders as the app's time link (▸ and the time): it plays in place. The citation lines list the source, the pages and the link out.

No checked mark left: the answer is the fixed line "The literature on this machine does not answer this." The model's own sentence goes before it when it says the sources do not answer. Then comes the closest place to read: the top BM25 hit for the question, with its pages.

**Limit.** Sentences between the marks are the model's own words. Code cannot check a paraphrase. The sheet says so under its title.

## Transport

- `POST /api/ask` with `{question, context}` starts a run and returns `{run}`. A question has 1 to 500 characters.
- `GET /api/ask/{run}` streams server-sent events. Each step is one `data:` line (`{type: step, tool, arg, ok}`). Then the answer comes (`{type: answer, paragraphs, citations, grounded, cost, model, subject, seconds}`) or an error (`{type: error, message, cost}`). Last comes `event: end`. A late reader gets the whole run again.
- The loop is async. Model calls and tools run in worker threads, so the player and the other routes stay free.
- Runs live in memory for 15 minutes after their end.
- Each run appends one line to `data/ask/runs.jsonl` (git ignores it): the question, the context block, the steps, the raw answer, marks kept and dropped, the answer, the cost, the seconds. It is for review. The app never shows it.

## The sheet

"Ask more" is a round button at the bottom right of the album, track, stop, theory, thread and concept routes. It is not on the timeline. It hides in Listen blind. The concept sheet has an "Ask more" link too.

The button opens the bottom sheet. The sheet holds a question box and two or three suggested questions built from the context, with no model call. The steps show as plain lines while they run. Then the answer, the citation lines and a Copy button appear. Nothing is counted or scored (principle 11).

## Model

The default is `deepseek/deepseek-v4.1-flash` through OpenRouter, with low reasoning effort. `TRANE_ASK_MODEL` overrides it. The key is `OPENROUTER_API_KEY` in `.env`.

## Eval (2026-10-12)

`uv run python -m trane.ask eval` runs the 15 questions in `bench/ask/questions.yaml` on each model: 5 the literature answers, 5 about a moment in a track, 5 the literature cannot answer. The answers go to `data/ask/eval-<date>.jsonl`. The table is the second run, after the tighter check.

| Model | Checked-citation rate | Grounded (literature + moment) | Moment answers with a checked time | Correct refusals | Errors | Mean cost per question | Mean seconds |
|---|---|---|---|---|---|---|---|
| deepseek/deepseek-v4.1-flash | 91% (92/101) | 10/10 | 5/5 | 5/5 (4 by the regex; the fifth read by hand) | 0 | 0.0029 USD | 14.9 |
| z-ai/glm-5.3-flash | 64% (61/96) | 9/10 | 5/5 | 5/5 | 0 | 0.0011 USD | 15.9 |
| google/gemini-3.8-flash | 87% (65/75) | 9/10 | 4/5 | 4/5 | 2 (Google 504) | 0.0079 USD | 14.2 |

- The checked-citation rate is the share of written marks that passed the check. A dropped mark drops its sentence.
- DeepSeek writes the most marks, passes the most and never failed a run. It costs a third of Gemini. GLM paraphrases quotes, so a third of its marks fail.
- A correct refusal on a question the literature cannot answer can still carry checked quotes. Asked about a 2026 tour, DeepSeek says no itinerary exists and quotes the one launch show.
- Read by hand: the moment answers place their times on notes and digest rows, and the literature answers quote the right passages (Schuller's frame, Dolphy's "5/4 … 9/4", DeVeaux and Giddins on the So What bridge). The first run had one-word quotes ("stops") and unmarked claims with times. The tighter check now cuts both.
- A first-run gap: dropped quotes are mostly OCR faults in old PDFs (spaced letters) that the model tidied. The check is right to drop them.
