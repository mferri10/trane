# Connections review: are the connections worth showing?

The connection engine (`trane/v2/connect/`, trane-a91) computes the connections between records and between
tracks from the store. This file is its proof on the records that the store holds. `docs/architecture.md`, "The
connections", describes the engine. Run date: 2026-12-17, on 37 records, in two rounds.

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

**The class of a model.** Its useful part is the contrasts: 15 between records, each with the words of its source.
A class that only says "names" halves the weight of a passage, and six weak connections fall under the floor. The
session marked two of the contrasts as none (a leader and a sideman; a remark about one record). Three runs of the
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

<!-- numbers: start (written by `python -m trane.v2.connect.review report`) -->

The store holds 37 records and 323 tracks. The engine keeps 85 connections between records (of 666 pairs) and 551 between tracks.

| | Records | Tracks |
|---|---|---|
| Connections that show aligned (floor 0.9; 1.8) | 84 | 388 |
| Connections that show oppositional (floor 1.2; 2.4) | 20 | 211 |
| Of these: the tunes alone carry it (a tune layer of 0.8 or more; one layer, or under the floor) | 2 | – |
| Of all connections: one person leads both records | 27 | 194 |
| Factors on the social layer | 116 | 0 |
| Factors on the historical layer | 60 | 0 |
| Factors on the sound layer | 94 | 1489 |
| Factors on the critical layer | 127 | 5 |
| Factors on the tune layer | 5 | 1 |

A record shows 4 aligned connections at the middle (from 0 to 13) and 1 oppositional ones (from 0 to 6). 4 record(s) show none: *Body and Soul*, *Hot Fives & Sevens*, *Never No Lament (Blanton–Webster Band)*, *Urban Bushmen*.

### The legacy stops

| Stop | Pair of records | Layers | Place in a list of five | Pair of tracks |
|---|---|---|---|---|
| time-vs-pulse | *Saxophone Colossus* – *Spiritual Unity*: no connection | – | – | none |
| theme-as-material | *Saxophone Colossus* – *Spiritual Unity*: no connection | – | – | none |
| who-holds-the-floor | *Saxophone Colossus* – *Spiritual Unity*: no connection | – | – | none |
| room-without-piano | *Brilliant Corners* – *Reflections: Steve Lacy Plays Thelonious Monk*: aligned 1.4, oppositional 0.0 | critical, historical, tune | aligned 4 of 8 for *Brilliant Corners*; aligned 1 of 4 for *Reflections: Steve Lacy Plays Thelonious Monk* | none |
| two-altos-at-the-bridge | *Jazz at Massey Hall* – *Something Else!!!!*: no connection | – | – | none |
| who-takes-the-rhythm-bridge | *Never No Lament (Blanton–Webster Band)* – *Jazz at Massey Hall*: no connection | – | – | none |
| perdido-last-bridge | *Never No Lament (Blanton–Webster Band)* – *Jazz at Massey Hall*: no connection | – | – | none |
| drums-over-one-ground | *Never No Lament (Blanton–Webster Band)* – *Jazz in Silhouette*: no connection | – | – | none |
| floor-under-the-soloist | *Kind of Blue* – *Journey in Satchidananda*: no connection | – | – | none |
| two-beats-or-none | *Giant Steps* – *The Shape of Jazz to Come*: aligned 1.75, oppositional 0.0 | critical, historical, sound | aligned 6 of 12 for *Giant Steps*; aligned 2 of 6 for *The Shape of Jazz to Come* | none |
| who-keeps-the-form | *Live at the Village Vanguard* – *Out to Lunch!*: aligned 0.93, oppositional 0.0 | critical, historical, social | aligned 9 of 10 for *Live at the Village Vanguard*; aligned 5 of 5 for *Out to Lunch!* | none |
| when-the-bass-stops | *Mingus Ah Um* – *The Black Saint and the Sinner Lady*: aligned 1.72, oppositional 0.0 | critical, social | aligned 1 of 4 for *The Black Saint and the Sinner Lady*; aligned 2 of 5 for *Mingus Ah Um* | none |
| everyone-at-once | *Hot Fives & Sevens* – *Urban Bushmen*: no connection | – | – | none |
| one-horn-one-song | *Body and Soul* – *In Europe, Vol. 1*: no connection | – | – | none |
| leave-the-vamp | *My Favorite Things* – *Karma*: no connection | – | – | none |
| simple-tune-as-prayer | *A Love Supreme* – *Spirits Rejoice*: aligned 1.19, oppositional 0.0 | critical, historical | aligned 12 of 13 for *A Love Supreme*; aligned 3 of 5 for *Spirits Rejoice* | none |

