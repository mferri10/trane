"""The source pack of one record: what the stored literature says about it, counted.

The writer (`trane.v2.write`) sees the pack and nothing else. The pack holds:

    facts     what the store knows: title, artist, dates, label, tracks, players
    sources   the bibliographic line and the stance of each source that gave a claim
    claims    one fact or judgement each, with the verbatim quotes that state it and the count of
              independent sources (`weight`); about the record, a track, or a moment of a track
    featured  the track with the most independent sources

How it is built:

    passages()  code finds the passages: a stored text of SHORT_WORDS words or less that names the record is
                read whole; a longer one gives only the index chunks that name the record, a track or the session
    read()      a model reads each batch of passages and extracts claims, each with a verbatim quote
    verify()    code keeps a claim only when its quote is in the stored text, and when every name and number
                of the claim is in the passage or in the facts: the reader may not add from memory
    group()     a model groups the claims that state the same thing; code counts the independent sources

    uv run python -m trane.v2.pack <record> [--reader MODEL] [--out FILE] [--passages-only]

No legacy excerpt (`content/literature/`) is read: a new record has none.
"""

import argparse
import collections
import datetime
import hashlib
import json
import re
import sys
from pathlib import Path

from trane import content, sources
from trane.ask import index, model
from trane.v2 import ledger as ledger_mod
from trane.v2 import store, textcheck

VERSION = "pack-1"
READER = "deepseek/deepseek-v4.1-flash"
SHORT_WORDS = 8000        # a stored text this short is read whole
MAX_CHUNKS = 240          # index chunks of long texts, per record
MAX_PER_SOURCE = 12       # index chunks of one long text
BATCH_WORDS = 6000        # passages in one reading call
QUOTE_WORDS = (4, 60)     # a supporting quote: words, least and most
TIMEOUT = 600
MONTHS = "January February March April May June July August September October November December".split()
TOPICS = ("sound", "culture", "society", "history", "reception", "session", "other")
ABOUT = ("record", "track", "moment")
# A credit with one of these roles is not a player: the name is a fact, but it does not find passages.
STAFF_ROLES = ("liner notes", "design", "photography", "art direction", "graphic design", "mastering", "producer", "transfer",
               "engineer", "recording engineer")


# ---------------- facts ----------------


def facts(conn, record: str) -> dict:
    """What the store knows about the record. The writer may state any of it."""
    r = conn.execute("SELECT * FROM records WHERE id = ?", (record,)).fetchone()
    if r is None:
        raise KeyError(f"no record {record!r} in the store")
    tracks = [dict(t) for t in conn.execute(
        "SELECT id, slug, position, title, duration FROM tracks WHERE record = ? ORDER BY disc, position", (record,))]
    players, staff = collections.OrderedDict(), collections.OrderedDict()
    for c in conn.execute(
            "SELECT g.name, c.role, c.track FROM credits c JOIN tags g ON g.id = c.tag WHERE c.record = ? ORDER BY c.rowid", (record,)):
        if c["role"].split(",")[0].split("/")[0].strip().lower() in STAFF_ROLES:
            if c["track"] is None:
                staff.setdefault(c["name"], {"name": c["name"], "roles": []})["roles"].append(c["role"])
            continue
        p = players.setdefault(c["name"], {"name": c["name"], "roles": [], "tracks": []})
        if c["role"] and c["role"] not in p["roles"] and c["track"] is None:
            p["roles"].append(c["role"])
        if c["track"] and c["track"].split("/", 1)[1] not in p["tracks"]:
            p["tracks"].append(c["track"].split("/", 1)[1])
    for p in players.values():
        if len(p["tracks"]) in (0, len(tracks)):
            p["tracks"] = []  # on every track: say nothing
    return {
        "id": r["id"], "title": r["title"], "artist": r["artist"], "year": r["year"], "recorded": r["recorded"],
        "recorded_on": r["recorded_on"], "label": r["label"],
        "tracks": [{"slug": t["slug"], "title": t["title"], "minutes": round((t["duration"] or 0) / 60, 1)} for t in tracks],
        "players": list(players.values()), "staff": list(staff.values()),
    }


