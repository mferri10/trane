"""The proof of the connections: are they worth showing? (`docs/connections-review.md`)

    uv run python -m trane.v2.connect.review serve [--port N]    # the page where Marco marks the connections
    uv run python -m trane.v2.connect.review report [--out FILE] # the numbers, and the marks so far, as markdown

Three questions, on the records that the store holds, with no model in the loop:
  1. Do the pairs of the legacy stops (`content/pairings.yaml`) appear among the best connections?
  2. For each record, the five best aligned and the five best oppositional connections, with their factors.
     Marco marks each one good, obvious or wrong.
  3. The share of connections per mix of layers.
It also compares the engine with and without the readings of the model, and lists the links that only an
embedding makes.

The page is plain and local. It reads the store (run the engine first) and saves each mark at once to
`data/v2/review/marks.json`: {"<direction>|<grain>|<a>|<b>": "good" | "obvious" | "wrong"}. A mark belongs to a pair
in one direction, so a pair that two records list is marked once.
"""

import argparse
import collections
import html
import http.server
import json
import re
import threading
from pathlib import Path

from trane import content
from trane.v2 import store
from trane.v2.connect import aggregate, critical, text_credits
from trane.v2.connect import settings as S
from trane.v2.connect.core import Library, passes, tune_alone

MARKS = store.DIR / "review" / "marks.json"
SESSION = content.ROOT / "bench" / "connections"   # marks-session-*.json: the marks of a session, kept in git
# What a session may say is wrong with a connection, beside its mark.
FLAGS = {
    "filler-terms": "the second layer is glossary terms that many records share",
    "calendar": "the only strong reason is the date",
    "era-open": "the ground is an era with no end",
    "no-ground": "an opposition with no real common ground",
    "tempo": "the contrast is slow against fast, said several times",
    "embed": "an embedding carries part of the sum",
    "embed-only": "an embedding is the only reason",
    "false-record-measure": "a line about a record that its own number contradicts",
    "false-leader": "a player named as the leader of a record that is not theirs",
    "false-measure": "a measure that misreads the track",
    "guest-missed": "a player on one track counted as a member",
    "wording-modal": "\"modal\" said of a track that only has few chord changes per beat",
    "wording-no-bass": "\"lays out\" said of a record with no bass",
    "misclass": "the model called a passage a contrast that is none",
    "missing-composer": "the real tie is the composer, which the store does not hold",
    "junk-passage": "a passage that is a table or a box, not a sentence",
    "arbitrary-track": "the sources compare the records; the track is not what they mean",
    "filler": "the ground is a list or a remark beside the point",
    # the curated lists (trane-a108)
    "memory-heart": "the heart of the story rests on the model's memory",
    "credit-from-memory": "a memory sentence states who wrote or played what; true here, and the check cannot see it",
    "memory-blur": "a memory sentence is loose about where or when",
    "thin": "the story is about two musicians, or only about measures, more than about the two records",
    "list": "the story fits the other list better",
    "biography": "the story is biography more than sound",
}
REPORT = content.ROOT / "docs" / "connections-review.md"
VALUES = ("good", "obvious", "wrong")
BEST = 5              # the best connections of a record in one direction that Marco marks
TRACKS = 20           # the strongest track connections in one direction on the page
_LOCK = threading.Lock()


def key(direction: str, grain: str, a: str, b: str) -> str:
    return f"{direction}|{grain}|{a}|{b}"


def load_marks(path: Path | None = None) -> dict:
    p = path or MARKS
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return {}


def session_marks(folder: Path | None = None) -> dict:
    """The marks of the sessions: {key: {mark, flags, why}}, from every `marks-session-*.json` (a later file wins)."""
    out = {}
    for p in sorted((folder or SESSION).glob("marks-session-*.json")):
        try:
            out.update(json.loads(p.read_text()))
        except ValueError:
            continue
    return out


def save_mark(k: str, value: str | None, path: Path | None = None) -> dict:
    """Set or clear one mark. The file is written whole, through a temp file and a rename."""
    p = path or MARKS
    with _LOCK:
        marks = load_marks(p)
        if value is None:
            marks.pop(k, None)
        else:
            marks[k] = value
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(marks, indent=1, sort_keys=True))
        tmp.replace(p)
    return marks


# ---------------------------------------------------------------- what the store holds

def stored(conn) -> dict:
    """The connections of the store with their factors: {(grain, a, b): row}."""
    factors = {f["id"]: dict(f) for f in conn.execute("SELECT * FROM factors")}
    out = {}
    for c in conn.execute("SELECT * FROM connections"):
        row = dict(c)
        row["lines"], row["layers"] = json.loads(c["lines"]), json.loads(c["layers"])
        row["factors"] = [factors[i] for i in json.loads(c["factors"]) if i in factors]
        out[(c["grain"], c["a"], c["b"])] = row
    return out


def best(conns: dict, grain: str, item: str, direction: str, most: int | None = BEST) -> list:
    """The connections of one record or track that pass the floor in one direction, the strongest first."""
    mine = [c for (g, a, b), c in conns.items() if g == grain and item in (a, b) and passes(grain, direction, c[direction], c["layers"])]
    mine.sort(key=lambda c: (-c[direction], c["a"], c["b"]))
    return mine[:most] if most else mine


