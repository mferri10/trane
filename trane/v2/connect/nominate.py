"""Pairs of records that one chapter treats together: nominations for the curator (trane-a106).

A book groups records by theme over many pages. No single passage says so, and the critical layer reads passages of
700 characters. This module reads chapters (`trane.ask.index.chapters`; a window of 12 chunks in a text with none).
A pair is nominated when one chapter names each of its records at least twice.

**A nomination is a hint, never a reason.** It makes no factor and no connection, and the engine does not read the
table. The curator reads the chapter and decides.

What counts as a mention: the name rules of `texts.py`, and three more, because a chapter is long:
  - a title in a list, a discography or an index does not count (`PROSE_MIN` over the words around it);
  - a title that is also a tune or plain words ("Reflections", "Giant Steps") needs its artist near it, or in the
    title of the chapter or of the source;
  - a title that is part of the artist's name ("Pharoah" of Pharoah Sanders) counts only before a bracket or beside
    the word "album", "LP" or "record". Quotation marks do not help: "she named me “Pharoah”".

Left out: two records of one leader, and the sources of the stance `reference` (`settings.NOMINATE_*`), which go by the
alphabet; the notes, the index and the discography of a book.

The score, from 0 to 1, is a product. It falls with the number of records in the chapter, with the share of the
texts that name each record, and with the length of the chapter. A pair of one era keeps a part of it only. So does a
pair with a record whose title is also a tune: a chapter on “Body and Soul” is mostly about the tune.
"""

import collections
import itertools
import json
import re

from trane.ask import chapters as chapter_finder
from trane.ask import index
from trane.v2 import pack, store
from trane.v2.connect import settings as S
from trane.v2.connect import social, texts
from trane.v2.connect.core import Library, noisy_or, rarity

MADE_BY = "nominate@1"
BESIDE = re.compile(r"\b(album|LP|record|recording|disc|CD)s?\W{0,3}$", re.I)
AFTER = re.compile(r"^\W{0,2}\s*(\(|album\b|LP\b|record\b|session\b)", re.I)


class Mentions:
    """Where a text names a record, by the rules above."""

    def __init__(self, lib: Library, names: texts.Names):
        self.names = names
        self.own_name, self.loose, self.artist = {}, {}, {}
        for rid, r in lib.records.items():
            title = pack._words(texts.variants(r["title"])[-1])
            self.own_name[rid] = set(title.split()) <= set(pack._words(r["artist"]).split())
            self.loose[rid] = not names.plain[rid]
            self.artist[rid] = names.artist[rid]

    def of(self, rid: str, text: str, about: str = "", skip: int = 0) -> int:
        """How often `text` names the record. `about`: the titles of the chapter and the source. `skip`: characters at
        the start that the chunk before holds too."""
        spans = []
        for a, b in self.names.names_record(rid, text):   # two forms of one title are one mention
            if b > skip and (not spans or a >= spans[-1][1]):
                spans.append((a, b))
        return sum(self._counts(rid, text, a, b, about) for a, b in spans)

    def _counts(self, rid: str, text: str, a: int, b: int, about: str) -> bool:
        half = S.NOMINATE_AROUND // 2
        around = " ".join(text[:a].split()[-half:] + text[b:].split()[:half])
        if texts.prose_share(around) < S.PROSE_MIN:
            return False
        if self.own_name[rid]:
            return bool(BESIDE.search(text[max(0, a - 14):a]) or AFTER.match(text[b:b + 12]))
        if self.loose[rid] and self.artist[rid]:
            near = text[max(0, a - S.NOMINATE_NEAR):b + S.NOMINATE_NEAR]
            return bool(self.artist[rid].search(near) or self.artist[rid].search(about))
        return True


def eligible(lib: Library, sid: str) -> bool:
    s = lib.sources.get(sid)
    return bool(s) and sid not in S.NOMINATE_NEVER and (s["stance"] not in S.NOMINATE_NOT or sid in S.NOMINATE_YET)


