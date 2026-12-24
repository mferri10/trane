"""What the literature claims about people and ideas (trane-a107)."""

import argparse
import collections
import concurrent.futures
import hashlib
import json
import multiprocessing
import re
import zlib

from trane import sources
from trane.ask import chapters as finder
from trane.ask import index
from trane.v2 import pack, store, textcheck

PIECE_WORDS = 1500       # what a reader marks as one piece: a claim says in which piece its quote stands
SHINGLE, SAMPLE = 8, 64  # the copies: runs of 8 words, one in 64 of them
COPY_SHARE = 0.6         # a text with this share of its runs in a longer text is a copy of it
SKIP = re.compile(r"^\W*(index|(selected |general |select )?bibliograph|acknowledg|(selected |select |a )?discograph|(end)?notes\b|references|"
                  r"(table of )?contents|appendix|works cited|credits|permissions|also by|about the author|copyright|list of|filmograph)", re.I)
ENDS = re.compile(r"[.!?][”\"’')\]]*$")


def _prints(text: str) -> set:
    ws = re.findall(r"[^\W_]+", text.lower())
    return {h for i in range(len(ws) - SHINGLE + 1) if (h := zlib.crc32(" ".join(ws[i:i + SHINGLE]).encode())) % SAMPLE == 0}


def copies(texts: dict) -> dict:
    """{copy: the longer text that holds it}. A reprint is one voice, and it is read once."""
    prints = {sid: _prints(t) for sid, t in texts.items()}
    order = sorted(prints, key=lambda s: (-len(prints[s]), s))
    where, out = collections.defaultdict(list), {}
    for sid in order:
        hits = collections.Counter(o for h in prints[sid] for o in where[h])
        best = hits.most_common(1)
        if best and len(prints[sid]) >= 3 and best[0][1] >= COPY_SHARE * len(prints[sid]):
            out[sid] = best[0][0]
            continue
        for h in prints[sid]:
            where[h].append(sid)
    return out


