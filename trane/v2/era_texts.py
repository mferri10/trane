"""The texts of the eras (trane-a121): the usual story from memory, the disputes from the sources.

Each era has one text of about 400 words. It opens with the usual story, which may rest on memory and then wears the
mark. Two or three disputes follow. A dispute is an argument of two voices that disagree, told in prose; its passages
stand under it, and it ends on one or two tracks to hear. Four steps make a text:

    pack      code      the era, its records, the disputes and the claims that touch its styles, its people, its records
    finder    a model   up to FOUND_MOST disputes: the question, two sides with their claims, what is at stake, the tracks
    window    code      the full passage around each claim, from the stored text; the notes and the section maps of the tracks
    writer    a model   the text, sentence by sentence, each with its passages or the mark of memory

`problems` is the check, and it decides alone: an era whose text fails twice has none. The first three texts are the ones
that Marco read and accepted (`era_texts_first.yaml`); they pass the same check, and the writer gets them as examples.
A text stands until a session writes it again: a new record in an era changes nothing (Marco, `op3` of trane-p11).

    uv run python -m trane.v2.era_texts list                          the eras, and who wrote the text of each
    uv run python -m trane.v2.era_texts load                          the accepted texts of `era_texts_first.yaml`
    uv run python -m trane.v2.era_texts pack <era>                    what the finder reads
    uv run python -m trane.v2.era_texts try <era> … --budget USD --out DIR      write to files; stores nothing
    uv run python -m trane.v2.era_texts write <era> … --budget USD    write and store; an era that has a text gets a new one
    uv run python -m trane.v2.era_texts store <file.json> …           store what `try` wrote, after the check
"""

import argparse
import collections
import functools
import json
import re
import sys
from pathlib import Path

from trane import content, sources
from trane.v2 import claim_sets, eras as eras_mod, ledger as ledger_mod, pack as pack_mod, provider, store, textcheck
from trane.v2.openai_batch import OutOfCredit

VERSION = "era-texts-1"
FINDER_PROMPT = Path(__file__).with_name("era_finder_prompt.md")
WRITER_PROMPT = Path(__file__).with_name("era_writer_prompt.md")
FIRST = Path(__file__).with_name("era_texts_first.yaml")
LEDGER = store.DIR / "era-texts-ledger.jsonl"
EFFORT = "medium"
TIMEOUT = 900

# What the finder reads. A number here bounds the eye of the model, never the store.
DISPUTES_MOST = 40
CLAIMS_MOST = 170
PER_NAME = 16            # claims about one person or one record: no one fills the list
SECOND_HOP = 6           # names outside the era that its claims bring up: what they quarrel over comes in too
FAR = 40                 # claims of those names in all
QUARRELS = 20            # claims against or by such a name, in the whole store
FOUND_MOST = 5           # disputes the finder may propose
SIDE_CLAIMS = 3          # claims of one side
WINDOW = (130, 190)      # words of the stored text before and after a claim

# The text.
DISPUTES = (2, 3)
STORY_WORDS = 130        # the story and the turn together
DISPUTE_WORDS = (55, 125)
TOTAL_WORDS = 450
HEAR_WORDS = 60
QUESTION_WORDS = 9
SHOWN_WORDS = (8, 110)   # a passage that stands under a dispute
FACTS = "facts"

INSTRUMENTS = ("soprano saxophone", "alto saxophone", "tenor saxophone", "baritone saxophone", "bass clarinet", "clarinet", "flute", "trumpet",
               "cornet", "flugelhorn", "trombone", "tuba", "french horn", "piano", "organ", "guitar", "violin", "cello", "vibraphone", "harp", "oboe")


# ---------------------------------------------------------------- the stored text of a source

@functools.lru_cache(maxsize=24)
def clean(source: str) -> str:
    """The stored text of a source for the eye: no page marks, one space between words, a word cut at a line end joined
    again. It keeps a real hyphen: one that the text writes elsewhere, or one between two whole words."""
    return _clean(sources.MARKS.sub(" ", sources.text_of(source) or ""))


def _clean(text: str) -> str:
    def word(w: str) -> bool:
        return w in textcheck.ordinary() or w in textcheck.COMMON

    def joined(m):
        left, right = m.group(1).lower(), m.group(2).lower()
        real = not m.group(2).islower() or f"{left}-{right}" in compounds or (word(left) and word(right) and not word(left + right) and left + right not in plain)
        return m.group(1) + ("-" if real else "") + m.group(2)

    plain = set(re.findall(r"[^\W\d_]+", text.lower()))
    compounds = set(re.findall(r"[^\W\d_]+-[^\W\d_]+", text.lower()))
    text = re.sub(r"\u00ad\s*", "", text)
    text = re.sub(r"([^\W\d_]+)(?:-[ \t]*| -)\n\s*([^\W\d_]+)", joined, text)
    return re.sub(r"\s+", " ", claim_sets.readable(text)).strip()


def stands(words: str, text: str) -> bool:
    """Do these words stand in the text, unbroken? Signs and case are free, words are not; no ellipsis skips ahead."""
    return any(q and f" {q} " in f" {sources.norm(text, join, fold)} "
               for fold, join in sources.TRIES for q in [sources.norm(words, fold=fold)])


def _locate(quote: str, text: str) -> tuple | None:
    """(start, end) of a quote in a clean text, by its words. A damaged word does not lose the place."""
    ws = re.findall(r"\w+", _clean(quote))
    for size in (len(ws), 12, 6, 4):
        for a in range(0, max(1, min(len(ws) - size + 1, 12))):
            part = ws[a:a + size]
            m = re.search(r"\W+".join(map(re.escape, part)), text, re.I) if len(part) >= min(4, len(ws)) else None
            if m:
                return m.start(), min(len(text), max(m.end(), m.start() + len(quote)))
    return None


def window(source: str, quote: str) -> str:
    """The passage around a claim: what comes before it and after it."""
    text = clean(source)
    at = _locate(quote, text)
    if at is None:
        return claim_sets.readable(quote)
    near = text[max(0, at[0] - 20 * WINDOW[0]):at[0]]   # a slice: a search from the start of a book is slow
    before = " ".join(near.split(" ")[-WINDOW[0] - 1:])
    after = " ".join(text[at[1]:at[1] + 20 * WINDOW[1]].split(" ")[:WINDOW[1] + 1])
    return before + text[at[0]:at[1]] + after