# ---------------- passages ----------------


def _surname_list(names: list) -> list:
    out = []
    for n in names:
        for part in re.split(r"[\[\]/&]| and ", n):
            words = re.findall(r"[^\W\d_]+", part)
            if words and len(words[-1]) > 2 and words[-1] not in out:
                out.append(words[-1])
    return out


def _names_re(names: list) -> re.Pattern:
    return re.compile(r"(?<!\w)(" + "|".join(re.escape(s) for s in names) + r")(?!\w)")


def _words(s: str) -> str:
    return " ".join(re.findall(r"\w+", s.lower()))


def _title_re(title: str, bare: bool) -> re.Pattern:
    """A title as it stands in a text: case kept, punctuation loose. A one-word title must sit in quotes unless `bare`."""
    words = re.findall(r"[\w'’]+", title)
    body = r"[\W_]+".join(re.escape(w).replace("'", "['’]").replace("’", "['’]") for w in words)
    if len(words) == 1 and not bare:
        return re.compile(rf"[\"“‘'*_]{body}[\"”’'*_!,.]")
    return re.compile(rf"(?<!\w){body}(?!\w)")


def matcher(f: dict):
    """Returns `score(text) -> (points, reasons)`: does a passage name the record, a track or the session?

    A title alone is not enough: "Love" and "Evidence" are words, and a tune has many recordings.
    The record: its title with the surname of the artist or of a player. A track: its title with the
    artist (a one-word title in quotes). The session: its month and year with the artist and a player.
    """
    artist = _surname_list([f["artist"]])
    sidemen = [s for s in _surname_list([p["name"] for p in f["players"]]) if s not in artist]
    artist_re, people_re = _names_re(artist), _names_re(artist + sidemen)
    sidemen_re = _names_re(sidemen) if sidemen else None
    record = _title_re(f["title"], bare=True)
    tracks = [(t["slug"], _title_re(t["title"], bare=False)) for t in f["tracks"] if _words(t["title"]) != _words(f["title"])]
    session = None
    if f.get("recorded_on"):
        y, m = f["recorded_on"][:4], int(f["recorded_on"][5:7])
        session = re.compile(rf"{MONTHS[m - 1]}(?: \d{{1,2}})?,? {y}")

    def score(text: str):
        if not people_re.search(text):
            return 0, []
        points, why = 0, []
        if record.search(text):
            points += 3
            why.append("record")
        if artist_re.search(text):
            for slug, rx in tracks:
                if rx.search(text):
                    points += 2
                    why.append(f"track:{slug}")
            if session and sidemen_re and session.search(text) and sidemen_re.search(text):
                points += 1
                why.append("session")
        return points, why

    return score


def _fts_terms(f: dict) -> str:
    phrases = [f["title"]] + [t["title"] for t in f["tracks"]]
    if f.get("recorded_on"):
        phrases.append(f"{MONTHS[int(f['recorded_on'][5:7]) - 1]} {f['recorded_on'][:4]}")
    parts = []
    for p in phrases:
        w = re.findall(r"\w+", p)
        if w:
            parts.append('"' + " ".join(w) + '"')
    return " OR ".join(dict.fromkeys(parts))


def _same_text(ids: list) -> dict:
    """Source id -> the first id that holds the same text: one page stored under two ids is read once."""
    seen, out = {}, {}
    for sid in sorted(ids):
        text = sources.text_of(sid)
        if text is None:
            continue
        h = hashlib.sha256(text.encode()).hexdigest()
        out[sid] = seen.setdefault(h, sid)
    return out


def _fair(by_source: dict, limit: int) -> list:
    """At most `limit` chunks: the best chunk of every source first, then the second best, and so on."""
    out, depth = [], 0
    while len(out) < limit:
        layer = [found[depth] for found in by_source.values() if len(found) > depth]
        if not layer:
            break
        layer.sort(key=lambda h: -h["points"])
        out += layer[: limit - len(out)]
        depth += 1
    return out