def pieces(sid: str, text: str, limit: int = PIECE_WORDS) -> list:
    """The text in pieces that end at a sentence and never cross a chapter: [{n, source, chapter, title, first, last, text}].
    `text` keeps the line ends of the stored text, so that a quote is found in it as it is in the whole."""
    spans, page = [], None      # (start, end, page) of each word; the same words that the chapter offsets count
    at = 0
    for m in list(index.PAGE.finditer(text)) + [None]:
        stop = m.start() if m else len(text)
        spans += [(w.start(), w.end(), page) for w in re.compile(r"\S+").finditer(text, at, stop)]
        if m:
            page = int(m.group(1)) if m.group(1) else page
            at = m.end()
    marks = list(finder.find(text)[1]) or [(0, "")]
    if marks[0][0] > 0:
        marks.insert(0, (0, ""))
    out = []
    for k, (a, title) in enumerate(marks):
        end = min(marks[k + 1][0] if k + 1 < len(marks) else len(spans), len(spans))
        if SKIP.match(title) or finder.back_matter(title):
            continue
        while a < end:
            b = min(a + limit, end)
            if end - b < limit // 4:
                b = end
            else:
                b = next((c for c in range(b, max(a + limit // 2, b - 300), -1) if ENDS.search(text[spans[c - 1][0]:spans[c - 1][1]])), b)
            body = index.PAGE.sub("\n", text[spans[a][0]:spans[b - 1][1]])
            if pack.prose_share(body) >= pack.PROSE_MIN:
                out.append({"n": len(out) + 1, "source": sid, "chapter": k + 1 if title else None, "title": title, "words": b - a,
                            "first": spans[a][2], "last": spans[b - 1][2], "text": body})
            a = b
    return out


def library(only: list | None = None) -> tuple[dict, dict]:
    """({source: text}, {copy: original}) of every stored text that can be read."""
    texts = {}
    for sid in only or store.catalogue():
        t = sources.text_of(sid)
        if t is not None and not sources.thin(t):
            texts[sid] = t
    return texts, copies(texts)


# ---------------- the reading queue ----------------

WORK = store.DIR / "claims"      # guide.md, queue/<slice>/NN.txt + pieces.json, out/<slice>.json
SLICE_WORDS, FILE_WORDS = 60000, 9000    # what one reader reads, and what one file of it holds
# The schools of criticism first, so that a run that stops has read the best texts.
ORDER = ("social", "historiography", "formal", "interaction", "idiom", "musician", "unset", "press", "reference")

# A stored issue of a trade or hi-fi magazine holds a page or two on jazz (trane-a100). Its other pages are not read. A
# jazz magazine is read whole.
GENERAL = re.compile(r"worldradiohistory\.com/(?!.*(?:down-?beat|coda|jazz))", re.I)
JAZZ = re.compile(r"\b(?:jazz\w*|be-?bop|hard bop|improvis\w*|avant-?garde|dixieland|ragtime|free music)\b", re.I)


def _people() -> re.Pattern:
    conn = store.reader()
    try:
        names = {r[0] for r in conn.execute("SELECT name FROM tags WHERE type = 'person'") if len(r[0].split()) > 1}
    finally:
        conn.close()
    return re.compile(r"(?<!\w)(?:" + "|".join(sorted(map(re.escape, names), key=len, reverse=True)) + r")(?!\w)", re.I) if names else re.compile(r"(?!)")


def on_jazz(text: str, people: re.Pattern) -> bool:
    """The page says a word of jazz, or names two musicians whom the store knows."""
    return bool(JAZZ.search(text)) or len({m.group().lower() for m in people.finditer(text)}) > 1


def _cite(sid: str, catalogue: dict) -> str:
    s = catalogue.get(sid) or {}
    return ", ".join(str(x) for x in (s.get("author") or "no author", s.get("title"), s.get("in"), s.get("year")) if x)


def queue(work=None, only: list | None = None, log=print) -> list:
    """Cuts every text that no reading holds yet into slices: a slice is what one reader reads. Returns the new slices."""
    work = work or WORK
    catalogue = store.catalogue()
    done = {p["source"] for f in work.glob("queue/*/pieces.json") for p in json.loads(f.read_text()).values()}
    texts, twin = library(only)
    twins = collections.defaultdict(list)
    for c, o in twin.items():
        twins[o].append(c)
    ids = [s for s in texts if s not in twin and s not in done]
    rank = {k: i for i, k in enumerate(ORDER)}
    ids.sort(key=lambda s: (rank.get((catalogue.get(s) or {}).get("stance") or "unset", len(ORDER)), -len(texts[s]), s))
    with concurrent.futures.ProcessPoolExecutor(8, mp_context=multiprocessing.get_context("fork")) as pool:
        cut = list(pool.map(pieces, ids, [texts[s] for s in ids], chunksize=4))
    general = {s for s in ids if GENERAL.search((catalogue.get(s) or {}).get("url") or "")}
    if general:
        people, whole = _people(), sum(p["words"] for ps in cut for p in ps)
        cut = [[p for p in ps if s not in general or on_jazz(p["text"], people)] for s, ps in zip(ids, cut)]
        log(f"{len(general)} issues of general magazines: {whole - sum(p['words'] for ps in cut for p in ps):,} words with no jazz left out")
    slices, now, size = [], [], 0
    for p in (p for ps in cut for p in ps):
        # A slice closes when it is full; a text of its own size or less is not cut for a few words.
        if size + p["words"] > SLICE_WORDS * (1.15 if now and now[-1]["source"] == p["source"] else 1):
            slices.append(now)
            now, size = [], 0
        now.append(p)
        size += p["words"]
    if now:
        slices.append(now)
    start = max((int(d.name) for d in work.glob("queue/*") if d.name.isdigit()), default=0)
    names = []
    for k, sl in enumerate(slices, start + 1):
        folder = work / "queue" / f"{k:03d}"
        folder.mkdir(parents=True)
        files, words = [[]], 0
        seen = None
        for n, p in enumerate(sl, 1):
            p["n"] = n
            if words and words + p["words"] > FILE_WORDS:
                files.append([])
                words, seen = 0, None
            head = ""
            if p["source"] != seen:
                seen = p["source"]
                head = f"##### text {seen}: {_cite(seen, catalogue)}\n"
                if twins[seen]:
                    head += "This page can hold pieces of several authors. Its other ids:\n" + \
                        "".join(f"  {t}: {_cite(t, catalogue)}\n" for t in sorted(twins[seen]))
                head += "\n"
            files[-1].append(head + f"=== piece {n}" + (f" | {p['title']}" if p["title"] else "") + f" ===\n{p['text'].strip()}\n")
            words += p["words"]
        for i, f in enumerate(files, 1):
            (folder / f"{i:02d}.txt").write_text("\n".join(f))
        (folder / "pieces.json").write_text(json.dumps(
            {str(p["n"]): {x: p[x] for x in ("source", "chapter", "title", "first", "last", "words")} | {"ids": [p["source"], *sorted(twins[p["source"]])]}
             for p in sl}, ensure_ascii=False, indent=0))
        names.append(folder.name)
    log(f"{len(ids)} texts, {sum(p['words'] for ps in cut for p in ps):,} words, {len(names)} slices")
    return names


# ---------------- what a reader hands in ----------------

LINE_WORDS, OBJECT_WORDS, QUOTE_WORDS = 30, 8, (5, 60)     # a little over what the guide asks
TALKS_OF_TEXT = re.compile(r"^(?:the|this) (?:author|passage|text|book|article|writer|chapter)\b", re.I)
FIELDS = ("piece", "relation", "side", "subject", "subject_kind", "object", "object_kind", "line", "quote", "speaker", "weight")


def _bodies(folder) -> dict:
    """{piece: its text} of one slice, as its reader saw it."""
    out = {}
    for f in sorted(folder.glob("*.txt")):
        parts = re.split(r"(?m)^=== piece (\d+)(?: \| .*)? ===$", f.read_text())
        for n, body in zip(parts[1::2], parts[2::2]):
            out[n] = re.sub(r"(?s)\n##### text .*\Z", "", body)
    return out


def _plain(x) -> str:
    return " ".join(str(x or "").split())


def _joined(text: str) -> str:
    """One apostrophe, and the words that a line end splits."""
    return re.sub(r"(\w)[-\u00ad][ \t]*\n\s*(\w)", r"\1\2", text).replace("’", "'")


def _strange(line: str, corpus: textcheck.Corpus) -> list:
    """The names and numbers of a line that the text does not hold, in any case: a heading or a scan can write a name in capitals."""
    return [w for kind, w in textcheck.held(line.replace("’", "'"), corpus) if kind == "number" or w.lower() not in corpus.lower]


def _names(subject: str, text: str) -> bool:
    words = set(sources.norm(text).split())
    return any(w in words for w in sources.norm(subject).split() if len(w) > 2)


def checked(name: str, work=None) -> tuple[list, list]:
    """(claims, problems) of one slice. A claim stays when its quote stands in the piece, when each name and number of its
    line stands in the text that the slice holds of that source, and when the piece names its subject. A musician who speaks
    of himself for a whole piece of an interview counts when another piece of that text names him."""
    work = work or WORK
    folder = work / "queue" / name
    meta, body = json.loads((folder / "pieces.json").read_text()), _bodies(folder)
    catalogue = store.catalogue()
    raw = json.loads((work / "out" / f"{name}.json").read_text())
    known = {}
    for sid in {p["source"] for p in meta.values()}:
        ns = [n for n, p in meta.items() if p["source"] == sid]
        known[sid] = textcheck.Corpus([body[n].replace("’", "'") for n in ns] + [_joined(body[n]) for n in ns] + [meta[n]["title"] for n in ns] +
                                      [_cite(t, catalogue) for t in meta[ns[0]]["ids"]])
    out, bad, seen = [], [], set()
    for i, c in enumerate(raw):
        def no(why, i=i, c=c):
            bad.append(f"claim {i}: {why} | {_plain(c.get('line') if isinstance(c, dict) else c)[:90]}")
        if not isinstance(c, dict) or any(f not in c for f in FIELDS):
            no(f"missing {[f for f in FIELDS if f not in c] if isinstance(c, dict) else 'everything'}")
            continue
        n, x = str(c["piece"]), {f: _plain(c[f]) for f in FIELDS if f not in ("piece", "weight")}
        x["line"] = x["line"][:1].upper() + x["line"][1:]
        if n not in meta:
            no(f"no piece {n}")
        elif x["relation"] not in store.CLAIM_RELATIONS or x["side"] not in store.CLAIM_SIDES or c["weight"] not in (2, 3) \
                or x["subject_kind"] not in store.CLAIM_KINDS or x["object_kind"] not in store.CLAIM_KINDS:
            no("a relation, a side, a kind or a weight that the guide does not have")
        elif c.get("source") and c["source"] not in meta[n]["ids"]:
            no(f"source {c['source']} is no id of this text")
        elif not x["subject"] or not x["object"] or len(x["object"].split()) > OBJECT_WORDS:
            no("no subject or object, or an object that is too long")
        elif len(x["line"].split()) > LINE_WORDS or TALKS_OF_TEXT.match(x["line"]):
            no("the line is too long, or it speaks of the text")
        elif not QUOTE_WORDS[0] <= len(x["quote"].split()) <= QUOTE_WORDS[1]:
            no(f"the quote has {len(x['quote'].split())} words")
        elif sources.find(x["quote"], body[n]) is None:
            no(f"the quote does not stand in piece {n}")
        elif (miss := _strange(x["line"], known[meta[n]["source"]])):
            no(f"the line names what the text does not hold: {', '.join(miss)}")
        elif x["subject_kind"] in ("person", "group", "record", "label") and not _names(x["subject"], body[n] + " " + meta[n]["title"]) and not (
                sources.norm(x["speaker"]) == sources.norm(x["subject"]) and
                _names(x["subject"], " ".join(body[m] for m, p in meta.items() if p["source"] == meta[n]["source"]))):
            no(f"piece {n} does not name {x['subject']}")
        elif (key := (x["relation"], sources.norm(x["subject"]), sources.norm(x["quote"]))) in seen:
            no("the same claim twice")
        else:
            seen.add(key)
            p = meta[n]
            pages = "" if p["first"] is None else str(p["first"]) if p["first"] == p["last"] else f"{p['first']}–{p['last']}"
            x["speaker"] = "" if x["speaker"].lower() in ("none", "null") else x["speaker"]
            out.append(x | {"weight": c["weight"], "source": c.get("source") or p["source"], "read_in": p["source"], "ids": p["ids"], "piece": int(n),
                            "chapter": p["chapter"], "chapter_title": p["title"], "pages": pages})
    return out, bad


# ---------------- into the store ----------------

MADE_BY = "claude-opus-5-6 claims-1"
BANDS = re.compile(r"(?:'s)?\s+(?:trio|quartet|quintet|sextet|septet|octet|nonet|big band|band|group|orchestra|and his orchestra|& his orchestra)$", re.I)
TYPES = {"person": ("person",), "group": ("person",), "label": ("label",), "place": ("place",), "style": ("style", "era"), "era": ("era", "style"),
         "term": ("term", "style", "tune"), "idea": ("term", "style")}


class Names:
    """Which tag or record of the store a name stands for. A name that two tags share stands for none."""

    def __init__(self, conn):
        self.tags = collections.defaultdict(set)
        for t in conn.execute("SELECT id, type, name, aliases FROM tags"):
            for n in [t["name"], *(store.loads(t["aliases"]) or [])]:
                self.tags[t["type"], self.key(n, t["type"])].add(t["id"])
        self.records = collections.defaultdict(list)
        for r in conn.execute("SELECT id, title, artist FROM records"):
            self.records[self.key(re.sub(r"\s*[(:].*", "", r["title"]))].append((r["id"], r["artist"]))

    @staticmethod
    def key(name: str, kind: str = "") -> str:
        k = re.sub(r"^the ", "", sources.norm(name.replace("’", "").replace("‐", "-")))
        return re.sub(r" (records?|recordings)$", "", k) if kind == "label" else k

    def find(self, name: str, kind: str, near: str = "") -> tuple:
        """(tag, record). `near` is the text that must name the artist of a record: many titles are plain words."""
        if kind == "record":
            words = set(sources.norm(near).split())
            hits = [r for r, artist in self.records.get(self.key(name), []) if words & {w for w in sources.norm(artist).split() if len(w) > 3}]
            return None, hits[0] if len(hits) == 1 else None
        for n in [name] + ([BANDS.sub("", name)] if kind == "group" else []):
            for t in TYPES.get(kind, ()):
                hits = self.tags.get((t, self.key(n, t)), ())
                if len(hits) == 1:
                    return next(iter(hits)), None
        return None, None


def link(conn) -> int:
    """Joins the names of the claims to the tags and the records. It runs again when a record brings new people in."""
    names, n = Names(conn), 0
    for c in conn.execute("SELECT * FROM claims").fetchall():
        near = f"{c['line']} {c['quote']} {c['subject']} {c['object']}"
        new = (*names.find(c["subject"], c["subject_kind"], near), *names.find(c["object"], c["object_kind"], near))
        if new != (c["subject_tag"], c["subject_record"], c["object_tag"], c["object_record"]):
            conn.execute("UPDATE claims SET subject_tag = ?, subject_record = ?, object_tag = ?, object_record = ? WHERE id = ?", (*new, c["id"]))
            n += 1
    return n


def claim_id(c: dict) -> str:
    return hashlib.sha1("|".join([c["source"], c["relation"], *(sources.norm(c[k]) for k in ("subject", "object", "quote"))]).encode()).hexdigest()[:12]


def gather(work=None, log=print) -> list:
    """The good claims of every slice that is read. The same words in two texts are kept once, under the text that is
    about them: the shorter one, which a longer page reprints."""
    work = work or WORK
    names = sorted(f.stem for f in (work / "out").glob("*.json"))
    with concurrent.futures.ProcessPoolExecutor(8, mp_context=multiprocessing.get_context("fork")) as pool:
        got = list(pool.map(checked, names, [work] * len(names)))
    refused = sum(len(bad) for _, bad in got)
    # A reader can name another id of a page that holds pieces of several authors: the words must stand in that text too.
    named = collections.defaultdict(set)
    for good, _ in got:
        for c in good:
            if c["source"] != c["read_in"]:
                named[c["source"]].add(c["quote"])
    gone = {(s, q) for s, qs in named.items() for q in sources.lost(sorted(qs), sources.MARKS.sub("\n", sources.text_of(s) or ""))}
    refused += sum((c["source"], c["quote"]) in gone for good, _ in got for c in good)
    size = collections.Counter()
    for f in work.glob("queue/*/pieces.json"):
        for p in json.loads(f.read_text()).values():
            size[p["source"]] += p["words"]
    seen, out = {}, []
    for c in sorted((c for good, _ in got for c in good if (c["source"], c["quote"]) not in gone), key=lambda c: (size[c["source"]], c["source"], c["piece"])):
        key = sources.norm(c["quote"])
        if any(sources.norm(o["subject"]) == sources.norm(c["subject"]) and o["source"] != c["source"] for o in seen.get(key, ())):
            continue
        seen.setdefault(key, []).append(c)
        out.append(c | {"id": claim_id(c)})
    out = list({c["id"]: c for c in out}.values())
    log(f"{len(names)} slices, {len(out)} claims, {refused} refused by the check")
    return out


COLUMNS = ("id", "source", "chapter", "chapter_title", "pages", "relation", "side", "subject", "subject_kind", "object", "object_kind", "line",
           "quote", "speaker", "weight", "made_by")


def load(conn, claims: list, made_by: str = MADE_BY) -> int:
    """Puts claims in the table. A claim that stands there keeps its row; its own group is itself until `group` runs."""
    n = 0
    # The same words about the same subject in a text that came later: a reprint of a claim that stands (trane-a100).
    stands = {(sources.norm(r["quote"]), sources.norm(r["subject"])): r["source"] for r in conn.execute("SELECT quote, subject, source FROM claims")}
    for c in claims:
        if stands.get((sources.norm(c["quote"]), sources.norm(c["subject"])), c["source"]) != c["source"]:
            continue
        row = [(c | {"made_by": made_by})[k] for k in COLUMNS]
        n += conn.execute(f"INSERT OR IGNORE INTO claims ({', '.join(COLUMNS)}, grp) VALUES ({', '.join('?' * (len(COLUMNS) + 1))})",
                          [*row, c["id"]]).rowcount
    return n


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="do", required=True)
    sub.add_parser("queue", help="cut the texts that no slice holds yet into slices")
    c = sub.add_parser("slice", help="check what a reader handed in for one slice")
    c.add_argument("name")
    sub.add_parser("load", help="put the claims of every slice that is read into the store, and join the names")
    sub.add_parser("sheets", help="write the lists that the readers of the groups compare")
    c = sub.add_parser("sets", help="check what a reader handed in for one sheet")
    c.add_argument("name")
    sub.add_parser("docket", help="write the disputes that the sheets gave, for the last reader")
    sub.add_parser("group", help="read the sets of every sheet: groups, voices, disputes")
    args = ap.parse_args(argv)
    from trane.v2 import claim_sets

    if args.do == "queue":
        queue()
    elif args.do == "load":
        found = gather()
        with store.writer() as conn:
            print(f"{load(conn, found)} new, {link(conn)} joined")
    elif args.do == "sheets":
        print("\n".join(claim_sets.sheets(store.reader(), WORK)))
    elif args.do == "sets":
        bad = claim_sets.refusals(store.reader(), WORK, args.name)
        print("\n".join(bad + [f"{len(bad)} refused"]))
    elif args.do == "docket":
        print(claim_sets.docket(store.reader(), WORK), "disputes")
    elif args.do == "group":
        with store.writer() as conn:
            claim_sets.apply(conn, WORK)
    elif args.do == "slice":
        good, bad = checked(args.name)
        print("\n".join(bad))
        print(f"{len(good)} good, {len(bad)} refused")


if __name__ == "__main__":
    main()
