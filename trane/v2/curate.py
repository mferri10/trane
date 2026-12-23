"""The curator (trane-a108): five connections alike and two apart per record, each with a story.

The engine (`trane.v2.connect`) computes every connection. It is the scaffold. Two models curate, in two roles:

    the interpreter   reads the pack of a record and writes its reading: which connections to keep, in which list,
                      and the story of each as points. A point names its grounds: refs of the pack, or `memory`.
    the writer        turns the points of one pair of records into a head and a body (`write.write_connection`).

One file stands between the two roles and the store. `plan` writes `<record>.pack.json` and `<record>.pack.txt`
(what the interpreter reads) into `data/v2/curate/`. The interpreter writes `<record>.reading.json` beside them.
The interpreter never touches the store.

The interpreter has two routes with one instructions file (`curate_prompt.md`) and one check (`check_reading`):

    harness   a session gives each pack to a subagent; `made_by` is `harness:<model>`. For bulk runs.
    api       `read` sends the instructions and the pack text to INTERPRETER through OpenRouter. For the ingest.

    uv run python -m trane.v2.curate plan [<record> …] [--out DIR]     the packs
    uv run python -m trane.v2.curate check <record> [--dir DIR]         what code refuses in a reading
    uv run python -m trane.v2.curate read <record> … --budget USD       the api route
"""

import argparse
import collections
import hashlib
import json
import re
import sys
from pathlib import Path

from trane.v2 import claim_sets, ledger as ledger_mod, pack as pack_mod, store, textcheck
from trane.v2.connect import nominate, social, texts
from trane.v2.connect.core import Library, passes

VERSION = "curate-1"
WORK = store.DIR / "curate"
PROMPT = Path(__file__).with_name("curate_prompt.md")
INTERPRETER = "anthropic/claude-opus-5.6"   # the api route; the harness route runs the same model as a subagent
EFFORT = "medium"
TIMEOUT = 900

CAP = {"alike": 5, "apart": 2}      # Marco, 2026-12-22: a record shows this many connections at most, and a track too
POINTS = (1, 5)                     # points of one kept connection, least and most
POINT_WORDS = 45                    # a point is one statement
TRACK_PAIRS = 2                     # track pairs that make one connection audible

# What the pack shows. A number here bounds what the interpreter reads, never what the engine computes.
ENGINE_MOST = 16         # candidates with an engine connection, the strongest first
NOMINATED_MOST = 6       # candidates that only a chapter nominates
CLAIMED_MOST = 6         # candidates that only a claim of the literature joins
SAID_MOST = 4            # critics' texts shown under one factor
CHAPTERS_MOST = 2        # chapters shown for one nominated pair, by two authors
EXCERPT_WORDS = 70       # words of a chapter around the place where it names a record
CLAIMS_PAIR = 4          # claims of the literature that join the people of the two records
CLAIMS_OWN = 8           # claims about the record itself
CLAIMS_LEADER = 6        # claims about its leader
QUOTES_OWN = 12          # stored quotes about the record
TRACKS_MOST = 3          # track connections of the two records

PAIR = "two"                        # a connection joins two records: the word is no number from outside
MEMORY = "memory"
FACTS = "facts"
LISTS = ("alike", "apart")
DIRECTION = {"alike": "aligned", "apart": "oppositional"}


# ---------------------------------------------------------------- the pack

def _plain(line: str) -> str:
    """A line of the engine without its markdown: *Karma* is Karma."""
    return re.sub(r"\*([^*]+)\*", r"\1", line or "").strip()


def _who(lib: Library, sid: str, speaker: str = "") -> dict:
    s = lib.sources.get(sid) or {}
    author = s.get("author") or s.get("venue") or sid
    return {"who": f"{speaker}, in {author}" if speaker and speaker not in author else author, "year": s.get("year"),
            "stance": s.get("stance") or "", "source": sid}


def _short_facts(lib: Library, people: dict, rid: str, most: int = 9) -> dict:
    """A record in a few lines: what the interpreter may state about a candidate."""
    r = lib.records[rid]
    order = {"leader": 0, "front": 1, "rhythm": 2, "guest": 3}
    players = []
    for tag, p in sorted(people.get(rid, {}).items(), key=lambda kv: (order.get(kv[1]["cls"], 9), lib.tags[kv[0]]["name"])):
        if not p["cls"]:
            continue
        roles = list(dict.fromkeys(y.strip() for x in p["roles"] if x for y in social._show(x).split(",") if y.strip()))[:3]
        players.append(lib.tags[tag]["name"] + (f" ({', '.join(roles)})" if roles else ""))
    return {"id": rid, "title": r["title"], "artist": r["artist"], "year": r["year"], "recorded": r["recorded"] or "",
            "recorded_on": r["recorded_on"] or "", "label": r["label"] or "", "players": players[:most],
            "tracks": [lib.tracks[t]["title"] for t in lib.by_record[rid]]}


