# Connections review: are the connections worth showing?

The connection engine (`trane/v2/connect/`, trane-a91) computes the connections between records and between
tracks from the store. This file is its proof on the records that the store holds. `docs/architecture.md`, "The
connections", describes the engine. Run date: 2026-12-17, on 37 records, in two rounds; round 3: 2026-12-22.

The numbers between the two markers are written by code: `uv run python -m trane.v2.connect.review report`.
Run it again after each change of a setting, and when the store holds 100 records. The words outside the markers
are written by hand.

## What the proof asks

1. Do the pairs of the 16 legacy stops (`content/pairings.yaml`) appear among the best connections?
2. For each record: the five best aligned and the five best oppositional connections, with their factors. Each
   one gets a mark: good, obvious or wrong.
3. What share of the connections does each mix of layers make?
4. What does the class of a model change? The engine runs with the classes and without them.
5. Are the links of the embeddings empty? An embedding factor has no words.

## Who marked

Marco gave the marks to the session (2026-12-17): "evaluate them yourself pls, i need to judge at a higher level
of abstraction". The session read every connection with all its factors and gave each one a mark, one sentence of
reason and, where something is at fault, the kind of fault. The marks are in `bench/connections/`.

- **Good**: worth showing. The factors give a reason to go from one record to the other.
- **Obvious**: true, and no news: two records of one leader.
- **Wrong**: a line is false, or the reason shown is no reason.

Two limits. A session checks a line against its numbers, which anyone can do again. For "worth showing" it uses
what it knows about the records: that is a model's memory. Memory may judge a connection here. It never makes one:
no mark enters the engine. And this is one judge. The page (`review serve`) shows each mark with its reason, and
Marco's own mark, when he gives one, stands beside it.

## Round 1: what the first engine showed

160 connections: 66 good, 47 obvious, 47 wrong. The table "What the session found wrong, by kind" counts the
faults. They fall into four groups.

**The wrong ones are thin, not false.** Most of them pass the two-layer rule on filler. The date is strong by
itself (two records of one season score 0.9), so any trace on a second layer makes a connection: *Kind of Blue*
and *Reflections*, four months apart, "the bridge". The second layer is most often glossary terms that many
records share ("dynamics", "rubato", "the riff"), or an embedding. An era with no end ("Spiritual and after",
1965 to today) joined records 35 years apart.

**Some lines were false.** A record took the words of a minority of its tracks: "a bass that does not walk"
beside a middle track that walks for 0.78 of its length. "Pharoah Sanders leads *Journey in Satchidananda*": a
"featuring" credit. Paul Chambers counted as a member of *Brilliant Corners* for one track. "Modal" for a track
that only has few chord changes per beat, such as "Cherokee" at 320 beats a minute. A bass that "does not walk" on
a record with no bass.

**The obvious ones are the strongest.** Two records of one leader agree on four layers, so they fill the top of
every list.

**Slow against fast is the cheapest contrast.** A fast track has more onsets a second, fewer per beat and fewer
chord changes per beat. One ballad against one fast tune gave five oppositional factors.

