# The harvest measurement (trane-a94)

`uv run python -m trane.v2.harvest measure meditations out-to-lunch ahmed-play-monk --scratch DIR` ran the harvest job on
copies of the store, the library and the Ask index. Nothing stayed live (Marco, pre-brief of trane-a94). The records are
the three of the writing bench: heavy, medium and thin literature.

Each round holds `measure.json` (the comparison with the hand-made harvest) and one report per record (the queries,
the counts, the selected, rejected and index-tied sources, the tokens and the USD). No page text is here: the texts
stay in the scratch library.

| Round | Change |
|---|---|
| 1 | The first job. Shops on unknown hosts passed the select call (store.bluenote.com, Soundohm, Cafe Oto's shop) |
| 2 | Shops by path and subdomain, a stricter prompt, the record's year needs the page's date, ids by site name |
| 3 | A `site:` search on the two top hosts of the site table: the scanned *Down Beat* and *Coda* of the time |

Round 3, with the limits of 12 searches, 40 fetches and 40 select calls:

| Record | Hand-made sources | Found by the job | By search | In the index | New texts | Index ties added | Model USD | Oxylabs requests |
|---|---|---|---|---|---|---|---|---|
| *Meditations* | 28 | 19 | 1 | 18 | 15 | 41 | 0.028 | 52 |
| *Out to Lunch!* | 18 | 11 | 4 | 7 | 15 | 28 | 0.017 | 33 |
| *Play Monk* | 9 | 6 | 6 | 0 | 5 | 0 | 0.013 | 40 |

A run takes 2 to 3 minutes with no cache, most of it in the searches (one Oxylabs search takes about a minute).

What the job misses is not in any search hit: the reviews of the time in scanned issues that the hand-made harvest
found by browsing (*Down Beat* 1965 and 1966 for *Meditations*), interviews with the players that do not name the
record (Elvin Jones, Pharoah Sanders, Frank Kofsky's interview with Coltrane), and a few web pages. What it adds: the 1964
*Down Beat* review and a 1965 *Coda* review of *Out to Lunch!*, three pages on "Hat and Beard", *The Wire*'s 1995
essay, new reviews of *Play Monk* (Jazzwise, Magnet, OndaRock), concert reviews from FIMAV 2026.

The select call is lenient at the edge: it keeps a review of *First Meditations* and of *Musical Prophet*, which
discuss the record in passing. A rerun can differ on such a text (the FIMAV gig review: yes in round 1, no in round 2).