def to_mark(conn, conns: dict | None = None) -> list:
    """What the page shows: [{record, direction, connections}] for records, then the strongest track pairs."""
    conns = stored(conn) if conns is None else conns
    out = []
    for r in conn.execute("SELECT id FROM records ORDER BY coalesce(recorded_on, year || '-12-31'), title"):
        for direction in ("aligned", "oppositional"):
            out.append({"grain": "record", "item": r["id"], "direction": direction, "connections": best(conns, "record", r["id"], direction),
                        "all": len(best(conns, "record", r["id"], direction, None))})
    for direction in ("aligned", "oppositional"):
        mine = [c for (g, _, _), c in conns.items() if g == "track" and passes("track", direction, c[direction], c["layers"])]
        mine.sort(key=lambda c: (-c[direction], c["a"], c["b"]))
        # One pair of records gives one row: its strongest pair of tracks.
        seen, top = set(), []
        for c in mine:
            pair = (c["a"].split("/")[0], c["b"].split("/")[0])
            if pair not in seen:
                seen.add(pair)
                top.append(c)
        out.append({"grain": "track", "item": "", "direction": direction, "connections": top[:TRACKS], "all": len(mine)})
    return out


# ---------------------------------------------------------------- the legacy stops

def legacy_stops(lib: Library, conns: dict) -> list:
    """One row per legacy stop: where its pair of records and its pair of tracks stand in the connections."""
    out = []
    for p in content.load_yaml("pairings.yaml", []) or []:
        ra, rb = p["a"]["album"], p["b"]["album"]
        ta, tb = f"{ra}/{p['a']['track']}", f"{rb}/{p['b']['track']}"
        row = {"id": p["id"], "title": p.get("title", ""), "a": ta, "b": tb, "known": ra in lib.records and rb in lib.records}
        pair = tuple(sorted((ra, rb)))
        rec = conns.get(("record", *pair))
        row["record"] = {d: round(rec[d], 2) for d in ("aligned", "oppositional")} if rec else None
        row["places"] = {}
        for d in ("aligned", "oppositional"):
            for me, other in ((ra, rb), (rb, ra)):
                mine = best(conns, "record", me, d, None)
                at = next((i for i, c in enumerate(mine, 1) if other in (c["a"], c["b"])), None)
                if at:
                    row["places"][f"{d}:{me}"] = (at, len(mine))
        trk = conns.get(("track", *sorted((ta, tb))))
        row["track"] = {d: round(trk[d], 2) for d in ("aligned", "oppositional")} if trk else None
        row["layers"] = sorted(rec["layers"]) if rec else []
        out.append(row)
    return out


# ---------------------------------------------------------------- the numbers

def mix(conns: dict, grain: str) -> list:
    """[(layers, count, share)] of the connections of one grain, by their mix of layers."""
    n = collections.Counter(" + ".join(sorted(c["layers"])) for (g, _, _), c in conns.items() if g == grain)
    total = sum(n.values()) or 1
    return [(k, v, v / total) for k, v in n.most_common()]


def as_rows(result: aggregate.Result) -> dict:
    """The connections of a computed result in the shape of `stored()`."""
    out = {}
    for c in result.connections:
        out[(c.grain, c.a, c.b)] = {"grain": c.grain, "a": c.a, "b": c.b, "aligned": c.aligned, "oppositional": c.oppositional,
                                    "same_leader": int(c.same_leader),
                                    "direction": c.direction, "strength": c.strength, "layers": c.layers, "lines": c.lines,
                                    "factors": [{"layer": f.layer, "kind": f.kind, "direction": f.direction, "strength": f.strength, "line": f.line,
                                                 "data": json.dumps(f.data | {"family": f.family})} for f in c.factors]}
    return out


def compare(conn) -> dict:
    """The engine with the readings of the model against the engine with none: what the model changes."""
    lib = Library(conn)
    classes = aggregate.classes_of(conn)
    links = critical.pool(lib)
    out = {}
    runs = {}
    for name, cls in (("without", None), ("with", classes)):
        res = aggregate.compute(lib, cls, links=links)
        runs[name] = as_rows(res)
        crit = [f for f in res.factors if f.layer == "critical" and f.grain == "record"]
        out[name] = {"records": sum(1 for k in runs[name] if k[0] == "record"), "tracks": sum(1 for k in runs[name] if k[0] == "track"),
                     "critical_aligned": sum(1 for f in crit if f.direction == "aligned"),
                     "critical_contrast": sum(1 for f in crit if f.direction == "oppositional")}
    a, b = runs["without"], runs["with"]
    rec = lambda rows: {k for k in rows if k[0] == "record"}  # noqa: E731
    out["only_without"] = sorted(k[1:] for k in rec(a) - rec(b))
    out["only_with"] = sorted(k[1:] for k in rec(b) - rec(a))
    moved, same = 0, 0
    for r in lib.records:
        for d in ("aligned", "oppositional"):
            x = [(c["a"], c["b"]) for c in best(a, "record", r, d)]
            y = [(c["a"], c["b"]) for c in best(b, "record", r, d)]
            if x or y:
                same += x == y
                moved += x != y
    out["lists_same"], out["lists_changed"] = same, moved
    out["classes"] = dict(collections.Counter(c["relation"] for c in classes.values()))
    out["contrasts"] = [(k[1], k[2], next(f["line"] for f in c["factors"] if f["kind"] == "contrast"))
                        for k, c in sorted(b.items()) if k[0] == "record" and any(f["kind"] == "contrast" for f in c["factors"])]
    return out


SWEEP = {"record": {"aligned": (0.6, 0.8, 1.0, 1.2, 1.5), "oppositional": (0.8, 1.0, 1.2, 1.5)},
         "track": {"aligned": (1.5, 1.8, 2.1), "oppositional": (1.8, 2.0, 2.4, 2.8)}}