def linked_sources(conn, record: str) -> list:
    """The sources that the store ties to the record: those a harvest fetched for it. Only the tie is read, no excerpt."""
    return [r[0] for r in conn.execute("SELECT DISTINCT source FROM quotes WHERE record = ? ORDER BY source", (record,))]


def passages(f: dict, linked: list | None = None, db=None) -> list:
    """The passages to read: [{id, source, twins, pages, why, points, words, text}].

    Every stored text is searched. A text of SHORT_WORDS words or less is read whole when it is about the record:
    the record's title stands in its own title, half of its chunks name the record or a track, or it is `linked`
    (a harvest fetched it for this record). Every other text gives only its chunks that name the record, a track
    or the session. A linked long text that names none of them gives its chunks with the artist and a player.
    """
    linked = set(linked or [])
    own = db is None
    db = db or index.connect()
    try:
        score = matcher(f)
        rows = [dict(r) for r in db.execute(
            "SELECT c.id, c.source, c.n, c.page_from, c.page_to, c.head, c.text FROM fts JOIN chunks c ON c.rowid = fts.rowid "
            "WHERE fts MATCH ?", (_fts_terms(f),))]
        sizes = {r["source"]: r["chunks"] for r in db.execute("SELECT source, chunks FROM texts")}
        hit_sources = {r["source"] for r in rows}
        context = {sid: index.of_source(db, sid) for sid in sorted(linked - hit_sources) if sid in sizes}
    finally:
        if own:
            db.close()
    hits, heads = collections.defaultdict(list), {}
    for r in rows:
        points, why = score(r["text"])
        heads[r["source"]] = r["head"]
        if points:
            hits[r["source"]].append({"n": r["n"], "points": points, "why": why, "page_from": r["page_from"],
                                      "page_to": r["page_to"], "text": r["text"], "id": r["id"]})
    # A linked text that names neither the record nor a track: its chunks with the artist and a player.
    artist = _names_re(_surname_list([f["artist"]]))
    sidemen = [x for x in _surname_list([p["name"] for p in f["players"]]) if not artist.fullmatch(x)]
    side_re = _names_re(sidemen) if sidemen else None
    for sid in sorted(linked - set(hits)):
        for c in context.get(sid) or (index.of_source(index.connect(), sid) if sid in sizes else []):
            if artist.search(c["text"]) and (side_re is None or side_re.search(c["text"])):
                hits[sid].append({"n": c["n"], "points": 1, "why": ["context"], "page_from": c["page_from"],
                                  "page_to": c["page_to"], "text": c["text"], "id": c["id"]})
        if sid in sizes and sid not in hits and sources.words(sources.text_of(sid) or "") <= SHORT_WORDS:
            hits[sid] = []  # short and linked: read whole even with no name in it
    first = _same_text(list(hits))
    twins = collections.defaultdict(list)
    for sid, head in first.items():
        if sid != head:
            twins[head].append(sid)
    title = _title_re(f["title"], bare=True)
    whole, chunks, seen = [], {}, {}
    for sid in sorted(hits, key=lambda x: (x not in linked, x)):
        found = hits[sid]
        if first.get(sid) != sid:
            continue
        text = sources.text_of(sid)
        n_words = sources.words(text)
        about = sid in linked or title.search(heads.get(sid, "")) is not None or len(found) * 2 >= max(1, sizes.get(sid, 1))
        if n_words <= SHORT_WORDS and about:
            body = sources.MARKS.sub(" ", text).strip()
            key = _words(body)[:300]
            if key in seen:  # the same page fetched twice: one text, two ids
                twins[seen[key]].append(sid)
                continue
            seen[key] = sid
            whole.append({"id": f"{sid}#all", "source": sid, "twins": twins[sid], "pages": "",
                          "why": sorted({w for h in found for w in h["why"]}) or ["linked"], "points": sum(h["points"] for h in found),
                          "words": n_words, "text": body})
            continue
        # A chunk that names only the session is weak: keep it only when the text has nothing stronger.
        strong = [h for h in found if h["points"] >= 2] or found
        strong.sort(key=lambda h: (-h["points"], h["n"]))
        mine = []
        for h in strong:
            key = _words(h["text"])[:300]
            if key in seen and seen[key] != sid:
                if sid not in twins[seen[key]]:
                    twins[seen[key]].append(sid)
                continue
            seen[key] = sid
            mine.append({"id": h["id"], "source": sid, "twins": twins[sid], "pages": index.pages(h), "why": h["why"],
                         "points": h["points"], "n": h["n"], "words": len(h["text"].split()), "text": h["text"]})
        if mine:
            chunks[sid] = mine[:MAX_PER_SOURCE]
    long = _fair(chunks, MAX_CHUNKS)
    long.sort(key=lambda p: (p["source"], p["n"]))
    whole.sort(key=lambda p: -p["points"])
    return whole + long


