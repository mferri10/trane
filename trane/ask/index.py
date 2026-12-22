"""The literature index: every stored source text cut into passages, searchable with SQLite FTS5 (BM25).

A passage (a "chunk") is about 400 words. Each one overlaps the one before by 50 words, so a short quote
across the cut sits whole in one of them. A chunk keeps its source id and its printed pages (the
`[page N]` marks of a book text). Its id is `<source-id>#<n>`.

The index file is data/ask/index.sqlite, ignored by git. `build()` adds new and changed texts and drops
removed ones; an unchanged text keeps its chunks.

A chunk of a long text knows its chapter: a number from 1 on and a title (`trane.ask.chapters` finds them). The number
is 0 before the first chapter, and empty in a text with no clear chapters. `chapters()` gives the chapters of a source,
or windows of a fixed length when it has none.
"""

import json
import re
import sqlite3
from pathlib import Path

from trane import content, sources
from trane.ask import chapters as chapter_finder

INDEX = content.ROOT / "data" / "ask" / "index.sqlite"
CHUNK_WORDS = 400
OVERLAP = 50
WINDOW = 12              # chunks in a window of a text with no clear chapters: about 4,250 words, the length of a chapter
WINDOW_STEP = 6          # the windows overlap by half
PAGE = re.compile(r"\[page (\d+)\]|\[from [^\]]*\]")
STOP = set("a an and are as at be but by did do does for from had has have he her his how i in is it its me my "
           "of on or she so than that the their them then there these they this to was we were what when where "
           "which who why will with would you your about into".split())

# `chunks` holds the passages; `fts` indexes their head (author, title) and text over the same rowids.
SCHEMA = """
CREATE TABLE IF NOT EXISTS chunks (
    rowid INTEGER PRIMARY KEY, id TEXT UNIQUE, source TEXT, n INTEGER, page_from INTEGER, page_to INTEGER, head TEXT, text TEXT,
    chapter INTEGER, chapter_title TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS chunks_source ON chunks (source, n);
CREATE VIRTUAL TABLE IF NOT EXISTS fts USING fts5(
    head, text, content = 'chunks', content_rowid = 'rowid', tokenize = 'porter unicode61 remove_diacritics 2'
);
CREATE TABLE IF NOT EXISTS texts (source TEXT PRIMARY KEY, mtime REAL, size INTEGER, chunks INTEGER, how TEXT, marked INTEGER);
"""
# An index from before the chapters gets the columns; its chunks keep their rowids and their ids (trane-a106).
# `texts.how`: the sign that gave the chapters, "windows" or "short"; `texts.marked`: the version of the rules.
ADDED = (("chunks", "chapter", "INTEGER"), ("chunks", "chapter_title", "TEXT NOT NULL DEFAULT ''"), ("texts", "how", "TEXT"),
         ("texts", "marked", "INTEGER"))
COLS = "id, source, n, page_from, page_to"


def _drop(db, source_id):
    rows = db.execute("SELECT rowid, head, text FROM chunks WHERE source = ?", (source_id,)).fetchall()
    db.executemany("INSERT INTO fts (fts, rowid, head, text) VALUES ('delete', ?, ?, ?)", [tuple(r) for r in rows])
    db.execute("DELETE FROM chunks WHERE source = ?", (source_id,))


def chunk(text: str) -> list[dict]:
    """Cut a stored text into chunks: {n, page_from, page_to, text}. Page is None where the text has no marks."""
    words, pages, page = [], [], None
    for i, part in enumerate(PAGE.split(text)):
        # re.split with one group yields text, group, text, group, ... The group is None for a `[from …]` mark.
        if i % 2:
            if part is not None:
                page = int(part)
            continue
        for w in (part or "").split():
            words.append(w)
            pages.append(page)
    out, step = [], CHUNK_WORDS - OVERLAP
    for n, start in enumerate(range(0, max(1, len(words) - OVERLAP), step)):
        end = min(start + CHUNK_WORDS, len(words))
        if start >= end:
            break
        out.append({"n": n, "page_from": pages[start], "page_to": pages[end - 1], "text": " ".join(words[start:end])})
    return out


def mark(text: str, n_chunks: int) -> tuple[str, list]:
    """(how, [(chapter, title)] per chunk). A chunk belongs to the chapter that holds its middle word."""
    if n_chunks <= WINDOW:
        return "short", [(None, "")] * n_chunks
    how, starts = chapter_finder.find(text)
    if not starts:
        return "windows", [(None, "")] * n_chunks
    out, k, total = [], 0, chapter_finder.lines_of(text)[1]
    for n in range(n_chunks):
        start = n * (CHUNK_WORDS - OVERLAP)
        middle = (start + min(start + CHUNK_WORDS, total)) // 2
        while k < len(starts) and starts[k][0] <= middle:
            k += 1
        out.append((k, starts[k - 1][1] if k else ""))
    return how, out


