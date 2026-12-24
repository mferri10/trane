# How to put the claims together

A sheet lists claims that books and articles on jazz make about people and ideas, one per line:

`id | relation | subject > object | the claim | who says it, year`

A `subject` sheet stands in blocks, one per subject: compare inside a block. A `firsts` sheet leaves out the relation and the source, and is there for the disputes: compare across the whole sheet, and look for one thing that two subjects are each called the first to do, or to bring in. Its `same` list may stay empty.

In a later round some lines end in `NEW`. The lines without it were compared before: hand in only the sets and the disputes that hold a NEW claim. A new claim that belongs to an old set needs one id of that set beside its own.

Find two things.

## `same`: the claims that make the same point

Two claims make the same point when a listener would learn the same thing from either: the same subject, and the same first, the same break, the same debt. "Coltrane took his long lines from Sonny Rollins' practice" and "Coltrane learned to practise from Rollins" are two points. "Cecil Taylor brought atonality into jazz" and "Taylor was the first pianist to leave the key" are one. A general claim and a precise one are the same only when the precise one adds a detail, not another point. The same teacher is not enough: what was taken must be the same, or one of the two does not say what was taken.

`first` and `brought` may stand in one set. No other two relations may.

A set can hold two claims of one author, or of one musician who tells it twice: code counts the voices.

## `disputes`: the claims that contradict each other

- two subjects that are each called the first to do the same thing, in the same scope (the first on the soprano saxophone in modern jazz, and the first on it in jazz, do not contradict each other);
- one claim that says what another denies: that a music came out of the blues, and that it did not.

A difference in taste is no dispute, and neither is an `against` by itself. Give one id for each side; the sets bring the rest along.

## The work

Read every line yourself; do not match by keyword and do not write a script that finds the sets. In doubt, leave two claims apart: a false set tells a listener that two books agree when they do not.

Hand in one JSON object: `{"same": [["id", "id"], …], "disputes": [["id", "id"], …]}`.

## The last sheets: `disputes`

They list every dispute that the readers found, as numbered blocks, each claim with its words. Keep a dispute only when both sides cannot be true, or when two people judge the same thing in opposite ways and a listener would want to know that they disagree. Drop:

- a difference in emphasis, in scope, or in the years meant;
- two influences on one player, when neither text says "not the other";
- a claim that is only general beside one that is precise;
- a dispute that another block already holds: keep the clearer one.

`point`: what they disagree on, 12 words at most, as a plain noun phrase or a "whether" with the names in it: "Whether the Haig had a piano when Mulligan played there". It does not say who is right.

Hand in `{"keep": [{"ids": ["id", "id"], "point": "…"}, …]}`.
