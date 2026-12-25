"""Tags by rule, each with its origin, and the rules of their panels (trane-a93).

A tag is a person, a label, a place, an era or a style, a term, a theory, a tune or an event. Every tagging names its
origin; the store refuses one with none. The legacy import (`trane.v2.import_legacy`) makes the tags of the
discography: persons, labels, places, tunes, and the terms of the legacy excerpts. This module adds the rest:

    eras and styles   from stored sentences that name a record so. Code finds the sentences: an era or style name of
                      `VOCAB` and a record named by the rules of `trane.v2.connect.texts`, in one window of two
                      sentences, or in a stored quote about the record. One bounded call per sentence (`classify`)
                      says whether it applies the name to the record, denies it, says that the artist rejects it, or
                      only mentions both, and whether it gives the name to the record or to one track; a class
                      counts only when its words stand in the sentence. A record (or a track) carries the tag when
                      one sentence applies it; the connection engine reads only a record that `STYLE_MIN_SOURCES`
                      independent sources name so. Each tagging says who names the record so (`named_by`:
                      a critic or the artist); a sentence that refuses the name stays as a `dissent`.
    terms             from a measurement: a track deep in a tail of a measure of the library (`TERM_MEASURES`), on the
                      window where the value holds. Origin `feature:<id>`.

The panel of a tag (`due`, `store_panel`): a written text from the tag pack (`trane.v2.pack.build_tag`, the writer
`trane.v2.write.write_panel`) for a tag that `WRITTEN` admits, or that has a legacy text, and whose pack holds
`LEAST_SOURCES` independent sources or more; a plain panel (its facts, its records, its links) for any other. A legacy
text stays in `tags.body` and shows until a written panel stands (trane-a100; before that it was never written again); its
tag needs `LEAST_FOR_OLD` sources, and a tag of `KEEPS_OLD` keeps it. A written panel is written again when its pack holds twice the independent sources
it was written from (`REFRESH`).

    uv run python -m trane.v2.tags classify --budget USD [--dry-run]   the calls; the classes go to `tag_classes`
    uv run python -m trane.v2.tags assign                               every tagging of this module, again; no call
    uv run python -m trane.v2.tags due [--packs DIR]                    which tags get a written panel, and why
"""

import argparse
import collections
import concurrent.futures
import hashlib
import json
import re
import sys
from pathlib import Path

import numpy as np

from trane import sources as stored
from trane.ask import model
from trane.v2 import ledger as ledger_mod
from trane.v2 import pack, provider, store
from trane.v2.connect import clips, texts
from trane.v2.connect import settings as S
from trane.v2.connect.core import Library
from trane.v2.connect.sound import Sound

LEDGER = store.DIR / "tags-ledger.jsonl"
PER_PAIR = 6          # sentences of one name and one record that get a class: the stored quotes first, then the shortest
WINDOW_WORDS = 90     # a window longer than this keeps only the sentence of the name
WORKERS = 8
ROUND = 60
QUOTE_PREFIX = "tags:"   # the quotes this module stores: a window of a stored text

# ---------------------------------------------------------------- the vocabulary of eras and styles
#
# A name a source uses for a record. `aliases` match in any case, `exact` only as written. A hyphen and a space are
# one. The seven eras are the legacy eras: their texts stay. A name is a code change (pre-brief, 2026-12-17).