def _meta(source_id: str) -> dict:
    p = sources.SOURCES / f"{source_id}.json"
    try:
        return json.loads(p.read_text()) if p.exists() else {}
    except ValueError:
        return {}


def _catalogue() -> dict:
    """The legacy source list, with the sources a harvest stored in the v2 store (trane-a94)."""
    from trane.v2 import store  # late: the store imports content, and the cloud host may hold no store

    try:
        return store.catalogue()
    except Exception:  # an unreadable store must not take Ask down
        return content.load_sources()


def source_info(source_id: str, catalogue: dict | None = None) -> dict:
    """What the app shows for a source: the citation line, a short author-date tag, and the link out.

    A text without a record in content/sources.yaml or in the store shows its id and the URL it was fetched from.
    """
    catalogue = _catalogue() if catalogue is None else catalogue
    s = catalogue.get(source_id)
    if s is None:
        url = _meta(source_id).get("url", "")
        return {"id": source_id, "cite": source_id, "short": source_id, "href": url, "head": source_id.replace("-", " ")}
    surname = content._author_key(s["author"]).split()[-1] if s["author"] else s["title"]
    return {
        "id": source_id,
        "cite": content.citation(s),
        "short": f"{surname} {s['year'] or 'n.d.'}",
        "href": s["url"],
        "head": f"{s['author']} {s['title']} {s['in']}",
    }


def connect(path: Path | None = None) -> sqlite3.Connection:
    # The Ask loop runs each tool in a worker thread, one at a time; the connection travels with it.
    db = sqlite3.connect(path or INDEX, check_same_thread=False)
    db.row_factory = sqlite3.Row
    return db


def build(log=print) -> dict:
    """Bring the index in line with data/sources/. Returns counts: added, dropped, kept, chunks."""
    INDEX.parent.mkdir(parents=True, exist_ok=True)
    db = connect()
    db.executescript(SCHEMA)
    for table, col, kind in ADDED:
        if col not in {r["name"] for r in db.execute(f"PRAGMA table_info({table})")}:
            db.execute(f"ALTER TABLE {table} ADD COLUMN {col} {kind}")
    catalogue = _catalogue()
    marked = {r["source"]: r["marked"] for r in db.execute("SELECT source, marked FROM texts")}
    again = 0
    have = {r["source"]: (r["mtime"], r["size"]) for r in db.execute("SELECT source, mtime, size FROM texts")}
    files = {p.stem: p for p in sorted(sources.SOURCES.glob("*.txt"))} if sources.SOURCES.exists() else {}
    added = dropped = 0
    for sid in sorted(set(have) - set(files)):
        _drop(db, sid)
        db.execute("DELETE FROM texts WHERE source = ?", (sid,))
        dropped += 1
    for sid, p in files.items():
        st = p.stat()
        if have.get(sid) == (st.st_mtime, st.st_size):
            if marked[sid] != chapter_finder.VERSION:   # new rules: only the marks change
                n = db.execute("SELECT count(*) FROM chunks WHERE source = ?", (sid,)).fetchone()[0]
                how, marks = mark(p.read_text() if n > WINDOW else "", n)
                db.executemany("UPDATE chunks SET chapter = ?, chapter_title = ? WHERE source = ? AND n = ?",
                               [(c, t, sid, i) for i, (c, t) in enumerate(marks)])
                db.execute("UPDATE texts SET how = ?, marked = ? WHERE source = ?", (how, chapter_finder.VERSION, sid))
                again += 1
            continue
        _drop(db, sid)
        text = p.read_text()
        parts = chunk(text)
        how, marks = mark(text, len(parts))
        head = source_info(sid, catalogue)["head"]
        for c, (number, title) in zip(parts, marks):
            cur = db.execute(
                "INSERT INTO chunks (id, source, n, page_from, page_to, head, text, chapter, chapter_title) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (f"{sid}#{c['n']}", sid, c["n"], c["page_from"], c["page_to"], head, c["text"], number, title),
            )
            db.execute("INSERT INTO fts (rowid, head, text) VALUES (?, ?, ?)", (cur.lastrowid, head, c["text"]))
        db.execute("INSERT OR REPLACE INTO texts (source, mtime, size, chunks, how, marked) VALUES (?, ?, ?, ?, ?, ?)",
                   (sid, st.st_mtime, st.st_size, len(parts), how, chapter_finder.VERSION))
        added += 1
    db.commit()
    total = db.execute("SELECT count(*) FROM chunks").fetchone()[0]
    kept = len(files) - added
    db.execute("INSERT INTO fts (fts) VALUES ('optimize')")
    db.commit()
    db.close()
    log(f"index: {added} texts added or changed, {dropped} dropped, {kept} unchanged; {total} chunks"
        + (f"; chapters marked again in {again} texts" if again else ""))
    return {"added": added, "dropped": dropped, "kept": kept, "chunks": total}