def sweep(conn) -> list:
    """What another floor would keep: [(grain, direction, floor, connections, the most on one item, legacy pairs)].
    The engine runs once with the lowest floors of `SWEEP`; the rules (two layers, common ground) stay."""
    lib = Library(conn)
    keep = S.FLOOR
    S.FLOOR = {g: {d: min(v) for d, v in dirs.items()} for g, dirs in SWEEP.items()}
    try:
        rows = as_rows(aggregate.compute(lib, aggregate.classes_of(conn) if S.USE_CLASSES else None))
    finally:
        S.FLOOR = keep
    legacy = {"record": set(), "track": set()}
    for p in content.load_yaml("pairings.yaml", []) or []:
        ta, tb = f"{p['a']['album']}/{p['a']['track']}", f"{p['b']['album']}/{p['b']['track']}"
        legacy["record"].add(tuple(sorted((p["a"]["album"], p["b"]["album"]))))
        legacy["track"].add(tuple(sorted((ta, tb))))
    out = []
    for grain, dirs in SWEEP.items():
        for d, floors in dirs.items():
            for fl in floors:
                mine = [(a, b) for (g, a, b), c in rows.items() if g == grain and (c[d] >= fl or (d == "aligned" and tune_alone(g, c["layers"])))]
                per = collections.Counter(x for pair in mine for x in pair)
                out.append((grain, d, fl, len(mine), max(per.values(), default=0), len(legacy[grain] & set(mine)), len(legacy[grain])))
    return out


def embed_only(conns: dict) -> list:
    """The record connections that an embedding holds over the floor: without their embedding factors, the sound
    layer has no aligned factor left."""
    out = []
    for (g, a, b), c in sorted(conns.items()):
        if g != "record":
            continue
        snd = [f for f in c["factors"] if f["layer"] == "sound" and f["direction"] == "aligned"]
        if snd and all(f["kind"].startswith("embed:") for f in snd):
            out.append((a, b, c["aligned"], [f["line"] for f in snd]))
    return out


def tally(marks: dict, conns: dict) -> dict:
    """The marks by direction, by mix of layers and by strength."""
    by_dir = collections.defaultdict(collections.Counter)
    by_mix = collections.defaultdict(collections.Counter)
    by_band = collections.defaultdict(collections.Counter)
    wrong = []
    for k, v in sorted(marks.items()):
        direction, grain, a, b = k.split("|")
        c = conns.get((grain, a, b))
        by_dir[(grain, direction)][v] += 1
        if not c:
            continue
        by_mix[(grain, " + ".join(sorted(c["layers"])))][v] += 1
        band = int(c[direction] * 2) / 2
        by_band[(grain, direction, band)][v] += 1
        if v == "wrong":
            wrong.append((grain, direction, a, b, c[direction], [f["line"] for f in c["factors"]]))
    return {"by_dir": by_dir, "by_mix": by_mix, "by_band": by_band, "wrong": wrong, "n": len(marks)}


# ---------------------------------------------------------------- the report

def readings(conn, lib: Library) -> list:
    """What the model read in the linking texts, the misreads by record, and the credits that come from a text."""
    links = critical.pool(lib)
    rows = {r["key"]: r for r in conn.execute("SELECT * FROM classes")}
    live = {critical.key(a, b, i["text"]) for (_, a, b), items in links.items() for i in items}
    n = collections.Counter(rows[k]["relation"] for k in live if k in rows)
    out = [f"{len(live)} texts name two records or tracks. {len(live - set(rows))} of them have no reading and make no factor.\n",
           "| What the text does | Texts | With a line of what it says |\n|---|---|---|"]
    for rel in critical.RELATIONS:
        out.append(f"| {rel} | {n[rel]} | {sum(1 for k in live if k in rows and rows[k]['relation'] == rel and rows[k]['said'])} |")
    per = collections.Counter(x for k in live if k in rows and rows[k]["relation"] == "misread" for x in (rows[k]["a"], rows[k]["b"]))
    if per:
        out.append(f"\nThe records with the most misreads (a misread counts on both of its records): "
                   f"{', '.join(f'{_name(lib, r)} {c}' for r, c in per.most_common(6))}.")
    credits, refused = text_credits.found(conn)
    out.append(f"\n{len(credits)} credit(s) come from a text, because the discography does not hold the player:\n")
    for c in credits:
        by = "; ".join(f"“{b['words']}” ({(lib.sources[b['source']]['author'] or lib.sources[b['source']]['title'])})" for b in c["by"])
        out.append(f"- {c['name']}, {c['role']}, on {_name(lib, c['track'] or c['record'])}: {by}")
    why = collections.Counter(r["why"] for r in refused)
    out.append(f"\n{len(refused)} player(s) of a text got no credit: {', '.join(f'{v} {k}' for k, v in why.most_common()) or 'none'}.\n")
    out += [f"- {r['name']} on {_name(lib, r['record'])} ({r['why']}): “{r['words']}”" for r in refused if r["why"] != "a surname alone"]
    return out


def _name(lib: Library, item: str) -> str:
    if "/" in item:
        t = lib.tracks.get(item)
        return f"“{t['title']}” (*{lib.records[t['record']]['title']}*)" if t else item
    r = lib.records.get(item)
    return f"*{r['title']}*" if r else item


