# Connections review: are the connections worth showing?

The connection engine (`trane/v2/connect/`, trane-a91) computes the connections between records and between
tracks from the store. This file is its proof on the records that the store holds. `docs/architecture.md`, "The
connections", describes the engine. Run date of the first proof: 2026-12-17, on 37 records.

The numbers between the two markers are written by code: `uv run python -m trane.v2.connect.review report`.
Run it again after each change of a setting, and when the store holds 100 records. The words outside the markers
are written by hand.

## What the proof asks

1. Do the pairs of the 16 legacy stops (`content/pairings.yaml`) appear among the best connections?
2. For each record: the five best aligned and the five best oppositional connections, with their factors. Marco
   marks each one good, obvious or wrong. He reads; he does not listen.
3. What share of the connections does each mix of layers make?

Two more questions came from the pre-brief (2026-12-17):

4. What does the class of a model change? The engine runs with the classes and without them.
5. Are the links of the embeddings empty? An embedding factor has no words.

## How to mark

`uv run python -m trane.v2.connect.review serve --port <free port>` serves the page. It shows the connections of
question 2, and the strongest pairs of tracks as an optional part. A click saves the mark at once to
`data/v2/review/marks.json`. A pair that two records list is one mark. `review report` then writes the marks into
"The marks" below: by direction, by mix of layers and by strength, and the list of the ones marked wrong.

- **Good**: worth showing. The factors give a reason to go from one record to the other.
- **Obvious**: true, and no news: two records of one band from one year.
- **Wrong**: a factor is false, or the two have nothing to say to each other.

## What the numbers say

**1. The engine finds 5 of the 16 legacy stops.** Four pairs of records show as aligned and one as oppositional.
The other eleven are no connection, and a lower floor brings back only two or three ("Other floors"). The cause
is not a weight. It is what a legacy stop is:

- **A stop compares two moments; the engine compares two tracks or two records.** "Keeping time vs. pulse" sets
  70 s of a drum solo in "St. Thomas" against 65 s of "Ghosts". Over the whole track, "St. Thomas" is a steady
  calypso, and no measure puts the two tracks in opposite tails. No pair of tracks of a legacy stop has a
  connection of its own.
- **A stop joins records that share one thing only.** Seven of the eleven lost stops have factors on one layer
  or on none, mostly the critical one: stored quotes describe both records with the same rare terms. The rule
  says that a connection needs two layers. *Saxophone Colossus* and *Spiritual Unity* (three stops) share two
  terms and nothing else: no player, eight years apart, no far measure on the records. The other four lost
  stops have two weak layers, and their sum stays under the floor.
- **Two of them need a tune that the store cannot see.** "Perdido" is on two records, but *Never No Lament* has
  no MusicBrainz release, so its tracks have no work. "Cotton Tail" and "Wee" both stand on the chords of "I Got
  Rhythm". Three stored texts say so for "Cotton Tail"; the code finds no such sentence for "Wee".

So the engine and the legacy stops do different work. The engine finds neighbours and contrasts between records
that already have something in common. A legacy stop is a made juxtaposition around one idea. If the new version
must find such pairs too, it needs one of these, and each is a decision for Marco: a comparison of moments (the
curves of two tracks, window against window); a connection on one strong layer alone; or paths (`trane-a99`),
which are the made juxtapositions of the new version.

**2. The strongest aligned connections are the obvious ones**, as the brief said: the Coltrane records with each
other, the two Shipp records, the two Coleman records, the two Ayler records, *Out to Lunch!* with *Point of
Departure*. Four layers agree
there. The marks will say where "obvious" ends; the table "By strength" then gives a ceiling as well as a floor.

**3. The critical layer is in most connections.** The literature of these 37 records was harvested record by
record, so a stored text often names two of them. The mix of layers will move when the store holds records with
less literature.