VOCAB = [
    {"id": "era:new-orleans-chicago", "aliases": ["New Orleans jazz", "New Orleans style", "New Orleans polyphony", "Chicago style",
                                                  "hot jazz", "Dixieland", "traditional jazz"]},
    {"id": "era:swing", "aliases": ["swing era", "big band era", "swing band"]},
    {"id": "era:bebop", "aliases": ["bebop", "be-bop", "bop era"]},
    {"id": "era:hard-bop", "name": "Hard bop", "aliases": ["hard bop"]},
    {"id": "era:1959", "aliases": []},
    {"id": "era:new-thing", "exact": ["New Thing"], "aliases": ["fire music", "new black music"]},
    {"id": "era:spiritual", "name": "Spiritual jazz", "aliases": ["spiritual jazz"]},
    {"id": "style:cool-jazz", "name": "Cool jazz", "aliases": ["cool jazz", "the cool school", "birth of the cool school"]},
    {"id": "style:west-coast-jazz", "name": "West Coast jazz", "aliases": ["West Coast jazz", "West Coast school", "West Coast sound"]},
    {"id": "style:third-stream", "name": "Third stream", "aliases": ["third stream"]},
    {"id": "style:soul-jazz", "name": "Soul jazz", "aliases": ["soul jazz", "funky jazz"]},
    {"id": "style:post-bop", "name": "Post-bop", "aliases": ["post-bop", "postbop"]},
    {"id": "style:modal-jazz", "name": "Modal jazz", "aliases": ["modal jazz", "modal music", "modal playing", "modal improvisation",
                                                                 "modal approach", "modal piece", "modal tune", "modal record", "modal album"]},
    {"id": "style:free-jazz", "name": "Free jazz", "aliases": ["free jazz", "free music", "free playing"]},
    {"id": "style:avant-garde", "name": "Avant-garde jazz", "aliases": ["avant-garde jazz", "jazz avant-garde", "the avant-garde", "avant-gardist"]},
    {"id": "style:free-improvisation", "name": "Free improvisation", "aliases": ["free improvisation", "free improvised music", "improvised music"]},
    {"id": "style:loft-jazz", "name": "Loft jazz", "aliases": ["loft jazz", "loft scene", "loft era"]},
    {"id": "style:jazz-rock", "name": "Jazz-rock", "aliases": ["jazz-rock", "jazz fusion", "electric jazz", "fusion music"]},
    {"id": "style:chamber-jazz", "name": "Chamber jazz", "aliases": ["chamber jazz"]},
    {"id": "style:latin-jazz", "name": "Latin jazz", "aliases": ["Latin jazz", "Afro-Cuban jazz", "Cubop"]},
    {"id": "style:kansas-city", "name": "Kansas City jazz", "aliases": ["Kansas City jazz", "Kansas City style", "Kansas City swing"]},
    {"id": "style:stride", "name": "Stride piano", "aliases": ["stride piano", "stride style"]},
]


def _alias_re(alias: str, exact: bool) -> re.Pattern:
    words = re.findall(r"[^\W_]+", alias)
    body = r"[\s\-‐–]+".join(re.escape(w) for w in words)
    return re.compile(rf"(?<![\w-]){body}(?![\w-])", 0 if exact else re.I)


def patterns(entry: dict) -> list:
    return [_alias_re(a, False) for a in entry.get("aliases", [])] + [_alias_re(a, True) for a in entry.get("exact", [])]


def phrases(entry: dict) -> list:
    return list(entry.get("aliases", [])) + list(entry.get("exact", []))


def upsert_vocab(conn) -> None:
    """Every name of `VOCAB` as a tag. A new tag has no text; an existing one keeps its text. `name` renames a legacy era."""
    for e in VOCAB:
        type_, slug = e["id"].split(":", 1)
        row = conn.execute("SELECT name FROM tags WHERE id = ?", (e["id"],)).fetchone()
        aliases = store.dumps(phrases(e))
        if row is None:
            conn.execute("INSERT INTO tags (id, type, name, aliases) VALUES (?, ?, ?, ?)",
                         (e["id"], type_, e.get("name") or slug.replace("-", " ").capitalize(), aliases))
        else:
            conn.execute("UPDATE tags SET name = ?, aliases = ? WHERE id = ?", (e.get("name") or row["name"], aliases, e["id"]))


# ---------------------------------------------------------------- the sentences that name a record so


def key(tag: str, record: str, text: str) -> str:
    return hashlib.sha1(f"{tag}|{record}|{stored.norm(text)}".encode()).hexdigest()[:16]