def numbers(db_path=None, marks_path=None) -> str:
    """The measured part of the report, as markdown: every figure comes from the store at the time of the call."""
    conn = store.reader(db_path)
    try:
        lib = Library(conn)
        conns = stored(conn)
        nf = collections.Counter((f["grain"], f["layer"]) for f in conn.execute("SELECT grain, layer FROM factors"))
        rec = {k: c for k, c in conns.items() if k[0] == "record"}
        trk = {k: c for k, c in conns.items() if k[0] == "track"}
        n_rec, n_trk = len(lib.records), len(lib.tracks)
        out = []
        w = out.append
        w(f"The store holds {n_rec} records and {n_trk} tracks. The engine keeps {len(rec)} connections between records "
          f"(of {n_rec * (n_rec - 1) // 2} pairs) and {len(trk)} between tracks.\n")
        w("| | Records | Tracks |\n|---|---|---|")
        for d in ("aligned", "oppositional"):
            w(f"| Connections that show {d} (floor {S.FLOOR['record'][d]}; {S.FLOOR['track'][d]}) | "
              f"{sum(passes('record', d, c[d], c['layers']) for c in rec.values())} | {sum(passes('track', d, c[d], c['layers']) for c in trk.values())} |")
        carried = sum(1 for c in rec.values() if tune_alone("record", c["layers"])
                      and (c["aligned"] < S.FLOOR["record"]["aligned"] or len(c["layers"]) < S.MIN_LAYERS))
        w(f"| Of these: the tunes alone carry it (a tune layer of {S.TUNE_ALONE} or more; one layer, or under the floor) | {carried} | – |")
        w(f"| Of all connections: one person leads both records | {sum(1 for c in rec.values() if c['same_leader'])} | "
          f"{sum(1 for c in trk.values() if c['same_leader'])} |")
        for layer in store.LAYERS:
            w(f"| Factors on the {layer} layer | {nf[('record', layer)]} | {nf[('track', layer)]} |")
        per = {r: (len(best(conns, "record", r, "aligned", None)), len(best(conns, "record", r, "oppositional", None))) for r in lib.records}
        al, op = sorted(v[0] for v in per.values()), sorted(v[1] for v in per.values())
        w(f"\nA record shows {al[len(al) // 2]} aligned connections at the middle (from {al[0]} to {al[-1]}) and {op[len(op) // 2]} oppositional "
          f"ones (from {op[0]} to {op[-1]}). {sum(1 for a, o in per.values() if a + o == 0)} record(s) show none: "
          f"{', '.join(_name(lib, r) for r, (a, o) in sorted(per.items()) if a + o == 0) or 'no record'}.\n")

        w("### The legacy stops\n")
        stops = legacy_stops(lib, conns)
        w("| Stop | Pair of records | Layers | Place in a list of five | Pair of tracks |\n|---|---|---|---|---|")
        hit5 = hit = trk_hit = 0
        for s in stops:
            ra, rb = s["a"].split("/")[0], s["b"].split("/")[0]
            places = "; ".join(f"{k.split(':')[0]} {v[0]} of {v[1]} for {_name(lib, k.split(':')[1])}" for k, v in sorted(s["places"].items()))
            in5 = any(v[0] <= BEST for v in s["places"].values())
            hit5 += in5
            hit += bool(s["places"])
            trk_hit += bool(s["track"])
            rec_txt = f"aligned {s['record']['aligned']}, oppositional {s['record']['oppositional']}" if s["record"] else "no connection"
            trk_txt = f"aligned {s['track']['aligned']}, oppositional {s['track']['oppositional']}" if s["track"] else "none"
            w(f"| {s['id']} | {_name(lib, ra)} – {_name(lib, rb)}: {rec_txt} | {', '.join(s['layers']) or '–'} | {places or '–'} | {trk_txt} |")
        w(f"\n{hit5} of {len(stops)} pairs of records stand among the five best of one of their two records; {hit} of {len(stops)} pass a floor; "
          f"{trk_hit} of {len(stops)} pairs of tracks have a connection of their own.\n")

        w("### Other floors\n")
        w("The floor is a setting. This table shows what each floor keeps, with the same rules. The floor in use is in bold.\n")
        w("| | Floor | Connections | The most on one record or track | Legacy pairs kept |\n|---|---|---|---|---|")
        for grain, d, fl, n, most, hit_, of in sweep(conn):
            mark = "**" if fl == S.FLOOR[grain][d] else ""
            w(f"| {grain}s, {d} | {mark}{fl}{mark} | {n} | {most} | {hit_} of {of} |")
        w("")

        w("### The mix of layers\n")
        for grain, label in (("record", "records"), ("track", "tracks")):
            w(f"Between {label}:\n\n| Layers | Connections | Share |\n|---|---|---|")
            for k, v, share in mix(conns, grain):
                w(f"| {k} | {v} | {share:.0%} |")
            w("")

        w("### What the texts say\n")
        for line in readings(conn, lib):
            w(line)
        w("")

        w("### With and without the readings of the model\n")
        cmp = compare(conn)
        w(f"The readings in the store: {', '.join(f'{v} {k}' for k, v in sorted(cmp['classes'].items())) or 'none'}.\n")
        w("| | With no reading | With the readings |\n|---|---|---|")
        for k, label in (("records", "Connections between records"), ("tracks", "Connections between tracks"),
                         ("critical_aligned", "Aligned critical factors between records"), ("critical_contrast", "Contrast factors between records")):
            w(f"| {label} | {cmp['without'][k]} | {cmp['with'][k]} |")
        w(f"\nOf the lists of five (one per record and direction), {cmp['lists_same']} are the same in both runs and {cmp['lists_changed']} differ. "
          f"{len(cmp['only_without'])} connection(s) between records exist only with no reading, {len(cmp['only_with'])} only with the readings.\n")
        if cmp["contrasts"]:
            w("The contrasts that the model found, each with what its source says:\n")
            for a, b, line in cmp["contrasts"]:
                w(f"- {_name(lib, a)} – {_name(lib, b)}: {line}")
            w("")

        w("### The links of the embeddings\n")
        emb = collections.Counter(f["grain"] for f in conn.execute("SELECT grain FROM factors WHERE kind LIKE 'embed:%'"))
        only = embed_only(conns)
        w(f"{emb['record']} embedding factors join records and {emb['track']} join tracks. In {len(only)} connection(s) between records the "
          f"embedding is the only aligned sound factor:\n")
        for a, b, strength, lines in only:
            w(f"- {_name(lib, a)} – {_name(lib, b)} (aligned {strength:.2f}): {'; '.join(lines)}")
        w("")

        asked = {key(g["direction"], g["grain"], c["a"], c["b"]) for g in to_mark(conn, conns) for c in g["connections"]}
        sess = session_marks()
        if sess:
            w("### The marks of the session\n")
            now, gone = {k: v for k, v in sess.items() if k in asked}, {}
            for k, v in sess.items():
                d, g, a_, b_ = k.split("|")
                c = conns.get((g, a_, b_))
                if not (c and passes(g, d, c[d], c["layers"])):
                    gone[k] = v
            n = collections.Counter(v["mark"] for v in sess.values())
            w(f"A session marked {len(sess)} connections: {n['good']} good, {n['obvious']} obvious, {n['wrong']} wrong. Each mark has a reason in "
              f"`bench/connections/`. The page asks for {len(asked)} marks now; {len(now)} of them have one.\n")
            w("| | Good | Obvious | Wrong | Not marked |\n|---|---|---|---|---|")
            by = collections.defaultdict(collections.Counter)
            for k in asked:
                d, g, _, _ = k.split("|")
                by[(g, d)][sess[k]["mark"] if k in sess else "none"] += 1
            for (g, d), c in sorted(by.items()):
                w(f"| {g}s, {d} | {c['good']} | {c['obvious']} | {c['wrong']} | {c['none']} |")
            ng = collections.Counter(v["mark"] for v in gone.values())
            w(f"\n{len(gone)} marked connections are no longer shown: {ng['good']} good, {ng['obvious']} obvious, {ng['wrong']} wrong.\n")
            fl = collections.Counter(f for v in sess.values() for f in v.get("flags", []))
            fw = collections.Counter(f for v in sess.values() if v["mark"] == "wrong" for f in v.get("flags", []))
            fs_ = collections.Counter(f for k, v in sess.items() if k not in gone for f in v.get("flags", []))
            w("What the session found wrong, by kind. A fault of one line is fixed in the line, so its connection can stay:\n\n"
              "| Fault | Marks | Of them wrong | Connection still shown |\n|---|---|---|---|")
            for f, c in fl.most_common():
                w(f"| {FLAGS.get(f, f)} | {c} | {fw[f]} | {fs_[f]} |")
            left = sorted((k, v) for k, v in sess.items() if v["mark"] == "wrong" and k not in gone)
            if left:
                w(f"\nMarked wrong and still shown ({len(left)}):\n")
                for k, v in left:
                    d, g, a_, b_ = k.split("|")
                    w(f"- {_name(lib, a_)} – {_name(lib, b_)} ({d}): {v['why']}")
            w("")
        marks = load_marks(marks_path)
        t = tally({k: v for k, v in marks.items() if k in asked}, conns)
        if t["n"]:
            w("### Marco's marks\n")
            w(f"{t['n']} of {len(asked)} are given.\n")
            w("| | Good | Obvious | Wrong |\n|---|---|---|---|")
            for (grain, d), c in sorted(t["by_dir"].items()):
                w(f"| {grain}s, {d} | {c['good']} | {c['obvious']} | {c['wrong']} |")
            w("\nBy mix of layers:\n\n| Layers | Good | Obvious | Wrong |\n|---|---|---|---|")
            for (grain, m), c in sorted(t["by_mix"].items(), key=lambda kv: -sum(kv[1].values())):
                w(f"| {grain}s: {m} | {c['good']} | {c['obvious']} | {c['wrong']} |")
            if t["wrong"]:
                w("\nMarked wrong:\n")
                for grain, d, a_, b_, strength, lines in t["wrong"]:
                    w(f"- {_name(lib, a_)} – {_name(lib, b_)} ({d} {strength:.2f}): {'; '.join(lines[:4])}")
            w("")
        out += curated_numbers(conn, lib, marks, session_marks())
        return "\n".join(out)
    finally:
        conn.close()