**4. The class of a model changes little.** About a third of the lists of five change. The
22 contrasts between records are the useful part: each carries the words of its source ("it may be seen as a
rejoinder to the scalar concepts of Kind of Blue"). A class that only says "names" halves the weight of a
passage, and four weak connections fall under the floor. The whole run cost 0.12 USD.

**5. The embeddings: to be marked.** In 17 connections between records an embedding is the only aligned sound
factor. Some look right (*Out to Lunch!* and *Point of Departure*, made 25 days apart with the same drummer),
some look empty (*Jazz Advance* and *My Favorite Things*). The page shows them with the other factors. If the
marks say "wrong" for these, `settings.EMBED` goes down or the factor goes out.

## What is not built, or weak

- **Oppositional connections between records are few.** A record is the mean of its tracks, so its contrast is
  small; *A Love Supreme* has four unlike movements. Most contrasts live between tracks.
- **A pair of tracks has many oppositional connections.** Any low tail against any high tail is a contrast, on 14
  measures. The common ground and the floor hold the number down; the floor for tracks is high for that reason.
- **The historical layer is the date.** The store holds no style tag and no event tag (`trane-a93`).
- **The label makes no factor.** Six records carry a reissue label and four carry none.
- **The tune layer finds one pair by work id** ("Bemsha Swing"), and no contrafact pair. The code reads four
  contrafact sentences ("Cotton Tail" on "I Got Rhythm" in three texts, "Spotlite" on "Just You, Just Me" in
  one). The store holds no track of the older tune, and no second track on the same chords. The four records
  with no MusicBrainz release have no works.
- **282 stored texts have no row in `sources`**, so they cannot be evidence and are not read. The harvest job
  (`trane-a94`) will give them a row.
- **The featured track comes from a pack for three records only** (the writing bench). The others take the track
  with the most connections until the ingest pipeline builds their packs.
- **A measure says "a bass that holds one note" for a place in the library, not for a fact.** The words of a tail
  are relative: the lowest fifth of 323 tracks. They will move with the library.

<!-- numbers: start (written by `python -m trane.v2.connect.review report`) -->

The store holds 37 records and 323 tracks. The engine keeps 124 connections between records (of 666 pairs) and 891 between tracks.

| | Records | Tracks |
|---|---|---|
| Connections over the aligned floor (1.0; 1.8) | 108 | 530 |
| Connections over the oppositional floor (1.2; 2.4) | 28 | 426 |
| Factors on the social layer | 124 | 0 |
| Factors on the historical layer | 145 | 0 |
| Factors on the sound layer | 182 | 2349 |
| Factors on the critical layer | 193 | 5 |
| Factors on the tune layer | 1 | 1 |

A record shows 6 aligned connections at the middle (from 0 to 14) and 1 oppositional ones (from 0 to 8). 2 record(s) show none: *Play Monk*, *Hot Fives & Sevens*.

### The legacy stops

| Stop | Pair of records | Layers | Place in a list of five | Pair of tracks |
|---|---|---|---|---|
| time-vs-pulse | *Saxophone Colossus* – *Spiritual Unity*: no connection | – | – | none |
| theme-as-material | *Saxophone Colossus* – *Spiritual Unity*: no connection | – | – | none |
| who-holds-the-floor | *Saxophone Colossus* – *Spiritual Unity*: no connection | – | – | none |
| room-without-piano | *Brilliant Corners* – *Reflections: Steve Lacy Plays Thelonious Monk*: aligned 0.82, oppositional 1.29 | critical, historical, sound | oppositional 7 of 7 for *Brilliant Corners*; oppositional 1 of 2 for *Reflections: Steve Lacy Plays Thelonious Monk* | none |
| two-altos-at-the-bridge | *Jazz at Massey Hall* – *Something Else!!!!*: no connection | – | – | none |
| who-takes-the-rhythm-bridge | *Never No Lament (Blanton–Webster Band)* – *Jazz at Massey Hall*: no connection | – | – | none |
| perdido-last-bridge | *Never No Lament (Blanton–Webster Band)* – *Jazz at Massey Hall*: no connection | – | – | none |
| drums-over-one-ground | *Never No Lament (Blanton–Webster Band)* – *Jazz in Silhouette*: no connection | – | – | none |
| floor-under-the-soloist | *Kind of Blue* – *Journey in Satchidananda*: no connection | – | – | none |
| two-beats-or-none | *Giant Steps* – *The Shape of Jazz to Come*: aligned 1.93, oppositional 0.0 | critical, historical, sound | aligned 6 of 14 for *Giant Steps*; aligned 2 of 7 for *The Shape of Jazz to Come* | none |
| who-keeps-the-form | *Live at the Village Vanguard* – *Out to Lunch!*: aligned 1.52, oppositional 0.0 | critical, historical, social | aligned 9 of 10 for *Live at the Village Vanguard*; aligned 3 of 6 for *Out to Lunch!* | none |
| when-the-bass-stops | *Mingus Ah Um* – *The Black Saint and the Sinner Lady*: aligned 1.72, oppositional 0.0 | critical, social | aligned 1 of 7 for *The Black Saint and the Sinner Lady*; aligned 3 of 6 for *Mingus Ah Um* | none |
| everyone-at-once | *Hot Fives & Sevens* – *Urban Bushmen*: no connection | – | – | none |
| one-horn-one-song | *Body and Soul* – *In Europe, Vol. 1*: no connection | – | – | none |
| leave-the-vamp | *My Favorite Things* – *Karma*: no connection | – | – | none |
| simple-tune-as-prayer | *A Love Supreme* – *Spirits Rejoice*: aligned 1.4, oppositional 0.0 | critical, historical | aligned 10 of 13 for *A Love Supreme*; aligned 4 of 8 for *Spirits Rejoice* | none |

5 of 16 pairs of records stand among the five best of one of their two records; 5 of 16 pass a floor; 0 of 16 pairs of tracks have a connection of their own.

### Other floors

The floor is a setting. This table shows what each floor keeps, with the same rules. The floor in use is in bold.

| | Floor | Connections | The most on one record or track | Legacy pairs kept |
|---|---|---|---|---|
| records, aligned | 0.6 | 201 | 19 | 7 of 13 |
| records, aligned | 0.8 | 146 | 16 | 5 of 13 |
| records, aligned | **1.0** | 108 | 14 | 4 of 13 |
| records, aligned | 1.2 | 86 | 13 | 4 of 13 |
| records, aligned | 1.5 | 58 | 9 | 3 of 13 |
| records, oppositional | 0.8 | 41 | 13 | 1 of 13 |
| records, oppositional | 1.0 | 35 | 10 | 1 of 13 |
| records, oppositional | **1.2** | 28 | 8 | 1 of 13 |
| records, oppositional | 1.5 | 13 | 5 | 0 of 13 |
| tracks, aligned | 1.5 | 883 | 49 | 0 of 15 |
| tracks, aligned | **1.8** | 530 | 33 | 0 of 15 |
| tracks, aligned | 2.1 | 384 | 24 | 0 of 15 |
| tracks, oppositional | 1.8 | 1447 | 72 | 2 of 15 |
| tracks, oppositional | 2.0 | 1121 | 64 | 0 of 15 |
| tracks, oppositional | **2.4** | 442 | 42 | 0 of 15 |
| tracks, oppositional | 2.8 | 103 | 16 | 0 of 15 |

### The mix of layers

Between records:

| Layers | Connections | Share |
|---|---|---|
| critical + historical + sound | 31 | 25% |
| critical + historical + social + sound | 28 | 23% |
| critical + social + sound | 15 | 12% |
| historical + sound | 10 | 8% |
| critical + social | 9 | 7% |
| critical + historical | 9 | 7% |
| critical + historical + social | 8 | 6% |
| critical + sound | 6 | 5% |
| historical + social + sound | 3 | 2% |
| historical + social | 2 | 2% |
| social + sound | 2 | 2% |
| critical + historical + tune | 1 | 1% |

Between tracks:

| Layers | Connections | Share |
|---|---|---|
| critical + historical + social + sound | 286 | 32% |
| critical + historical + sound | 217 | 24% |
| critical + social + sound | 151 | 17% |
| critical + sound | 120 | 13% |
| historical + sound | 88 | 10% |
| historical + social + sound | 21 | 2% |
| social + sound | 7 | 1% |
| critical + historical + tune | 1 | 0% |

### With and without the classes of the model

The classes in the store: 47 contrasts, 59 likens, 216 names.

| | With no class | With the classes |
|---|---|---|
| Connections between records | 128 | 124 |
| Connections between tracks | 923 | 891 |
| Aligned critical factors between records | 179 | 171 |
| Contrast factors between records | 0 | 22 |

Of the lists of five (one per record and direction), 41 are the same in both runs and 18 differ. 4 connection(s) between records exist only with no class, 0 only with the classes.

The contrasts that the model found, each with the words of its source:

- *A Love Supreme* – *Giant Steps*: Bill Milkowski sets the two against each other: “way harder to play than more complex Coltrane tunes like ‘Giant Steps’”
- *A Love Supreme* – *Interstellar Space*: Hank Shteamer sets the two against each other: “A Love Supreme have taken their rightful places in the jazz canon. But in the half-century since it was recorded, Interstellar Space”
- *A Love Supreme* – *Kind of Blue*: Ben Ratliff and Ashley Kahn set the two against each other: “This is not to say that all modal music had the same impact as A Love Supreme. (Kind of Blue,”
- *A Love Supreme* – *Meditations*: Howard Mandel sets the two against each other: “the more tempestuous long-form follow-up to A Love Supreme”
- *A Love Supreme* – *Point of Departure*: Joseph Neff sets the two against each other: “yet it lacks the fervent following inspired by other documents of its era such as John Coltrane’s A Love Supreme”
- *Freedom Suite* – *Saxophone Colossus*: Martin Williams (M.W.) and Hans-Jürgen Schaal set the two against each other: “It is not as good as either of those sets.”
- *Freedom Suite* – *We Insist! Freedom Now Suite*: Ingrid Monson sets the two against each other: “politics of the Freedom Suite with greater artistic distance than the more “in your face” approach of Candid Records”
- *Giant Steps* – *Interstellar Space*: Hank Shteamer and Stuart Nicholson set the two against each other: “have taken their rightful places in the jazz canon. But in the half-century since it was recorded, Interstellar Space has steadily amassed a following”
- *Giant Steps* – *Kind of Blue*: Scott DeVeaux and Gary Giddins, Stuart Nicholson and Bob Blumenthal set the two against each other: “it may be seen as a rejoinder to the scalar concepts of Kind of Blue.”
- *Giant Steps* – *Live at Birdland (or Crescent)*: J. F. Grandchamps sets the two against each other: “While the 1959 recordings are not political albums, they provide the creative foundation that Coltrane would later use for more socially-oriented music”
- *Giant Steps* – *Live at the Village Vanguard*: Thomas Andrew Babin sets the two against each other: “flowered through Giant Steps (1960) ... A second period of “modal linearity” ... Live! at the Village Vanguard (1962)”
- *Giant Steps* – *Meditations*: Iain Anderson sets the two against each other: “emphasized his pattern-based approach to chords and scales (such as ‘‘Giant Steps’’ and ‘‘Impressions’’) rather than his ‘‘outside’’ work (on the albums Ascension and Meditations”
- *Giant Steps* – *My Favorite Things*: Markiquis Jabbar McKnight sets the two against each other: “If Coltrane had been self-critical about “Giant Steps,” he was giddy about ‘My Favorite Things.””
- *Interstellar Space* – *Meditations*: Howard Mandel, Ashley Kahn and DBW (warr.org) set the two against each other: “hard to distinguish Ali’s contributions from Jones’ on Meditations, his fast hands, fine touch and collaborative sensitivity to Trane are readily apparent in Interstellar Space”
- *Kind of Blue* – *The Shape of Jazz to Come*: Wikipedia and Francis Davis set the two against each other: “Though Davis and Coleman both offered alternatives to the rigid rules of bebop, Davis would never reconcile himself to Coleman's free jazz innovations”
- *Kind of Blue* – *Something Else!!!!*: Francis Davis sets the two against each other: “But it was Coleman who was making the cleanest break with convention”
- *Live at the Village Vanguard* – *Meditations*: Geoff Dyer sets the two against each other: “it still loses me after the first two pieces, “Love” and “Compassion.” Numerous times in the past the quartet had brought a tune back”
- *Live at the Village Vanguard* – *My Favorite Things*: Ben Ratliff sets the two against each other: ““My Favorite Things,” Coltrane’s hit, would not be heard on Live at the Village Vanguard”
- *New Orbit* – *Pastoral Composure*: Tom Hull and Phil Freeman set the two against each other: “The only personel change from Pastoral Composure is a new trumpet player -- Wadada Leo Smith replaces Roy Campbell -- but the pace slows down considerably.”
- *Our Man in Jazz* – *Saxophone Colossus*: Aidan Levy sets the two against each other: “preferred Our Man in Jazz to The Bridge, What’s New, and even Saxophone Colossus”
- *The Shape of Jazz to Come* – *Something Else!!!!*: A. D. Amorosi and Ethan Iverson set the two against each other: “Not the innovative, harmolodic, alto saxophone–playing composer of the future, free-form The Shape of Jazz to Come. Not the blues-honking lounge musician”
- *Spirits Rejoice* – *Spiritual Unity*: Jack Cooke, Kenny Dorham, Bill Mathieu and 3 more set the two against each other: “le climat de Spiritual Unity apparait curieusement plus abstrait”

### The links of the embeddings

60 embedding factors join records and 155 join tracks. In 17 connection(s) between records the embedding is the only aligned sound factor:

- *Body and Soul* – *Never No Lament (Blanton–Webster Band)* (aligned 1.37): the horn parts sound alike to the embedding network: each is among the nearest 3 of the other; the drums parts sound alike to the embedding network: each is among the nearest 3 of the other; the piano parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Brilliant Corners* – *Saxophone Colossus* (aligned 2.80): the horn parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Brilliant Corners* – *Something Else!!!!* (aligned 1.16): the horn parts sound alike to the embedding network: each is among the nearest 3 of the other
- *In Europe, Vol. 1* – *Live at the Village Vanguard* (aligned 2.12): the two sound alike as a whole to the embedding network: each is among the nearest 3 of the other
- *Giant Steps* – *Kind of Blue* (aligned 3.42): the two sound alike as a whole to the embedding network: each is among the nearest 3 of the other; the piano parts sound alike to the embedding network: each is among the nearest 3 of the other; the drums parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Giant Steps* – *Live at the Village Vanguard* (aligned 2.29): the drums parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Jazz Advance* – *My Favorite Things* (aligned 0.77): the two sound alike as a whole to the embedding network: each is among the nearest 3 of the other
- *Jazz at Massey Hall* – *We Insist! Freedom Now Suite* (aligned 1.41): the two sound alike as a whole to the embedding network: each is among the nearest 3 of the other
- *Jazz in Silhouette* – *Mingus Ah Um* (aligned 1.57): the horn parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Let Freedom Ring* – *Spiritual Unity* (aligned 0.40): the drums parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Live at Birdland (or Crescent)* – *Meditations* (aligned 2.21): the horn parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Live at Birdland (or Crescent)* – *Reflections: Steve Lacy Plays Thelonious Monk* (aligned 0.77): the drums parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Live at the Village Vanguard* – *My Favorite Things* (aligned 2.99): the piano parts sound alike to the embedding network: each is among the nearest 3 of the other; the horn parts sound alike to the embedding network: each is among the nearest 3 of the other
- *My Favorite Things* – *Pastoral Composure* (aligned 1.32): the two sound alike as a whole to the embedding network: each is among the nearest 3 of the other
- *Our Man in Jazz* – *The Shape of Jazz to Come* (aligned 1.82): the two sound alike as a whole to the embedding network: each is among the nearest 3 of the other; the horn parts sound alike to the embedding network: each is among the nearest 3 of the other
- *Our Man in Jazz* – *Something Else!!!!* (aligned 1.72): the horn parts sound alike to the embedding network: each is among the nearest 3 of the other; the two sound alike as a whole to the embedding network: each is among the nearest 3 of the other
- *Out to Lunch!* – *Point of Departure* (aligned 3.34): the drums parts sound alike to the embedding network: each is among the nearest 3 of the other

### The marks

The page asks for 160 marks. 0 are given.

<!-- numbers: end -->