# ---------------- reading ----------------

READ_SYSTEM = """You read passages from the jazz literature for one record. You extract what the passages say about \
this record. You add nothing from your own memory: a claim holds only what its passage states.

Write one claim for each statement that a passage makes about:
- this record as a whole: its sound, how it was made, what it changed, how it was received, what it meant in culture, \
in society or in history;
- one of its tracks, or a moment inside a track;
- the session and the band in the months around it, when it bears on the record: who joined, who left, why.

Skip a statement about another record, about another recording of the same tune, or about a player's life with no \
tie to this record. Many passages name the record only in passing: take what they say about it and nothing else. \
A passage that says nothing about this record gives no claim.

Each claim is an object with these fields:
- "text": one plain, dry sentence in your own words that states the thing itself: "Rashied Ali plays a second drum \
set on every track." Never open with "The passage states", "The author says" or "The source notes". No praise and no \
image of your own; the quote keeps the passage's phrasing. For an opinion, say whose it is in general terms: "The \
reviewer finds the rhythm section too loud." Use only names, dates and numbers that stand in the passage or in the \
record facts.
- "about": "record", "track" or "moment".
- "track": the slug of the track from the record facts, or null.
- "moment": where in the track, in the passage's own terms ("the opening", "Sanders's solo", "at 3:20"), or null.
- "topic": "sound", "culture", "society", "history", "reception", "session" or "other".
- "kind": "fact", or "judgement" for an opinion of the author or of the speaker.
- "speaker": the name of the person whose words the passage reports (a musician in an interview), or null.
- "quote": the words of the passage that state the claim. Copy them exactly, as one run of 4 to 60 words, with no \
ellipsis and no correction.
- "passage": the id of the passage.
- "lift": true when the quote is a sentence good enough to print as it stands: one complete thought, specific to \
this record, clear without its context. Most quotes are not.

Reply with one JSON object: {"claims": [...]}. An empty list is a good answer."""


def _source_line(sid: str, catalogue: dict) -> str:
    s = catalogue.get(sid)
    if not s:
        return sid
    return ", ".join(str(x) for x in (s["author"], s["title"], s["in"], s["year"] or "n.d.", s["kind"]) if x)


def batches(found: list, limit: int = BATCH_WORDS) -> list:
    out, cur, n = [], [], 0
    for p in found:
        if cur and n + p["words"] > limit:
            out.append(cur)
            cur, n = [], 0
        cur.append(p)
        n += p["words"]
    if cur:
        out.append(cur)
    return out


def read_messages(f: dict, batch: list, catalogue: dict) -> list:
    parts = []
    for p in batch:
        head = f"[passage {p['id']}] {_source_line(p['source'], catalogue)}" + (f", {p['pages']}" if p["pages"] else "")
        parts.append(f"{head}\n{p['text']}")
    user = "The record facts:\n" + json.dumps(_facts_for_model(f), ensure_ascii=False, indent=1) + "\n\nThe passages:\n\n" + "\n\n".join(parts)
    return [{"role": "system", "content": READ_SYSTEM}, {"role": "user", "content": user}]