# ---------------------------------------------------------------- the curated lists (trane-a108)

CURATED = ("alike", "apart")


def curated_key(name: str, record: str, other: str) -> str:
    """The mark of one kept connection of one record. It belongs to the record that keeps it: the other record may
    keep the pair in another list, or not at all."""
    return f"{name}|curated|{record}|{other}"


def curated(conn) -> dict:
    """record -> its kept connections in the order of the page, each with the text of its pair."""
    from trane.v2 import curate

    texts_ = {(t["a"], t["b"]): dict(t) | {"sentences": json.loads(t["sentences"])} for t in conn.execute("SELECT * FROM texts WHERE kind = 'connection'")}
    out = collections.defaultdict(list)
    for (rid, other), k in curate.stored(conn).items():
        out[rid].append(k | {"text": texts_.get(tuple(sorted((rid, other))))})
    return out


def curated_numbers(conn, lib: Library, marks: dict, sess: dict) -> list:
    """The lines of the report about the curated lists."""
    kept = curated(conn)
    if not kept:
        return []
    rows = [k for ks in kept.values() for k in ks]
    engine = {(c["a"], c["b"]) for c in conn.execute("SELECT a, b FROM connections WHERE grain = 'record'")}
    sentences = [x for t in conn.execute("SELECT sentences FROM texts WHERE kind = 'connection'") for x in json.loads(t["sentences"])]
    out = ["### The curated lists", "",
           f"{len(kept)} of {len(lib.records)} records are curated: {len(rows)} kept connections "
           f"({sum(1 for k in rows if k['list'] == 'alike')} alike, {sum(1 for k in rows if k['list'] == 'apart')} apart) on "
           f"{len({tuple(sorted((k['record'], k['other']))) for k in rows})} pairs. "
           f"{sum(1 for k in rows if tuple(sorted((k['record'], k['other']))) not in engine)} are no connection of the engine. "
           f"{sum(1 for k in rows if k['basis'] == 'memory')} rest on memory alone, and {sum(1 for k in rows if k['pinned'])} are pinned by a path. "
           f"{sum(1 for x in sentences if x['memory'])} of {len(sentences)} sentences rest on memory.", ""]
    for who, got in (("Marco", marks), ("The session", {k: v["mark"] for k, v in sess.items()})):
        mine = [got.get(curated_key(k["list"], k["record"], k["other"])) for k in rows]
        if any(mine):
            out.append(f"{who} marked {sum(1 for m in mine if m)} of {len(rows)}: " + ", ".join(f"{sum(1 for m in mine if m == v)} {v}" for v in VALUES) + ".")
    wrong = [k for k in rows if "wrong" in (marks.get(curated_key(k["list"], k["record"], k["other"])),
                                             (sess.get(curated_key(k["list"], k["record"], k["other"])) or {}).get("mark"))]
    for k in wrong:
        why = (sess.get(curated_key(k["list"], k["record"], k["other"])) or {}).get("why", "")
        out.append(f"- Marked wrong: {_name(lib, k['record'])} – {_name(lib, k['other'])} ({k['list']}). {why}".rstrip())
    flags = collections.Counter(f for k in rows for f in (sess.get(curated_key(k["list"], k["record"], k["other"])) or {}).get("flags") or [])
    if flags:
        out += ["", "| The session's reservation | Kept connections |", "|---|---|"]
        out += [f"| {FLAGS.get(f, f)} | {n} |" for f, n in flags.most_common()]
    return out + [""]