**What makes a good connection**, by the marks: a sideman on both records (Flanagan on *Saxophone Colossus* and
*Giant Steps*; Cherry and Higgins with Coleman and then with Rollins); a sentence of a critic ("a rejoinder to the
scalar concepts of Kind of Blue"; "now Sonny had half of Ornette's band"); two tracks at the same extreme of a
measure that is not the tempo ("Your Lady" and "My Favorite Things": a pedal, one home note, harmony that stays;
"Psalm" and "Alabama": the tenor leads, the tempo moves, the drums are sparse); one in each extreme with real
common ground ("Giant Steps" against "Flamenco Sketches"); the same tune ("Bemsha Swing" by Monk and by Taylor,
25 days apart). **The embeddings** mostly say a shared player again (the same horn player, the same drummer). Where
no player is shared, nothing checks them.

## Round 2: what changed

Faults of the engine, fixed:

- A record sits in a tail only when half of its tracks do.
- The leader is the artist of the record. A credit line for one track makes a guest.
- An era joins two records made ten years apart at most.
- A measure that follows the tempo counts once with it.
- The words: "few chord changes per beat", not "modal"; "little or no bass"; "even or nearly even eighth notes".
  What the bass does is absent on a track with no bass.
- The classifier reads a contrast more strictly: the difference must be between the two records themselves.

Rules and weights, tested against the marks of round 1 before they were set:

- **The date is context, not a reason.** The other layers must reach 0.4 together. The common ground of an
  oppositional connection does not count the date. This alone removed 9 wrong connections and no good one.
- A term counts by the square of how rare it is, and not at all on more than a fifth of the records.
- An embedding gives 0.3 at most (it was 0.5).
- The aligned floor for records is 0.9 (it was 1.0): a sideman and a date now pass with no filler.

Marco's decisions (2026-12-17):

- **A contrast that a critic states makes a connection oppositional**, also with no far measure. Of the 18
  oppositional connections between records, 15 have such a contrast and 4 have a far measure.
- **A connection between two records of one leader is kept and tagged** (`same_leader`): 27 of the 77 connections
  between records. The app can list them apart.
- **Paths carry the made juxtapositions.** See "The legacy stops".

The result: the lists now ask for 128 marks, and all have one: 71 good, 43 obvious, 14 wrong. Of the connections
marked in round 1 and 2, 54 are no longer shown: 37 wrong, 5 obvious, 12 good.

What it cost:

- **Twelve good connections are gone.** Nine are oppositions between two records that rested on the mean of a
  record, or on a class that the stricter reading took back. Most of them live on between tracks, where they are
  true: *Kind of Blue* against *Giant Steps* is "Flamenco Sketches" against "Giant Steps". Three are aligned and
  thin (a guest and a date).
- **Five records show no connection**: *Hot Fives & Sevens*, *Body and Soul*, *Never No Lament*, *Urban Bushmen*
  and *Play Monk*. Each stands alone in its years in this library. What they had before was filler.
- A record shows three aligned connections at the middle, not six.

## Round 3: the texts are read (trane-a105)

Run date: 2026-12-22, on 39 records. Before, the engine counted that a text names two records. Now a model reads
each linking text first (583 texts) and says what the text does with the pair, in one line, with the words of the
text that show it. `docs/architecture.md`, "The connections", has the rules.

**What was wrong.** *Pharoah* is a record and a first name. 133 of its 134 linking texts speak of the player Pharoah
Sanders, or of his first record of 1964. All critical links of *Pharoah*
are gone but one: John Mulvey, on the vocal that leads back to *Karma*. *Lawrence of Newark* – *Pharoah* had such a
false link too. It now stands on a player: Pharoah Sanders plays on *Lawrence of Newark* (a stored text says so, and
the discography does not).

**What a text counts** (Marco, 2026-12-22): 0.6 from one source that states a relation, 0.84 from two. A text that
only names the two counts 0.15 as a quote and 0.075 as a passage. A misread counts nothing.

**How well the model reads.** A session labelled 72 texts by hand (`bench/connections/readings-truth.json`). The
prompt gives 66 of them the right reading. It finds 18 of 19 misreads, and calls 2 true links a misread. After the run
the session went through every misread and every stated relation. It corrected 12 readings by hand: 5
misreads that were true links, and 7 that said too much. Such a reading has `hand` as its model, and no run drops it.
The first run took too many texts for a misread, so the prompt changed and 273 texts were read again. The whole cost
was 1.69 USD.

| | Before | After |
|---|---|---|
| Aligned connections between records | 86 | 87 |
| Oppositional connections between records | 25 | 28 |
| Aligned connections between tracks | 377 | 405 |
| Oppositional connections between tracks | 208 | 207 |

**The lists side by side.** The five best connections of each record, with the strength. Bold: only in this column.
11 aligned lists and 12 oppositional lists hold the same records in the same order, and are not shown.

Aligned:

| Record | Before | After |
|---|---|---|
| *Brilliant Corners* | Saxophone Colossus 2.5, Freedom Suite 2.0, Jazz Advance 1.6, **Reflections: Steve Lacy Plays Thelonious Monk** 1.4, Kind of Blue 1.2 | Saxophone Colossus 2.5, Freedom Suite 1.8, Jazz Advance 1.6, Kind of Blue 1.2, **Our Man in Jazz** 1.2 |
| *Freedom Suite* | Saxophone Colossus 2.6, Brilliant Corners 2.0, We Insist! Freedom Now Suite 1.8, Jazz Advance 0.9 | Saxophone Colossus 2.7, We Insist! Freedom Now Suite 1.9, Brilliant Corners 1.8, Jazz Advance 0.9 |
| *Giant Steps* | Kind of Blue 3.2, My Favorite Things 2.7, A Love Supreme 2.2, Interstellar Space 2.1, **Live at the Village Vanguard** 1.9 | Kind of Blue 3.2, My Favorite Things 2.7, Interstellar Space 2.3, A Love Supreme 2.2, **The Shape of Jazz to Come** 2.1 |
| *Interstellar Space* | Meditations 3.0, A Love Supreme 2.4, Giant Steps 2.1, Live at the Village Vanguard 1.9, **My Favorite Things** 1.7 | Meditations 3.2, A Love Supreme 2.5, Giant Steps 2.3, Live at the Village Vanguard 1.5, **Spiritual Unity** 1.3 |
| *Jazz in Silhouette* | We Insist! Freedom Now Suite 1.2 | We Insist! Freedom Now Suite 1.2, **Kind of Blue** 1.1 |
| *Journey in Satchidananda* | Pharoah 1.9, Karma 1.7, Meditations 1.0 | Karma 1.7, Meditations 1.0, Pharoah 1.0 |
| *Karma* | Pharoah 2.1, Journey in Satchidananda 1.7, Meditations 1.7, A Love Supreme 1.3, Live at the Village Vanguard 0.9 | Meditations 1.8, Pharoah 1.7, Journey in Satchidananda 1.7, A Love Supreme 1.3, Live at the Village Vanguard 1.2 |
| *Lawrence of Newark* | – | **Pharoah** 1.4, **Meditations** 0.9 |
| *Let Freedom Ring* | Our Man in Jazz 1.8, Out to Lunch! 1.1 | Our Man in Jazz 2.1, **Point of Departure** 1.2, Out to Lunch! 0.9 |
| *Live at Birdland (or Crescent)* | My Favorite Things 2.5, A Love Supreme 2.1, Live at the Village Vanguard 1.9, Meditations 1.9, Giant Steps 1.3 | My Favorite Things 2.6, Live at the Village Vanguard 2.2, A Love Supreme 2.1, Meditations 1.8, Giant Steps 1.6 |
| *Live at the Village Vanguard* | My Favorite Things 2.8, Live at Birdland (or Crescent) 1.9, Giant Steps 1.9, **Interstellar Space** 1.9, A Love Supreme 1.8 | My Favorite Things 2.7, Live at Birdland (or Crescent) 2.2, Giant Steps 2.0, A Love Supreme 1.9, **In Europe, Vol. 1** 1.7 |
| *Meditations* | Interstellar Space 3.0, A Love Supreme 3.0, My Favorite Things 1.9, Live at Birdland (or Crescent) 1.9, **Pharoah** 1.8 | Interstellar Space 3.2, A Love Supreme 3.0, **Karma** 1.8, My Favorite Things 1.8, Live at Birdland (or Crescent) 1.8 |
| *Mingus Ah Um* | The Black Saint and the Sinner Lady 1.8, Kind of Blue 1.8, Giant Steps 1.7, **The Shape of Jazz to Come** 1.5, Jazz at Massey Hall 1.3 | Giant Steps 2.0, Kind of Blue 1.9, The Black Saint and the Sinner Lady 1.7, Jazz at Massey Hall 1.6, **We Insist! Freedom Now Suite** 1.2 |
| *My Favorite Things* | Live at the Village Vanguard 2.8, Giant Steps 2.7, Live at Birdland (or Crescent) 2.5, Kind of Blue 2.3, A Love Supreme 2.0 | Giant Steps 2.7, Live at the Village Vanguard 2.7, Live at Birdland (or Crescent) 2.6, Kind of Blue 2.4, A Love Supreme 2.0 |
| *Our Man in Jazz* | Let Freedom Ring 1.8, The Shape of Jazz to Come 1.5, Something Else!!!! 1.3, Saxophone Colossus 1.3, Brilliant Corners 1.2 | Let Freedom Ring 2.1, The Shape of Jazz to Come 1.7, Something Else!!!! 1.3, Brilliant Corners 1.2, Saxophone Colossus 1.1 |
| *Out to Lunch!* | Point of Departure 3.1, A Love Supreme 1.4, In Europe, Vol. 1 1.2, Let Freedom Ring 1.1, **Live at the Village Vanguard** 0.9 | Point of Departure 3.2, A Love Supreme 1.9, In Europe, Vol. 1 1.2, Let Freedom Ring 0.9 |
| *Pharoah* | Karma 2.1, Journey in Satchidananda 1.9, **Meditations** 1.8 | Karma 1.7, **Lawrence of Newark** 1.4, Journey in Satchidananda 1.0 |
| *Point of Departure* | Out to Lunch! 3.1, A Love Supreme 1.0, In Europe, Vol. 1 1.0 | Out to Lunch! 3.2, **Spiritual Unity** 1.5, **Let Freedom Ring** 1.2, In Europe, Vol. 1 1.0, A Love Supreme 0.9 |
| *Reflections: Steve Lacy Plays Thelonious Monk* | Brilliant Corners 1.4, Jazz Advance 1.4, Play Monk 1.0, My Favorite Things 0.9 | Jazz Advance 1.2, Brilliant Corners 1.1, Play Monk 1.0, My Favorite Things 0.9 |
| *Saxophone Colossus* | Freedom Suite 2.6, Brilliant Corners 2.5, Our Man in Jazz 1.3, Giant Steps 1.3 | Freedom Suite 2.7, Brilliant Corners 2.5, Giant Steps 1.3, Our Man in Jazz 1.1 |
| *Spirits Rejoice* | Spiritual Unity 3.0, Meditations 1.6, **A Love Supreme** 1.2, Interstellar Space 1.0, The Black Saint and the Sinner Lady 0.9 | Spiritual Unity 3.1, Meditations 1.6, Interstellar Space 1.0, The Black Saint and the Sinner Lady 0.9 |
| *Spiritual Unity* | Spirits Rejoice 3.0, A Love Supreme 1.6, Meditations 1.4, Interstellar Space 1.3 | Spirits Rejoice 3.1, A Love Supreme 1.9, Meditations 1.8, **Point of Departure** 1.5, Interstellar Space 1.3 |
| *The Shape of Jazz to Come* | Something Else!!!! 2.8, Giant Steps 1.8, Kind of Blue 1.7, Our Man in Jazz 1.5, **Mingus Ah Um** 1.5 | Something Else!!!! 2.6, Giant Steps 2.1, Kind of Blue 1.8, Our Man in Jazz 1.7, **My Favorite Things** 1.1 |
| *We Insist! Freedom Now Suite* | Freedom Suite 1.8, Jazz at Massey Hall 1.3, Jazz in Silhouette 1.2 | Freedom Suite 1.9, Jazz at Massey Hall 1.6, Jazz in Silhouette 1.2, **Mingus Ah Um** 1.2 |

Oppositional:

| Record | Before | After |
|---|---|---|
| *A Love Supreme* | Kind of Blue 2.9, Giant Steps 1.6, Meditations 1.6 | Kind of Blue 3.6, Giant Steps 3.0, Meditations 2.7, **Interstellar Space** 2.2 |
| *Giant Steps* | Kind of Blue 2.3, A Love Supreme 1.6, Interstellar Space 1.6, **Meditations** 1.6, My Favorite Things 1.6 | Kind of Blue 3.0, My Favorite Things 3.0, A Love Supreme 3.0, Interstellar Space 2.7, **Live at the Village Vanguard** 2.2 |
| *Interstellar Space* | Meditations 2.3, New Orbit 1.7, Giant Steps 1.6, **Pharoah** 1.3 | Meditations 2.9, Giant Steps 2.7, **A Love Supreme** 2.2, New Orbit 1.7 |
| *Kind of Blue* | A Love Supreme 2.9, Giant Steps 2.3, The Shape of Jazz to Come 2.0, **Mingus Ah Um** 1.6 | A Love Supreme 3.6, Giant Steps 3.0, The Shape of Jazz to Come 2.2 |
| *Live at the Village Vanguard* | Meditations 1.6, Karma 1.4 | **Giant Steps** 2.2, Meditations 2.2, **My Favorite Things** 2.2, Karma 1.5 |
| *Meditations* | Interstellar Space 2.3, Karma 1.6, A Love Supreme 1.6, Giant Steps 1.6, Live at the Village Vanguard 1.6 | Interstellar Space 2.9, A Love Supreme 2.7, Giant Steps 2.2, Live at the Village Vanguard 2.2, Karma 1.6 |
| *Mingus Ah Um* | **Kind of Blue** 1.6 | **We Insist! Freedom Now Suite** 2.2 |
| *My Favorite Things* | Giant Steps 1.6 | Giant Steps 3.0, **Live at the Village Vanguard** 2.2 |
| *Pharoah* | Lawrence of Newark 1.9, Meditations 1.4, **Interstellar Space** 1.3 | Lawrence of Newark 2.1, Meditations 1.3 |
| *Spirits Rejoice* | – | **Spiritual Unity** 2.2 |
| *Spiritual Unity* | New Orbit 1.5 | **Spirits Rejoice** 2.2, New Orbit 1.5 |
| *We Insist! Freedom Now Suite* | Freedom Suite 1.6 | Freedom Suite 2.2, **Mingus Ah Um** 2.2 |

**Still weak.** Coltrane's own records fill the top of each other's lists more than before: many texts set them side
by side, and each one now counts. Which connections show, and in what order, is the work of `trane-a108`. A passage
that is cut in the middle of a thought can still be read wrong: `trane-a106` widens the window.

## The curator: the bench of six records (trane-a108)

Marco read the lists and found no story in them: "This is a series of observations we are stringing together mathematically, and at the end of the day it looks like the drums patters are always winning." The curator answers that (`docs/architecture.md`, The curator). Before anything was stored, six records went through both roles: *Kind of Blue* and *A Love Supreme* (heavy literature), *Lawrence of Newark* and *For Alto* (thin), *Hot Fives & Sevens* and *Play Monk* (the edges of the library). `bench/connections/curator/` holds the packs, the readings, the texts, the ledger and the verdicts. Run date: 2026-12-23, on 39 records.

- **The lists.** The six pages showed 34 rows of the engine. The curator kept 29 connections on 28 pairs: 16 from those pages, 10 that only a claim or a chapter of the books brought, 3 that the interpreter proposed from memory (*For Alto* with *In Europe, Vol. 1* and with *Urban Bushmen*; *Lawrence of Newark* with *Karma*).
- ***Hot Fives & Sevens*** had no connection. It got five, all from claims of the books: Armstrong and Hawkins, Mingus, Davis, Parker, Ellington.
- **The leader.** *A Love Supreme* had six other Coltrane records on its page. The interpreter kept two, *Meditations* and *My Favorite Things*.
- **The texts.** 28 of 28 passed the check, 2 on the second call.
- **Memory.** 17 of 111 points rested on memory, and 23 of 139 sentences. The session judged each memory sentence from its own knowledge (`marks-session.json`): 21 true and commonly held, 1 blurred, 1 true but a credit. Blurred: "*Body and Soul* is almost all one tenor saxophone solo" is true of the track; the record holds 19 tracks. The credit: "On *In Europe, Vol. 1*, Dolphy plays “God Bless the Child” alone"; the store holds that track. Each fault became a rule of the check.
- **The two routes** agreed: the same seven records for *A Love Supreme*, three of four for *Lawrence of Newark*.
- **The weak points.** Many claims of the books are about two musicians, not about two records: the interpreter must say what the two records have of it. The pairs of tracks often miss the story: 9 of 29 connections named one, because the engine measures bass, drums and tempo and the stories are mostly about ideas.
- **The cost.** 1.42 USD: 0.94 for 45 writer calls (two manners), 0.48 for three readings through the API.

Marco's rulings at the pre-brief (2026-12-23): memory as in the bench; a claim of the books makes a candidate; the body is told as one paragraph; two records of the same leader at most; a new record enters older lists through its own reading; 6 USD for the first run on the 39 records.

## The curator: the first run on the 39 records (2026-12-23)

After the merge a session curated the whole store on the subagent route: 39 packs, 39 Opus subagents, `curate apply`. The numbers under "The curated lists" below are written by code.

- **The lists.** The 39 pages showed 230 rows of the engine. They now keep 225 connections, 160 alike and 65 apart, on 153 pairs. 12 records keep seven; no record keeps fewer than three. 105 kept connections are no connection of the engine: a claim, a chapter or the interpreter's memory brought them. 27 are proposals from memory, two per record at most. 29 kept connections join two records of one leader.
- **The texts.** 153 texts, one per pair. 572 sentences, 129 of them on memory. 73 kept connections name a pair of tracks.
- **The pins.** 35 kept connections are pinned by a shown path.
- **The tracks.** By code, a track now shows five connections alike and two apart at most (165 tracks have a list).
- **What failed.** Four texts failed the check twice in the first pass. Three failed on the rule for a track that has the title of its record: the rule refused "the title track", which says the track well enough. The rule was mended and all four texts passed. No reading was refused.
- **The cost.** 4.04 USD for 180 writer calls, under the budget of 6 USD. The readings cost no API money.

**The session's marks** (`bench/connections/marks-session-2026-12-23-trane-a108.json`). The session read every text and judged it from its own knowledge, with no source: that is a model's memory judging a model's memory, and it is one judge. It found no false line and marked all 225 good. It states a reservation on 47, each with one sentence. The kinds are in the table below. The three that matter:

- **The heart on memory (28).** In a proposal, and in a few candidates, the main point has no stored ground. Examples: Coltrane's own remark about John Gilmore (*Jazz in Silhouette* and *Live at the Village Vanguard*); McLean's debt to Coleman (*Something Else!!!!* and *Let Freedom Ring*); "Alabama" beside "Tears for Johannesburg". The session holds each one true. Each deserves a source.
- **Thin (12).** The story is about two musicians more than about the two records, or only about measures. The plainest case: *Kind of Blue* and *Mingus Ah Um* "sound most alike when the bands play quietly". The bench reading of the same pair had the gospel roots and the shared studio; this one lost them.
- **A credit from memory (3).** "Monk wrote the tune", of "Bemsha Swing". It is true, and the check cannot see a credit that names no new word.

What the subagents reported beside their readings: a claim dated before its record; two books that disagree on the form of *The Freedom Suite*; a pack that lists one track for *Let Freedom Ring*; "sparse piano" measured on a record with no pianist (*Out to Lunch!*). These are faults of the store and the engine, not of the curator.

## The legacy stops

The engine finds 3 of the 16 legacy stops (5 before round 2). The cause is not a weight.
It is what a legacy stop is:

- **A stop compares two moments; the engine compares two tracks or two records.** "Keeping time vs. pulse" sets
  70 s of a drum solo in "St. Thomas" against 65 s of "Ghosts". Over the whole track, "St. Thomas" is a steady
  calypso, and no measure puts the two tracks in opposite tails. No pair of tracks of a legacy stop has a
  connection of its own.
- **A stop joins records that share one thing only**, mostly a term of the glossary. *Saxophone Colossus* and
  *Spiritual Unity* (three stops) share two terms and nothing else: no player, eight years apart.
- **Two stops need a tune that the store cannot see.** "Perdido" is on two records, but *Never No Lament* has no
  MusicBrainz release, so its tracks have no work. "Cotton Tail" and "Wee" both stand on the chords of "I Got
  Rhythm"; three stored texts say so for "Cotton Tail", and the code finds no such sentence for "Wee".

The engine and the legacy stops do different work. The engine finds neighbours and contrasts between records
that have something in common. A legacy stop is a made juxtaposition around one idea. Marco's decision: the paths
(`trane-a99`) carry the made juxtapositions of the new version, and the engine feeds them candidates. The engine
does not compare moments.

## The other questions

**The mix of layers.** The critical layer is in most connections. The literature of these 37 records was
harvested record by record, so a stored text often names two of them. The mix will move when the store holds
records with less literature.

**The class of a model** (2026-12-17; round 3 replaced it with the readings). Its useful part is the contrasts: 15
between records, each with the words of its source. A class that only says "names" halves the weight of a passage,
and six weak connections fall under the floor. The session marked two of the contrasts as none (a leader and a sideman; a remark about one record). Three runs of the
classifier cost 0.31 USD in all.

**The embeddings.** They stay, at a lower weight. The connections where an embedding is the only aligned sound
factor are listed under "The links of the embeddings", for a later look.

## What is not built, or weak

- **The composer** (trane-a102). The store holds who wrote each work (`work_credits`, from MusicBrainz). A
  factor joins two records when half of the tracks of each, and two tracks at least, are tunes by one composer.
  It finds one connection: *Brilliant Corners* – *Reflections* (4 of 5 and 7 of 7 by Monk), aligned 1.4, with the
  date, the era and two passages. That pair is the legacy stop "room-without-piano". The passages are about other
  recordings of the tunes, so the composer is the real reason. 22 records pass the floor for one composer. The
  other pairs among them have one leader on both records (Coltrane, Mingus, Ornette Coleman), and the factor
  leaves those out. A standard makes no factor: Gershwin has 2 of 4 tracks of *My Favorite Things*, and no other
  record passes the floor for him or for any other writer of standards.
- ***Play Monk* connects on its tunes alone** (trane-a103). Its recordings carry no work in MusicBrainz, so its six
  tracks have hand-made links (`content/works-manual.yaml`). With them it has a composer factor with *Reflections*
  (1.0) and *Brilliant Corners* (0.8), and its "Bye-Ya" plays the work of the "Bye-Ya" of *Reflections*. The tune
  is its only layer with each record: it was made sixty years later, by other players, and no stored text names
  both. A connection needs two layers, with one exception (Marco, 2026-12-17): a pair of records with a tune layer
  of 0.8 or more (`settings.TUNE_ALONE`) is a connection by itself, and passes the aligned floor. *Play Monk* now
  shows *Reflections* (1.0) and *Brilliant Corners* (0.8); both are marked good. No other pair changed. In the
  table of other floors, the rule also keeps *Brilliant Corners* – *Reflections* (1.4) at the floor of 1.5.
- **Slow against fast still leads the oppositional lists of tracks.** It counts once now, but a ballad against a
  fast tune is true on almost any common ground. "Pannonica" (63 beats a minute) is in many of them.
- **The glossary terms are legacy data.** A session chose them for the legacy quotes. `trane-a93` makes the tags
  of the new version; the term factor should then read those.
- **The historical layer is the date.** The store holds no style tag and no event tag (`trane-a93`).
- **The label makes no factor.** Six records carry a reissue label and four carry none.
- **The tune layer finds one pair by work id** ("Bemsha Swing"), and no contrafact pair. The code reads four
  contrafact sentences ("Cotton Tail" on "I Got Rhythm" in three texts, "Spotlite" on "Just You, Just Me" in
  one). The store holds no track of the older tune, and no second track on the same chords.
- **289 stored texts have no row in `sources`**, so they cannot be evidence and are not read (`trane-a94`).
- **The featured track comes from a pack for three records only** (the writing bench). The others take the track
  with the most connections until the ingest pipeline builds their packs.
- **The words of a measure are relative.** "Sparse drums" is a place in the lowest fifth of 323 tracks. The words
  will move with the library.

## The canon (trane-a100)

Run date: 2026-12-25, on the 100 records of the canon and *Pharoah*. Numbers only: nobody marked the new connections.

- **The interpreter** (one Opus subagent per record) read 101 packs. The check refused no reading in the end.
- **The lists** hold 592 kept connections on 443 pairs of records. 44 records have the full seven, and one record has a single one.
- **The texts:** 444 were asked for, 31 needed the second call, and 2 failed it: they named a record where the point speaks of the track with the same title. *Kind of Blue* – *My Favorite Things* keeps its older text. *Giant Steps* – *Maiden Voyage* had none, so that connection is out. 379 of 1,707 sentences rest on memory.
- **The marks of the tables below are old.** They were given on 37 to 39 records and stand on 180 of the 592 kept connections.
- **Outside the engine:** 237 of the 592 are no connection of the engine, and 92 rest on memory alone (27 of 225 on 39 records).
- **The report took 22 minutes** on 101 records; it compares every pair of tracks for each floor.

<!-- numbers: start (written by `python -m trane.v2.connect.review report`) -->

The store holds 101 records and 894 tracks. The engine keeps 414 connections between records (of 5050 pairs) and 2864 between tracks.

| | Records | Tracks |
|---|---|---|
| Connections that show aligned (floor 0.9; 1.8) | 389 | 1812 |
| Connections that show oppositional (floor 1.2; 2.4) | 104 | 1229 |
| Of these: the tunes alone carry it (a tune layer of 0.8 or more; one layer, or under the floor) | 3 | – |
| Of all connections: one person leads both records | 67 | 626 |
| Factors on the social layer | 424 | 0 |
| Factors on the historical layer | 334 | 0 |
| Factors on the sound layer | 544 | 7377 |
| Factors on the critical layer | 373 | 7 |
| Factors on the tune layer | 42 | 19 |

A record shows 7 aligned connections at the middle (from 0 to 24) and 1 oppositional ones (from 0 to 14). 7 record(s) show none: *Aida*, *Body and Soul*, *City of Glass*, *Coin Coin Chapter One: Gens de couleur libres*, *Gerry Mulligan Quartet*, *The Complete Decca Recordings*, *The Jazz Workshop*.

### The legacy stops

| Stop | Pair of records | Layers | Place in a list of five | Pair of tracks |
|---|---|---|---|---|
| time-vs-pulse | *Saxophone Colossus* – *Spiritual Unity*: no connection | – | – | none |
| theme-as-material | *Saxophone Colossus* – *Spiritual Unity*: no connection | – | – | none |
| who-holds-the-floor | *Saxophone Colossus* – *Spiritual Unity*: no connection | – | – | none |
| room-without-piano | *Brilliant Corners* – *Reflections: Steve Lacy Plays Thelonious Monk*: aligned 1.63, oppositional 0.0 | critical, historical, tune | aligned 5 of 14 for *Brilliant Corners*; aligned 2 of 9 for *Reflections: Steve Lacy Plays Thelonious Monk* | none |
| two-altos-at-the-bridge | *Jazz at Massey Hall* – *Something Else!!!!*: no connection | – | – | none |
| who-takes-the-rhythm-bridge | *Never No Lament (Blanton–Webster Band)* – *Jazz at Massey Hall*: no connection | – | – | none |
| perdido-last-bridge | *Never No Lament (Blanton–Webster Band)* – *Jazz at Massey Hall*: no connection | – | – | none |
| drums-over-one-ground | *Never No Lament (Blanton–Webster Band)* – *Jazz in Silhouette*: no connection | – | – | none |
| floor-under-the-soloist | *Kind of Blue* – *Journey in Satchidananda*: no connection | – | – | none |
| two-beats-or-none | *Giant Steps* – *The Shape of Jazz to Come*: aligned 2.16, oppositional 0.0 | critical, historical, sound | aligned 7 of 21 for *Giant Steps*; aligned 4 of 10 for *The Shape of Jazz to Come* | none |
| who-keeps-the-form | *Live at the Village Vanguard* – *Out to Lunch!*: aligned 1.05, oppositional 0.0 | critical, historical, social | aligned 17 of 17 for *Live at the Village Vanguard*; aligned 11 of 12 for *Out to Lunch!* | none |
| when-the-bass-stops | *Mingus Ah Um* – *The Black Saint and the Sinner Lady*: aligned 1.73, oppositional 2.2 | critical, social | aligned 2 of 9 for *The Black Saint and the Sinner Lady*; aligned 6 of 13 for *Mingus Ah Um*; oppositional 2 of 2 for *The Black Saint and the Sinner Lady*; oppositional 3 of 4 for *Mingus Ah Um* | none |
| everyone-at-once | *Hot Fives & Sevens* – *Urban Bushmen*: no connection | – | – | none |
| one-horn-one-song | *Body and Soul* – *In Europe, Vol. 1*: no connection | – | – | none |
| leave-the-vamp | *My Favorite Things* – *Karma*: no connection | – | – | none |
| simple-tune-as-prayer | *A Love Supreme* – *Spirits Rejoice*: aligned 1.34, oppositional 0.0 | critical, historical | aligned 17 of 21 for *A Love Supreme*; aligned 8 of 18 for *Spirits Rejoice* | none |

3 of 16 pairs of records stand among the five best of one of their two records; 5 of 16 pass a floor; 0 of 16 pairs of tracks have a connection of their own.

### Other floors

The floor is a setting. This table shows what each floor keeps, with the same rules. The floor in use is in bold.

| | Floor | Connections | The most on one record or track | Legacy pairs kept |
|---|---|---|---|---|
| records, aligned | 0.6 | 510 | 30 | 6 of 13 |
| records, aligned | 0.8 | 436 | 26 | 5 of 13 |
| records, aligned | 1.0 | 344 | 22 | 5 of 13 |
| records, aligned | 1.2 | 277 | 17 | 4 of 13 |
| records, aligned | 1.5 | 169 | 15 | 3 of 13 |
| records, oppositional | 0.8 | 111 | 15 | 1 of 13 |
| records, oppositional | 1.0 | 109 | 15 | 1 of 13 |
| records, oppositional | **1.2** | 104 | 14 | 1 of 13 |
| records, oppositional | 1.5 | 88 | 13 | 1 of 13 |
| tracks, aligned | 1.5 | 4218 | 69 | 0 of 15 |
| tracks, aligned | **1.8** | 1812 | 58 | 0 of 15 |
| tracks, aligned | 2.1 | 1047 | 45 | 0 of 15 |
| tracks, oppositional | 1.8 | 4189 | 106 | 2 of 15 |
| tracks, oppositional | 2.0 | 3404 | 95 | 1 of 15 |
| tracks, oppositional | **2.4** | 1281 | 58 | 0 of 15 |
| tracks, oppositional | 2.8 | 298 | 29 | 0 of 15 |

### The mix of layers

Between records:

| Layers | Connections | Share |
|---|---|---|
| historical + sound | 81 | 20% |
| historical + social | 39 | 9% |
| historical + social + sound | 38 | 9% |
| critical + historical + sound | 35 | 8% |
| social + sound | 33 | 8% |
| critical + historical + social | 33 | 8% |
| critical + social | 33 | 8% |
| critical + historical + social + sound | 29 | 7% |
| critical + historical | 24 | 6% |
| critical + social + sound | 19 | 5% |
| critical + sound | 19 | 5% |
| social + tune | 6 | 1% |
| social + sound + tune | 4 | 1% |
| tune | 3 | 1% |
| critical + historical + tune | 3 | 1% |
| historical + social + tune | 3 | 1% |
| sound + tune | 2 | 0% |
| critical + tune | 2 | 0% |
| historical + social + sound + tune | 2 | 0% |
| historical + sound + tune | 2 | 0% |
| critical + historical + social + sound + tune | 1 | 0% |
| critical + sound + tune | 1 | 0% |
| critical + social + sound + tune | 1 | 0% |
| historical + tune | 1 | 0% |

Between tracks:

| Layers | Connections | Share |
|---|---|---|
| historical + social + sound | 784 | 27% |
| social + sound | 623 | 22% |
| critical + historical + sound | 423 | 15% |
| critical + historical + social + sound | 422 | 15% |
| critical + social + sound | 302 | 11% |
| historical + sound | 190 | 7% |
| critical + sound | 100 | 3% |
| social + sound + tune | 5 | 0% |
| social + tune | 3 | 0% |
| sound + tune | 2 | 0% |
| historical + social + sound + tune | 2 | 0% |
| critical + historical + tune | 2 | 0% |
| critical + tune | 2 | 0% |
| critical + sound + tune | 1 | 0% |
| critical + historical + social | 1 | 0% |
| critical + social + sound + tune | 1 | 0% |
| critical + social + tune | 1 | 0% |

### What the texts say

1587 texts name two records or tracks. 0 of them have no reading and make no factor.

| What the text does | Texts | With a line of what it says |
|---|---|---|
| likens | 139 | 139 |
| contrasts | 179 | 179 |
| groups | 181 | 180 |
| names | 584 | 434 |
| misread | 504 | 497 |

The records with the most misreads (a misread counts on both of its records): *Pharoah* 248, *A Love Supreme* 69, *Free Jazz* 62, *Meditations* 55, *My Favorite Things* 53, *Lennie Tristano* 50.

8 credit(s) come from a text, because the discography does not hold the player:

- Juma Santos, percussion, on *Lawrence of Newark*: “percussionists Abdul Hakim, Umar Abdel Muizz and Juma Santos” (Lawrence Of Newark)
- Pharoah Sanders, tenor saxophone, on *Lawrence of Newark*: “Pharoah Sanders on Tenor Sax” (Lawrence Of Newark)
- Bud Powell, piano, on *Our Man in Paris*: “Bud Powell, piano” (Ben Ratliff)
- Dexter Gordon, tenor saxophone, on *Our Man in Paris*: “Dexter Gordon, tenor saxophone” (Ben Ratliff)
- Kenny Clarke, drums, on *Our Man in Paris*: “Kenny Clarke, drums” (Ben Ratliff)
- Lester Bowie, trumpet, on *Sound*: “trumpeter Lester Bowie” (Down Beat, April 1997)
- Malachi Favors, bass, on *Sound*: “bassist Malachi Favors” (Down Beat, April 1997)
- Archie Shepp, tenor saxophone, on *The World of Cecil Taylor*: “featuring Archie Shepp on tenor saxophone” (Piero Scaruffi)

47 player(s) of a text got no credit: 28 a surname alone, 11 no person tag, 7 one source, and the discography has a line-up without this name, 1 no instrument in the words.

- Paul Chambers on *A Love Supreme* (one source, and the discography has a line-up without this name): “Paul Chambers, bass”
- Benny Maupin on *Bitches Brew* (no person tag): “Benny Maupin’s bass clarinet on his post-Hancock Bitches Brew”
- Karl Berger on *Complete Communion* (no person tag): “featuring Pharoah Sanders and Gato Barbieri on saxophones and Karl Berger on vibes”
- Pharoah Sanders on *Complete Communion* (one source, and the discography has a line-up without this name): “featuring Pharoah Sanders and Gato Barbieri on saxophones and Karl Berger on vibes”
- Steve Kuhn on *Focus* (no person tag): “On piano, Gatz had one of the guys everyone was talking about – Steve Kuhn”
- Rashid Ali on *Journey in Satchidananda* (no person tag): “Rashid Ali on drums”
- Wyn- ton Kelly on *Kind of Blue* (no person tag): “On one track only, “Freddie Freeloader,” a relatively conventional twelve- bar blues, Davis used his group’s recently hired pianist, Jamaican-born Wyn- ton Kelly”
- Abdul Hakim on *Lawrence of Newark* (no person tag): “percussionists Abdul Hakim, Umar Abdel Muizz and Juma Santos”
- Juini Booth on *Lawrence of Newark* (no person tag): “Juini Booth on Bass”
- Umar Abdel Muizz on *Lawrence of Newark* (no person tag): “percussionists Abdul Hakim, Umar Abdel Muizz and Juma Santos”
- Charles Clarke on *Levels and Degrees of Light* (no person tag): “Levels and Degrees of Light - Charles Clarke, Leonard Jones - bass”
- Dennis Charles on *Looking Ahead!* (no instrument in the words): “Dennis Charles-d”
- Pierre Michelot on *Our Man in Paris* (no person tag): “Pierre Michelot, bass”
- Carlos Ward on *Pharoah* (no person tag): “Carlos Ward, alto saxophone”
- Elvin Jones on *Pharoah* (one source, and the discography has a line-up without this name): “Rashied Ali, Elvin Jones, drums”
- Jimmy Garrison on *Pharoah* (one source, and the discography has a line-up without this name): “Jimmy Garrison, bass”
- McCoy Tyner on *Pharoah* (one source, and the discography has a line-up without this name): “McCoy Tyner, piano”
- Rashied Ali on *Pharoah* (one source, and the discography has a line-up without this name): “Rashied Ali, Elvin Jones, drums”
- Donald Ayler on *Spiritual Unity* (one source, and the discography has a line-up without this name): “Both albums feature Albert's brother, trumpet player Donald Ayler”

### With and without the readings of the model

The readings in the store: 179 contrasts, 182 groups, 140 likens, 506 misread, 586 names.

| | With no reading | With the readings |
|---|---|---|
| Connections between records | 454 | 414 |
| Connections between tracks | 3128 | 2864 |
| Aligned critical factors between records | 376 | 308 |
| Contrast factors between records | 0 | 65 |

Of the lists of five (one per record and direction), 41 are the same in both runs and 120 differ. 54 connection(s) between records exist only with no reading, 14 only with the readings.

The contrasts that the model found, each with what its source says:

- *A Love Supreme* – *Four for Trane*: Ashley Kahn: Four for Trane used only Coltrane's older Atlantic-era compositions, while A Love Supreme's tunes were too unstructured for most chord-oriented players
- *A Love Supreme* – *Giant Steps*: Scott DeVeaux and Gary Giddins: Giant Steps shows Coltrane's sheets-of-sound harmonic improvisation, while A Love Supreme shows his modal improvisation (and 5 more sources)
- *A Love Supreme* – *Interstellar Space*: Graham Reid: A Love Supreme and Interstellar Space are both exceptional, but Interstellar Space is further out and posthumous (and 2 more sources)
- *A Love Supreme* – *Journey in Satchidananda*: Andy Beta: A Love Supreme is a canonical entry point to jazz, while critics, players, and listeners had long written off Journey in Satchidananda
- *A Love Supreme* – *Kind of Blue*: Ben Ratliff: A Love Supreme had greater impact; Kind of Blue, another modal masterpiece, has no religious or social meaning and is just music (and 3 more sources)
- *A Love Supreme* – *Meditations*: Scott Anderson: Coltrane's year of transition begins with A Love Supreme, his greatest work, and ends with Meditations, a similarly conceptualized but radically freer work (and 1 more source)
- *A Love Supreme* – *My Favorite Things*: Coda: My Favorite Things was a popular success, but Coltrane is best remembered for A Love Supreme (and 3 more sources)
- *A Love Supreme* – *On the Corner*: Andy Beta: A Love Supreme is a canonical entry point to jazz, while On the Corner was written off by critics, players, and listeners
- *A Night at the Village Vanguard* – *Saxophone Colossus*: Eric Nisenson: Saxophone Colossus marks a key year in Sonny Rollins's career; A Night at the Village Vanguard, the following year, is more monumental
- *Birth of the Cool* – *Kind of Blue*: Dominic Martinez: Birth of the Cool and Kind of Blue mark a big musical leap by Miles Davis within a decade
- *Birth of the Cool* – *Out of the Cool*: Martin Johnson: Birth of the Cool is canonical, while Out of the Cool is overlooked but also of enormous importance
- *Bitches Brew* – *Free Jazz*: Daniel Felsenthal: Bitches Brew is in a far different vein from Free Jazz, though both used two bassists
- *Bitches Brew* – *Kind of Blue*: Alexander James Hallenbeck: Kind of Blue was created without post-production studio gimmickry, unlike Bitches Brew and later Davis albums (and 5 more sources)
- *Bitches Brew* – *My Favorite Things*: Joe Maita: Bitches Brew marks Miles Davis moving toward rock and the mainstream, while My Favorite Things shows Coltrane moving in the opposite direction
- *Bitches Brew* – *On the Corner*: Contributors to Wikimedia projects: Bitches Brew has a foreboding nature, while On the Corner has a primitive and funky undercurrent (and 3 more sources)
- *The Black Saint and the Sinner Lady* – *Mingus Ah Um*: Wikipedia: Mingus Ah Um is a seminal post-bop recording, while The Black Saint and the Sinner Lady is a progressive big band experiment
- *The Black Saint and the Sinner Lady* – *Pithecanthropus Erectus*: Scott Saul: The Black Saint and the Sinner Lady synthesizes two musical strains that Mingus had separated and pitted against each other in Pithecanthropus Erectus (and 1 more source)
- *Change of the Century* – *Free Jazz*: Charles Hersch: Change of the Century's liner notes describe soloist and group as separate, while Free Jazz strives for a polyphonic relationship between soloist and ensemble (and 3 more sources)
- *Change of the Century* – *Something Else!!!!*: Ethan Iverson: The horn interludes in Change of the Century are not heard on Something Else!!!! (and 1 more source)
- *Charles Mingus Presents Charles Mingus* – *Mingus Ah Um*: Stuart Broomer: Charles Mingus Presents Charles Mingus was recorded by Mingus's greatest small group, while Mingus Ah Um had already made his greatest statement as a composer (and 4 more sources)
- *Complete Communion* – *Free Jazz*: Ekkehard Jost: Free Jazz began negating tune-playing, while Complete Communion offered an alternative that negated that negation
- *Four for Trane* – *Giant Steps*: Robert Spencer: Moving immediately from Giant Steps to Four for Trane can produce a jarring effect
- *Free Jazz* – *Meditations*: John O'Gallagher: Meditations is set apart from Ornette Coleman’s earlier Free Jazz by characteristics of form and modal structure (and 1 more source)
- *Free Jazz* – *My Favorite Things*: Amiri Baraka: Free Jazz is set against My Favorite Things as music that change-ears will not admit is jazz
- *Free Jazz* – *Out to Lunch!*: Ted Gioia: Out to Lunch shows Dolphy half ready to make the leap, while his Free Jazz sideman date shows reluctance to leave structure and tradition behind
- *Free Jazz* – *The Shape of Jazz to Come*: Bob Blumenthal: The Shape of Jazz to Come is with his quartet, while Free Jazz is collective free improvisation (and 2 more sources)
- *Free Jazz* – *Something Else!!!!*: C. Michael Bailey: Something Else!!!! conservatively employed a standard bebop quintet, while Free Jazz came after Coleman's gradual reform from bebop (and 2 more sources)
- *Freedom Suite* – *Saxophone Colossus*: Martin Williams (M.W.): Freedom Suite is not as good as Saxophone Colossus or Way Out West (and 1 more source)
- *Freedom Suite* – *We Insist! Freedom Now Suite*: Ingrid Monson: Freedom Suite presents its politics with greater artistic distance than the more in-your-face approach of We Insist! Freedom Now Suite
- *Giant Steps* – *Interstellar Space*: Hank Shteamer: Giant Steps is among earlier Coltrane efforts in the jazz canon, while Interstellar Space later amassed a following and influenced many musicians (and 2 more sources)
- *Giant Steps* – *Kind of Blue*: Scott DeVeaux and Gary Giddins: Giant Steps may be seen as a rejoinder to the scalar concepts of Kind of Blue (and 11 more sources)
- *Giant Steps* – *Live at the Village Vanguard*: Thomas Andrew Babin: Giant Steps belongs to Coltrane’s vertical harmonic period, while Live! at the Village Vanguard belongs to his later modal linearity period
- *Giant Steps* – *Meditations*: Iain Anderson: Giant Steps is cited for Coltrane's pattern-based approach to chords and scales, while Meditations is cited for his outside work
- *Giant Steps* – *Milestones*: Jeff Bair: Milestones uses a sparse two-mode modal structure, in stark contrast to Giant Steps, which uses dense chord construction and major thirds cycles
- *Giant Steps* – *My Favorite Things*: Andy Beta: Coltrane made great leaps between Giant Steps and My Favorite Things (and 10 more sources)
- *In Greenwich Village* – *New Grass*: “Record3”: In Greenwich Village is live Impulse recordings, while New Grass is a missing studio recording
- *Intents and Purposes* – *Unit Structures*: Joseph Neff: Unit Structures was on CD by 1987, but Intents and Purposes languished until its 2010 CD reissue
- *Interstellar Space* – *Meditations*: Howard Mandel: Ali’s contributions are hard to distinguish from Jones’ on Meditations but readily apparent in Interstellar Space (and 2 more sources)
- *Interstellar Space* – *My Favorite Things*: Sacha O'Grady: Fans of My Favorite Things may struggle with Interstellar Space's seemingly random, multidirectional explorations
- *Jazz Advance* – *The World of Cecil Taylor*: Treble staff: The World of Cecil Taylor is more avant garde than Jazz Advance, marking Taylor's radical changes
- *Jazz Advance* – *Unit Structures*: John Fordham: Jazz Advance shows Taylor's roots in traditional jazz piano, but by 1966's Unit Structures this had changed
- *Jazz at Massey Hall* – *Pithecanthropus Erectus*: Bob Blumenthal: Jazz at Massey Hall was issued on Mingus's own small label, while Pithecanthropus Erectus was work for other labels that crystallized his revolutionary ideas
- *Jazz in Silhouette* – *Kind of Blue*: William Sites: Kind of Blue is an example of modal innovations, while Jazz in Silhouette by contrast gestures in many different directions at once
- *Kind of Blue* – *Milestones*: Samuel Barrett: Milestones is indebted to hard bop with fast speeds, angular phrases and driving rhythms, while Kind of Blue is more relaxed, spacious, even cool (and 3 more sources)
- *Kind of Blue* – *My Favorite Things*: Matt J. Popham: My Favorite Things is a startling omission, while Kind of Blue is one of the albums about which there is nothing left to say
- *Kind of Blue* – *On the Corner*: Colin Fleming: Kind of Blue is less likely to be suggested as a starting point, while On the Corner is where you may end up (and 1 more source)
- *Kind of Blue* – *The Shape of Jazz to Come*: Tosh: Kind of Blue established modal jazz while The Shape of Jazz to Come began free jazz, showing jazz evolving in multiple directions
- *Kind of Blue* – *Somethin’ Else*: Contributors to Wikimedia projects: Adderley appeared on Kind of Blue as a member of Miles Davis's sextet, then on his own album Somethin' Else (and 2 more sources)
- *Kind of Blue* – *Something Else!!!!*: Francis Davis: Kind of Blue introduced spaciousness by replacing chords with modes, but Coleman's Something Else made a cleaner break with convention
- *Kind of Blue* – *Time Out*: altrockchick: Time Out sold a million and charted high, while Kind of Blue eventually became the best-selling jazz album but never appeared on the Billboard 200
- *Levels and Degrees of Light* – *Song For*: Ekkehard Jost: Levels and Degrees of Light treats sounds as central, while Song For foregrounds the evolution of sound structures
- *Live at the Village Vanguard* – *Meditations*: Geoff Dyer: Meditations loses the listener after its first two pieces, while Live at the Village Vanguard has the quartet bringing a tune back from silence
- *Live at the Village Vanguard* – *My Favorite Things*: Scott Saul: Live at the Village Vanguard made the jazz community reflect on Coltrane’s changes, while My Favorite Things’ popularity had camouflaged them (and 1 more source)
- *Machine Gun* – *Spiritual Unity*: Michael H. Little: Albert Ayler’s Spiritual Unity is something one can sit through, while Machine Gun is a dare to check out
- *Maiden Voyage* – *Point of Departure*: Joseph Neff: Point of Departure lacks the fervent following inspired by other documents of its era, such as Maiden Voyage
- *Milestones* – *Somethin’ Else*: Richard Cook and Brian Morton: Adderley's cameo appearances on Milestones were outclassed by the leader's return favor on Somethin' Else
- *Mingus Ah Um* – *Pithecanthropus Erectus*: Graham Wood: Pithecanthropus Erectus was chosen over Mingus Ah-Um by a hair (and 1 more source)
- *Mingus Ah Um* – *We Insist! Freedom Now Suite*: Ingrid Monson: We Insist! Freedom Now Suite was issued with political content, while Mingus Ah Um had its “Fables of Faubus” lyrics nixed
- *New Grass* – *Spirits Rejoice*: Richard Koloda: Critics felt Ayler moved with unnerving swiftness from the torrential outpourings of Spirits Rejoice to the irredeemably banal R&Spirits Rejoice of New Grass
- *New Grass* – *Spiritual Unity*: Bob Blumenthal: Spiritual Unity is named among albums of Ayler's disruptive, eruptive vision, while New Grass is named as later love-beads and peace-sign banality
- *New Orbit* – *Pastoral Composure*: Tom Hull: New Orbit changes Pastoral Composure's trumpet player and slows the pace considerably (and 6 more sources)
- *Our Man in Jazz* – *Saxophone Colossus*: Aidan Levy: Sonny preferred Our Man in Jazz to Saxophone Colossus (and 1 more source)
- *Out to Lunch!* – *Point of Departure*: Blue Note Records: Out to Lunch was Dolphy's finale as leader, while Point of Departure was an Andrew Hill album with Dolphy as sideman (and 2 more sources)
- *The Shape of Jazz to Come* – *Something Else!!!!*: Francis Davis: Coleman's 1959 music truly represented Something Else, but whether it also forecast The Shape of Jazz to Come is problematical (and 5 more sources)
- *Spirits Rejoice* – *Spiritual Unity*: Contributors to Wikimedia projects: Spirits Rejoice has a much larger band than the sparse trio of the earlier Spiritual Unity (and 2 more sources)

### The links of the embeddings

115 embedding factors join records and 193 join tracks. In 38 connection(s) between records the embedding is the only aligned sound factor:

- *A Love Supreme* – *Four for Trane* (aligned 2.97): the drums parts sound alike to the embedding network: each is among the nearest 3 of the other
- *A Love Supreme* – *Meditations* (aligned 2.98): the drums parts sound alike to the embedding network: each is among the nearest 3 of the other; the two sound alike as a whole to the embedding network: each is among the nearest 3 of the other; the piano parts sound alike to the embedding network: each is among the nearest 3 of the other
- *A Love Supreme* – *Speak No Evil* (aligned 1.82): the horn parts sound alike to the embedding network: each is among the nearest 3 of the other
- *A Love Supreme* – *The Real McCoy* (aligned 1.60): the two sound alike as a whole to the embedding network: each is among the nearest 3 of the other; the piano parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Birth of the Cool* – *The Complete Savoy and Dial Studio Recordings* (aligned 1.06): the drums parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Brilliant Corners* – *Freedom Suite* (aligned 1.99): the horn parts sound alike to the embedding network: each is among the nearest 3 of the other; the two sound alike as a whole to the embedding network: each is among the nearest 3 of the other
- *Brilliant Corners* – *Genius of Modern Music, Volume 1* (aligned 1.30): the piano parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Brilliant Corners* – *Kind of Blue* (aligned 1.46): the two sound alike as a whole to the embedding network: each is among the nearest 3 of the other
- *Brilliant Corners* – *Thelonious Monk with John Coltrane* (aligned 2.03): the horn parts sound alike to the embedding network: each is among the nearest 3 of the other; the piano parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Charles Mingus Presents Charles Mingus* – *In Europe, Vol. 1* (aligned 1.74): the horn parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Complete Communion* – *Speak No Evil* (aligned 1.28): the drums parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Fire Music* – *Four for Trane* (aligned 2.89): the horn parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Fire Music* – *Out to Lunch!* (aligned 1.27): the two sound alike as a whole to the embedding network: each is among the nearest 3 of the other; the drums parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Free Jazz* – *Live at the Village Vanguard* (aligned 1.41): the drums parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Freedom Suite* – *Giant Steps* (aligned 1.39): the drums parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Freedom Suite* – *Saxophone Colossus* (aligned 2.48): the horn parts sound alike to the embedding network: each is among the nearest 3 of the other; the two sound alike as a whole to the embedding network: each is among the nearest 3 of the other
- *Giant Steps* – *Kind of Blue* (aligned 3.12): the two sound alike as a whole to the embedding network: each is among the nearest 3 of the other
- *Giant Steps* – *Live at the Village Vanguard* (aligned 2.27): the drums parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Giant Steps* – *My Favorite Things* (aligned 2.61): the horn parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Giant Steps* – *Thelonious Monk with John Coltrane* (aligned 1.42): the horn parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Horace Silver and the Jazz Messengers* – *Saxophone Colossus* (aligned 1.16): the horn parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Jazz at Massey Hall* – *The Complete Savoy and Dial Studio Recordings* (aligned 2.17): the horn parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Kind of Blue* – *Maiden Voyage* (aligned 1.05): the horn parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Let Freedom Ring* – *Point of Departure* (aligned 1.47): the piano parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Live at Birdland (or Crescent)* – *Meditations* (aligned 2.02): the horn parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Live at the Village Vanguard* – *My Favorite Things* (aligned 2.73): the piano parts sound alike to the embedding network: each is among the nearest 3 of the other; the horn parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Maiden Voyage* – *Point of Departure* (aligned 1.47): the drums parts sound alike to the embedding network: each is among the nearest 3 of the other; the horn parts sound alike to the embedding network: each is among the nearest 3 of the other; the two sound alike as a whole to the embedding network: each is among the nearest 3 of the other; the piano parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Maiden Voyage* – *Speak No Evil* (aligned 2.87): the drums parts sound alike to the embedding network: each is among the nearest 3 of the other; the two sound alike as a whole to the embedding network: each is among the nearest 3 of the other; the piano parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Meditations* – *The Real McCoy* (aligned 1.76): the piano parts sound alike to the embedding network: each is among the nearest 3 of the other
- *My Favorite Things* – *Pastoral Composure* (aligned 1.02): the two sound alike as a whole to the embedding network: each is among the nearest 3 of the other
- *Never No Lament (Blanton–Webster Band)* – *The Famous 1938 Carnegie Hall Jazz Concert* (aligned 1.12): the drums parts sound alike to the embedding network: each is among the nearest 3 of the other
- *O'Neal's Porch* – *Pastoral Composure* (aligned 2.06): the drums parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Our Man in Jazz* – *The Shape of Jazz to Come* (aligned 1.91): the horn parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Out to Lunch!* – *Unit Structures* (aligned 1.62): the drums parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Pithecanthropus Erectus* – *The Tatum Group Masterpieces* (aligned 0.99): the piano parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Point of Departure* – *Speak No Evil* (aligned 1.69): the two sound alike as a whole to the embedding network: each is among the nearest 3 of the other
- *Somethin’ Else* – *Thelonious Monk with John Coltrane* (aligned 1.43): the drums parts sound alike to the embedding network: each is among the nearest 3 of the other
- *The Complete Aladdin Recordings of Lester Young* – *The Complete Savoy and Dial Studio Recordings* (aligned 1.71): the drums parts sound alike to the embedding network: each is among the nearest 3 of the other; the two sound alike as a whole to the embedding network: each is among the nearest 3 of the other

### The marks of the session

A session marked 421 connections: 315 good, 53 obvious, 53 wrong. Each mark has a reason in `bench/connections/`. The page asks for 406 marks now; 105 of them have one.

| | Good | Obvious | Wrong | Not marked |
|---|---|---|---|---|
| records, aligned | 31 | 27 | 7 | 197 |
| records, oppositional | 15 | 3 | 6 | 80 |
| tracks, aligned | 4 | 3 | 0 | 13 |
| tracks, oppositional | 7 | 2 | 0 | 11 |

266 marked connections are no longer shown: 234 good, 7 obvious, 25 wrong.

What the session found wrong, by kind. A fault of one line is fixed in the line, so its connection can stay:

| Fault | Marks | Of them wrong | Connection still shown |
|---|---|---|---|
| the second layer is glossary terms that many records share | 31 | 30 | 21 |
| the heart of the story rests on the model's memory | 28 | 0 | 0 |
| the only strong reason is the date | 20 | 20 | 7 |
| the contrast is slow against fast, said several times | 15 | 8 | 8 |
| the story is about two musicians, or only about measures, more than about the two records | 12 | 0 | 0 |
| an embedding carries part of the sum | 9 | 7 | 4 |
| a line about a record that its own number contradicts | 8 | 0 | 8 |
| the ground is an era with no end | 7 | 7 | 6 |
| "modal" said of a track that only has few chord changes per beat | 7 | 2 | 3 |
| an opposition with no real common ground | 6 | 6 | 1 |
| a player on one track counted as a member | 4 | 3 | 2 |
| the model called a passage a contrast that is none | 3 | 3 | 3 |
| the ground is a list or a remark beside the point | 3 | 2 | 2 |
| a player named as the leader of a record that is not theirs | 3 | 0 | 2 |
| a memory sentence states who wrote or played what; true here, and the check cannot see it | 3 | 0 | 0 |
| an embedding is the only reason | 2 | 2 | 0 |
| the story is biography more than sound | 2 | 0 | 0 |
| a memory sentence is loose about where or when | 2 | 0 | 0 |
| a passage that is a table or a box, not a sentence | 1 | 0 | 1 |
| "lays out" said of a record with no bass | 1 | 0 | 1 |
| a measure that misreads the track | 1 | 1 | 1 |
| the real tie is the composer, which the store does not hold | 1 | 1 | 0 |
| the sources compare the records; the track is not what they mean | 1 | 1 | 0 |
| the story fits the other list better | 1 | 0 | 0 |

Marked wrong and still shown (28):

- *A Love Supreme* – *Spirits Rejoice* (aligned): Nine months and glossary terms. The legacy stop saw more here than the engine shows.
- *A Love Supreme* – *Spiritual Unity* (aligned): Five months and glossary terms.
- *The Black Saint and the Sinner Lady* – *Karma* (aligned): Same producer, glossary terms, an embedding.
- *The Black Saint and the Sinner Lady* – *Spirits Rejoice* (aligned): Glossary terms and embeddings.
- *Brilliant Corners* – *Giant Steps* (aligned): Chambers plays one track of Brilliant Corners; the rest is glossary terms and an embedding.
- *Brilliant Corners* – *Kind of Blue* (aligned): Chambers plays one track of Brilliant Corners; the rest is glossary terms and an embedding.
- *Brilliant Corners* – *Something Else!!!!* (aligned): Fifteen months, glossary terms, both fast.
- *Giant Steps* – *Something Else!!!!* (aligned): Fifteen months, glossary terms, both fast.
- *Jazz in Silhouette* – *The Shape of Jazz to Come* (aligned): Calendar.
- *Live at Birdland (or Crescent)* – *Out to Lunch!* (aligned): Same studio and year; glossary terms.
- *Live at Birdland (or Crescent)* – *Spiritual Unity* (aligned): Nine months and glossary terms.
- *Meditations* – *Urban Bushmen* (aligned): 15 years apart; era with no end, glossary terms.
- *New Orbit* – *Spirits Rejoice* (aligned): 35 years apart.
- *Pastoral Composure* – *Spirits Rejoice* (aligned): 35 years apart.
- *Point of Departure* – *Spiritual Unity* (aligned): Same year and one list.
- *Spirits Rejoice* – *Urban Bushmen* (aligned): 15 years apart; era with no end, glossary terms.
- “Part 3: Pursuance” (*A Love Supreme*) – “Everytime We Say Goodbye” (*My Favorite Things*) (aligned): A fast blues and a ballad; the bass line of the first is misread.
- *Giant Steps* – *Live at the Village Vanguard* (oppositional): The source says that one combines the other with the modal pieces. That likens them.
- *Interstellar Space* – *New Orbit* (oppositional): 33 years apart; the only ground is an era with no end.
- *Jazz Advance* – *Karma* (oppositional): The ground is glossary terms only.
- *Live at the Village Vanguard* – *Meditations* (oppositional): The words are about Meditations alone.
- *Meditations* – *New Orbit* (oppositional): 35 years apart; the ground is an era with no end and one term.
- *Out to Lunch!* – *Point of Departure* (oppositional): Leader on one, sideman on the other: no contrast.
- “Pannonica” (*Brilliant Corners*) – “3-06 Moon Over Cuba” (*Never No Lament (Blanton–Webster Band)*) (oppositional): 1956 against 1941 on two glossary terms.
- “Pannonica” (*Brilliant Corners*) – “the sphinx” (*Something Else!!!!*) (oppositional): Slow against fast on glossary terms.
- “Blue in Green” (*Kind of Blue*) – “chippie” (*Something Else!!!!*) (oppositional): A ballad against a fast tune, on glossary terms.
- “Blue in Green” (*Kind of Blue*) – “the sphinx” (*Something Else!!!!*) (oppositional): Slow against fast on one glossary term.
- “Goodbye Pork Pie Hat” (*Mingus Ah Um*) – “All Africa” (*We Insist! Freedom Now Suite*) (oppositional): Sparse against busy drums on a list as ground.

### The curated lists

101 of 101 records are curated: 592 kept connections (425 alike, 167 apart) on 443 pairs. 237 are no connection of the engine. 92 rest on memory alone, and 52 are pinned by a path. 379 of 1707 sentences rest on memory.

The session marked 180 of 592: 180 good, 0 obvious, 0 wrong.

| The session's reservation | Kept connections |
|---|---|
| the heart of the story rests on the model's memory | 21 |
| the story is about two musicians, or only about measures, more than about the two records | 9 |
| a memory sentence states who wrote or played what; true here, and the check cannot see it | 3 |
| a memory sentence is loose about where or when | 2 |
| the story is biography more than sound | 1 |

<!-- numbers: end -->