def _facts_for_model(f: dict) -> dict:
    return {k: f[k] for k in ("title", "artist", "recorded", "label", "tracks", "players")} | (
        {"staff": f["staff"]} if f.get("staff") else {})


def facts_corpus(f: dict) -> list:
    texts = [f["title"], f["artist"], f["recorded"], f["label"], str(f.get("year") or ""), f.get("recorded_on") or ""]
    texts += [t["title"] for t in f["tracks"]]
    for p in f["players"] + f.get("staff", []):
        texts += [p["name"]] + p["roles"]
    return texts


def verify(raw: list, batch: list, f: dict, dropped: collections.Counter, examples: list | None = None) -> list:
    """Keep a claim only when code can stand behind it. `dropped` counts the reasons; `examples` keeps what was dropped."""
    examples = [] if examples is None else examples

    def drop(reason, c, detail=""):
        dropped[reason] += 1
        examples.append({"reason": reason, "detail": detail, "text": str(c.get("text") or "")[:300] if isinstance(c, dict) else "",
                         "quote": str(c.get("quote") or "")[:400] if isinstance(c, dict) else "",
                         "passage": str(c.get("passage") or "") if isinstance(c, dict) else ""})

    by_id = {p["id"]: p for p in batch}
    slugs = {t["slug"] for t in f["tracks"]}
    kept = []
    for c in raw if isinstance(raw, list) else []:
        if not isinstance(c, dict):
            drop("not an object", c)
            continue
        p = by_id.get(str(c.get("passage") or "").strip())
        text, quote = str(c.get("text") or "").strip(), str(c.get("quote") or "").strip()
        if p is None:
            drop("unknown passage", c)
            continue
        if not text or not quote:
            drop("no text or no quote", c)
            continue
        n = len(quote.split())
        if not QUOTE_WORDS[0] <= n <= QUOTE_WORDS[1] or "…" in quote or "..." in quote:
            drop("quote length or ellipsis", c)
            continue
        if sources.find(quote, p["text"]) is None:
            drop("quote not in the passage", c)
            continue
        corpus = textcheck.Corpus([p["text"]] + facts_corpus(f))
        miss = textcheck.held(text, corpus)
        if miss:
            drop("a name or number from outside the passage", c, ", ".join(w for _, w in miss))
            continue
        about = c.get("about") if c.get("about") in ABOUT else "record"
        track = c.get("track") if c.get("track") in slugs else None
        if about != "record" and track is None:
            about = "record"
        speaker = str(c.get("speaker") or "").strip() or None
        if speaker and textcheck.held(speaker, corpus):
            speaker = None
        kept.append({
            "text": text, "about": about, "track": track if about != "record" else None,
            "moment": (str(c.get("moment") or "").strip() or None) if about == "moment" else None,
            "topic": c.get("topic") if c.get("topic") in TOPICS else "other",
            "kind": "judgement" if c.get("kind") == "judgement" else "fact",
            "speaker": speaker, "quote": quote, "passage": p["id"], "source": p["source"], "pages": p["pages"],
            "lift": c.get("lift") is True,
        })
    return kept