def _curated_card(lib: Library, k: dict, engine: set, sess: dict) -> str:
    e = html.escape
    r = lib.records.get(k["other"]) or {"title": k["other"], "artist": "", "year": ""}
    chips = [f"{k['list']} {k['position']}"]
    if tuple(sorted((k["record"], k["other"]))) not in engine:
        chips.append("not in the engine")
    if k["basis"] == "memory":
        chips.append("rests on memory alone")
    if k["pinned"]:
        chips.append("pinned by a path")
    t = k["text"]
    body = (f"<p class=h>{_line(t['head'])}</p><p class=x>" + " ".join(f"<span{' class=m' if x['memory'] else ''}>{_line(x['text'])}</span>" for x in t["sentences"]) + "</p>"
            ) if t else "<p class=none>No text.</p>"
    points = "".join(f"<li{' class=m' if p['memory'] else ''}>{e(p['text'])} <small>{e(', '.join(g['ref'] for g in p['grounds']) or ('the facts' if p.get('facts') else 'memory'))}</small></li>"
                     for p in k["points"])
    key_ = curated_key(k["list"], k["record"], k["other"])
    said = sess.get(key_)
    note = f"<p class='s {e(said['mark'])}'>session: <b>{e(said['mark'])}</b>. {e(said.get('why', ''))}</p>" if said else ""
    buttons = "".join(f"<button data-v={v} class={v}>{v}</button>" for v in VALUES)
    return (f"<div class=c data-k=\"{e(key_)}\"><div><div class=t>{e(r['title'])} <small>{e(r['artist'])}, {r['year'] or ''} · {' · '.join(chips)}</small></div>"
            f"{body}<ul class='f p'>{points}</ul>{note}</div><div class=b>{buttons}</div></div>")


START, END = "<!-- numbers: start (written by `python -m trane.v2.connect.review report`) -->", "<!-- numbers: end -->"


def report(out: Path | None = None, db_path=None, marks_path=None) -> Path:
    """Write the numbers between the two markers of the report. The words around them are written by hand."""
    out = out or REPORT
    body = numbers(db_path, marks_path)
    text = out.read_text() if out.exists() else f"# Connections review\n\n{START}\n{END}\n"
    if START not in text or END not in text:
        raise SystemExit(f"{out}: the markers of the numbers are missing")
    head, rest = text.split(START, 1)
    tail = rest.split(END, 1)[1]
    out.write_text(f"{head}{START}\n\n{body}\n{END}{tail}")
    return out


# ---------------------------------------------------------------- the page