def _window(text: str, start: int, end: int) -> tuple:
    """(a, b): the sentence that holds the span and the sentence before it; only the one sentence when the two are
    longer than WINDOW_WORDS words; a run of WINDOW_WORDS words around the span when the sentence alone is longer."""
    cuts = [0] + [m.end() for m in texts.SENTENCE_END.finditer(text)] + [len(text)]
    i = max(n for n, c in enumerate(cuts) if c <= start)
    j = min(n for n, c in enumerate(cuts) if c >= end)
    a, b = cuts[max(0, i - 1)], cuts[j]
    if len(text[a:b].split()) > WINDOW_WORDS:
        a = cuts[i]
    if len(text[a:b].split()) > WINDOW_WORDS:
        spans = [m.span() for m in re.finditer(r"\S+", text[a:b])]
        mid = next((n for n, (x, y) in enumerate(spans) if a + y > start), 0)
        lo = max(0, min(len(spans) - WINDOW_WORDS, mid - WINDOW_WORDS // 2))
        a, b = a + spans[lo][0], a + spans[min(len(spans), lo + WINDOW_WORDS) - 1][1]
    return a, b


def candidates(lib: Library, db=None, names: texts.Names | None = None, only: list | None = None) -> list:
    """The sentences that may name a record with an era or a style: [{key, tag, record, ref, source, pages, text}].

    A stored quote about a record that holds the name; a window of a stored text that holds the name and names a
    record. PER_PAIR per name and record at most: the quotes first, then the shortest windows. `only` keeps the
    records named.
    """
    names = names or texts.Names(lib)
    own = db is None
    db = db if db is not None else texts.open_index()
    found = collections.defaultdict(dict)
    wanted = set(only or lib.records)
    try:
        for e in VOCAB:
            rxs = patterns(e)
            if not rxs:
                continue
            for q in lib.quotes:
                if q["record"] in wanted and any(rx.search(q["quote"]) for rx in rxs):
                    k = key(e["id"], q["record"], q["quote"])
                    found[(e["id"], q["record"])][k] = {"key": k, "tag": e["id"], "record": q["record"], "ref": f"quote:{q['id']}",
                                                         "source": q["source"], "pages": q["page"], "text": q["quote"], "rank": (0, 0)}
            if db is None:
                continue
            for c in texts.chunks(db, phrases(e), lib):
                for rx in rxs:
                    for m in rx.finditer(c["text"]):
                        a, b = _window(c["text"], *m.span())
                        window = " ".join(c["text"][a:b].split())
                        if texts.prose_share(window) < S.PROSE_MIN:
                            continue
                        for rid in wanted:
                            if not names.names_record(rid, window, around=c["text"]):
                                continue
                            k = key(e["id"], rid, window)
                            found[(e["id"], rid)].setdefault(k, {"key": k, "tag": e["id"], "record": rid, "ref": f"passage:{c['id']}",
                                                                  "source": c["source"], "pages": c["pages"], "text": window,
                                                                  "rank": (1, len(window.split()))})
    finally:
        if own and db is not None:
            db.close()
    out = []
    for pair in sorted(found):
        out += sorted(found[pair].values(), key=lambda x: (x["rank"], x["key"]))[:PER_PAIR]
    return out


SYSTEM = """You get one passage from the jazz literature, one record, and the name of a jazz era or style. The passage \
holds the name and names the record. Say what the passage does with the record and the name.

Reply with one JSON object: {"relation": "applies" | "denies" | "artist rejects" | "mentions", "scope": "record" | "track", \
"track": "...", "by": "critic" | "artist", "words": "..."}

- "applies": the passage calls the record, or the music on it, by the name: it is an example of it, it belongs to \
it, it plays it, it founds or defines it. "The first modal jazz record" applies "modal jazz".
- "denies": the passage says that the record is not of that kind.
- "artist rejects": the passage says that the artist of the record rejects the name, for the record or for the \
music on it.
- "mentions": anything else: the name is about another record, about a period in general, about the artist's other \
work, or the passage only lists things.

"scope": "track" when the passage gives the name to one track of the record, not to the record as a whole; then \
"track" is the title of that track, as the list of tracks writes it. Else "record", and "track" is empty.

"by": "artist" when the words that apply or reject the name are the artist's own (the artist speaks, or writes); \
else "critic".

"words": the words of the passage that show the relation, copied exactly from the passage, 25 words at most. Leave \
it empty for "mentions".

Use only the passage. Do not use what you know about the record."""


def messages(lib: Library, item: dict) -> list:
    r = lib.records[item["record"]]
    name = lib.tags[item["tag"]]["name"] if item["tag"] in lib.tags else item["tag"]
    return [{"role": "system", "content": SYSTEM},
            {"role": "user", "content": f"Record: {r['title']} ({r['artist']}, {r['year'] or 'n.d.'})\n"
                                        f"Tracks: {'; '.join(lib.tracks[t]['title'] for t in lib.by_record[item['record']])}\n"
                                        f"Name: {name}\n\nPassage:\n{item['text']}"}]


def verified(reply: dict, item: dict, lib: Library) -> dict:
    """The class as the store keeps it. A relation with no words in the passage falls back to "mentions". "artist"
    counts only when the surname of the artist stands in the passage, or the source is the artist's own text."""
    relation = " ".join(str(reply.get("relation") or "").strip().lower().split())
    words = " ".join(str(reply.get("words") or "").split())
    if relation not in store.TAG_RELATIONS:
        return {"relation": "mentions", "named_by": None, "track": None, "words": "", "refused": f"unknown relation {relation!r}"}
    if relation == "mentions":
        return {"relation": "mentions", "named_by": None, "track": None, "words": ""}
    if not words or stored.find(words, item["text"]) is None:
        return {"relation": "mentions", "named_by": None, "track": None, "words": "", "refused": "the words are not in the passage"}
    track = None
    if str(reply.get("scope") or "").strip().lower() == "track":
        title = pack._words(str(reply.get("track") or ""))
        track = next((t for t in lib.by_record[item["record"]] if title and pack._words(lib.tracks[t]["title"]) == title
                      and pack._title_re(lib.tracks[t]["title"], bare=True).search(item["text"])), None)
        if track is None:
            return {"relation": "mentions", "named_by": None, "track": None, "words": "",
                    "refused": "a track that is not a track of the record, or not in the passage"}
    by = "artist" if str(reply.get("by") or "").strip().lower() == "artist" else "critic"
    if by == "artist":
        artist = lib.records[item["record"]]["artist"]
        surnames = [w for w in re.findall(r"[^\W\d_]+", artist) if len(w) > 2]
        author = (lib.sources.get(item["source"]) or {}).get("author") or ""
        if not any(re.search(rf"(?<!\w){re.escape(s)}(?!\w)", item["text"] + " " + author) for s in surnames[-1:]):
            by = "critic"
    return {"relation": relation, "named_by": by, "track": track, "words": words}


def spent(ledger: Path | None = None) -> float:
    rows = ledger_mod.rows(ledger or LEDGER)
    return ledger_mod.total(rows)["all"]["usd"] if rows else 0.0


def classify(budget: float, db_path=None, ledger: Path | None = None, chat=None, dry_run: bool = False, only: list | None = None,
             model_id: str | None = None, log=print) -> dict:
    """Class every candidate sentence that has no class, within the budget (USD; the whole ledger counts). A stored
    window whose words are not in the stored text of its source is not sent."""
    model_id, ledger = model_id or provider.model_of("classifier"), ledger or LEDGER
    conn = store.reader(db_path)
    try:
        lib = Library(conn)
        have = {r[0] for r in conn.execute("SELECT key FROM tag_classes")}
        todo = [c for c in candidates(lib, only=only) if c["key"] not in have]
    finally:
        conn.close()
    todo = [c for c in todo if c["ref"].startswith("quote:") or _found(c)]
    counts = collections.Counter(todo=len(todo))
    log(f"{len(todo)} sentences with no class; {spent(ledger):.4f} USD spent so far of {budget:.2f}")
    if dry_run or not todo:
        return dict(counts)

    def one(item):
        try:
            reply = ledger_mod.call(model_id, messages(lib, item), ledger=ledger, what="tag-class", record=item["record"], chat=chat,
                                    effort=provider.classifier_effort(), tag=item["tag"])
        except (model.ModelError, ledger_mod.ReplyError) as e:
            return item, None, str(e)[:200]
        return item, verified(reply, item, lib), ""

    with concurrent.futures.ThreadPoolExecutor(WORKERS) as pool:
        start = 0
        while start < len(todo):
            cost = spent(ledger)
            if cost >= budget:
                counts["stopped"] = 1
                log(f"budget reached: {cost:.4f} USD; {len(todo) - start} sentences left")
                break
            size = ROUND if start else 1
            got = list(pool.map(one, todo[start:start + size]))
            start += size
            rows = []
            for item, v, err in got:
                if v is None:
                    counts["failed"] += 1
                    continue
                counts[v["relation"]] += 1
                counts["refused"] += "refused" in v
                rows.append((item["key"], item["tag"], item["record"], v["track"], item["ref"], item["source"], item["pages"] or "",
                             item["text"], v["relation"], v["named_by"], v["words"], model_id))
            with store.writer(db_path) as w:
                w.executemany("INSERT OR REPLACE INTO tag_classes (key, tag, record, track, ref, source, pages, text, relation, named_by, "
                              "words, model) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
    log(" ".join(f"{k}={v}" for k, v in sorted(counts.items())) + f"; {spent(ledger):.4f} USD in the ledger")
    return dict(counts)


_found_cache: dict = {}


def _found(item: dict) -> bool:
    """The window stands in the stored text of its source."""
    k = (item["source"], item["text"])
    if k not in _found_cache:
        text = stored.text_of(item["source"])
        _found_cache[k] = text is not None and stored.find(item["text"], text) is not None
    return _found_cache[k]


# ---------------------------------------------------------------- terms from a measurement
#
# term -> (measure, the end of the library, why). A track gets the term when its depth in that tail is MIN_DEPTH or
# more: the outer half of the tail, past the noise of the measure (`trane.v2.connect.sound.depths`).

TERM_MEASURES = {
    "term:walking-bass": ("bass_walk", "high", "a walking bass for most of the track"),
    "term:pedal-point": ("bass_pedal", "high", "long pedal points"),
    "term:drone": ("bass_hold", "high", "a bass that holds one note"),
    "term:rubato": ("grid_share", "low", "almost no steady beat"),
    "term:swing-feel": ("swing_ratio", "high", "a hard swing"),
    "term:collective-improvisation": ("lead_share.band", "high", "nobody leads for most of the track: the band plays as one"),
}
MIN_DEPTH = 0.5


def measured(lib: Library, sound: Sound | None = None) -> list:
    """[{tag, record, track, ref, start, end, depth}]: the term taggings from a measurement."""
    sound = sound or Sound(lib)
    out = []
    for tag, (name, end, _) in TERM_MEASURES.items():
        if tag not in lib.tags or name not in sound.depth["track"]:
            continue
        d = sound.depth["track"][name]
        for i, track in enumerate(sound.items["track"]):
            depth = float(d[i]) if not np.isnan(d[i]) else 0.0
            if (depth if end == "high" else -depth) < MIN_DEPTH:
                continue
            fid = lib.values[name][track][0]
            clip = clips.of_measure(lib, track, name, end == "high")
            out.append({"tag": tag, "record": lib.record_of(track), "track": track, "ref": f"feature:{fid}",
                        "start": clip["start"] if clip else None, "end": clip["end"] if clip else None, "depth": round(abs(depth), 3)})
    return out


# ---------------------------------------------------------------- assign


def assign(db_path=None, log=print) -> dict:
    """Every tagging of this module, again, in one transaction, from the store and the stored classes: no model call.

    It drops the taggings it made before (the measured ones, and the quote taggings of eras and styles) and the
    windows it stored as quotes that nothing uses any more, then writes them again.
    """
    counts = collections.Counter()
    with store.writer(db_path) as conn:
        upsert_vocab(conn)
        conn.execute("DELETE FROM taggings WHERE origin = 'measurement'")
        conn.execute("DELETE FROM taggings WHERE origin = 'quote' AND tag IN (SELECT id FROM tags WHERE type IN ('era', 'style'))")
        lib = Library(conn)
        # eras and styles
        classes = [dict(r) for r in conn.execute("SELECT * FROM tag_classes WHERE relation != 'mentions' ORDER BY tag, record, key")]
        by_pair = collections.defaultdict(list)
        for c in classes:
            if c["record"] in lib.records and c["tag"] in lib.tags:
                by_pair[(c["tag"], c["record"])].append(c)
        keep_quotes = set()
        for (tag, rid), items in sorted(by_pair.items()):
            if not any(c["relation"] == "applies" for c in items):
                counts["refused only"] += 1
                continue
            for c in items:
                qid = _quote_for(conn, lib, c)
                if qid is None:
                    counts["window not found"] += 1
                    continue
                keep_quotes.add(qid)
                dissent = c["relation"] if c["relation"] != "applies" else None
                store.add_tagging(conn, tag, rid, "quote", f"quote:{qid}", c["track"], named_by=c["named_by"], dissent=dissent)
                counts["dissent" if dissent else lib.tags[tag]["type"]] += 1
        conn.execute(f"DELETE FROM quotes WHERE id LIKE '{QUOTE_PREFIX}%' AND id NOT IN (SELECT substr(origin_ref, 7) FROM taggings "
                     "WHERE origin = 'quote')")
        # terms from a measurement
        for m in measured(Library(conn)):
            store.add_tagging(conn, m["tag"], m["record"], "measurement", m["ref"], m["track"], m["start"], m["end"] if m["start"] is not None else None)
            counts["measured term"] += 1
    log(" ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    return dict(counts)


def _quote_for(conn, lib: Library, c: dict) -> str | None:
    """The quote id of a classed sentence: a stored quote as it is, or a window stored now as a quote of its source.
    None when the window is not in the stored text of its source."""
    if c["ref"].startswith("quote:"):
        return c["ref"][6:]
    qid = QUOTE_PREFIX + c["key"]
    if conn.execute("SELECT 1 FROM quotes WHERE id = ?", (qid,)).fetchone():
        return qid
    if c["source"] not in lib.sources or not _found(c):
        return None
    name = lib.tags[c["tag"]]["name"]
    why = {"applies": f"names the record {name}", "denies": f"says the record is not {name}",
           "artist rejects": f"says the artist rejects the name {name}"}[c["relation"]]
    conn.execute("INSERT INTO quotes (id, source, quote, page, why, record, found) VALUES (?, ?, ?, ?, ?, ?, 1)",
                 (qid, c["source"], c["text"], c["pages"], why, c["record"]))
    return qid


# ---------------------------------------------------------------- which tags get a written panel
#
# Pre-brief, 2026-12-17: a person on two records or more, every leader, every label, era, style and term, when its pack
# holds two independent sources or more; any other tag gets a plain panel. Tunes joined after the bench (Marco, same day).
# A legacy text admits its tag too (Marco, 2026-12-23). A written
# panel is written again when its pack has doubled.

WRITTEN = ("label", "era", "style", "term", "tune")   # tunes: Marco, 2026-12-17, after the panel bench
NOT_ON_RECORD = ("liner notes", "design", "photography", "art direction", "graphic design", "mastering", "transfer", "illustration",
                 "booklet editor", "compiler")
LEAST_SOURCES = 2
# The 65 legacy texts read beside the new ones (trane-a100, 2026-12-25): with two to four sources, all five new texts said
# less than the old one (a march with no word on what a march is). From six up, one was worse.
LEAST_FOR_OLD = 5
KEEPS_OLD = {"term:through-composed": "the new text left out that the piece does not return to its start"}
REFRESH = 2.0


def least(tag: str, old: bool) -> float:
    """The independent sources that the pack of a tag needs for a written panel. `old`: the tag has a legacy text."""
    if old and tag in KEEPS_OLD:
        return float("inf")
    return LEAST_FOR_OLD if old else LEAST_SOURCES


def by_rule(conn) -> dict:
    """tag id -> why the type rule admits it (before the pack is read)."""
    out = {}
    on = collections.defaultdict(set)
    for g in conn.execute("SELECT tag, record FROM taggings WHERE dissent IS NULL"):
        on[g["tag"]].add(g["record"])
    leaders = {r[0] for r in conn.execute("SELECT DISTINCT tag FROM credits WHERE role = 'leader'")}
    # A person is on a record as a player, a leader, a producer or an engineer; a photograph or liner notes do not count.
    plays = collections.defaultdict(set)
    for c in conn.execute("SELECT tag, record, role FROM credits"):
        if c["role"].split(",")[0].split("/")[0].strip().lower() not in NOT_ON_RECORD:
            plays[c["tag"]].add(c["record"])
    for t in conn.execute("SELECT id, type, body FROM tags"):
        if t["type"] == "person":
            if t["id"] in leaders:
                out[t["id"]] = "a leader"
            elif len(plays[t["id"]]) >= 2:
                out[t["id"]] = f"on {len(plays[t['id']])} records"
        elif t["type"] in WRITTEN and on[t["id"]]:
            out[t["id"]] = t["type"]
        if t["id"] not in out and t["body"].strip():
            out[t["id"]] = "a legacy text"
    return out


def due(conn, tag: str, independent: int | None) -> tuple:
    """(verdict, why) for one tag: `write`, `rewrite`, `keep` (a panel stands and needs nothing), `plain`.
    `independent` is the count of independent sources of its pack (None: no pack). A tag with a legacy text and no panel
    is due like any other; its old text shows until a panel stands (Marco, 2026-12-23)."""
    last = conn.execute("SELECT basis FROM texts WHERE kind = 'panel' AND tag = ? ORDER BY id DESC LIMIT 1", (tag,)).fetchone()
    rule = by_rule(conn).get(tag)
    if rule is None:
        return "plain", "the type rule does not admit it"
    if independent is None:
        return "plain", f"{rule}; no pack yet"
    old = conn.execute("SELECT trim(body) != '' FROM tags WHERE id = ?", (tag,)).fetchone()
    if old and old[0] and tag in KEEPS_OLD:
        return "plain", f"the legacy text stays: {KEEPS_OLD[tag]}"
    if independent < least(tag, bool(old and old[0])):
        return "plain", f"{rule}; {independent} independent source(s) in the pack"
    if last is None:
        return "write", f"{rule}; {independent} independent sources"
    if last["basis"] and independent >= REFRESH * last["basis"]:
        return "rewrite", f"the pack has {independent} independent sources, written from {last['basis']}"
    return "keep", f"written from {last['basis']}; the pack has {independent}"


def store_panel(conn, tag: str, panel: dict, pack: dict, writer: str) -> int:
    """A written panel into `texts`, with the count of independent sources of its pack (`basis`). A panel that failed
    the check is not stored."""
    if not panel.get("ok"):
        raise ValueError(f"{tag}: the panel failed the check")
    sources = sorted({f"source:{s['id']}" for s in panel.get("foot", [])})
    return conn.execute("INSERT INTO texts (kind, tag, body, sources, written_by, basis) VALUES ('panel', ?, ?, ?, ?, ?)",
                        (tag, panel["text"], json.dumps(sources), writer, pack["stats"]["independent"])).lastrowid


def rewrite(tags: list, budget: float, folder: Path, store_it: bool = False, db_path=None, ledger: Path | None = None, chat=None, log=print) -> dict:
    """The panels of these tags again: a new pack, then a new text, kept in `folder`. With `store_it` the kept texts go into the
    store, and no model is called. A text that failed the check is not stored: the old one stays."""
    from trane.v2 import write

    folder.mkdir(parents=True, exist_ok=True)
    ledger, out = ledger or LEDGER, {}
    start = spent(ledger)
    for tag in tags:
        f = folder / (tag.replace(":", "-") + ".json")
        if store_it:
            got = json.loads(f.read_text())
            with store.writer(db_path) as conn:
                store_panel(conn, tag, got["panel"], got["pack"], f"{write.WRITER} {write.VERSION}")
            log(f"{tag}: stored")
            continue
        if spent(ledger) - start >= budget:
            log(f"budget reached: {spent(ledger) - start:.2f} USD; {tag} and the rest stay as they are")
            break
        conn = store.reader(db_path)
        try:
            p = pack.build_tag(tag, ledger=ledger, conn=conn, chat=chat, log=lambda *_: None)
        finally:
            conn.close()
        x = write.write_panel(p, ledger=ledger, chat=chat)
        f.write_text(json.dumps({"panel": x, "pack": p}, ensure_ascii=False, indent=1) + "\n")
        out[tag] = x
        log(f"\n## {tag}: {'ok' if x.get('ok') else 'FAILED THE CHECK'}; {p['stats']['independent']} independent sources\n{x.get('text') or x.get('error')}")
    return out


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("classify")
    c.add_argument("--budget", type=float, required=True)
    c.add_argument("--dry-run", action="store_true")
    c.add_argument("--only", nargs="*")
    sub.add_parser("assign")
    d = sub.add_parser("due")
    d.add_argument("--packs", type=Path, help="a folder of tag packs (<type>-<slug>.json)")
    r = sub.add_parser("rewrite", help="the panels of some tags again: read them in --dir, then run it with --store")
    r.add_argument("tags", nargs="+")
    r.add_argument("--dir", type=Path, default=store.DIR / "tag-rewrites")
    r.add_argument("--budget", type=float, default=0.0, help="USD at most")
    r.add_argument("--store", action="store_true", help="store the texts of the last run; no model call")
    args = ap.parse_args(argv)
    if args.cmd == "rewrite":
        rewrite(args.tags, args.budget, args.dir, store_it=args.store)
    elif args.cmd == "classify":
        classify(args.budget, dry_run=args.dry_run, only=args.only)
    elif args.cmd == "assign":
        assign()
    else:
        conn = store.reader()
        verdicts = collections.Counter()
        for tag, why in sorted(by_rule(conn).items()):
            independent = None
            if args.packs:
                f = args.packs / (tag.replace(":", "-") + ".json")
                if f.exists():
                    independent = json.loads(f.read_text())["stats"]["independent"]
            v, reason = due(conn, tag, independent)
            verdicts[v] += 1
            print(f"{v:8} {tag:48} {reason}")
        print(" ".join(f"{k}={n}" for k, n in sorted(verdicts.items())))


if __name__ == "__main__":
    sys.exit(main())