def read(f: dict, found: list, reader: str, ledger: Path | None, effort: str = "low", workers: int = 8, chat=None, log=print):
    """Read every batch. Returns {claims, dropped, examples, failed}."""
    import concurrent.futures

    catalogue = content.load_sources()
    dropped, failed, claims, examples = collections.Counter(), [], [], []

    def one(i_batch):
        i, batch = i_batch
        reply = ledger_mod.call(reader, read_messages(f, batch, catalogue), ledger=ledger, what="read", record=f["id"],
                                effort=effort, timeout=TIMEOUT, chat=chat, batch=i, passages=len(batch))
        return reply.get("claims")

    todo = list(enumerate(batches(found)))
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(one, b): b for b in todo}
        for fut in concurrent.futures.as_completed(futures):
            i, batch = futures[fut]
            try:
                raw = fut.result()
            except (model.ModelError, ledger_mod.ReplyError) as e:
                failed.append({"batch": i, "error": str(e)[:200], "passages": [p["id"] for p in batch]})
                log(f"  batch {i}: FAILED {e}")
                continue
            kept = verify(raw, batch, f, dropped, examples)
            claims += kept
            log(f"  batch {i}: {len(raw or [])} claims, {len(kept)} kept")
    claims.sort(key=lambda c: (c["source"], c["passage"], c["text"]))
    return {"claims": claims, "dropped": dict(dropped), "examples": examples, "failed": failed}


# ---------------- grouping ----------------

GROUP_SYSTEM = """You get numbered claims about one jazz record, taken from different sources. The purpose is to \
count how many sources make the same point. Put two claims in one group when they make the same point about the \
same thing, also when the words differ and when one adds a detail that the other lacks. Example: "The band has two \
drummers", "A second drummer joined for this session" and "Both drummers play on every track" make one point. \
Claims on one subject that say different things stay apart: "The reviewer finds the second drummer too loud" is \
another point.

For each group write "point": one plain, dry sentence that states what its claims share. Use only names, dates \
and numbers that stand in those claims.

Reply with one JSON object: {"groups": [{"point": "…", "ids": [1, 5, 9]}]}. List only groups of two or more claims. \
A claim sits in one group at most."""


def scopes(claims: list) -> dict:
    """The claims by scope: the record, or one track. Only claims of one scope can make one point."""
    out = collections.defaultdict(list)
    for i, c in enumerate(claims):
        out[c["track"] or ""].append(i)
    return dict(out)


def group_messages(claims: list, ids: list) -> list:
    lines = []
    for n, i in enumerate(ids, 1):
        c = claims[i]
        lines.append(f"{n}. " + (f"[{c['moment']}] " if c.get("moment") else "") + c["text"])
    return [{"role": "system", "content": GROUP_SYSTEM}, {"role": "user", "content": "\n".join(lines)}]


def group(claims: list, reader: str, ledger: Path | None, record: str, effort: str = "low", chat=None, log=print) -> tuple:
    """One grouping call per scope. Returns (groups as lists of claim indexes with their point, failures)."""
    import concurrent.futures

    out, failed = [], []

    def one(item):
        scope, ids = item
        for attempt in (1, 2):  # a reasoning model now and then spends its whole output on thinking: one more try
            try:
                reply = ledger_mod.call(reader, group_messages(claims, ids), ledger=ledger, what="group", record=record,
                                        effort=effort, timeout=TIMEOUT, chat=chat, scope=scope or "record", claims=len(ids))
                break
            except (model.ModelError, ledger_mod.ReplyError):
                if attempt == 2:
                    raise
        found = []
        for g in reply.get("groups") or []:
            if not isinstance(g, dict):
                continue
            mine = [ids[n - 1] for n in g.get("ids") or [] if isinstance(n, int) and 1 <= n <= len(ids)]
            if len(set(mine)) >= 2:
                found.append({"ids": sorted(set(mine)), "point": str(g.get("point") or "").strip()})
        return found

    todo = [(scope, ids) for scope, ids in scopes(claims).items() if len(ids) > 1]
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        futures = {pool.submit(one, t): t for t in todo}
        for fut in concurrent.futures.as_completed(futures):
            scope = futures[fut][0]
            try:
                out += fut.result()
            except (model.ModelError, ledger_mod.ReplyError) as e:
                failed.append({"batch": f"group:{scope or 'record'}", "error": str(e)[:200]})
                log(f"  grouping of {scope or 'record'} FAILED: {e}")
    return out, failed