def leaders(lib: Library, people: dict, rid: str) -> list:
    return sorted(t for t, p in people.get(rid, {}).items() if p["cls"] == "leader")


def pinned_pairs(conn) -> set:
    """The pairs of records that a shown path joins: a step whose factor joins two of their tracks."""
    out = set()
    for r in conn.execute("SELECT f.a, f.b FROM path_steps s JOIN paths p ON p.id = s.path JOIN factors f ON f.id = s.factor "
                          "WHERE p.status = 'shown' AND f.grain = 'track'"):
        a, b = r["a"].split("/")[0], r["b"].split("/")[0]
        if a != b:
            out.add((min(a, b), max(a, b)))
    return out


def _has_table(conn, name: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)).fetchone() is not None


class Packer:
    """Builds packs from one read of the store. `db` is the Ask index (None: a chapter is shown with no excerpt)."""

    def __init__(self, conn, db=None):
        self.conn, self.db = conn, db
        self.lib = Library(conn)
        self.people = social.people(self.lib)
        self.names = texts.Names(self.lib) if db is not None else None
        self.factors = {r["id"]: dict(r) for r in conn.execute("SELECT * FROM factors")}
        self.conns = collections.defaultdict(dict)          # grain -> (a, b) -> row
        for r in conn.execute("SELECT * FROM connections"):
            self.conns[r["grain"]][(r["a"], r["b"])] = dict(r) | {"layers": json.loads(r["layers"]), "factors": json.loads(r["factors"])}
        self.by_tracks = collections.defaultdict(list)      # (record a, record b) -> track connections
        for (a, b), c in self.conns["track"].items():
            ra, rb = a.split("/")[0], b.split("/")[0]
            self.by_tracks[(min(ra, rb), max(ra, rb))].append(c)
        self.nominated = {(p["a"], p["b"]): p for p in nominate.pairs(conn)}
        self.pins = pinned_pairs(conn)
        self.disputed = claim_sets.disputes(conn)
        self.lead = {rid: leaders(self.lib, self.people, rid) for rid in self.lib.records}
        self.claims = [dict(r) for r in conn.execute("SELECT * FROM claims WHERE subject_tag IS NOT NULL OR subject_record IS NOT NULL "
                                                     "OR object_tag IS NOT NULL OR object_record IS NOT NULL")]
        self.current = collections.defaultdict(list)
        if _has_table(conn, "curated"):
            for r in conn.execute("SELECT record, other, list, position, pinned FROM curated ORDER BY record, list, position"):
                self.current[r["record"]].append(dict(r))

    # ---- the claims of the literature

    def _sides(self, c: dict) -> tuple:
        """What a claim is about, on each side: the tags and records it names."""
        return ({c["subject_tag"], c["subject_record"]} - {None}, {c["object_tag"], c["object_record"]} - {None})

    def _heads(self, rows: list, most: int) -> list:
        """One claim per group, the heaviest groups first: several voices, then the weight."""
        best = {}
        for c in sorted(rows, key=lambda c: (c["id"] != c["grp"], -c["weight"], c["id"])):
            best.setdefault(c["grp"], c)
        return sorted(best.values(), key=lambda c: (-c["voices"], -c["weight"], c["relation"] not in ("from", "against"), c["id"]))[:most]

    def claims_between(self, a: str, b: str) -> list:
        """The claims that join the two records: one side names a record or a leader of `a`, the other of `b`."""
        xa, xb = {a, *self.lead[a]}, {b, *self.lead[b]}
        if xa & xb - {a, b}:
            return []   # one leader on both: the claim is about one person
        out = []
        for c in self.claims:
            s, o = self._sides(c)
            if (s & xa and o & xb) or (s & xb and o & xa):
                out.append(c)
        return self._heads(out, CLAIMS_PAIR)

    def claims_about(self, rid: str) -> list:
        own = [c for c in self.claims if rid in (c["subject_record"], c["object_record"])]
        mine = self._heads(own, CLAIMS_OWN)
        seen = {c["grp"] for c in mine}
        for tag in self.lead[rid]:
            rows = sorted(claim_sets.of_tag(self.conn, tag), key=lambda c: claim_sets.rank(c, c["grp"] in self.disputed, tag))
            heads = [dict(c) for c in rows if c["id"] == c["grp"] and c["grp"] not in seen]
            mine += claim_sets.spread(heads, CLAIMS_LEADER, lambda c: c["relation"])
        return mine

    # ---- one pack

    def pack(self, rid: str) -> dict:
        lib = self.lib
        refs, count = {}, collections.Counter()

        def ref(prefix: str, **fields) -> str:
            count[prefix] += 1
            rid_ = f"{prefix}{count[prefix]}"
            refs[rid_] = {"id": rid_, **{k: v for k, v in fields.items() if v not in (None, "", [])}}
            return rid_

        made = {}

        def claim_ref(c: dict) -> str:
            if c["id"] not in made:   # one claim about two leaders stands under each record of theirs: one ref
                made[c["id"]] = ref("C", kind="claim", ref=f"claim:{c['id']}", says=c["line"], words=claim_sets.readable(c["quote"]),
                                    relation=c["relation"], voices=c["voices"], **_who(lib, c["source"], c["speaker"]))
            return made[c["id"]]

        # What the store holds about the record itself.
        about = []
        essay = self.conn.execute("SELECT body FROM texts WHERE kind = 'essay' AND record = ?", (rid,)).fetchone()
        if essay:
            about.append(ref("E", kind="essay", ref=f"record:{rid}", says=essay["body"]))
        quotes = [dict(q) for q in self.conn.execute(
            "SELECT * FROM quotes WHERE record = ? AND found = 1 AND why <> '' ORDER BY track IS NOT NULL, t IS NOT NULL, id", (rid,))]
        for q in _fair(quotes, QUOTES_OWN):
            if q["source"] in lib.sources:
                about.append(ref("Q", kind="quote", ref=f"quote:{q['id']}", says=q["why"], words=q["quote"],
                                 track=lib.tracks[q["track"]]["title"] if q["track"] in lib.tracks else None, **_who(lib, q["source"])))
        about += [claim_ref(c) for c in self.claims_about(rid)]

        # The candidates: the engine's connections, the nominated pairs, the pairs that a claim joins.
        engine = {}
        for (a, b), c in self.conns["record"].items():
            if rid in (a, b):
                engine[b if a == rid else a] = c
        held = {r["other"] for r in self.current[rid]}
        pinned = {b if a == rid else a for a, b in self.pins if rid in (a, b)}
        ranked = sorted(engine, key=lambda o: (o not in held, -max(engine[o]["aligned"], engine[o]["oppositional"]), o))
        chosen = ranked[:max(ENGINE_MOST, len(held & set(engine)))]
        nominated = {b if a == rid else a: p for (a, b), p in self.nominated.items() if rid in (a, b)}
        chosen += sorted((o for o in nominated if o not in engine), key=lambda o: (-nominated[o]["score"], o))[:NOMINATED_MOST]
        joined = {}
        for o in lib.records:
            if o != rid and o not in engine and o not in nominated:
                cs = self.claims_between(rid, o)
                if cs and (cs[0]["voices"] >= 2 or cs[0]["weight"] >= 3):
                    joined[o] = cs
        chosen += sorted(joined, key=lambda o: (-sum(c["voices"] for c in joined[o]), o))[:CLAIMED_MOST]

        candidates = []
        for o in chosen:
            pair = (min(rid, o), max(rid, o))
            mine, why, told = [], [], set()
            c = engine.get(o)
            shows = [name for name, d in DIRECTION.items() if c and passes("record", d, c[d], c["layers"])]
            if c:
                why.append("engine")
                for fid in c["factors"]:
                    f = self.factors.get(fid)
                    if not f or f["kind"].startswith("embed:"):
                        continue   # an embedding factor has no words: nothing to tell
                    data = json.loads(f["data"])
                    said = [s for s in data.get("said") or [] if s.get("source") in lib.sources and (s.get("words") or s.get("line"))][:SAID_MOST]
                    if f["layer"] == "critical" and said:
                        for s in said:   # a critic's text speaks for itself: the factor is only its count
                            if (s["source"], s.get("words")) in told:
                                continue   # one text under a quote factor and under a passage factor
                            told.add((s["source"], s.get("words")))
                            mine.append(ref("S", kind="said", ref=s["ref"], factor=fid, says=s.get("line") or "", words=claim_sets.readable(s.get("words") or ""),
                                            relation=s["relation"], pages=s.get("pages"), **_who(lib, s["source"])))
                    else:
                        mine.append(ref("F", kind="factor", ref=f"factor:{fid}", says=_plain(f["line"]), layer=f["layer"],
                                        direction=f["direction"], strength=f["strength"]))
            if o in nominated:
                why.append("nominated")
                mine += self._chapters(ref, rid, o, nominated[o])
            between = joined.get(o) or self.claims_between(rid, o)
            if between:
                why.append("claims")
                mine += [claim_ref(x) for x in between]
            mine += self._track_pairs(ref, rid, o)
            candidates.append({"record": o, **_short_facts(lib, self.people, o), "same_leader": bool(c and c["same_leader"]),
                               "why": why, "engine": {name: c[d] for name, d in DIRECTION.items()} if c else None, "shows": shows,
                               "pinned": pair in self.pins, "refs": mine})

        out = {"version": VERSION, "record": rid, "facts": pack_mod.facts(self.conn, rid), "leaders": [lib.tags[t]["name"] for t in self.lead[rid]],
               "about": about, "candidates": candidates, "refs": refs,
               "library": [{"id": r["id"], "title": r["title"], "artist": r["artist"], "year": r["year"]}
                           for r in sorted(lib.records.values(), key=lambda r: (r["recorded_on"] or str(r["year"]), r["id"])) if r["id"] != rid],
               "current": self.current[rid], "pinned": sorted(pinned & held), "cap": CAP}
        out["signature"] = signature(out)
        return out

    def _chapters(self, ref, rid: str, o: str, pair: dict) -> list:
        """The chapters that treat the two records together, with the words around each record: two authors at most."""
        lib, out, seen = self.lib, [], set()
        for ch in pair["chapters"]:
            fam = texts.family(lib, ch["source"])
            if fam in seen or len(out) >= CHAPTERS_MOST:
                continue
            seen.add(fam)
            mine, other = ("a", "b") if pair["a"] == rid else ("b", "a")
            s = lib.sources[ch["source"]]
            where = f"the chapter “{ch['chapter_title']}”" if ch["chapter_title"] else "one stretch of the text"
            says = (f"{s['author'] or s['venue'] or ch['source']}, {s['title']} ({s['year'] or 'n.d.'}): {where} names "
                    f"{lib.records[rid]['title']} {ch['times_' + mine]} times and {lib.records[o]['title']} {ch['times_' + other]} times")
            words = [x for x in (self._excerpt(rid, ch["chunks_" + mine]), self._excerpt(o, ch["chunks_" + other])) if x]
            out.append(ref("N", kind="chapter", ref=f"source:{ch['source']}", says=says, words=words, chapter=ch["chapter"], **_who(lib, ch["source"])))
        return out

    def _excerpt(self, rid: str, chunk_ids: list) -> str:
        """The words of a chapter around the first place where it names the record."""
        if self.db is None:
            return ""
        for cid in chunk_ids:
            row = self.db.execute("SELECT text FROM chunks WHERE id = ?", (cid,)).fetchone()
            spans = self.names.names_record(rid, row["text"]) if row else []
            if spans:
                a, b = spans[0]
                half = EXCERPT_WORDS // 2
                before, after = row["text"][:a].split()[-half:], row["text"][b:].split()[:half]
                return claim_sets.readable(" ".join(["…", *before, row["text"][a:b], *after, "…"]))
        return ""

    def _track_pairs(self, ref, rid: str, o: str) -> list:
        """The engine's track connections of the two records that can be heard: a factor of their own with two clips."""
        lib, out = self.lib, []
        rows = self.by_tracks.get((min(rid, o), max(rid, o)), [])
        for c in sorted(rows, key=lambda c: (-max(c["aligned"], c["oppositional"]), c["a"], c["b"])):
            own = [self.factors[f] for f in c["factors"] if f in self.factors]
            heard = [f for f in own if f["clip_a"] and f["clip_b"] and not f["kind"].startswith("embed:")]
            if not heard:
                continue
            lead = max(heard, key=lambda f: f["strength"])
            mine, other = (c["a"], c["b"]) if c["a"].startswith(rid + "/") else (c["b"], c["a"])
            lines = "; ".join(dict.fromkeys(_plain(f["line"]) for f in sorted(heard, key=lambda f: -f["strength"])))
            out.append(ref("T", kind="tracks", ref=f"factor:{lead['id']}", says=lines, track=mine, other=other,
                           titles=[lib.tracks[mine]["title"], lib.tracks[other]["title"]],
                           list="apart" if lead["direction"] == "oppositional" else "alike"))
            if len(out) >= TRACKS_MOST:
                break
        return out


