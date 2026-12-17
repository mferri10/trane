"""The proof of the connections: are they worth showing? (`docs/connections-review.md`)

    uv run python -m trane.v2.connect.review serve [--port N]    # the page where Marco marks the connections
    uv run python -m trane.v2.connect.review report [--out FILE] # the numbers, and the marks so far, as markdown

Three questions, on the records that the store holds, with no model in the loop:
  1. Do the pairs of the legacy stops (`content/pairings.yaml`) appear among the best connections?
  2. For each record, the five best aligned and the five best oppositional connections, with their factors.
     Marco marks each one good, obvious or wrong.
  3. The share of connections per mix of layers.
It also compares the engine with and without the classes of the model, and lists the links that only an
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
from trane.v2.connect import aggregate, critical
from trane.v2.connect import settings as S
from trane.v2.connect.core import Library

MARKS = store.DIR / "review" / "marks.json"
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
    mine = [c for (g, a, b), c in conns.items() if g == grain and item in (a, b) and c[direction] >= S.FLOOR[grain][direction]]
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
        mine = [c for (g, _, _), c in conns.items() if g == "track" and c[direction] >= S.FLOOR["track"][direction]]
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
                                    "direction": c.direction, "strength": c.strength, "layers": c.layers, "lines": c.lines,
                                    "factors": [{"layer": f.layer, "kind": f.kind, "direction": f.direction, "strength": f.strength, "line": f.line,
                                                 "data": json.dumps(f.data | {"family": f.family})} for f in c.factors]}
    return out


def compare(conn) -> dict:
    """The engine with the classes of the model against the engine with none: what the model changes."""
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
                mine = [(a, b) for (g, a, b), c in rows.items() if g == grain and c[d] >= fl]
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
            w(f"| Connections over the {d} floor ({S.FLOOR['record'][d]}; {S.FLOOR['track'][d]}) | "
              f"{sum(c[d] >= S.FLOOR['record'][d] for c in rec.values())} | {sum(c[d] >= S.FLOOR['track'][d] for c in trk.values())} |")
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

        w("### With and without the classes of the model\n")
        cmp = compare(conn)
        w(f"The classes in the store: {', '.join(f'{v} {k}' for k, v in sorted(cmp['classes'].items())) or 'none'}.\n")
        w("| | With no class | With the classes |\n|---|---|---|")
        for k, label in (("records", "Connections between records"), ("tracks", "Connections between tracks"),
                         ("critical_aligned", "Aligned critical factors between records"), ("critical_contrast", "Contrast factors between records")):
            w(f"| {label} | {cmp['without'][k]} | {cmp['with'][k]} |")
        w(f"\nOf the lists of five (one per record and direction), {cmp['lists_same']} are the same in both runs and {cmp['lists_changed']} differ. "
          f"{len(cmp['only_without'])} connection(s) between records exist only with no class, {len(cmp['only_with'])} only with the classes.\n")
        if cmp["contrasts"]:
            w("The contrasts that the model found, each with the words of its source:\n")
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

        w("### The marks\n")
        marks = load_marks(marks_path)
        asked = {key(g["direction"], g["grain"], c["a"], c["b"]) for g in to_mark(conn, conns) for c in g["connections"]}
        t = tally({k: v for k, v in marks.items() if k in asked}, conns)
        w(f"The page asks for {len(asked)} marks. {t['n']} are given.\n")
        if t["n"]:
            w("| | Good | Obvious | Wrong |\n|---|---|---|---|")
            for (grain, d), c in sorted(t["by_dir"].items()):
                w(f"| {grain}s, {d} | {c['good']} | {c['obvious']} | {c['wrong']} |")
            w("\nBy mix of layers:\n\n| Layers | Good | Obvious | Wrong |\n|---|---|---|---|")
            for (grain, m), c in sorted(t["by_mix"].items(), key=lambda kv: -sum(kv[1].values())):
                w(f"| {grain}s: {m} | {c['good']} | {c['obvious']} | {c['wrong']} |")
            w("\nBy strength:\n\n| Sum | Good | Obvious | Wrong |\n|---|---|---|---|")
            for (grain, d, band), c in sorted(t["by_band"].items()):
                w(f"| {grain}s, {d}, {band:.1f} to {band + 0.5:.1f} | {c['good']} | {c['obvious']} | {c['wrong']} |")
            if t["wrong"]:
                w("\nMarked wrong:\n")
                for grain, d, a, b, strength, lines in t["wrong"]:
                    w(f"- {_name(lib, a)} – {_name(lib, b)} ({d} {strength:.2f}): {'; '.join(lines[:4])}")
            w("")
        return "\n".join(out)
    finally:
        conn.close()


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


def _card(lib: Library, c: dict, direction: str, me: str) -> str:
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
    return (f"<div class=c data-k=\"{e(key(direction, grain, c['a'], c['b']))}\"><div><div class=t>{head} "
            f"<small>· {direction} {c[direction]:.2f}</small></div><ul class=f>{''.join(rows)}</ul></div><div class=b>{buttons}</div></div>")


def page(db_path=None, marks_path=None) -> str:
    conn = store.reader(db_path)
    try:
        lib = Library(conn)
        groups = to_mark(conn)
        e = html.escape
        body = ["<p class=lead>Each record lists its five best aligned and its five best oppositional connections, with the factors that "
                "make them. Mark each one: <b>good</b> (worth showing), <b>obvious</b> (true, and you knew it) or <b>wrong</b>. "
                "A click on the same button again clears the mark. A pair that two records list is one mark. "
                "Read; you do not need to listen.</p>"]
        last = None
        for g in groups:
            if g["grain"] == "record":
                r = lib.records[g["item"]]
                if g["item"] != last:
                    body.append(f"<h2 id=\"{e(g['item'])}\">{e(r['title'])} <small>{e(r['artist'])}, {r['year'] or ''}</small></h2>")
                    last = g["item"]
                more = f" · {g['all']} pass the floor" if g["all"] > len(g["connections"]) else ""
                body.append(f"<h3>{g['direction']}{more}</h3>")
            else:
                if last != "tracks":
                    body.append("<h2 id=tracks>Tracks <small>the strongest pair of tracks of each pair of records; optional</small></h2>")
                    last = "tracks"
                body.append(f"<h3>{g['direction']} · {g['all']} pass the floor</h3>")
            if not g["connections"]:
                body.append("<div class=none>No connection passes the floor.</div>")
            body += [_card(lib, c, g["direction"], g["item"]) for c in g["connections"]]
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
                if len(parts) != 4 or parts[0] not in store.DIRECTIONS or parts[1] not in ("record", "track") or v not in (*VALUES, None):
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