# ---------------------------------------------------------------- the pack

def _who(author: str, speaker: str) -> str:
    return f"{speaker}, in {author}" if speaker and speaker != author else author or speaker


def _names(conn, rid: str) -> tuple[set, set]:
    """(the person tags, the band names) that stand for a record: its artist, or the players of a band."""
    r = conn.execute("SELECT artist FROM records WHERE id = ?", (rid,)).fetchone()
    artist = (r["artist"] or "").lower()
    people = {c["id"]: c["name"] for c in conn.execute(
        "SELECT DISTINCT t.id, t.name FROM credits c JOIN tags t ON t.id = c.tag WHERE c.record = ? AND t.type = 'person'", (rid,))}
    lead = {i for i, n in people.items() if n.lower() in artist}
    return lead or set(people), set() if lead and len(artist) < 25 else {sources.norm(r["artist"])}


def _heads(conn) -> dict:
    return {c["id"]: dict(c) for c in conn.execute(
        "SELECT c.*, s.author, s.venue, s.year, s.title AS source_title FROM claims c JOIN sources s ON s.id = c.source WHERE c.id = c.grp")}


def _touches(c: dict, tags: set, records: set, bands: set) -> bool:
    return bool({c["subject_tag"], c["object_tag"]} & tags or {c["subject_record"], c["object_record"]} & records
                or bands and {sources.norm(c["subject"]), sources.norm(c["object"])} & bands)


def _main_name(c: dict, styles: set) -> str:
    """The person or the record that a claim is about: what `PER_NAME` counts."""
    for side in ("subject", "object"):
        if c[f"{side}_kind"] in ("person", "group", "record"):
            return c[f"{side}_tag"] or c[f"{side}_record"] or sources.norm(c[side])
    return next((t for t in (c["subject_tag"], c["object_tag"]) if t in styles), c["subject"])