def _fair(quotes: list, most: int) -> list:
    """The first quotes of a record, one per source before a second of any source."""
    by = collections.OrderedDict()
    for q in quotes:
        by.setdefault(q["source"], []).append(q)
    out = []
    while len(out) < most and any(by.values()):
        for qs in by.values():
            if qs and len(out) < most:
                out.append(qs.pop(0))
    return out


def signature(pack: dict) -> str:
    """What makes a record due again: its candidates, and for each one the factors, the chapters and the claims that
    the pack shows. A strength that moves is no change."""
    seen = []
    for c in pack["candidates"]:
        kinds = sorted({pack["refs"][r]["ref"] for r in c["refs"] if pack["refs"][r]["kind"] in ("factor", "said", "chapter", "claim")})
        seen.append([c["record"], kinds])
    return hashlib.sha256(json.dumps(sorted(seen)).encode()).hexdigest()[:16]


# ---------------------------------------------------------------- what the interpreter reads

def _ref_line(r: dict) -> str:
    """One ref as the interpreter and the writer read it."""
    k = r["kind"]
    if k == "factor":
        return f"[{r['id']}] engine, {r['layer']}, {'apart' if r['direction'] == 'oppositional' else 'alike'}: {r.get('says', '')}"
    if k == "tracks":
        return f"[{r['id']}] two tracks, “{r['titles'][0]}” and “{r['titles'][1]}” ({r['list']}): {r.get('says', '')}"
    by = f"{r.get('who', '')}, {r.get('year') or 'n.d.'}" + (f" ({r['stance']})" if r.get("stance") else "")
    if k == "said":
        return f"[{r['id']}] a critic {r['relation']}. {by}: {r.get('says', '')} — the words: “{r.get('words', '')}”"
    if k == "claim":
        voices = f", {r['voices']} voices" if r.get("voices", 1) > 1 else ""
        return f"[{r['id']}] a claim of the books ({r['relation']}{voices}). {by}: {r.get('says', '')} — the words: “{r.get('words', '')}”"
    if k == "quote":
        on = f" on “{r['track']}”" if r.get("track") else ""
        return f"[{r['id']}] a stored quote{on}. {by}: {r.get('says', '')} — the words: “{r.get('words', '')}”"
    if k == "chapter":
        return f"[{r['id']}] one chapter treats both. {r.get('says', '')}." + "".join(f"\n      “{w}”" for w in r.get("words") or [])
    if k == "essay":
        return f"[{r['id']}] the essay of the record:\n      " + r.get("says", "").replace("\n\n", "\n      ")
    return f"[{r['id']}] {r.get('says', '')}"