def census(lib: Library, db) -> list:
    """The chapters that name a record: [{source, chapter, title, first, last, records: {record: {chunk number: times}}}]."""
    names = texts.Names(lib)
    mentions = Mentions(lib, names)
    rows = collections.defaultdict(dict)   # source -> chunk number -> (chapter title, text, the records that may stand there)
    for rid in sorted(lib.records):
        for c in texts.chunks(db, texts.variants(lib.records[rid]["title"]), lib):
            if eligible(lib, c["source"]):
                rows[c["source"]].setdefault(c["n"], (c["text"], []))[1].append(rid)
    out, seen = [], set()
    for sid in sorted(rows):
        # One text can stand under two ids (an issue of a magazine with two articles, a book and its foreword).
        first = db.execute("SELECT group_concat(text, ' ') FROM (SELECT text FROM chunks WHERE source = ? ORDER BY n LIMIT 3)", (sid,)).fetchone()[0]
        size = db.execute("SELECT count(*) FROM chunks WHERE source = ?", (sid,)).fetchone()[0]
        if (first, size) in seen:
            continue
        seen.add((first, size))
        s = lib.sources[sid]
        for ch in index.chapters(db, sid):
            if chapter_finder.back_matter(ch["title"]):
                continue
            about = f"{ch['title']} {s['title']}"
            records = collections.defaultdict(dict)
            for n in sorted(rows[sid]):
                if not ch["first"] <= n <= ch["last"]:
                    continue
                text, rids = rows[sid][n]
                skip = len(" ".join(text.split(" ")[:index.OVERLAP])) if n > ch["first"] else 0
                for rid in rids:
                    times = mentions.of(rid, text, about, skip)
                    if times:
                        records[rid][n] = times
            if records:
                out.append({"source": sid, **ch, "records": dict(records)})
    return out


def _leaders(lib: Library) -> dict:
    """record -> the person tags that lead it."""
    return {rid: {t for t, p in persons.items() if p["cls"] == "leader"} for rid, persons in social.people(lib).items()}


def _tunes(lib: Library) -> set:
    """The records whose title is also a tune: a track of the library, or a tune tag."""
    tunes = {pack._words(t["title"]) for t in lib.tracks.values()} | {pack._words(t["name"]) for t in lib.tags.values() if t["type"] == "tune"}
    return {rid for rid, r in lib.records.items() if pack._words(texts.variants(r["title"])[-1]) in tunes}


def _years(lib: Library, a: str, b: str) -> int | None:
    x, y = lib.records[a], lib.records[b]
    if x["recorded_on"] and y["recorded_on"]:
        (ya, ma), (yb, mb) = ((int(r["recorded_on"][:4]), int(r["recorded_on"][5:7] or 1)) for r in (x, y))
        return abs((ya * 12 + ma) - (yb * 12 + mb)) // 12
    return abs(x["year"] - y["year"]) if x["year"] and y["year"] else None


def nominations(lib: Library, found: list) -> list:
    """The nominated pairs, one row per pair and chapter; of overlapping windows, the best. The best score first."""
    named = [(c, sorted(r for r, on in c["records"].items() if sum(on.values()) >= S.NOMINATE_TIMES)) for c in found]
    named = [(c, rs) for c, rs in named if rs]
    # How common a record is: the texts that name it in some chapter. *Kind of Blue* stands beside everything.
    total = len({c["source"] for c, _ in named})
    common = collections.defaultdict(set)
    for c, rs in named:
        for r in rs:
            common[r].add(c["source"])
    leaders, tunes = _leaders(lib), _tunes(lib)
    best: dict = {}
    for c, rs in named:
        length = c["last"] - c["first"] + 1
        for a, b in itertools.combinations(rs, 2):
            if leaders.get(a, set()) & leaders.get(b, set()) or lib.records[a]["artist"] == lib.records[b]["artist"]:
                continue
            rare = (rarity(len(common[a]), total) * rarity(len(common[b]), total)) ** 0.5
            years = _years(lib, a, b)
            if not rare:
                continue
            score = (rare * (2 / len(rs)) ** 0.5 * min(1.0, S.NOMINATE_LENGTH / length) ** 0.5
                     * (1.0 if years is not None and years >= S.NOMINATE_ERAS else S.NOMINATE_SAME_ERA)
                     * S.NOMINATE_TUNE ** len({a, b} & tunes))
            row = {"a": a, "b": b, "source": c["source"], "chapter": c["chapter"], "chapter_title": c["title"], "first": c["first"], "last": c["last"],
                   "chunks_a": [f"{c['source']}#{n}" for n in sorted(c["records"][a])], "chunks_b": [f"{c['source']}#{n}" for n in sorted(c["records"][b])],
                   "times_a": sum(c["records"][a].values()), "times_b": sum(c["records"][b].values()), "years": years, "score": round(score, 4)}
            key = (a, b, c["source"], c["chapter"])   # every window of a source has the chapter None
            if key not in best or score > best[key]["score"]:
                best[key] = row
    return sorted(best.values(), key=lambda r: (-r["score"], r["a"], r["b"], r["source"], r["first"]))