def stale() -> bool:
    """True when a stored text is newer than the index, or the index is missing."""
    if not INDEX.exists():
        return True
    db = connect()
    try:
        have = {r["source"]: (r["mtime"], r["size"]) for r in db.execute("SELECT source, mtime, size FROM texts")}
    finally:
        db.close()
    files = {p.stem: p.stat() for p in sources.SOURCES.glob("*.txt")} if sources.SOURCES.exists() else {}
    return set(have) != set(files) or any(have[k] != (s.st_mtime, s.st_size) for k, s in files.items())


def match_query(q: str) -> str:
    """A free query as an FTS5 expression: "quoted phrases" stay phrases, other words join with OR.

    Stop words drop out. An empty result means the query has nothing to search for.
    """
    phrases = [p.strip() for p in re.findall(r'"([^"]+)"', q) if p.strip()]
    rest = re.sub(r'"[^"]*"', " ", q)
    terms = [w for w in re.findall(r"\w+", rest.lower()) if w not in STOP and len(w) > 1]
    parts = ['"' + " ".join(re.findall(r"\w+", p)) + '"' for p in phrases if re.findall(r"\w+", p)]
    parts += [f'"{w}"' for w in dict.fromkeys(terms)]
    return " OR ".join(parts)


def search(db: sqlite3.Connection, q: str, k: int = 6, source: str | None = None) -> list[dict]:
    expr = match_query(q)
    if not expr:
        return []
    where, args = "fts MATCH ?", [expr]
    if source:
        where += " AND c.source = ?"
        args.append(source)
    rows = db.execute(
        f"SELECT c.id, c.source, c.n, c.page_from, c.page_to, snippet(fts, 1, '', '', ' … ', 48) AS snip, "
        f"bm25(fts, 0.4, 1.0) AS score FROM fts JOIN chunks c ON c.rowid = fts.rowid WHERE {where} ORDER BY score LIMIT ?",
        [*args, k * 2],
    ).fetchall()
    # The same text stored under two ids (a book and its foreword, a review and its reprint) shows once.
    out, seen = [], set()
    for r in rows:
        if r["snip"] in seen:
            continue
        seen.add(r["snip"])
        out.append(dict(r))
    return out[:k]


def get(db: sqlite3.Connection, chunk_id: str) -> dict | None:
    r = db.execute(f"SELECT {COLS}, text FROM chunks WHERE id = ?", (chunk_id,)).fetchone()
    return dict(r) if r else None


def neighbours(db: sqlite3.Connection, source: str, n: int) -> list[dict]:
    rows = db.execute(f"SELECT {COLS}, text FROM chunks WHERE source = ? AND n BETWEEN ? AND ? ORDER BY n", (source, n - 1, n + 1))
    return [dict(r) for r in rows]


def of_source(db: sqlite3.Connection, source: str) -> list[dict]:
    return [dict(r) for r in db.execute(f"SELECT {COLS}, text FROM chunks WHERE source = ? ORDER BY n", (source,))]


def chapters(db: sqlite3.Connection, source: str) -> list[dict]:
    """The chapters of a source in order: [{chapter, title, first, last}], `first` and `last` its chunk numbers. A text
    with no clear chapters gives windows of `WINDOW` chunks, half overlapped: `chapter` is None and `title` is empty.
    What stands before the first chapter is left out."""
    rows = db.execute("SELECT chapter, chapter_title AS title, min(n) AS first, max(n) AS last FROM chunks WHERE source = ? "
                      "GROUP BY chapter ORDER BY first", (source,)).fetchall()
    if rows and rows[0]["chapter"] is not None:
        return [dict(r) for r in rows if r["chapter"]]
    count = rows[0]["last"] + 1 if rows else 0
    out = []
    for first in range(0, count, WINDOW_STEP):
        out.append({"chapter": None, "title": "", "first": first, "last": min(first + WINDOW, count) - 1})
        if first + WINDOW >= count:
            break
    return out


def report(db: sqlite3.Connection) -> list[dict]:
    """How the chapters of each long source were found: [{source, how, chapters, chunks}], the longest first."""
    return [dict(r) for r in db.execute(
        "SELECT t.source, t.how, t.chunks, (SELECT count(DISTINCT c.chapter) FROM chunks c WHERE c.source = t.source AND c.chapter > 0) AS chapters "
        "FROM texts t WHERE t.how <> 'short' ORDER BY t.chunks DESC, t.source")]


def pages(c: dict) -> str:
    a, b = c.get("page_from"), c.get("page_to")
    if a is None and b is None:
        return ""
    if a is None or a == b:
        return f"p. {b}"
    return f"pp. {a}–{b}" if b is not None else f"p. {a}"