CSS = """
:root { color-scheme: light dark; --ink: #1b1b1b; --paper: #f7f5ef; --line: #c9c4b6; --soft: #6b675d; --good: #1f7a4d; --obvious: #8a6d1a; --wrong: #a3322b; }
@media (prefers-color-scheme: dark) { :root { --ink: #e8e4d8; --paper: #171612; --line: #3b382f; --soft: #9a9588; --good: #4fb783; --obvious: #d1ab3d; --wrong: #e0655c; } }
* { box-sizing: border-box; }
body { margin: 0; font: 15px/1.45 system-ui, sans-serif; color: var(--ink); background: var(--paper); }
header { position: sticky; top: 0; background: var(--paper); border-bottom: 1px solid var(--line); padding: 10px 20px; display: flex; gap: 20px; align-items: baseline; z-index: 2; flex-wrap: wrap; }
header b { font-size: 16px; } header span { color: var(--soft); }
main { max-width: 980px; margin: 0 auto; padding: 10px 20px 80px; }
h2 { margin: 34px 0 2px; font-size: 20px; } h2 small { font-weight: normal; color: var(--soft); font-size: 14px; }
h3 { margin: 18px 0 6px; font-size: 13px; text-transform: uppercase; letter-spacing: .06em; color: var(--soft); }
.c { border: 1px solid var(--line); padding: 10px 12px; margin: 8px 0; display: grid; grid-template-columns: 1fr auto; gap: 10px; }
.c.good { border-left: 5px solid var(--good); } .c.obvious { border-left: 5px solid var(--obvious); } .c.wrong { border-left: 5px solid var(--wrong); }
.t { font-weight: 600; } .t small { font-weight: normal; color: var(--soft); }
.f { margin: 3px 0 0; padding: 0; list-style: none; font-size: 14px; }
.f li { margin: 2px 0; } .f .l { display: inline-block; min-width: 82px; color: var(--soft); font-size: 12px; text-transform: uppercase; letter-spacing: .04em; }
.f .opp { font-weight: 600; } .f .inh { color: var(--soft); }
.b { display: flex; flex-direction: column; gap: 4px; }
.b button { font: inherit; padding: 4px 12px; border: 1px solid var(--line); background: none; color: var(--ink); cursor: pointer; min-width: 84px; }
.b button.on.good { background: var(--good); color: var(--paper); } .b button.on.obvious { background: var(--obvious); color: var(--paper); }
.b button.on.wrong { background: var(--wrong); color: var(--paper); }
.none { color: var(--soft); font-size: 14px; } p.lead { color: var(--soft); max-width: 70ch; }
p.s { margin: 6px 0 0; font-size: 13px; color: var(--soft); } p.s.good b { color: var(--good); } p.s.obvious b { color: var(--obvious); } p.s.wrong b { color: var(--wrong); }
p.h { margin: 6px 0 2px; font-weight: 600; } p.x { margin: 0 0 6px; max-width: 68ch; } .m { background: color-mix(in srgb, var(--obvious) 28%, transparent); }
.f.p { font-size: 13px; color: var(--soft); } .f.p li.m { color: var(--ink); } h3.cur { color: var(--ink); }
"""

JS = """
const marks = __MARKS__;
function paint() {
  document.querySelectorAll('.c').forEach(c => {
    const m = marks[c.dataset.k];
    c.classList.remove('good', 'obvious', 'wrong');
    if (m) c.classList.add(m);
    c.querySelectorAll('button').forEach(b => b.classList.toggle('on', b.dataset.v === m));
  });
  const keys = new Set([...document.querySelectorAll('.c')].map(c => c.dataset.k));
  const done = [...keys].filter(k => marks[k]).length;
  document.getElementById('n').textContent = done + ' of ' + keys.size + ' marked';
}
document.addEventListener('click', async e => {
  const b = e.target.closest('button[data-v]');
  if (!b) return;
  const k = b.closest('.c').dataset.k;
  const v = marks[k] === b.dataset.v ? null : b.dataset.v;
  const r = await fetch('mark', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({key: k, mark: v})});
  if (!r.ok) { alert('The mark was not saved: ' + r.status); return; }
  if (v) marks[k] = v; else delete marks[k];
  paint();
});
paint();
"""


def _line(text: str) -> str:
    """A line of a factor as HTML: escaped, with *a title* in italics."""
    return re.sub(r"\*([^*]+)\*", r"<i>\1</i>", html.escape(text))


def _card(lib: Library, c: dict, direction: str, me: str, sess: dict | None = None) -> str:
    e = html.escape
    grain = c["grain"]
    if grain == "record":
        other = c["b"] if c["a"] == me else c["a"]
        r = lib.records[other]
        head = f"{e(r['title'])} <small>{e(r['artist'])}, {r['year'] or ''}</small>"
    else:
        ta, tb = lib.tracks[c["a"]], lib.tracks[c["b"]]
        ra, rb = lib.records[ta["record"]], lib.records[tb["record"]]
        head = (f"“{e(ta['title'])}” <small>{e(ra['title'])}, {ra['year'] or ''}</small> — “{e(tb['title'])}” "
                f"<small>{e(rb['title'])}, {rb['year'] or ''}</small>")
    rows = []
    own = collections.defaultdict(list)
    for f in c["factors"]:
        own[f["layer"]].append(f)
    for layer in store.LAYERS:
        if layer not in c["layers"]:
            continue
        fs = sorted(own.get(layer, []), key=lambda f: (f["direction"] != direction, f["kind"].startswith("embed:"), -f["strength"]))
        if not fs:   # a layer of the two records, counted for a pair of tracks
            rows.append(f"<li class=inh><span class=l>{layer}</span>{_line(c['lines'].get(layer, ''))} <small>(the two records)</small></li>")
            continue
        for f in fs[:6]:
            cls = " class=opp" if f["direction"] == "oppositional" else ""
            rows.append(f"<li{cls}><span class=l>{layer}</span>{_line(f['line'])} <small>{f['strength']:.2f}</small></li>")
        if len(fs) > 6:
            rows.append(f"<li class=inh><span class=l>{layer}</span>and {len(fs) - 6} more</li>")
    buttons = "".join(f"<button data-v={v} class={v}>{v}</button>" for v in VALUES)
    k = key(direction, grain, c["a"], c["b"])
    said = (sess or {}).get(k)
    note = f"<p class='s {e(said['mark'])}'>session: <b>{e(said['mark'])}</b>. {e(said.get('why', ''))}</p>" if said else ""
    chip = " <small>· same leader</small>" if c.get("same_leader") else ""
    return (f"<div class=c data-k=\"{e(k)}\"><div><div class=t>{head} "
            f"<small>· {direction} {c[direction]:.2f}</small>{chip}</div><ul class=f>{''.join(rows)}</ul>{note}</div><div class=b>{buttons}</div></div>")