def _record_lines(f: dict) -> list:
    out = [f"{f['title']} — {f['artist']} ({f['year'] or 'n.d.'}) [{f['id']}]",
           f"  Recorded: {f.get('recorded') or f.get('recorded_on') or 'unknown'}. Label: {f.get('label') or 'unknown'}."]
    players = f["players"]
    if players and isinstance(players[0], dict):
        players = [p["name"] + (f" ({'; '.join(p['roles'][:2])})" if p["roles"] else "") for p in players]
    out.append("  Players: " + ("; ".join(players) or "the store holds none"))
    tracks = [t["title"] if isinstance(t, dict) else t for t in f["tracks"]]
    out.append("  Tracks: " + "; ".join(f"“{t}”" for t in tracks[:14]) + (f" and {len(tracks) - 14} more" if len(tracks) > 14 else ""))
    return out


def view(pack: dict) -> str:
    """The pack as text: what the interpreter reads, on either route."""
    refs = pack["refs"]
    out = ["THE RECORD", *_record_lines(pack["facts"]), ""]
    out.append("WHAT THE STORE HOLDS ABOUT IT")
    out += [_ref_line(refs[r]) for r in pack["about"]] or ["(nothing)"]
    shown = set(pack["about"])
    out.append("")
    if pack["current"]:
        out.append("ITS PRESENT LISTS")
        for c in pack["current"]:
            out.append(f"  {c['list']} {c['position']}: {c['other']}" + (" — PINNED: a path uses it, it must stay" if c["other"] in pack["pinned"] else ""))
        out.append("")
    out.append(f"THE CANDIDATES ({len(pack['candidates'])})")
    for c in pack["candidates"]:
        out.append("")
        out.append("=== " + _record_lines(c)[0])
        out += _record_lines(c)[1:]
        notes = []
        if c["engine"]:
            notes.append("the engine connects them: " + ", ".join(f"{k} {v:.2f}" for k, v in c["engine"].items() if v)
                         + (f"; shown today as {' and '.join(c['shows'])}" if c["shows"] else ""))
        if "nominated" in c["why"]:
            notes.append("a chapter nominates the pair")
        if c["why"] == ["claims"]:
            notes.append("only claims of the books join them")
        if c["same_leader"]:
            notes.append("ONE LEADER ON BOTH")
        out.append("  " + ". ".join(notes) + ".")
        for r in c["refs"]:
            out.append("  " + (_ref_line(refs[r]) if r not in shown else f"[{r}] (above) {refs[r].get('says', '')}"))
            shown.add(r)
    out += ["", "EVERY OTHER RECORD OF THE LIBRARY (a record that is no candidate can only be proposed from memory)"]
    cand = {c["record"] for c in pack["candidates"]}
    out += [f"  [{r['id']}] {r['title']} — {r['artist']} ({r['year'] or 'n.d.'})" for r in pack["library"] if r["id"] not in cand]
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- the check of a reading