def run() -> dict:
    """Compute the nominations and replace the table. Reads the index; calls no model."""
    conn = store.reader()
    try:
        lib = Library(conn)
        db = texts.open_index()
        if db is None:
            raise SystemExit("no Ask index: run `uv run python -m trane.ask index`")
        try:
            found = census(lib, db)
        finally:
            db.close()
        rows = nominations(lib, found)
    finally:
        conn.close()
    with store.writer() as w:
        w.execute("DELETE FROM nominations")
        for r in rows:
            r = r | {"chunks_a": store.dumps(r["chunks_a"]), "chunks_b": store.dumps(r["chunks_b"]), "made_by": MADE_BY}
            w.execute(f"INSERT INTO nominations ({', '.join(r)}) VALUES ({', '.join('?' for _ in r)})", list(r.values()))
    return {"chapters": len(found), "nominations": len(rows), "pairs": len({(r["a"], r["b"]) for r in rows}),
            "sources": len({r["source"] for r in rows})}


def pairs(conn) -> list:
    """The nominated pairs with their chapters: [{a, b, score, years, chapters}], the best first. The score of a pair
    is the sum under 1 of its two best chapters by two authors: a third adds nothing, because famous records stand
    together in many books."""
    lib = Library(conn)
    by = collections.defaultdict(list)
    for r in conn.execute("SELECT * FROM nominations ORDER BY score DESC, source, first"):
        by[(r["a"], r["b"])].append(dict(r) | {"chunks_a": json.loads(r["chunks_a"]), "chunks_b": json.loads(r["chunks_b"])})
    out = []
    for (a, b), rows in by.items():
        voices: dict = {}
        for r in rows:
            voices.setdefault(texts.family(lib, r["source"]), r["score"])
        two = sorted(voices.values(), reverse=True)[:2]
        out.append({"a": a, "b": b, "score": round(noisy_or(two), 4), "years": rows[0]["years"], "voices": len(voices), "chapters": rows})
    return sorted(out, key=lambda p: (-p["score"], p["a"], p["b"]))


def show(most: int = 50) -> str:
    """The best pairs with their chapters, as text."""
    conn = store.reader()
    try:
        lib = Library(conn)
        name = lambda r: f"{lib.records[r]['title']} ({lib.records[r]['artist']}, {lib.records[r]['year']})"  # noqa: E731
        out = []
        for i, p in enumerate(pairs(conn)[:most], 1):
            out.append(f"{i:3d}. {p['score']:.2f}  {name(p['a'])} — {name(p['b'])}" + (f"  [{p['years']} years]" if p["years"] is not None else ""))
            for r in p["chapters"][:4]:
                s = lib.sources[r["source"]]
                where = f"“{r['chapter_title']}”" if r["chapter_title"] else f"passages {r['first']}–{r['last']}"
                out.append(f"        {r['score']:.2f}  {s['author'] or s['venue'] or r['source']}, {s['title']} ({s['year'] or 'n.d.'}): {where}; {r['times_a']} and {r['times_b']} times")
            if len(p["chapters"]) > 4:
                out.append(f"        and {len(p['chapters']) - 4} more chapters")
        return "\n".join(out) or "no nominations"
    finally:
        conn.close()