def family(sid: str, catalogue: dict, twin_of: dict) -> str:
    """Two sources of one family are not independent: the same text, or the same author."""
    sid = twin_of.get(sid, sid)
    s = catalogue.get(sid) or {}
    author = content._author_key(s.get("author") or "").lower()
    return f"author:{author}" if author else f"source:{sid}"


def merge(claims: list, groups: list, catalogue: dict, twin_of: dict) -> list:
    """Claims in, pack claims out: one per group, with its support and its count of independent sources.

    `groups` is [{ids: [claim indexes], point}]. A group's point becomes the text of the claim when every name and
    number of it stands in the claims of the group; else the plainest claim of the group gives the text.
    """
    parent, point = list(range(len(claims))), {}

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for g in groups:
        ids = [i for i in g["ids"] if 0 <= i < len(claims)]
        # A model may put a track claim with a record claim: code keeps the scopes apart.
        by_scope = collections.defaultdict(list)
        for i in ids:
            by_scope[claims[i]["track"] or ""].append(i)
        for same in by_scope.values():
            for i in same[1:]:
                parent[root(i)] = root(same[0])
            if len(same) > 1 and len(by_scope) == 1 and g.get("point"):
                point[same[0]] = g["point"]
    sets = collections.defaultdict(list)
    for i in range(len(claims)):
        sets[root(i)].append(i)
    out = []
    for idx in sets.values():
        members = [claims[i] for i in idx]
        families, quotes_seen, support = {}, {}, []
        for m in sorted(members, key=lambda m: (not m["lift"], m["source"])):
            fam = family(m["source"], catalogue, twin_of)
            # The same words in two sources: one reprints or cites the other.
            fam = quotes_seen.setdefault(sources.norm(m["quote"]), fam)
            families.setdefault(fam, m["source"])
            support.append({k: m[k] for k in ("source", "quote", "pages", "speaker", "lift", "kind")} | {"family": fam})
        head = min(members, key=lambda m: (m["kind"] != "fact", len(m["text"])))
        text = head["text"]
        shared = next((point[i] for i in idx if i in point), "")
        if shared and not textcheck.held(shared, textcheck.Corpus([m["text"] for m in members])):
            text = shared
        moments = [m["moment"] for m in members if m.get("moment")]
        about = "moment" if moments else ("track" if head["track"] else "record")
        out.append({
            "text": text, "about": about, "track": head["track"], "moment": moments[0] if moments else None,
            "topic": collections.Counter(m["topic"] for m in members).most_common(1)[0][0],
            "kind": "fact" if any(m["kind"] == "fact" for m in members) else "judgement",
            "weight": len(families), "sources": sorted(set(families.values())), "support": support,
            "said_as": sorted({m["text"] for m in members if m["text"] != text}),
        })
    out.sort(key=lambda c: (-c["weight"], c["about"] != "record", c["track"] or "", c["text"]))
    for i, c in enumerate(out, 1):
        c["id"] = f"c{i}"
    return out


def featured(f: dict, claims: list) -> str | None:
    """The track with the most independent sources. A tie goes to the track with more claims, then to the earlier one."""
    fams, count = collections.defaultdict(set), collections.Counter()
    for c in claims:
        if c["track"]:
            fams[c["track"]] |= {s["family"] for s in c["support"]}
            count[c["track"]] += 1
    order = [t["slug"] for t in f["tracks"]]
    best = sorted(fams, key=lambda t: (-len(fams[t]), -count[t], order.index(t)))
    return best[0] if best else None


# ---------------- the pack ----------------