def _ref_texts(r: dict) -> list:
    words = r.get("words") or []
    return [r.get("says", ""), r.get("who", ""), str(r.get("year") or ""), *(words if isinstance(words, list) else [words]), *r.get("titles", [])]


def _facts_texts(f: dict) -> list:
    players = [p["name"] if isinstance(p, dict) else p for p in f["players"]]
    roles = [x for p in f["players"] if isinstance(p, dict) for x in p["roles"]]
    tracks = [t["title"] if isinstance(t, dict) else t for t in f["tracks"]]
    staff = [x for p in f.get("staff", []) for x in [p["name"], *p["roles"]]]
    return [f["title"], f["artist"], str(f.get("year") or ""), f.get("recorded") or "", f.get("recorded_on") or "", f.get("label") or "",
            *players, *roles, *tracks, *staff]


def _candidate(pack: dict, other: str) -> dict | None:
    return next((c for c in pack["candidates"] if c["record"] == other), None)


def other_facts(pack: dict, other: str) -> dict | None:
    c = _candidate(pack, other)
    if c:
        return c
    r = next((r for r in pack["library"] if r["id"] == other), None)
    return (r | {"players": [], "tracks": [], "recorded": "", "label": ""}) if r else None


def whole_corpus(pack: dict) -> textcheck.Corpus:
    """Everything the pack holds: what a point from memory may name."""
    texts_ = _facts_texts(pack["facts"]) + list(pack.get("leaders") or [])
    for c in pack["candidates"]:
        texts_ += _facts_texts(c)
    for r in pack["library"]:
        texts_ += [r["title"], r["artist"], str(r["year"] or "")]
    for r in pack["refs"].values():
        texts_ += _ref_texts(r)
    return textcheck.Corpus(texts_ + [PAIR])