def pack(conn, era_id: str) -> dict:
    """What the finder reads about one era."""
    era = next((e for e in eras_mod.stored(conn) if e["id"] == era_id), None)
    if era is None:
        raise KeyError(f"no era {era_id!r}")
    styles, records = set(era["tags"]), {r["record"] for r in era["records"]}
    people, bands = set(), set()
    for rid in records:
        p, b = _names(conn, rid)
        people |= p
        bands |= b
    heads = _heads(conn)
    mine = {i for i, c in heads.items() if _touches(c, styles | people, records, bands)}

    # The names outside the era that its claims bring up, and that much of the literature quarrels over (Marsalis, for Shipp
    # and Leo Smith): their own claims carry the quarrel too.
    own_names = {sources.norm(r["name"]) for r in conn.execute("SELECT id, name FROM tags WHERE type = 'person'") if r["id"] in people} | bands
    sides = {i: {sources.norm(c[x]) for x in ("subject", "object") if c[f"{x}_kind"] in ("person", "group")} for i, c in heads.items()
             if c["relation"] in ("against", "break")}
    quarrels = collections.Counter(n for ns in sides.values() for n in ns)
    known = {n for n, k in quarrels.items() if k >= QUARRELS and " " in n} - own_names
    said = collections.Counter(sources.norm(c[x]) for c in heads.values() for x in ("subject", "object"))
    here = " | ".join(f" {sources.norm(heads[i]['line'])} " for i in mine)
    # The most disputed first, by the share of its claims that are against something: a good sideman is in many claims and few quarrels.
    hop = sorted((n for n in known if here.count(f" {n} ") >= 2), key=lambda n: (-quarrels[n] / said[n], n))[:SECOND_HOP]

    refs: dict = {}
    ids: dict = {}

    def ref(cid: str) -> str:
        if cid not in ids:
            c = heads[cid]
            ids[cid] = f"C{len(ids) + 1}"
            refs[ids[cid]] = {"id": ids[cid], "claim": cid, "source": c["source"], "author": c["author"] or c["venue"] or c["source"], "speaker": c["speaker"],
                              "year": c["year"], "title": c["source_title"], "venue": c["venue"] or "", "pages": c["pages"], "relation": c["relation"], "line": c["line"],
                              "quote": c["quote"], "voices": c["voices"]}
        return ids[cid]

    disputes = []
    for d in conn.execute("SELECT a, b, point FROM claim_disputes"):
        a, b = heads.get(d["a"]), heads.get(d["b"])
        if not a or not b or not {d["a"], d["b"]} & mine:
            continue
        firsts = {a["relation"], b["relation"]} <= {"first", "brought"}   # who came first: thin material
        on_style = _touches(a, styles, set(), set()) or _touches(b, styles, set(), set())
        both = {d["a"], d["b"]} <= mine
        disputes.append(((firsts, not on_style, not both, -(a["voices"] + b["voices"]), d["a"]), d))
    disputes = [d for _, d in sorted(disputes, key=lambda x: x[0])[:DISPUTES_MOST]]
    listed = [{"point": d["point"], "a": ref(d["a"]), "b": ref(d["b"])} for d in disputes]

    disputed = {x for d in conn.execute("SELECT a, b FROM claim_disputes") for x in (d["a"], d["b"])}

    def weight(i: str) -> tuple:
        c = heads[i]
        return (-(2 * (c["relation"] in ("against", "break")) + (c["relation"] == "from") + (i in disputed) + (c["side"] == "society")
                  + (c["weight"] == 3) + 2 * bool({c["subject_tag"], c["object_tag"]} & styles) + min(c["voices"], 4) - 1), i)

    own, per = [], collections.Counter()
    for i in sorted(mine, key=weight):
        name = _main_name(heads[i], styles)
        if per[name] < (PER_NAME * 3 if name in styles else PER_NAME):
            per[name] += 1
            own.append(i)
    far = dict.fromkeys(i for n in hop for i in sorted((i for i, ns in sides.items() if i not in mine and n in ns), key=weight)[:FAR // len(hop)])
    claims = [ref(i) for i in own[:CLAIMS_MOST - len(far)] + list(far)]

    tracks = collections.defaultdict(list)
    for t in conn.execute("SELECT id, record, title FROM tracks ORDER BY record, disc, position"):
        tracks[t["record"]].append({"id": t["id"], "title": t["title"]})
    library = [{**dict(r), "tracks": tracks[r["id"]]} for r in conn.execute(
        "SELECT id, title, artist, year FROM records ORDER BY coalesce(recorded_on, year || '-12-31'), id")]
    others = [{"era": e["name"], "questions": [d["question"] for d in json.loads(t["sentences"])["disputes"]]}
              for t in conn.execute("SELECT era, sentences FROM texts WHERE kind = 'era' AND era <> ? ORDER BY id", (era_id,))
              for e in [conn.execute("SELECT name FROM eras WHERE id = ?", (t["era"],)).fetchone()]]
    return {"version": VERSION, "era": {k: era[k] for k in ("id", "name", "year_from", "year_to", "scope", "tags")},
            "records": sorted(records), "why": {r["record"]: r["reason"] for r in era["records"]}, "facts": {r: record_facts(conn, r) for r in sorted(records)},
            "disputes": listed, "claims": claims, "refs": refs, "library": library, "others": others, "hop": hop}


def _by(r: dict) -> str:
    return f"{_who(r['author'], r['speaker'])}, {r['year'] or 'n.d.'}"


def view(p: dict) -> str:
    """The pack as text: what the finder reads."""
    e, refs, mine = p["era"], p["refs"], set(p["records"])
    line = lambda i: f"[{i}] ({refs[i]['relation']}) {refs[i]['line']} — {_by(refs[i])}, in “{refs[i]['title']}”"  # noqa: E731
    out = [f"THE ERA: {e['name']}, {e['year_from']} to {e['year_to']}", f"Scope: {e['scope']}", "", "ITS RECORDS, WITH THEIR TRACKS"]
    for r in p["library"]:
        if r["id"] in mine:
            out += [f"{r['title']} — {r['artist']} ({r['year'] or 'n.d.'}): {p['why'][r['id']]}",
                    "  " + "; ".join(f"{t['id']} = {t['title']}" for t in r["tracks"][:16])]
    out += ["", "STORED DISPUTES: TWO CLAIMS THAT CONTRADICT EACH OTHER"]
    for d in p["disputes"]:
        out += [f"* {d['point']}", "  " + line(d["a"]), "  " + line(d["b"])]
    if not p["disputes"]:
        out.append("(none)")
    shown = {x for d in p["disputes"] for x in (d["a"], d["b"])}
    out += ["", "CLAIMS OF THE BOOKS ABOUT ITS STYLES, ITS PEOPLE AND THOSE THEY ARGUE WITH", *[line(i) for i in p["claims"] if i not in shown]]
    if p["others"]:
        out += ["", "QUESTIONS THAT THE TEXTS OF OTHER ERAS ASK ALREADY", *[f"{o['era']}: " + " / ".join(o["questions"]) for o in p["others"]]]
    out += ["", "THE OTHER RECORDS OF THE LIBRARY, WITH SOME OF THEIR TRACKS"]
    out += [f"{r['title']} — {r['artist']} ({r['year'] or 'n.d.'}): " + "; ".join(t["id"] for t in r["tracks"][:5]) for r in p["library"] if r["id"] not in mine]
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- the finder

def _family(author: str, source: str) -> str:
    return content._author_key(author or "").lower() or source


def find_problems(p: dict, answer: dict) -> list:
    """What code refuses in an answer of the finder."""
    ds = answer.get("disputes") if isinstance(answer, dict) else None
    if not isinstance(ds, list) or any(not isinstance(d, dict) for d in ds):
        return ["the answer needs a list `disputes` of objects"]
    bad = [f"{len(ds)} disputes; the most is {FOUND_MOST}"] if len(ds) > FOUND_MOST else []
    tracks = {t["id"] for r in p["library"] for t in r["tracks"]}
    for n, d in enumerate(ds, 1):
        at = f"dispute {n}"
        if not str(d.get("question") or "").strip().endswith("?"):
            bad.append(f"{at}: `question` is one question")
        if not str(d.get("stake") or "").strip():
            bad.append(f"{at}: `stake` is empty")
        sides = d.get("sides")
        if not isinstance(sides, list) or len(sides) < 2 or any(not isinstance(s, dict) or not isinstance(s.get("claims"), list) or not s["claims"] for s in sides):
            bad.append(f"{at}: two `sides` at least, each with `stand` and its `claims`")
            continue
        used = [c for s in sides for c in s["claims"]]
        lost = [str(c) for c in used if c not in p["refs"]]
        if lost:
            bad.append(f"{at}: no claim {', '.join(lost)} in the pack")
            continue
        if len({_family(p["refs"][c]["author"], p["refs"][c]["source"]) for c in used}) < 2:
            bad.append(f"{at}: all its claims stand in books of one author; a dispute rests on two sources by two authors")
        ts = d.get("tracks")
        if not isinstance(ts, list) or not 1 <= len(ts) <= 3 or any(t not in tracks for t in ts):
            bad.append(f"{at}: `tracks` names one to three track ids of the pack (record/track)")
    return bad


def _ask(messages: list, check, *, role: str, what: str, era: str, model_id: str | None, ledger, chat, mark: dict | None, effort: str = EFFORT) -> tuple:
    """(answer, problems left): one call, the check, one more call that names the misses."""
    model_id = model_id or provider.model_of(role)
    answer, bad = {}, []
    for attempt in (1, 2):
        answer = ledger_mod.call(model_id, messages, ledger=ledger, what=what, record=era, effort=effort, timeout=TIMEOUT, chat=chat, attempt=attempt, **(mark or {}))
        bad = check(answer)
        if not bad:
            break
        messages = messages + [{"role": "assistant", "content": json.dumps(answer, ensure_ascii=False)},
                               {"role": "user", "content": "Code refused this answer. Each line names one miss:\n" + "\n".join(f"- {b}" for b in bad) +
                                "\n\nSend the whole answer again in the same JSON shape. Keep what was right. To mend a miss, take the word out or say "
                                "it with what the passages hold; never invent a ground."}]
    return answer, bad


def find(p: dict, *, model_id=None, ledger=None, chat=None, mark=None) -> tuple:
    msgs = [{"role": "system", "content": FINDER_PROMPT.read_text()}, {"role": "user", "content": view(p)}]
    return _ask(msgs, lambda a: find_problems(p, a), role="curator", what="era-finder", era=p["era"]["id"], model_id=model_id, ledger=ledger, chat=chat, mark=mark)


# ---------------------------------------------------------------- what the writer sees

def record_facts(conn, rid: str) -> dict:
    """The facts of a record, with the instrument of a player whom the discography credits track by track."""
    f = pack_mod.facts(conn, rid)
    for p in f["players"]:
        p["roles"] = p["roles"] or [r[0] for r in conn.execute(
            "SELECT DISTINCT c.role FROM credits c JOIN tags g ON g.id = c.tag WHERE c.record = ? AND g.name = ? AND c.role <> ''", (rid, p["name"]))]
    return f


def track_facts(conn, tid: str) -> dict | None:
    """A track as the listening line may speak of it: the credits, the notes that passed their check, the section map."""
    t = conn.execute("SELECT t.id, t.title, t.record, r.title AS album, r.artist, r.year, r.recorded, r.label FROM tracks t JOIN records r ON r.id = t.record "
                     "WHERE t.id = ?", (tid,)).fetchone()
    if t is None:
        return None
    from trane.evidence import core

    path = core.EVIDENCE / t["record"] / tid.split("/", 1)[1] / "hearing.json"
    sections = json.loads(path.read_text()).get("sections") or [] if path.exists() else []
    f = record_facts(conn, t["record"])
    slug = tid.split("/", 1)[1]
    players = [{"name": x["name"], "roles": x["roles"]} for x in f["players"] if not x["tracks"] or slug in x["tracks"]]
    writers = [w[0] for w in conn.execute("SELECT DISTINCT g.name FROM track_works w JOIN work_credits c ON c.mb_work = w.mb_work JOIN tags g ON g.id = c.tag "
                                          "WHERE w.track = ?", (tid,))]
    return dict(t) | {"players": players, "writers": writers, "sections": [{"start": s["start"], "what": s["what"]} for s in sections],
                      "notes": [{"t": n["t"], "body": n["body"]} for n in conn.execute(
                          "SELECT t, body FROM texts WHERE kind IN ('note', 'featured') AND track = ? ORDER BY kind, t", (tid,))]}


def clock(t: float) -> str:
    return f"{int(t) // 60}:{int(t) % 60:02d}"


def material(conn, p: dict, found: list) -> dict:
    """The pack of the writer: the era, and for each dispute its passages (`P1`, …) and its tracks."""
    passages, tracks, disputes, made = {}, {}, [], {}
    for d in found:
        sides = []
        for s in d["sides"]:
            mine = []
            for c in s["claims"][:SIDE_CLAIMS]:
                if c not in made:
                    r = p["refs"][c]
                    made[c] = f"P{len(passages) + 1}"
                    passages[made[c]] = {"id": made[c], "claim": r["claim"], "source": r["source"], "author": r["author"], "speaker": r["speaker"], "year": r["year"],
                                         "title": r["title"], "venue": r["venue"], "pages": r["pages"], "line": r["line"], "text": window(r["source"], r["quote"])}
                mine.append(made[c])
            sides.append({"stand": str(s.get("stand") or ""), "passages": mine})
        for t in d["tracks"]:
            tracks.setdefault(t, track_facts(conn, t))
        disputes.append({"question": d["question"].strip(), "stake": d["stake"].strip(), "sides": sides, "tracks": d["tracks"]})
    return {"version": VERSION, "era": p["era"], "records": p["records"], "facts": p["facts"], "passages": passages, "tracks": tracks, "disputes": disputes}


def _track_lines(t: dict) -> list:
    out = [f"[{t['id']}] {t['title']}, on {t['album']} by {t['artist']} ({t['year'] or 'n.d.'}). Recorded: {t['recorded'] or 'unknown'}."
           + (f" Written by {', '.join(t['writers'])}." if t["writers"] else ""),
           "  Credits: " + ("; ".join(x["name"] + (f" ({', '.join(x['roles'][:3])})" if x["roles"] else "") for x in t["players"][:14]) or "none")]
    out += [f"  note{' at ' + clock(n['t']) if n['t'] is not None else ''}: {n['body']}" for n in t["notes"]]
    return out + [f"  map at {clock(s['start'])}: {s['what']}" for s in t["sections"]]


def writer_view(m: dict) -> str:
    e = m["era"]
    out = [f"THE ERA: {e['name']}, {e['year_from']} to {e['year_to']}", f"Scope: {e['scope']}", "", "ITS RECORDS (ref: facts)"]
    for f in m["facts"].values():
        out.append(f"{f['title']} — {f['artist']} ({f['year'] or 'n.d.'}). Recorded: {f['recorded'] or 'unknown'}. Players: "
                   + "; ".join(x["name"] + (f" ({', '.join(x['roles'][:2])})" if x["roles"] else "") for x in f["players"][:14]))
    out += ["", f"THE DISPUTES THAT THE FINDER PROPOSES ({len(m['disputes'])})"]
    shown = set()
    for d in m["disputes"]:
        out += ["", f"=== {d['question']}", f"At stake: {d['stake']}"]
        for s in d["sides"]:
            out.append(f"-- a side: {s['stand']}")
            for i in s["passages"]:
                x = m["passages"][i]
                out.append(f"[{i}] {_by(x)}, in “{x['title']}”" + (f", p. {x['pages']}" if x["pages"] else "") + (" (above)" if i in shown else f". A reader noted: {x['line']}\n{x['text']}"))
                shown.add(i)
        out.append("Tracks: " + ", ".join(d["tracks"]))
    out += ["", "THE TRACKS", *[line for t in m["tracks"].values() if t for line in _track_lines(t)]]
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- the check

def _words(sentences: list) -> int:
    return sum(textcheck.words(s["text"]) for s in sentences)


def _bare(text: str) -> str:
    return textcheck.QUOTED.sub(textcheck._blank, text)


def _facts_corpus(m: dict) -> list:
    return [x for f in m["facts"].values() for x in pack_mod.facts_corpus(f)] + [m["era"]["name"], m["era"]["scope"], str(m["era"]["year_from"]), str(m["era"]["year_to"]),
                                                                              str(len(m["records"]))]


def _passage_texts(x: dict) -> list:
    return [x["text"], x["line"], x["author"], x["speaker"] or "", x["title"], x.get("venue") or "", str(x["year"] or ""), str(x.get("said") or "")]


def _track_texts(t: dict) -> list:
    return [t["title"], t["album"], t["artist"], str(t["year"] or ""), t["recorded"] or "", t["label"] or "", *t["writers"], *[y for x in t["players"] for y in [x["name"], *x["roles"]]],
            *[n["body"] for n in t["notes"]], *[s["what"] for s in t["sections"]], *[clock(x) for x in _starts(t)]]


def _starts(t: dict) -> list:
    return [s["start"] for s in t["sections"]] + [n["t"] for n in t["notes"] if n["t"] is not None]


def _strange(text: str, corpus: textcheck.Corpus, dates: textcheck.Corpus | None = None) -> list:
    """The names and the numbers that the corpus lacks. A count of years between two dates is no news, and neither is a
    small count in words ("two lines at once")."""
    miss = []
    years = sorted(corpus.years | (dates.years if dates else set()))
    for kind, w in textcheck.held(text.replace("’", "'"), corpus):
        if kind == "number":
            if w in ("1", "2", "3") and not re.search(rf"\b{w}\b", text):
                continue
            span = w.isdigit() and re.search(r"\byears?\b", text, re.I) and any(abs((b - a) - int(w)) <= 2 for a in years for b in years if b > a)
            if not span:
                miss.append(w)
        elif w.lower() not in corpus.lower:
            miss.append(w)
    return miss


def _style(text: str) -> list:
    out = [f"{name}: “{m.group().strip()}”" for name, rx in textcheck.STYLE.items()
           for m in (rx.finditer(text) if isinstance(rx, re.Pattern) else re.finditer(rx, text, re.I))]
    return out + [f"teleology: “{m.group()}”" for m in re.finditer(textcheck.TELEOLOGY, text, re.I)]


def _surname(name: str) -> str:
    return claim_sets.surname(re.sub(r"\(.*?\)", "", re.split(r" and |,|&", name)[0]))


def problems(m: dict, a: dict) -> list:
    """What code refuses in a text. Each line names one miss; an empty list is a text that may stand."""
    if not isinstance(a, dict) or not all(isinstance(a.get(k), list) for k in ("story", "turn", "disputes")):
        return ["the answer needs the lists `story`, `turn` and `disputes`"]
    bad: list = []

    def sentences(xs, where: str, known: set) -> list:
        good = []
        for n, s in enumerate(xs if isinstance(xs, list) else [], 1):
            if not isinstance(s, dict) or not str(s.get("text") or "").strip() or not isinstance(s.get("memory"), bool) or not isinstance(s.get("refs"), list):
                bad.append(f"{where}, sentence {n}: it needs `text`, `refs` (a list) and `memory` (true or false)")
                continue
            lost = [str(r) for r in s["refs"] if r not in known]
            if lost:
                bad.append(f"{where}, sentence {n}: no ref {', '.join(lost)}; the refs here are {', '.join(sorted(known)) or 'none'}")
            if s["memory"] and s["refs"]:
                bad.append(f"{where}, sentence {n}: a sentence rests on refs or on memory, never on both: split it")
            good.append(s)
        if not good:
            bad.append(f"{where}: no sentence")
        return good

    def plain(text: str, where: str) -> None:
        bad.extend(f"{where}: {x}" for x in _style(_bare(text)))
        if re.search(r"\[?\bP\d+\b\]?", text):
            bad.append(f"{where}: the text holds the id of a ref")

    facts = _facts_corpus(m)
    everything = facts + [x for y in m["passages"].values() for x in _passage_texts(y)] + [x for t in m["tracks"].values() if t for x in _track_texts(t)]
    whole = textcheck.Corpus(everything)

    # The usual story. Memory may name what the store does not hold, and always wears the mark.
    known = {FACTS, *m["passages"]}
    for part in ("story", "turn"):
        for n, s in enumerate(sentences(a[part], part, known), 1):
            plain(s["text"], f"{part}, sentence {n}")
            if textcheck.quoted(s["text"]):
                bad.append(f"{part}, sentence {n}: the usual story quotes nobody")
            if not s["memory"]:
                own = textcheck.Corpus([x for r in s["refs"] if r in known for x in (facts if r == FACTS else _passage_texts(m["passages"][r]))]) if s["refs"] else whole
                strange = _strange(s["text"], own)
                if strange:
                    bad.append(f"{part}, sentence {n}: its refs do not hold {', '.join(strange)}: take it out, name the right ref, or set `memory` to true")
    n = _words([s for k in ("story", "turn") for s in a[k] if isinstance(s, dict) and isinstance(s.get("text"), str)])
    if n > STORY_WORDS:
        bad.append(f"the story and the turn have {n} words; the most is {STORY_WORDS}")

    ds = a["disputes"]
    if not DISPUTES[0] <= len(ds) <= DISPUTES[1]:
        bad.append(f"{len(ds)} disputes; a text has {DISPUTES[0]} or {DISPUTES[1]}")
    total = n
    for k, d in enumerate(ds, 1):
        at = f"dispute {k}"
        if not isinstance(d, dict):
            bad.append(f"{at}: not an object")
            continue
        q = str(d.get("question") or "").strip()
        if not q.endswith("?") or textcheck.words(q) > QUESTION_WORDS:
            bad.append(f"{at}: `question` is one question of {QUESTION_WORDS} words at most")
        shown = [x for x in d.get("passages") or [] if isinstance(x, dict) and x.get("ref") in m["passages"] and str(x.get("words") or "").strip()]
        if len(shown) != len(d.get("passages") or []) or len(shown) < 2:
            bad.append(f"{at}: `passages` names two passages at least, each with its `ref` (P1, …) and its `words`")
        mine = {x["ref"] for x in shown}
        for x in shown:
            src = m["passages"][x["ref"]]
            if not stands(x["words"], src["text"]):
                bad.append(f"{at}: the words of {x['ref']} are no unbroken, exact copy from that passage: “{x['words'][:80]}…”")
            if not SHOWN_WORDS[0] <= textcheck.words(x["words"]) <= SHOWN_WORDS[1]:
                bad.append(f"{at}: the words of {x['ref']} are {textcheck.words(x['words'])}; show {SHOWN_WORDS[0]} to {SHOWN_WORDS[1]}, in whole sentences")
        if len({_family(m["passages"][i]["author"], m["passages"][i]["source"]) for i in mine}) < 2:
            bad.append(f"{at}: its passages come from one author; a dispute rests on two sources by two authors")
        ss = sentences(d.get("sentences"), at, mine)
        text = " ".join(s["text"] for s in ss)
        plain(text, at)
        words = _words(ss)
        total += words
        if not DISPUTE_WORDS[0] <= words <= DISPUTE_WORDS[1]:
            bad.append(f"{at}: {words} words; a dispute has {DISPUTE_WORDS[0]} to {DISPUTE_WORDS[1]}")
        heard = d["hear"].get("refs") if isinstance(d.get("hear"), dict) else None
        for i in sorted(mine - {r for s in ss for r in s["refs"]} - set(heard if isinstance(heard, list) else [])):
            bad.append(f"{at}: nothing rests on the passage {i}: name it in the `refs` of a sentence, or take it out")
        titles = {textcheck.title_key(t["title"]) for t in m["tracks"].values() if t} | {textcheck.title_key(f["title"]) for f in m["facts"].values()}
        for s in ss:
            for span in textcheck.quoted(s["text"]):
                if not any(stands(span, x["words"]) for x in shown) and textcheck.title_key(span) not in titles:
                    bad.append(f"{at}: “{span}” stands in none of the `words` that you show under this dispute")
        if not any(textcheck.quoted(s["text"]) for s in ss):
            bad.append(f"{at}: no voice is quoted; let the sources speak inside the argument")
        around = textcheck.Corpus(facts + [x for i in mine for x in _passage_texts(m["passages"][i])])
        for s in ss:
            own = whole if s["memory"] else textcheck.Corpus([x for r in s["refs"] if r in mine for x in _passage_texts(m["passages"][r])]) if s["refs"] else around
            strange = [w for w in _strange(_bare(s["text"]), own, around) if s["memory"] or w.lower() not in around.lower or w.isdigit()]
            if strange:
                bad.append(f"{at}: {', '.join(strange)} stands in no ground of this sentence: {s['text'][:90]}")
        low = sources.norm(text).split()
        named = {i for i in mine if any(_surname(v) in low for v in (m["passages"][i]["speaker"], m["passages"][i]["author"]) if v)}
        spans = textcheck.quoted(text)
        lifted = {x["ref"] for x in shown if any(stands(q, x["words"]) for q in spans)}
        for i in sorted(lifted - named):
            bad.append(f"{at}: the text does not say who speaks in {i} ({_who(m['passages'][i]['author'], m['passages'][i]['speaker'])})")
        if len(named) < 2:
            bad.append(f"{at}: the text names {len(named)} of its voices; it needs two")
        if not re.search(r"\b(1[89]|20)\d\d\b|\b(?:twenties|thirties|forties|fifties|sixties|seventies|eighties|nineties)\b", text):
            bad.append(f"{at}: the text does not say when: give a year or a decade")
        bad += _hear_problems(m, d.get("hear"), at, around)
    if total > TOTAL_WORDS:
        bad.append(f"the text has {total} words; the most is {TOTAL_WORDS}")
    return bad


def _hear_problems(m: dict, h, at: str, around: textcheck.Corpus) -> list:
    """The track to hear: a track of the store, and only what its credits, its notes, its map or a passage carries."""
    if not isinstance(h, dict) or not str(h.get("head") or "").strip() or not str(h.get("text") or "").strip() or not isinstance(h.get("tracks"), list):
        return [f"{at}: `hear` needs `head`, `text` and `tracks`"]
    lost = [str(t) for t in h["tracks"] if not m["tracks"].get(t)]
    if lost or not 1 <= len(h["tracks"]) <= 2:
        return [f"{at}, hear: `tracks` names one or two of the tracks you were given" + (f"; no track {', '.join(lost)}" if lost else "")]
    bad, text = [], h["text"]
    ts = [m["tracks"][t] for t in h["tracks"]]
    if textcheck.words(text) > HEAR_WORDS:
        bad.append(f"{at}, hear: {textcheck.words(text)} words; the most is {HEAR_WORDS}")
    bad += [f"{at}, hear: {x}" for x in _style(_bare(text))]
    starts = {clock(s) for t in ts for s in _starts(t)}
    bad += [f"{at}, hear: {c} is no time of a note or of the map of its tracks" for c in re.findall(r"\b\d+:\d\d\b", text) if c not in starts]
    corpus = textcheck.Corpus([x for t in ts for x in _track_texts(t)])
    strange = [w for w in _strange(re.sub(r"\b\d+:\d\d\b", " ", _bare(text)), corpus) if w.lower() not in around.lower and w not in around.numbers]
    if strange:
        bad.append(f"{at}, hear: the store does not hold {', '.join(strange)} for its tracks")
    # A map names an instrument by ear, and it can be wrong (it calls Mulligan's baritone a tenor): the credits decide.
    said = " ".join([text, h["head"]]).lower()
    held = " ".join([r for t in ts for x in t["players"] for r in x["roles"]] + [n["body"] for t in ts for n in t["notes"]]).lower().replace("sax ", "saxophone ")
    for i in INSTRUMENTS:
        if re.search(rf"\b{i}s?\b", said) and held and not re.search(rf"\b{i.replace(' saxophone', ' sax')}", held):
            bad.append(f"{at}, hear: no credit and no note names a {i} there; the map can be wrong")
    return bad


# ---------------------------------------------------------------- the writer

def first_texts() -> dict:
    import yaml

    return yaml.safe_load(FIRST.read_text())["eras"] if FIRST.exists() else {}


def _example(name: str, t: dict) -> str:
    out = [f"## {name}", "", " ".join(f"[memory] {s['text']}" if s.get("memory") else s["text"] for s in t["story"]), "", " ".join(s["text"] for s in t["turn"])]
    for d in t["disputes"]:
        out += ["", f"**{d['question']}** " + " ".join(s["text"] for s in d["sentences"]), "", "Shown under it:"]
        out += [f"- {_who(x['author'], x.get('speaker') or '')}, {x['year']}: “{x['words'].strip()}”" for x in d["passages"]]
        out += ["", f"Hear: {d['hear']['head']}. {d['hear']['text']}"]
    return "\n".join(out)


def instructions(era_id: str) -> str:
    """The rules of the writer with the accepted texts as examples, never the one of the era itself."""
    examples = "\n\n".join(_example(t["name"], t) for i, t in first_texts().items() if i != era_id)
    text = WRITER_PROMPT.read_text().replace("{STORY}", str(STORY_WORDS)).replace("{TOTAL}", str(TOTAL_WORDS))
    return text.replace("{examples}", examples)


def compose(m: dict, *, model_id=None, ledger=None, chat=None, mark=None) -> tuple:
    msgs = [{"role": "system", "content": instructions(m["era"]["id"])}, {"role": "user", "content": writer_view(m)}]
    return _ask(msgs, lambda a: problems(m, a), role="writer", what="era-text", era=m["era"]["id"], model_id=model_id, ledger=ledger, chat=chat, mark=mark)


def shape(m: dict, a: dict) -> dict:
    """An answer as the store keeps it: a sentence names its grounds, a passage carries its source."""
    def said(s, names):
        return {"text": s["text"].strip(), "memory": s["memory"], "grounds": [g for r in s["refs"] for g in names.get(r, [r])]}

    out = {"story": [], "turn": [], "disputes": []}
    top = {i: [f"source:{x['source']}"] for i, x in m["passages"].items()}
    for part in ("story", "turn"):
        out[part] = [said(s, top) for s in a[part]]
    for d in a["disputes"]:
        names = collections.defaultdict(list)   # one passage may be shown in two pieces
        for n, x in enumerate(d["passages"], 1):
            names[x["ref"]].append(f"p{n}")
        out["disputes"].append({
            "question": d["question"].strip(), "sentences": [said(s, names) for s in d["sentences"]],
            "passages": [{"id": f"p{n}", "words": re.sub(r"\s+", " ", x["words"]).strip(), "claim": m["passages"][x["ref"]].get("claim"),
                          **{k: m["passages"][x["ref"]][k] for k in ("source", "author", "speaker", "year", "pages")}} for n, x in enumerate(d["passages"], 1)],
            "hear": {"head": d["hear"]["head"].strip(), "text": d["hear"]["text"].strip(), "tracks": list(d["hear"]["tracks"]),
                     "grounds": [g for r in d["hear"].get("refs") or [] for g in names.get(r, [])]}})
    return out


def body(t: dict) -> str:
    """The text in plain words."""
    say = lambda xs: " ".join(s["text"] for s in xs)  # noqa: E731
    return "\n\n".join([say(t["story"]), say(t["turn"]), *[f"{d['question']}\n{say(d['sentences'])}" for d in t["disputes"]]])


def save(conn, era_id: str, t: dict, by: str) -> None:
    if not conn.execute("SELECT 1 FROM eras WHERE id = ?", (era_id,)).fetchone():
        raise KeyError(f"no era {era_id!r}")
    refs = dict.fromkeys([g for s in t["story"] for g in s["grounds"] if g != FACTS] + [f"source:{x['source']}" for d in t["disputes"] for x in d["passages"]])
    conn.execute("DELETE FROM texts WHERE kind = 'era' AND era = ?", (era_id,))
    conn.execute("INSERT INTO texts (kind, era, body, sentences, sources, written_by) VALUES ('era', ?, ?, ?, ?, ?)",
                 (era_id, body(t), json.dumps(t, ensure_ascii=False), json.dumps(list(refs)), by))


def make(conn, era_id: str, *, ledger=None, chat=None, mark=None, model_id=None) -> dict:
    """One era, from the pack to the checked text. Stores nothing."""
    p = pack(conn, era_id)
    found, bad = find(p, model_id=model_id, ledger=ledger, chat=chat, mark=mark)
    out = {"era": era_id, "found": found, "text": None, "answer": None, "material": None}
    if bad:
        return out | {"problems": [f"finder: {b}" for b in bad]}
    if len(found["disputes"]) < DISPUTES[0]:
        return out | {"problems": [f"the sources carry {len(found['disputes'])} dispute(s); a text needs {DISPUTES[0]}"]}
    m = material(conn, p, found["disputes"])
    answer, bad = compose(m, model_id=model_id, ledger=ledger, chat=chat, mark=mark)
    return out | {"answer": answer, "material": m, "problems": bad, "text": None if bad else shape(m, answer),
                  "written_by": f"{model_id or provider.model_of('writer')}@{VERSION}"}


def _spent(ledger: Path) -> float:
    return sum(r.get("usd", 0.0) for r in ledger_mod.rows(ledger))


def write(ids: list, *, budget: float, least: float = 0.0, ledger: Path | None = None, db_path=None, chat=None, mark=None, out: Path | None = None, keep: bool = True,
          log=print) -> dict:
    """Write the texts of these eras, one after the other: the finder of the next sees the questions of the one before.
    A failure leaves its era as it was. `out` keeps each result in a file; `keep` stores the texts."""
    ledger = ledger or LEDGER
    start, got = _spent(ledger), {"written": [], "failed": [], "left": []}
    for n, era_id in enumerate(ids):
        if budget - (_spent(ledger) - start) < max(least, 0.0001):
            got["left"] = ids[n:]
            log(f"era texts: the budget leaves no room for {len(ids) - n} more")
            break
        try:
            conn = store.reader(db_path)
            try:
                r = make(conn, era_id, ledger=ledger, chat=chat, mark=mark)
            finally:
                conn.close()
            if out:
                out.mkdir(parents=True, exist_ok=True)
                (out / f"{era_id}.json").write_text(json.dumps(r, ensure_ascii=False, indent=1) + "\n")
            if r["problems"]:
                raise ValueError("; ".join(r["problems"]))
            if keep:
                with store.writer(db_path) as w:
                    save(w, era_id, r["text"], r["written_by"])
        except (ledger_mod.Pending, OutOfCredit):
            raise
        except Exception as e:  # noqa: BLE001  an era with no text shows its records: a small harm
            got["failed"].append({"era": era_id, "why": f"{type(e).__name__}: {e}"[:1200]})
            log(f"era texts: {era_id} has no new text: {type(e).__name__}: {str(e)[:1200]}")
            continue
        got["written"].append(era_id)
        log(f"era texts: {era_id}: {len(r['text']['disputes'])} disputes, {textcheck.words(body(r['text']))} words, {_spent(ledger) - start:.2f} USD so far")
    return got


# ---------------------------------------------------------------- the accepted texts

def material_of(conn, era_id: str, t: dict) -> tuple:
    """(material, answer) of a text from the file or the store, so that `problems` can read it like a fresh one."""
    era = next(e for e in eras_mod.stored(conn) if e["id"] == era_id)
    records = sorted(r["record"] for r in era["records"])
    m = {"version": VERSION, "era": {k: era[k] for k in ("id", "name", "year_from", "year_to", "scope", "tags")}, "records": records,
         "facts": {r: record_facts(conn, r) for r in records}, "passages": {}, "tracks": {}, "disputes": []}
    a = {"story": [], "turn": [], "disputes": []}
    say = lambda s, names: {"text": s["text"], "memory": bool(s.get("memory")), "refs": [names.get(r, r) for r in s.get("refs") or []]}  # noqa: E731

    def opened(x: dict) -> str:
        i = f"P{len(m['passages']) + 1}"
        row = conn.execute("SELECT title, author, venue, year FROM sources WHERE id = ?", (x["source"],)).fetchone()
        if row is None:
            raise KeyError(f"no source {x['source']!r}")
        m["passages"][i] = {"id": i, "claim": x.get("claim"), "source": x["source"], "author": x.get("author") or row["author"], "speaker": x.get("speaker") or "",
                            "year": x.get("year") or row["year"], "title": row["title"], "venue": row["venue"] or "", "said": x.get("said"), "pages": str(x.get("pages") or ""), "line": "",
                            "text": window(x["source"], x["words"]) if stands(x["words"], clean(x["source"])) else ""}   # no words stand for themselves
        return i

    for d in t["disputes"]:
        names = {f"p{n}": opened(x) for n, x in enumerate(d["passages"], 1)}
        for tid in d["hear"]["tracks"]:
            m["tracks"][tid] = track_facts(conn, tid)
        a["disputes"].append({"question": d["question"], "sentences": [say(s, names) for s in d["sentences"]],
                              "hear": d["hear"] | {"refs": [names.get(r, r) for r in d["hear"].get("refs") or []]},
                              "passages": [{"ref": i, "words": x["words"]} for i, x in zip(names.values(), d["passages"])]})
    grounds = {f"g{n}": opened(x) for n, x in enumerate(t.get("grounds") or [], 1)}   # what the usual story rests on
    for part in ("story", "turn"):
        a[part] = [say(s, grounds) for s in t[part]]
    return m, a


def load(conn) -> list:
    """Store the accepted texts. Each one passes the check first."""
    done = []
    for era_id, t in first_texts().items():
        if not conn.execute("SELECT 1 FROM eras WHERE id = ?", (era_id,)).fetchone():
            continue
        m, a = material_of(conn, era_id, t)
        bad = problems(m, a)
        if bad:
            raise ValueError(f"{era_id}: " + "; ".join(bad))
        save(conn, era_id, shape(m, a), t["by"])
        done.append(era_id)
    return done


# ---------------------------------------------------------------- the bundle and the check

def views(conn, cite) -> dict:
    """{era: its text} for `eras.json`. `cite(source, pages)` gives {short, cite, href}."""
    out = {}
    for r in conn.execute("SELECT era, sentences, written_by, written_at FROM texts WHERE kind = 'era'"):
        t = json.loads(r["sentences"])
        for d in t["disputes"]:
            d["passages"] = [x | cite(x["source"], x["pages"]) for x in d["passages"]]
        out[r["era"]] = t | {"written_by": r["written_by"], "written_at": r["written_at"][:10]}
    return out


def check(conn, refs) -> list:
    """What is wrong with the stored texts, for `trane.v2.check`: a source or a track that is gone, one author for two sides."""
    errs = []
    for r in conn.execute("SELECT era, sentences FROM texts WHERE kind = 'era'"):
        t = json.loads(r["sentences"])
        for n, d in enumerate(t["disputes"], 1):
            where = f"era text {r['era']}, dispute {n}"
            errs += [f"{where}: no track {x}" for x in d["hear"]["tracks"] if x not in refs.tracks]
            for x in d["passages"]:
                why = refs.problem(f"source:{x['source']}")
                if why:
                    errs.append(f"{where}: source:{x['source']}: {why}")
            if len({_family(x["author"], x["source"]) for x in d["passages"]}) < 2:
                errs.append(f"{where}: its passages come from one author")
    return errs


def lost_passages(conn) -> list:
    """The shown passages that no longer stand in the stored text of their source (`trane.v2.check --quotes`)."""
    return [f"era text {r['era']}: a passage is not found in the stored text of {x['source']}: “{x['words'][:60]}…”"
            for r in conn.execute("SELECT era, sentences FROM texts WHERE kind = 'era'") for d in json.loads(r["sentences"])["disputes"]
            for x in d["passages"] if not stands(x["words"], clean(x["source"]))]


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", type=Path, default=None)
    sub = ap.add_subparsers(dest="do", required=True)
    sub.add_parser("list", help="the eras, and who wrote the text of each")
    sub.add_parser("load", help="store the accepted texts of era_texts_first.yaml")
    sub.add_parser("pack", help="what the finder reads").add_argument("era")
    for name, words in (("try", "write to files; stores nothing"), ("write", "write and store")):
        f = sub.add_parser(name, help=words)
        f.add_argument("eras", nargs="+")
        f.add_argument("--budget", type=float, required=True, help="USD: no era starts once this run has spent it")
        f.add_argument("--ledger", type=Path, default=LEDGER)
        f.add_argument("--out", type=Path, required=name == "try")
    sub.add_parser("store", help="store what `try` wrote, after the check").add_argument("files", nargs="+", type=Path)
    args = ap.parse_args(argv)
    if args.do in ("load", "store"):
        with store.writer(args.db) as conn:
            if args.do == "load":
                print(", ".join(load(conn)))
                return
            for f in args.files:
                r = json.loads(f.read_text())
                bad = problems(r["material"], r["answer"]) if r["answer"] else r["problems"]
                if bad:
                    raise SystemExit(f"{f}: " + "; ".join(bad))
                save(conn, r["era"], shape(r["material"], r["answer"]), r["written_by"])
                print(r["era"])
        return
    if args.do in ("try", "write"):
        got = write(args.eras, budget=args.budget, ledger=args.ledger, db_path=args.db, out=args.out, keep=args.do == "write")
        sys.exit(1 if got["failed"] else 0)
    conn = store.reader(args.db)
    if args.do == "pack":
        print(view(pack(conn, args.era)))
        return
    for e in eras_mod.stored(conn):
        t = conn.execute("SELECT written_by, written_at, body FROM texts WHERE kind = 'era' AND era = ?", (e["id"],)).fetchone()
        print(f"{e['id']}: " + (f"{textcheck.words(t['body'])} words, {t['written_by']}, {t['written_at'][:10]}" if t else "no text"))


if __name__ == "__main__":
    main()