5 of 16 pairs of records stand among the five best of one of their two records; 5 of 16 pass a floor; 0 of 16 pairs of tracks have a connection of their own.

### Other floors

The floor is a setting. This table shows what each floor keeps, with the same rules. The floor in use is in bold.

| | Floor | Connections | The most on one record or track | Legacy pairs kept |
|---|---|---|---|---|
| records, aligned | 0.6 | 104 | 14 | 6 of 13 |
| records, aligned | 0.8 | 90 | 14 | 6 of 13 |
| records, aligned | 1.0 | 75 | 13 | 4 of 13 |
| records, aligned | 1.2 | 65 | 11 | 3 of 13 |
| records, aligned | 1.5 | 47 | 8 | 3 of 13 |
| records, oppositional | 0.8 | 25 | 6 | 0 of 13 |
| records, oppositional | 1.0 | 23 | 6 | 0 of 13 |
| records, oppositional | **1.2** | 20 | 6 | 0 of 13 |
| records, oppositional | 1.5 | 18 | 6 | 0 of 13 |
| tracks, aligned | 1.5 | 636 | 41 | 0 of 15 |
| tracks, aligned | **1.8** | 388 | 26 | 0 of 15 |
| tracks, aligned | 2.1 | 254 | 19 | 0 of 15 |
| tracks, oppositional | 1.8 | 709 | 47 | 2 of 15 |
| tracks, oppositional | 2.0 | 567 | 40 | 0 of 15 |
| tracks, oppositional | **2.4** | 221 | 21 | 0 of 15 |
| tracks, oppositional | 2.8 | 61 | 13 | 0 of 15 |

### The mix of layers

Between records:

| Layers | Connections | Share |
|---|---|---|
| critical + historical + social + sound | 21 | 25% |
| critical + social + sound | 14 | 16% |
| critical + social | 11 | 13% |
| critical + historical + social | 8 | 9% |
| critical + historical + sound | 8 | 9% |
| critical + historical | 6 | 7% |
| historical + sound | 6 | 7% |
| historical + social | 4 | 5% |
| tune | 2 | 2% |
| historical + social + sound | 2 | 2% |
| historical + tune | 1 | 1% |
| critical + historical + tune | 1 | 1% |
| critical + sound | 1 | 1% |

Between tracks:

| Layers | Connections | Share |
|---|---|---|
| critical + historical + social + sound | 204 | 37% |
| critical + social + sound | 124 | 23% |
| critical + historical + sound | 89 | 16% |
| critical + sound | 58 | 11% |
| historical + sound | 35 | 6% |
| historical + social + sound | 25 | 5% |
| social + sound | 15 | 3% |
| critical + historical + tune | 1 | 0% |

### With and without the classes of the model

The classes in the store: 38 contrasts, 58 likens, 219 names.

| | With no class | With the classes |
|---|---|---|
| Connections between records | 89 | 85 |
| Connections between tracks | 594 | 551 |
| Aligned critical factors between records | 117 | 111 |
| Contrast factors between records | 0 | 16 |

Of the lists of five (one per record and direction), 24 are the same in both runs and 29 differ. 4 connection(s) between records exist only with no class, 0 only with the classes.