def build(record: str, reader: str = READER, ledger: Path | None = None, effort: str = "low", found: list | None = None,
          conn=None, chat=None, log=print, read_file: Path | None = None, grouper: str | None = None) -> dict:
    """The pack of one record. `read_file` keeps the verified claims of the reading: a second build groups them again
    and reads nothing. `grouper` is the model that groups; the reader by default."""
    conn = conn or store.reader()
    f = facts(conn, record)
    if found is None:
        found = passages(f, linked_sources(conn, record))
    log(f"{record}: {len(found)} passages, {sum(p['words'] for p in found):,} words, {len({p['source'] for p in found})} sources; reader {reader}")
    if read_file and read_file.exists():
        got = json.loads(read_file.read_text())
        log(f"  the reading is kept: {read_file.name}")
    else:
        got = read(f, found, reader, ledger, effort=effort, chat=chat, log=log)
        if read_file:
            read_file.parent.mkdir(parents=True, exist_ok=True)
            read_file.write_text(json.dumps(got, ensure_ascii=False, indent=1) + "\n")
    claims, dropped, failed = got["claims"], got["dropped"], list(got["failed"])
    catalogue = content.load_sources()
    twin_of = {t: p["source"] for p in found for t in p["twins"]}
    groups, group_failed = group(claims, grouper or reader, ledger, record, effort=effort, chat=chat, log=log)
    failed += group_failed
    merged = merge(claims, groups, catalogue, twin_of)
    used = sorted({s["source"] for c in merged for s in c["support"]})
    src = {}
    for sid in used:
        info, s = index.source_info(sid, catalogue), catalogue.get(sid) or {}
        src[sid] = {"short": info["short"], "cite": info["cite"], "url": info["href"], "author": s.get("author", ""),
                    "title": s.get("title", ""), "venue": s.get("in", ""), "year": s.get("year"), "kind": s.get("kind", ""),
                    "stance": s.get("stance", "unset"), "family": family(sid, catalogue, twin_of)}
    return {
        "version": VERSION, "record": record, "reader": reader, "grouper": grouper or reader, "effort": effort,
        "built_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "facts": f, "featured": featured(f, merged), "sources": src, "claims": merged,
        "stats": {
            "passages": len(found), "passage_words": sum(p["words"] for p in found), "sources_read": len({p["source"] for p in found}),
            "claims_read": len(claims) + sum(dropped.values()), "claims_kept": len(claims), "dropped": dropped,
            "claims": len(merged), "repeated": sum(1 for c in merged if c["weight"] > 1), "sources_used": len(used),
            "failed": failed,
        },
    }


def summary(pack: dict) -> str:
    s, by = pack["stats"], collections.Counter()
    for c in pack["claims"]:
        by[c["about"]] += 1
    top = "\n".join(f"    {c['weight']} × [{c['track'] or 'record'}] {c['text']}" for c in pack["claims"][:12])
    return (f"{pack['record']} ({pack['reader']}): {s['passages']} passages, {s['passage_words']:,} words, {s['sources_read']} sources read\n"
            f"  claims: {s['claims_read']} read, {s['claims_kept']} kept, dropped {s['dropped']}\n"
            f"  pack: {s['claims']} claims ({dict(by)}), {s['repeated']} with two or more independent sources, {s['sources_used']} sources used\n"
            f"  featured: {pack['featured']}; failed batches: {len(s['failed'])}\n{top}")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("record")
    ap.add_argument("--reader", default=READER)
    ap.add_argument("--effort", default="low")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--ledger", type=Path)
    ap.add_argument("--read-file", type=Path, help="keep the reading here; a second run groups it again and reads nothing")
    ap.add_argument("--grouper", help="the model that groups the claims (default: the reader)")
    ap.add_argument("--passages-only", action="store_true", help="print what would be read and stop: no model call")
    args = ap.parse_args(argv)
    conn = store.reader()
    f = facts(conn, args.record)
    found = passages(f, linked_sources(conn, args.record))
    if args.passages_only:
        for p in found:
            print(f"{p['points']:3} {p['words']:6} {p['id']:44} {','.join(p['why'])}")
        print(f"{len(found)} passages, {sum(p['words'] for p in found):,} words, {len({p['source'] for p in found})} sources")
        return
    pack = build(args.record, args.reader, args.ledger, args.effort, found=found, conn=conn, read_file=args.read_file, grouper=args.grouper)
    print(summary(pack))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(pack, ensure_ascii=False, indent=1) + "\n")
    if pack["stats"]["failed"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