def _strange(text: str, corpus: textcheck.Corpus) -> list:
    """The names and numbers of a point that the corpus does not hold. A point is a note, not prose: a name may stand
    in any case, and may open the point."""
    return [w for kind, w in textcheck.held(text.replace("’", "'"), corpus) if kind == "number" or w.lower() not in corpus.lower]


def check_reading(pack: dict, reading: dict) -> list:
    """What code refuses in a reading: one line per problem. An empty list is a reading that `apply` takes.

    A structure problem: an unknown record, a ref that the pack does not hold, a list over the cap, a displaced pin.
    A point problem: a name or a number that its grounds do not hold. A point from memory may name only what the
    pack holds; what it says with those names is the interpreter's own, and it is marked."""
    bad = []
    if not isinstance(reading, dict) or reading.get("record") != pack["record"] or not isinstance(reading.get("connections"), list):
        return [f"the reading needs `record` = {pack['record']!r} and a list `connections`"]
    known = {r["id"] for r in pack["library"]}
    whole = whole_corpus(pack)
    mine = _facts_texts(pack["facts"]) + list(pack.get("leaders") or []) + [PAIR]
    seen, count = set(), collections.Counter()
    for n, c in enumerate(reading["connections"], 1):
        if not isinstance(c, dict):
            bad.append(f"connection {n}: not an object")
            continue
        other, where = c.get("other"), f"connection {n} ({c.get('other')})"
        if other not in known:
            bad.append(f"{where}: no record {other!r} in the library; use an id in square brackets")
            continue
        if other in seen:
            bad.append(f"{where}: the record stands twice; one connection per record, in one list")
        seen.add(other)
        if c.get("list") not in LISTS:
            bad.append(f"{where}: `list` must be \"alike\" or \"apart\"")
        count[c.get("list")] += 1
        cand = _candidate(pack, other)
        allowed = set(pack["about"]) | set(cand["refs"] if cand else [])
        of = textcheck.Corpus(mine + _facts_texts(other_facts(pack, other)))
        points = c.get("points")
        if not isinstance(points, list) or not POINTS[0] <= len(points) <= POINTS[1]:
            bad.append(f"{where}: {POINTS[0]} to {POINTS[1]} points")
            points = points if isinstance(points, list) else []
        for i, p in enumerate(points, 1):
            at = f"{where}, point {i}"
            text, grounds = (p.get("text") or "").strip() if isinstance(p, dict) else "", p.get("grounds") if isinstance(p, dict) else None
            if not text or not isinstance(grounds, list) or not grounds:
                bad.append(f"{at}: a point needs `text` and a list `grounds`")
                continue
            if len(text.split()) > POINT_WORDS:
                bad.append(f"{at}: {len(text.split())} words; a point is one statement of {POINT_WORDS} words at most")
            if MEMORY in grounds:
                if grounds != [MEMORY]:
                    bad.append(f"{at}: a point rests on refs or on memory, never on both; split it")
                miss = _strange(text, whole)
                if miss:
                    bad.append(f"{at}: a point from memory names what the pack does not hold: {', '.join(miss)}")
                continue
            unknown = [g for g in grounds if g != FACTS and g not in allowed]
            if unknown:
                bad.append(f"{at}: {', '.join(map(str, unknown))} is no ref of this record or of this candidate")
                continue
            held = textcheck.Corpus([w for g in grounds if g != FACTS for w in _ref_texts(pack["refs"][g])])
            miss = [w for w in _strange(text, held) if w in _strange(text, of)]
            if miss:
                bad.append(f"{at}: its grounds do not hold: {', '.join(miss)}")
        tracks = c.get("tracks") or []
        if not isinstance(tracks, list) or len(tracks) > TRACK_PAIRS:
            bad.append(f"{where}: {TRACK_PAIRS} track pairs at most")
        else:
            for t in tracks:
                if t not in allowed or pack["refs"][t]["kind"] != "tracks":
                    bad.append(f"{where}: {t} is no track pair (a T ref) of this candidate")
    for name, most in CAP.items():
        if count[name] > most:
            bad.append(f"{count[name]} connections {name}; the cap is {most}")
    for o in pack["pinned"]:
        if o not in seen:
            bad.append(f"{o} is pinned: a path uses the connection, so it stays in the lists")
    return bad