The contrasts that the model found, each with the words of its source:

- *A Love Supreme* – *Giant Steps*: Bill Milkowski sets the two against each other: “way harder to play than more complex Coltrane tunes like ‘Giant Steps’”
- *A Love Supreme* – *Kind of Blue*: Ashley Kahn sets the two against each other: “A Love Supreme is not Kind of Blue , neither in style nor in effect.”
- *A Love Supreme* – *Point of Departure*: Joseph Neff sets the two against each other: “lacks the fervent following inspired by other documents of its era such as John Coltrane’s A Love Supreme”
- *Freedom Suite* – *Saxophone Colossus*: Martin Williams (M.W.) and Hans-Jürgen Schaal set the two against each other: “It is not as good as either of those sets.”
- *Freedom Suite* – *We Insist! Freedom Now Suite*: Ingrid Monson sets the two against each other: “present the politics of the Freedom Suite with greater artistic distance than the more “in your face” approach of Candid Records”
- *Giant Steps* – *Interstellar Space*: Stuart Nicholson sets the two against each other: “cyclical song forms such as ‘Giant Steps’ ... to the freedom and abstraction ... Interstellar Space”
- *Giant Steps* – *Kind of Blue*: Scott DeVeaux and Gary Giddins, Stuart Nicholson and Bob Blumenthal set the two against each other: “it may be seen as a rejoinder to the scalar concepts of Kind of Blue.”
- *Giant Steps* – *Meditations*: Iain Anderson sets the two against each other: “emphasized his pattern-based approach to chords and scales (such as ‘‘Giant Steps’’ and ‘‘Impressions’’) rather than his ‘‘outside’’ work (on the albums Ascension and Meditations”
- *Giant Steps* – *My Favorite Things*: Markiquis Jabbar McKnight sets the two against each other: “If Coltrane had been self-critical about “Giant Steps,” he was giddy about ‘My Favorite Things.””
- *Interstellar Space* – *Meditations*: Howard Mandel, Ashley Kahn and DBW (warr.org) set the two against each other: “hard to distinguish Ali’s contributions from Jones’ on Meditations, his fast hands, fine touch and collaborative sensitivity to Trane are readily apparent in Interstellar Space”
- *Kind of Blue* – *The Shape of Jazz to Come*: Wikipedia sets the two against each other: “Davis would never reconcile himself to Coleman's free jazz innovations”
- *Live at the Village Vanguard* – *Meditations*: Geoff Dyer sets the two against each other: “it still loses me after the first two pieces... Numerous times in the past the quartet had brought a tune back from the silence”
- *New Orbit* – *Pastoral Composure*: Tom Hull and Phil Freeman set the two against each other: “The only personel change from Pastoral Composure is a new trumpet player ... but the pace slows down considerably”
- *Our Man in Jazz* – *Saxophone Colossus*: Aidan Levy sets the two against each other: “preferred Our Man in Jazz to The Bridge, What’s New, and even Saxophone Colossus”
- *Out to Lunch!* – *Point of Departure*: Blue Note Records sets the two against each other: “sideman on Andrew Hill’s Point of Departure on Blue Note, Out to Lunch, comprising five Dolphy compositions, proved to be his finale as a leader”
- *The Shape of Jazz to Come* – *Something Else!!!!*: A. D. Amorosi and Ethan Iverson set the two against each other: “Not the innovative, harmolodic, alto saxophone–playing composer of the future, free-form The Shape of Jazz to Come. Not the blues-honking lounge musician”

### The links of the embeddings

46 embedding factors join records and 100 join tracks. In 20 connection(s) between records the embedding is the only aligned sound factor:

- *A Love Supreme* – *Giant Steps* (aligned 2.17): the horn parts sound alike to the embedding network: each is among the nearest 3 of the other
- *A Love Supreme* – *Live at Birdland (or Crescent)* (aligned 2.12): the drums parts sound alike to the embedding network: each is among the nearest 3 of the other; the horn parts sound alike to the embedding network: each is among the nearest 3 of the other
- *A Love Supreme* – *Meditations* (aligned 2.97): the drums parts sound alike to the embedding network: each is among the nearest 3 of the other; the two sound alike as a whole to the embedding network: each is among the nearest 3 of the other; the piano parts sound alike to the embedding network: each is among the nearest 3 of the other
- *A Love Supreme* – *Point of Departure* (aligned 1.01): the two sound alike as a whole to the embedding network: each is among the nearest 3 of the other
- *Brilliant Corners* – *Freedom Suite* (aligned 1.99): the horn parts sound alike to the embedding network: each is among the nearest 3 of the other; the two sound alike as a whole to the embedding network: each is among the nearest 3 of the other
- *Brilliant Corners* – *Kind of Blue* (aligned 1.24): the two sound alike as a whole to the embedding network: each is among the nearest 3 of the other
- *Brilliant Corners* – *Saxophone Colossus* (aligned 2.53): the horn parts sound alike to the embedding network: each is among the nearest 3 of the other
- *In Europe, Vol. 1* – *Live at the Village Vanguard* (aligned 1.70): the two sound alike as a whole to the embedding network: each is among the nearest 3 of the other
- *Giant Steps* – *Kind of Blue* (aligned 3.19): the two sound alike as a whole to the embedding network: each is among the nearest 3 of the other; the piano parts sound alike to the embedding network: each is among the nearest 3 of the other; the drums parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Giant Steps* – *Live at the Village Vanguard* (aligned 1.88): the drums parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Giant Steps* – *My Favorite Things* (aligned 2.70): the horn parts sound alike to the embedding network: each is among the nearest 3 of the other; the two sound alike as a whole to the embedding network: each is among the nearest 3 of the other
- *Jazz at Massey Hall* – *We Insist! Freedom Now Suite* (aligned 1.27): the two sound alike as a whole to the embedding network: each is among the nearest 3 of the other
- *Journey in Satchidananda* – *Karma* (aligned 1.68): the horn parts sound alike to the embedding network: each is among the nearest 3 of the other; the two sound alike as a whole to the embedding network: each is among the nearest 3 of the other; the drums parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Kind of Blue* – *My Favorite Things* (aligned 2.18): the drums parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Live at Birdland (or Crescent)* – *Meditations* (aligned 1.86): the horn parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Live at the Village Vanguard* – *My Favorite Things* (aligned 2.79): the piano parts sound alike to the embedding network: each is among the nearest 3 of the other; the horn parts sound alike to the embedding network: each is among the nearest 3 of the other
- *My Favorite Things* – *Pastoral Composure* (aligned 0.95): the two sound alike as a whole to the embedding network: each is among the nearest 3 of the other
- *Our Man in Jazz* – *The Shape of Jazz to Come* (aligned 1.50): the two sound alike as a whole to the embedding network: each is among the nearest 3 of the other; the horn parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Our Man in Jazz* – *Something Else!!!!* (aligned 1.34): the horn parts sound alike to the embedding network: each is among the nearest 3 of the other; the two sound alike as a whole to the embedding network: each is among the nearest 3 of the other
- *Out to Lunch!* – *Point of Departure* (aligned 3.09): the drums parts sound alike to the embedding network: each is among the nearest 3 of the other

### The marks of the session

A session marked 196 connections: 90 good, 53 obvious, 53 wrong. Each mark has a reason in `bench/connections/`. The page asks for 137 marks now; 134 of them have one.

| | Good | Obvious | Wrong | Not marked |
|---|---|---|---|---|
| records, aligned | 36 | 32 | 7 | 2 |
| records, oppositional | 12 | 2 | 5 | 1 |
| tracks, aligned | 13 | 6 | 1 | 0 |
| tracks, oppositional | 14 | 3 | 3 | 0 |

51 marked connections are no longer shown: 11 good, 5 obvious, 35 wrong.

What the session found wrong, by kind. A fault of one line is fixed in the line, so its connection can stay:

| Fault | Marks | Of them wrong | Connection still shown |
|---|---|---|---|
| the second layer is glossary terms that many records share | 31 | 30 | 10 |
| the only strong reason is the date | 20 | 20 | 4 |
| the contrast is slow against fast, said several times | 15 | 8 | 9 |
| an embedding carries part of the sum | 9 | 7 | 4 |
| a line about a record that its own number contradicts | 8 | 0 | 8 |
| the ground is an era with no end | 7 | 7 | 1 |
| "modal" said of a track that only has few chord changes per beat | 7 | 2 | 3 |
| an opposition with no real common ground | 6 | 6 | 1 |
| a player on one track counted as a member | 4 | 3 | 3 |
| the model called a passage a contrast that is none | 3 | 3 | 2 |
| the ground is a list or a remark beside the point | 3 | 2 | 2 |
| a player named as the leader of a record that is not theirs | 3 | 0 | 2 |
| an embedding is the only reason | 2 | 2 | 0 |
| a passage that is a table or a box, not a sentence | 1 | 0 | 1 |
| "lays out" said of a record with no bass | 1 | 0 | 1 |
| a measure that misreads the track | 1 | 1 | 1 |
| the real tie is the composer, which the store does not hold | 1 | 1 | 0 |
| the sources compare the records; the track is not what they mean | 1 | 1 | 0 |

Marked wrong and still shown (18):

- *A Love Supreme* – *Point of Departure* (aligned): Same year, an embedding, a remark on sales.
- *A Love Supreme* – *Spirits Rejoice* (aligned): Nine months and glossary terms. The legacy stop saw more here than the engine shows.
- *A Love Supreme* – *Spiritual Unity* (aligned): Five months and glossary terms.
- *The Black Saint and the Sinner Lady* – *Spirits Rejoice* (aligned): Glossary terms and embeddings.
- *Brilliant Corners* – *Giant Steps* (aligned): Chambers plays one track of Brilliant Corners; the rest is glossary terms and an embedding.
- *Brilliant Corners* – *Kind of Blue* (aligned): Chambers plays one track of Brilliant Corners; the rest is glossary terms and an embedding.
- *Freedom Suite* – *Jazz Advance* (aligned): Seventeen months and a bass measure.
- *Giant Steps* – *Something Else!!!!* (aligned): Fifteen months, glossary terms, both fast.
- “Part 3: Pursuance” (*A Love Supreme*) – “Everytime We Say Goodbye” (*My Favorite Things*) (aligned): A fast blues and a ballad; the bass line of the first is misread.
- *Brilliant Corners* – *Giant Steps* (oppositional): A slow record against a fast one, on a ground of one guest and glossary terms.
- *Interstellar Space* – *New Orbit* (oppositional): 33 years apart; the only ground is an era with no end.
- *Karma* – *Live at the Village Vanguard* (oppositional): The source likens the two; the engine shows a piano contrast.
- *Live at the Village Vanguard* – *Meditations* (oppositional): The words are about Meditations alone.
- *Out to Lunch!* – *Point of Departure* (oppositional): Leader on one, sideman on the other: no contrast.
- “Part 1: Acknowledgement” (*A Love Supreme*) – “Refuge” (*Point of Departure*) (oppositional): Drum strokes per beat, and a remark on sales as ground.
- “Pannonica” (*Brilliant Corners*) – “3-06 Moon Over Cuba” (*Never No Lament (Blanton–Webster Band)*) (oppositional): 1956 against 1941 on two glossary terms.
- “Pannonica” (*Brilliant Corners*) – “the sphinx” (*Something Else!!!!*) (oppositional): Slow against fast on glossary terms.
- “Blue in Green” (*Kind of Blue*) – “the sphinx” (*Something Else!!!!*) (oppositional): Slow against fast on one glossary term.

<!-- numbers: end -->