def page(db_path=None, marks_path=None) -> str:
    conn = store.reader(db_path)
    try:
        lib = Library(conn)
        groups = to_mark(conn)
        sess = session_marks()
        e = html.escape
        body = ["<p class=lead>Each record lists its five best aligned and its five best oppositional connections, with the factors that "
                "make them. Mark each one: <b>good</b> (worth showing), <b>obvious</b> (true, and you knew it) or <b>wrong</b>. "
                "A click on the same button again clears the mark. A pair that two records list is one mark. "
                "Read; you do not need to listen. A line that starts with <i>session</i> is the mark of a session, with its reason; "
                "your own mark is the button.</p>"]
        kept = curated(conn)
        engine = {(c["a"], c["b"]) for c in conn.execute("SELECT a, b FROM connections WHERE grain = 'record'")}
        if kept:
            body.append("<p class=lead>Above the engine's lists stand the <b>curated</b> lists of a record: five alike and two apart at most, each with "
                        "the text of its pair and, under it, the points of the interpreter with their grounds. A marked sentence rests on the "
                        "model's memory. Mark a curated connection as you mark the others.</p>")
        last = None
        for g in groups:
            if g["grain"] == "record":
                r = lib.records[g["item"]]
                if g["item"] != last:
                    body.append(f"<h2 id=\"{e(g['item'])}\">{e(r['title'])} <small>{e(r['artist'])}, {r['year'] or ''}</small></h2>")
                    last = g["item"]
                    for name in CURATED:
                        mine = [k for k in kept.get(g["item"], []) if k["list"] == name]
                        if mine:
                            body.append(f"<h3 class=cur>curated · {name}</h3>")
                            body += [_curated_card(lib, k, engine, sess) for k in mine]
                more = f" · {g['all']} pass the floor" if g["all"] > len(g["connections"]) else ""
                body.append(f"<h3>{g['direction']}{more}</h3>")
            else:
                if last != "tracks":
                    body.append("<h2 id=tracks>Tracks <small>the strongest pair of tracks of each pair of records; optional</small></h2>")
                    last = "tracks"
                body.append(f"<h3>{g['direction']} · {g['all']} pass the floor</h3>")
            if not g["connections"]:
                body.append("<div class=none>No connection passes the floor.</div>")
            body += [_card(lib, c, g["direction"], g["item"], sess) for c in g["connections"]]
        marks = json.dumps(load_marks(marks_path)).replace("</", "<\\/")
        return (f"<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width, initial-scale=1'>"
                f"<title>Connections review</title><style>{CSS}</style><header><b>Connections review</b><span id=n></span>"
                f"<span>{len(lib.records)} records</span></header><main>{''.join(body)}</main><script>{JS.replace('__MARKS__', marks)}</script></html>")
    finally:
        conn.close()


def serve(port: int, db_path=None, marks_path=None, host: str = "0.0.0.0") -> http.server.ThreadingHTTPServer:
    """The marking page on one port. GET / is the page, GET /marks the marks, POST /mark sets one mark."""
    class Handler(http.server.BaseHTTPRequestHandler):
        def _send(self, code: int, body: bytes, kind: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):  # noqa: N802
            if self.path.split("?")[0] in ("/", "/index.html"):
                self._send(200, page(db_path, marks_path).encode(), "text/html; charset=utf-8")
            elif self.path == "/marks":
                self._send(200, json.dumps(load_marks(marks_path)).encode(), "application/json")
            else:
                self._send(404, b"not found", "text/plain")

        def do_POST(self):  # noqa: N802
            if self.path != "/mark":
                return self._send(404, b"not found", "text/plain")
            try:
                data = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
                k, v = data["key"], data.get("mark")
                parts = k.split("|")
                engine = parts[0] in store.DIRECTIONS and parts[1] in ("record", "track")
                if len(parts) != 4 or not (engine or (parts[0] in CURATED and parts[1] == "curated")) or v not in (*VALUES, None):
                    raise ValueError(k)
            except (ValueError, KeyError, TypeError):
                return self._send(400, b"bad mark", "text/plain")
            save_mark(k, v, marks_path)
            self._send(200, b"{}", "application/json")

        def log_message(self, *args):
            pass

    return http.server.ThreadingHTTPServer((host, port), Handler)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="The proof of the connections.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve", help="the page where the connections are marked")
    s.add_argument("--port", type=int, default=7191)
    r = sub.add_parser("report", help="write the numbers into docs/connections-review.md")
    r.add_argument("--out", type=Path, default=None)
    a = ap.parse_args(argv)
    if a.cmd == "serve":
        srv = serve(a.port)
        print(f"the marking page: http://localhost:{a.port}/  (marks: {MARKS})", flush=True)
        srv.serve_forever()
    else:
        print(report(a.out))


if __name__ == "__main__":
    main()