def basis(pack: dict, connection: dict) -> str:
    """`memory`: the pair is no candidate, or every point of its story rests on memory. Else `grounded`."""
    grounded = any(g != MEMORY for p in connection["points"] for g in p["grounds"])
    return "grounded" if grounded and _candidate(pack, connection["other"]) else "memory"


# ---------------------------------------------------------------- the story of a pair: what the writer sees

def _shown_facts(f: dict) -> dict:
    """The facts of a record as the writer reads them."""
    players = [p["name"] + (f" ({'; '.join(p['roles'][:2])})" if p["roles"] else "") if isinstance(p, dict) else p for p in f["players"]]
    return {"id": f["id"], "title": f["title"], "artist": f["artist"], "year": f.get("year"), "recorded": f.get("recorded") or f.get("recorded_on") or "",
            "label": f.get("label") or "", "players": players[:10]}


def story(sides: list) -> dict:
    """The pack of one pair of records for the writer and the text check, from the sides that keep it.

    `sides` is [(pack, connection)]: one entry when one record keeps the other, two when each keeps the other. The
    points of the sides stand in one list, `p1`, `p2`, …. The result has the keys of a record pack, so
    `textcheck.check` reads it unchanged: a point is a claim, and the verbatim words of its grounds are its quotes."""
    first, conn0 = sides[0]
    a, b = first["facts"], other_facts(first, conn0["other"])
    if len(sides) > 1:
        b = sides[1][0]["facts"]
    points, sources, tracks = [], {}, []
    for pack, conn in sides:
        for p in conn["points"]:
            memory = p["grounds"] == [MEMORY]
            grounds = [pack["refs"][g] for g in p["grounds"] if g not in (MEMORY, FACTS)]
            support = []
            for r in grounds:
                words = r.get("words") or []
                for w in words if isinstance(words, list) else [words]:
                    if r.get("source"):
                        sources.setdefault(r["source"], {"author": r["who"], "title": "", "venue": "", "year": r.get("year"), "kind": r["kind"],
                                                         "stance": r.get("stance", ""), "cite": "", "url": ""})
                        support.append({"quote": w, "source": r["source"], "lift": r["kind"] != "chapter", "family": r["source"], "speaker": ""})
            if any(x["text"] == p["text"].strip() for x in points):
                continue
            points.append({"id": f"p{len(points) + 1}", "text": p["text"].strip(), "memory": memory, "facts": FACTS in p["grounds"],
                           "grounds": grounds, "refs": sorted({r["ref"] for r in grounds} | ({f"record:{a['id']}", f"record:{b['id']}"} if FACTS in p["grounds"] else set())),
                           "support": support, "about": "record", "track": None, "moment": "", "topic": "", "kind": "", "weight": 1})
        for t in conn.get("tracks") or []:
            r = pack["refs"][t]
            pair = {"a": r["track"], "b": r["other"], "titles": r["titles"], "factor": r["ref"], "says": r["says"], "list": r["list"]}
            if not any({x["a"], x["b"]} == {pair["a"], pair["b"]} for x in tracks):
                tracks.append(pair)
    titles = [t if isinstance(t, str) else t["title"] for f in (a, b) for t in f["tracks"]] + [t for x in tracks for t in x["titles"]]
    facts = {"title": a["title"], "artist": a["artist"], "recorded": "", "label": "", "records": [_shown_facts(a), _shown_facts(b)],
             "tracks": [{"title": t, "slug": t, "minutes": 0} for t in dict.fromkeys(titles)], "players": []}
    holds = {"facts": _facts_texts(a) + _facts_texts(b) + [PAIR],
             "points": {p["id"]: [p["text"]] + [w for r in p["grounds"] for w in _ref_texts(r)] for p in points}}
    return {"version": VERSION, "record": f"{min(a['id'], b['id'])}|{max(a['id'], b['id'])}", "pair": sorted([a["id"], b["id"]]),
            "facts": facts, "claims": points, "sources": sources, "tracks": tracks[:TRACK_PAIRS], "holds": holds,
            "lists": {pack["record"]: conn["list"] for pack, conn in sides}}


# ---------------------------------------------------------------- the files

def plan(records: list | None = None, out: Path | None = None, conn=None, log=print) -> list:
    """Write the pack of each record (`<record>.pack.json`, `<record>.pack.txt`). Reads the store; calls no model."""
    out = out or WORK
    out.mkdir(parents=True, exist_ok=True)
    own = conn is None
    conn = conn or store.reader()
    db = texts.open_index()
    try:
        packer = Packer(conn, db)
        done = []
        for rid in records or sorted(packer.lib.records):
            p = packer.pack(rid)
            (out / f"{rid}.pack.json").write_text(json.dumps(p, ensure_ascii=False, indent=1) + "\n")
            (out / f"{rid}.pack.txt").write_text(view(p))
            log(f"{rid}: {len(p['candidates'])} candidates, {len(p['refs'])} refs, {len(view(p).split())} words")
            done.append(rid)
        return done
    finally:
        if db is not None:
            db.close()
        if own:
            conn.close()


def load(record: str, folder: Path | None = None) -> tuple:
    """(pack, reading or None) of one record."""
    folder = folder or WORK
    pack = json.loads((folder / f"{record}.pack.json").read_text())
    f = folder / f"{record}.reading.json"
    return pack, json.loads(f.read_text()) if f.exists() else None


# ---------------------------------------------------------------- the api route

def messages(pack: dict) -> list:
    return [{"role": "system", "content": PROMPT.read_text()},
            {"role": "user", "content": view(pack) + "\nReply with the reading: one JSON object, as the instructions state it."}]


def read(pack: dict, *, model_id: str = INTERPRETER, effort: str = EFFORT, ledger: Path | None = None, chat=None, mark: dict | None = None) -> dict:
    """The reading of one pack through the API: one call, the check, one more call that names the misses. A reading
    that still fails keeps `problems`; `apply` refuses it."""
    msgs = messages(pack)
    reading, bad = {}, []
    for attempt in (1, 2):
        reading = ledger_mod.call(model_id, msgs, ledger=ledger, what="curate", record=pack["record"], effort=effort, timeout=TIMEOUT,
                                  chat=chat, attempt=attempt, **(mark or {}))
        reading["record"] = pack["record"]
        bad = check_reading(pack, reading)
        if not bad:
            break
        msgs = msgs + [{"role": "assistant", "content": json.dumps(reading, ensure_ascii=False)},
                       {"role": "user", "content": "Code refused this reading. Each line names one miss:\n" + "\n".join(f"- {b}" for b in bad) +
                        "\n\nSend the whole reading again in the same JSON shape. Keep what was right."}]
    return reading | {"made_by": model_id, "pack": pack["signature"], "problems": bad}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="do", required=True)
    p = sub.add_parser("plan", help="write the packs")
    p.add_argument("records", nargs="*")
    p.add_argument("--out", type=Path)
    c = sub.add_parser("check", help="what code refuses in the reading of one record")
    c.add_argument("record")
    c.add_argument("--dir", type=Path)
    r = sub.add_parser("read", help="the api route: the reading of each record through the API")
    r.add_argument("records", nargs="+")
    r.add_argument("--dir", type=Path)
    r.add_argument("--budget", type=float, required=True, help="USD: the run stops before the ledger crosses it")
    r.add_argument("--ledger", type=Path)
    r.add_argument("--model", default=INTERPRETER)
    r.add_argument("--effort", default=EFFORT)
    args = ap.parse_args(argv)
    if args.do == "plan":
        plan(args.records or None, args.out)
    elif args.do == "check":
        pack, reading = load(args.record, args.dir)
        if reading is None:
            sys.exit(f"no reading: write {args.record}.reading.json beside the pack")
        bad = check_reading(pack, reading)
        print("\n".join(bad + [f"{len(bad)} refused" if bad else f"the reading passes: {len(reading['connections'])} connections"]))
        sys.exit(1 if bad else 0)
    elif args.do == "read":
        folder = args.dir or WORK
        ledger = args.ledger or folder / "ledger.jsonl"
        for rid in args.records:
            spent = ledger_mod.total(ledger_mod.rows(ledger))["all"]["usd"] if ledger_mod.rows(ledger) else 0.0
            if spent >= args.budget:
                sys.exit(f"budget reached: {spent:.2f} USD of {args.budget}")
            pack, _ = load(rid, folder)
            reading = read(pack, model_id=args.model, effort=args.effort, ledger=ledger)
            (folder / f"{rid}.reading.json").write_text(json.dumps(reading, ensure_ascii=False, indent=1) + "\n")
            print(f"{rid}: {len(reading['connections'])} connections" + (f"; REFUSED: {len(reading['problems'])} problems" if reading["problems"] else ""))


if __name__ == "__main__":
    main()
