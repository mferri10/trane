"""Compile the v2 store into its bundle: JSON files under `data/build-v2/`, served at `/content/v2/`.

`uv run python -m trane.v2.build [--out DIR] [--db PATH] [--no-check]` runs `trane.v2.check` first; a problem
writes nothing and exits 1. It follows the rules of the legacy bundle (`trane.build`): the files go to a temp folder
next to the target and one rename makes them live; every JSON file of 1 KB and more gets a `.br` and a `.gz` twin;
the covers go in as WebP at three widths with a hash in the name, the portraits at two (`trane.v2.portraits`); `manifest.json` carries a version.

The bundle sits beside `data/build/`, not inside it: the legacy build replaces its whole folder with one rename.

The shapes are the data contract of the new app (`trane-a97`). `docs/architecture.md`, "The v2 bundle", lists them.
A shape change is an action.
"""

import argparse
import bisect
import datetime
import hashlib
import json
import math
import os
import re
import shutil
import statistics
import sys
import tempfile
import threading
from pathlib import Path

from trane import build as legacy_build
from trane import content
from trane.evidence import core as evidence
from trane.v2 import check as checker
from trane.v2 import claim_sets
from trane.v2 import curate
from trane.v2 import era_texts
from trane.v2 import eras
from trane.v2 import layout
from trane.v2 import portraits
from trane.v2 import store
from trane.v2.connect import core as connect
from trane.v2.write import short_name

BUILD = content.ROOT / "data" / "build-v2"
MANIFEST = "manifest.json"
# The audio file of every track of the store, for the server only (trane-a97). The app never reads it and
# `/content/v2/` refuses it. The cloud host has no store: this file tells its server where a track's audio is.
AUDIO = "audio.json"
PRIVATE = frozenset({AUDIO})
# The map of the records (trane-a98): a place per record and one line per connection between two records.
MAP = "map.json"
# What the search box reads (trane-a98): per record its people and its tags. The title, the artist and the year are in
# `records.json`.
SEARCH = "search.json"
# The paths (trane-a99): the list. One file per path stands beside it: `path/<id>.json`.
PATHS = "paths.json"
# The eras (trane-a120): each with its records, and the home of each record with the names that critics use beside it.
ERAS = "eras.json"
# The people of the Players page (trane-a112): one row per person on the wall.
PEOPLE = "people.json"
# The About page (trane-a114): the numbers that no other file holds, and the examples of its pictures.
ABOUT = "about.json"
# The examples that Marco read at the pre-brief. Each one stays while the store still holds what its picture shows;
# else `_about` picks another by rule, so the picture of the memory mark always shows a marked sentence.
ABOUT_PREFER = {"strip": "kind-of-blue/so-what", "quote": "kind-of-blue:evans-sowhat-form", "lists": "a-love-supreme",
                "story": ("brilliant-corners", "saxophone-colossus"), "tag": "style:modal-jazz"}
ABOUT_LAST = 3          # the newest ingested records that the page shows
ABOUT_QUOTE = (12, 45)  # the words of a quote that fits the picture
# The strips of the record page (trane-a110): one file per record, `strips/<id>.json`, so that a page of many tracks
# draws its stems from one small file and not from the evidence of each track.
LANES = ("horn", "piano", "bass", "drums")
STRIP_POINTS = 360
# A stem this far under the loudest stem of its track holds only the leak of the separation: nobody plays there.
SILENT_DB = 60.0
# The tempo of a strip (trane-a125) is the length of this many beats in a row, inside a run of steady beats only.
TEMPO_BEATS = 8
SEARCH_TAGS = ("style", "era", "label", "place", "event", "term", "tune")
# A role that puts no player on a record: the rule of the chips of the record's head (`STAFF` in `v2/pure.ts`).
STAFF = re.compile(r"^(engineer|recording|liner notes|mastering|artwork|photography|design|art direction|graphic design|"
                   r"transfer|remixer|mixer|illustration)\b")
_LOCK = threading.Lock()


class BuildError(Exception):
    """The v2 check found problems; the bundle was not written."""


def _rows(conn, sql, *args) -> list:
    return [dict(r) for r in conn.execute(sql, args)]


def _cite(src: dict, page: str = "") -> str:
    legacy = {"kind": src["kind"], "title": src["title"], "author": src["author"], "in": src["venue"], "year": src["year"]}
    return content.citation(legacy, page)


def tag_path(tag_id: str) -> str:
    """`person:bill-evans` → `tag/person/bill-evans.json`."""
    type_, _, slug = tag_id.partition(":")
    return f"tag/{type_}/{slug}.json"


def squeeze(values: list, n: int = STRIP_POINTS) -> list:
    """A lane as `n` whole numbers from 0 to 100: the loudest value of each stretch. A short lane repeats its values."""
    size = len(values)
    cut = [size * i // n for i in range(n + 1)]
    return [round(100 * max(values[a:max(b, a + 1)])) for a, b in zip(cut, cut[1:])]


def strip(track_id: str, duration: float | None = None) -> dict | None:
    """The four lanes of one track for its strip, and its tempo (`tempo_line`). A lane is null when its instrument does
    not play. None: the track has no stems yet."""
    folder = evidence.EVIDENCE / track_id

    def read(name: str) -> dict:
        try:
            return json.loads((folder / f"{name}.json").read_text()).get(name) or {}
        except (OSError, ValueError):
            return {}

    lanes, levels = read("lanes"), read("levels")
    if not any(lanes.get(k) for k in LANES):
        return None
    top = max(levels.values(), default=0.0)
    return {k: squeeze(lanes[k]) if lanes.get(k) and any(lanes[k]) and levels.get(k, top) > top - SILENT_DB else None for k in LANES} \
        | {"tempo": tempo_line(track_id, duration)}


def tempo_line(track_id: str, duration: float | None, n: int = STRIP_POINTS) -> list | None:
    """The tempo of one track along its strip: `n` whole numbers, 100 at the track's own tempo, 110 where it is 10 %
    faster. A point outside the runs of steady beats (`clips.beat_runs`, the runs behind `grid_share`) is null: the
    tracker gives beats on free music too, and they are no tempo. None: the track has no steady run, or no beats."""
    from trane.v2.connect import clips  # numpy: the cloud host serves the bundle and never builds it
    runs = clips.beat_runs(track_id)
    if not runs or not duration:
        return None
    lengths = [[(r[min(i + TEMPO_BEATS, len(r) - 1)] - r[max(0, min(i, len(r) - 1 - TEMPO_BEATS))]) / TEMPO_BEATS
                for i in range(len(r))] for r in runs]
    own = statistics.median(x for run in lengths for x in run)
    out: list = [None] * n
    for r, ls in zip(runs, lengths):
        for k in range(math.ceil(r[0] / duration * n), min(n, math.floor(r[-1] / duration * n) + 1)):
            # The eight beats around the point.
            i = max(0, bisect.bisect_right(r, k * duration / n) - 1 - TEMPO_BEATS // 2)
            out[k] = round(100 * own / ls[i])
    return out if any(x is not None for x in out) else None


def views(conn, cover_map: dict, old_map: dict | None = None, wall: list | None = None, faces: dict | None = None) -> dict:
    """Every file of the bundle but the pictures and the manifest: path → JSON-able body. `old_map` holds the places of
    the map of the bundle before this one (`{id: [x, y]}`): the layout starts from them. `wall` holds the people of the
    Players page (`portraits.wall`), `faces` their portraits (`portraits.write`)."""
    out: dict = {}
    faces = faces or {}
    sources = {s["id"]: s for s in _rows(conn, "SELECT * FROM sources")}
    tags = {t["id"]: t for t in _rows(conn, "SELECT * FROM tags")}
    records = _rows(conn, "SELECT * FROM records ORDER BY coalesce(recorded_on, year || '-12-31'), title")
    tracks = _rows(conn, "SELECT * FROM tracks ORDER BY record, disc, position")
    by_record: dict = {}
    for t in tracks:
        by_record.setdefault(t["record"], []).append(t)
    titles = {r["id"]: r for r in records}
    track_titles = {t["id"]: t["title"] for t in tracks}

    def quote_view(q: dict) -> dict:
        s = sources.get(q["source"], {})
        return {"id": q["id"], "quote": q["quote"], "why": q["why"], "source": q["source"],
                "cite": _cite(s, q["page"]) if s else q["source"], "href": q["url"] or s.get("url", ""),
                "stance": s.get("stance", "unset"), "record": q["record"], "track": q["track"], "t": q["t"]}

    quotes = {q["id"]: q for q in _rows(conn, "SELECT * FROM quotes WHERE found = 1")}
    all_quotes = {q["id"]: q["source"] for q in _rows(conn, "SELECT id, source FROM quotes")}

    def foot(refs: list) -> list:
        """The foot of a text: one line per author and year, `{id, short, cite, url}` (`trane.v2.write.foot`). A text
        keeps `source:` and `quote:` refs in the store; a quote stands for its source."""
        out: dict = {}
        for ref in refs or []:
            kind, _, rid = str(ref).partition(":")
            sid = rid if kind == "source" else all_quotes.get(rid) if kind == "quote" else None
            s = sources.get(sid or "")
            if s:
                short = short_name(sid, s)
                out.setdefault(short, {"id": sid, "short": short, "cite": _cite(s), "url": s.get("url") or ""})
        return [out[k] for k in sorted(out)]

    def text_view(t: dict) -> dict:
        return {"id": t["id"], "kind": t["kind"], "track": t["track"], "t": t["t"], "body": t["body"],
                "sources": foot(store.loads(t["sources"])), "where": t["place"], "reason": t["reason"]}

    taggings = _rows(conn, "SELECT * FROM taggings ORDER BY record, track, t_start, tag")
    credits = _rows(conn, "SELECT * FROM credits ORDER BY record, tag, role")
    works = _rows(conn, "SELECT * FROM track_works")
    tune_of = {t["mbid"]: t["id"] for t in tags.values() if t["type"] == "tune" and t["mbid"]}
    work_title = {w["mb_work"]: w["title"] for w in sorted(works, key=lambda w: w["track"])}
    wrote: dict = {}   # person tag -> the works it wrote
    for w in _rows(conn, "SELECT * FROM work_credits ORDER BY mb_work, role"):
        wrote.setdefault(w["tag"], []).append({"mbid": w["mb_work"], "title": work_title.get(w["mb_work"], ""),
                                               "tag": tune_of.get(w["mb_work"]), "role": w["role"], "fact": w["fact"]})
    conns = _rows(conn, "SELECT * FROM connections ORDER BY strength DESC")
    factors = {f["id"]: f for f in _rows(conn, "SELECT * FROM factors")}
    texts = _rows(conn, "SELECT * FROM texts ORDER BY id")
    # The featured track is the one its text was written for. The mark in `records` moves when the connection engine
    # runs with no source packs, and the text then stood under another track (trane-a110).
    wrote_on = {t["record"]: t["track"] for t in texts if t["kind"] == "featured" and t["track"] in track_titles}
    for r in records:
        r["featured"] = wrote_on.get(r["id"], r["featured"])

    def target(g: dict) -> dict:
        return {"track": g["track"], "start": g["t_start"], "end": g["t_end"], "origin": g["origin"], "ref": g["origin_ref"],
                "named_by": g["named_by"], "dissent": g["dissent"]}

    def author(sid: str) -> str:
        """Two quotes of one author are one source (`trane.v2.pack.family`)."""
        a = content._author_key((sources.get(sid) or {}).get("author") or "").lower()
        return f"author:{a}" if a else f"source:{sid}"

    def named(gs: list) -> dict | None:
        """An era or a style on one record: how many independent sources name the record so, by whom, and how many
        refuse the name."""
        quoted = [g for g in gs if g["origin"] == "quote" and g["origin_ref"][6:] in quotes]
        if not quoted:
            return None
        fams = lambda xs: len({author(quotes[g["origin_ref"][6:]]["source"]) for g in xs})  # noqa: E731
        yes = [g for g in quoted if not g["dissent"]]
        return {"sources": fams(yes), "critic": fams([g for g in yes if g["named_by"] != "artist"]),
                "artist": fams([g for g in yes if g["named_by"] == "artist"]), "dissent": fams([g for g in quoted if g["dissent"]]),
                "record": any(not g["track"] for g in yes)}

    panels: dict = {}
    for x in texts:
        if x["kind"] == "panel" and x["tag"]:
            panels[x["tag"]] = x   # the last one written

    def hear(t: dict, gs: list):
        """The "Hear it" clip of a tag: its own clip, else the window of a measured tagging, else the moment of a quote."""
        own = store.loads(t["clip"])
        if own:
            return own
        for origin in ("measurement", "quote"):
            for g in gs:
                if g["origin"] == origin and g["track"] and g["t_start"] is not None and not g["dissent"]:
                    end = g["t_end"] if g["t_end"] is not None else g["t_start"] + 30
                    return {"record": g["record"], "track": g["track"], "start": g["t_start"], "end": end,
                            "label": track_titles.get(g["track"], "")}
        return None

    def tag_brief(t: dict) -> dict:
        return {"id": t["id"], "type": t["type"], "name": t["name"], "short": t["short"]}

    # ---- tags.json and one file per tag
    counts: dict = {}
    for g in taggings:
        if not g["dissent"]:   # a quote that refuses the name puts no tag on a record
            counts.setdefault(g["tag"], set()).add(g["record"])
    out["tags.json"] = {"tags": [
        {**tag_brief(t), "aliases": store.loads(t["aliases"]) or [], "records": len(counts.get(t["id"], ()))}
        for t in sorted(tags.values(), key=lambda t: (t["type"], t["name"].lower()))
    ]}
    per_tag: dict = {}
    for g in taggings:
        per_tag.setdefault(g["tag"], {}).setdefault(g["record"], []).append(target(g))
    tag_rows: dict = {}
    for g in taggings:
        tag_rows.setdefault(g["tag"], []).append(g)
    def claim_cite(sid: str, pages: str) -> dict:
        s = sources.get(sid)
        if not s:
            return {"short": sid, "cite": sid, "href": ""}
        page = f", {'pp.' if '–' in pages else 'p.'} {pages}" if pages else ""
        return {"short": short_name(sid, s) + page, "cite": _cite(s), "href": s.get("url") or ""}

    # what the literature claims about the tag (trane-a107): the first ones in its file, all of them in a file of its own
    claimed = claim_sets.views(conn, claim_cite)
    for t in tags.values():
        refs = store.loads(t["sources"]) or []
        mine = claimed.get(t["id"], [])
        if len(mine) > claim_sets.TOP:
            out["claims/" + tag_path(t["id"])[len("tag/"):]] = {"tag": t["id"], "claims": mine}
        panel = panels.get(t["id"])
        tag_quotes = [quote_view(quotes[r[6:]]) for r in refs if r.startswith("quote:") and r[6:] in quotes]
        origin_quotes = {g["origin_ref"][6:] for g in taggings if g["tag"] == t["id"] and g["origin"] == "quote"}
        tag_quotes += [quote_view(quotes[q]) for q in sorted(origin_quotes) if q in quotes]
        out[tag_path(t["id"])] = {
            "tag": {**tag_brief(t), "body": t["body"], "aliases": store.loads(t["aliases"]) or [], "mbid": t["mbid"],
                    "from": t["span_from"], "to": t["span_to"], "clip": store.loads(t["clip"]),
                    "extra": store.loads(t["extra"]) or {}},
            # the written panel (trane-a93); null: the body is a legacy text, or the panel is plain
            "panel": {"body": panel["body"], "sources": foot(store.loads(panel["sources"])), "written_by": panel["written_by"],
                      "written_at": panel["written_at"], "basis": panel["basis"]} if panel else None,
            "portrait": faces.get(t["id"]),
            "hear": hear(t, tag_rows.get(t["id"], [])),
            "records": [
                {"id": rid, "title": titles[rid]["title"], "artist": titles[rid]["artist"], "year": titles[rid]["year"],
                 "targets": [{**x, "track_title": track_titles.get(x["track"])} for x in targets],
                 "named": named([g for g in tag_rows.get(t["id"], []) if g["record"] == rid]) if t["type"] in ("era", "style") else None}
                for rid, targets in sorted(per_tag.get(t["id"], {}).items(), key=lambda kv: (titles[kv[0]]["year"] or 0, kv[0]))
                if any(not x["dissent"] for x in targets)
            ],
            "quotes": tag_quotes,
            "works": sorted(wrote.get(t["id"], []), key=lambda w: (w["title"].lower(), w["role"])),
            "claims": {"count": len(mine), "top": mine[:claim_sets.TOP]},
        }

    # ---- the curated lists (trane-a108): what a record shows, and the text of each pair
    kept = curate.stored(conn)                      # (record, other) -> the kept connection
    track_kept = curate.track_lists(conn)           # track -> {alike: [...], apart: [...]}
    stories = {}
    # The ground of a text (trane-a113): what each reference of a sentence held on the day of the reading, and the
    # part of the card that shows it. A critic's text, a claim, a stored quote and a chapter are `critic`; a factor
    # goes by its layer (`players`, `hear`, else `facts`); the essay of a record is `facts`.
    part_of = {"said": "critic", "claim": "critic", "quote": "critic", "chapter": "critic", "essay": "facts"}
    layer_part = {"social": "players", "sound": "hear", "critical": "critic"}

    def grounds_of(a: str, b: str) -> list:
        out, seen = [], set()
        for key in ((a, b), (b, a)):
            for p in (kept.get(key) or {}).get("points", []):
                for g in p.get("grounds", []):
                    words = g.get("words") or ""
                    words = next((w for w in words if w), "") if isinstance(words, list) else words
                    says = "" if g["kind"] == "essay" else g.get("says") or ""
                    if (g["ref"], says, words) in seen:
                        continue
                    seen.add((g["ref"], says, words))
                    f = factors.get(int(g["ref"][7:])) if g["ref"].startswith("factor:") and g["ref"][7:].isdigit() else None
                    part = part_of.get(g["kind"]) or layer_part.get((f or {}).get("layer"), "hear" if g["kind"] == "tracks" else "facts")
                    out.append({"ref": g["ref"], "kind": g["kind"], "part": part, "says": says, "words": words,
                                "who": g.get("who") or "", "year": g.get("year")})
        return out

    for t in texts:
        if t["kind"] != "connection":
            continue
        pairs = []
        for me, other in ((t["a"], t["b"]), (t["b"], t["a"])):
            for x in (kept.get((me, other)) or {}).get("tracks", []):
                f = factors.get(int(x["factor"][7:])) if x["factor"].startswith("factor:") else None
                if f and not any({x["a"], x["b"]} == {y["a"]["track"], y["b"]["track"]} for y in pairs):
                    clips = {f["a"]: store.loads(f["clip_a"]), f["b"]: store.loads(f["clip_b"])}
                    first, second = (x["a"], x["b"]) if x["a"].startswith(t["a"] + "/") else (x["b"], x["a"])
                    pairs.append({"a": {"track": first, "title": track_titles.get(first, ""), "clip": clips.get(first)},
                                  "b": {"track": second, "title": track_titles.get(second, ""), "clip": clips.get(second)},
                                  "factor": f["id"], "line": x.get("says", ""), "list": x.get("list")})
        stories[(t["a"], t["b"])] = {"head": t["head"], "body": t["body"], "sentences": store.loads(t["sentences"]) or [],
                                     "grounds": grounds_of(t["a"], t["b"]),
                                     "tracks": pairs, "sources": foot(store.loads(t["sources"])), "written_by": t["written_by"]}

    def curated_of(me: str, other: str) -> dict:
        k = kept.get((me, other))
        return {"curated": {"list": k["list"], "position": k["position"], "basis": k["basis"], "pinned": bool(k["pinned"])} if k else None,
                "story": stories.get(tuple(sorted((me, other)))) if k else None}

    def factor_view(f: dict) -> dict:
        """A factor as the bundle gives it. A credit that stands on a text carries the words of that text
        (`data.credits`, trane-a113): the card of a connection shows them under "Who plays"."""
        v = {k: (store.loads(f[k]) if k in ("evidence", "clip_a", "clip_b", "data") else f[k])
             for k in ("id", "layer", "kind", "direction", "strength", "line", "evidence", "clip_a", "clip_b", "data")}
        if f["layer"] == "social":
            said = [quotes[e[6:]] for e in v["evidence"] or [] if e.startswith("quote:") and e[6:] in quotes]
            if said:
                v["data"] = (v["data"] or {}) | {"credits": [
                    {"words": q["quote"], "who": (sources.get(q["source"]) or {}).get("author") or (sources.get(q["source"]) or {}).get("venue") or q["source"],
                     "year": (sources.get(q["source"]) or {}).get("year")} for q in said]}
        return v

    # ---- connections per record
    per_conn: dict = {}
    map_lines = []
    for c in conns:
        layers = store.loads(c["layers"]) or {}
        line = {"strength": c["strength"], "direction": c["direction"], "aligned": c["aligned"], "oppositional": c["oppositional"],
                # which lists the app puts it in: the floors stay in the settings of the engine (trane-a97)
                "shows": {d: connect.passes(c["grain"], d, c[d], layers) for d in ("aligned", "oppositional")},
                "same_leader": bool(c["same_leader"]),
                "layers": layers, "lines": store.loads(c["lines"]) or {},
                "factors": [factor_view(factors[i]) for i in store.loads(c["factors"]) or [] if i in factors]}
        for me, other in ((c["a"], c["b"]), (c["b"], c["a"])):
            rid = me.split("/")[0]
            key = "records" if c["grain"] == "record" else "tracks"
            row = {"other": other, **line}
            if c["grain"] == "track":
                row["track"] = me
                row["other_title"] = track_titles.get(other, "")   # the app lists it without the other record's file
                mine = track_kept.get(me, {})
                row["curated"] = next(({"list": name, "position": mine[name].index(other) + 1} for name in mine if other in mine[name]), None)
            else:
                row |= curated_of(me, other)
            per_conn.setdefault(rid, {"records": [], "tracks": []})[key].append(row)
        if c["grain"] == "record" and any(line["shows"].values()):
            map_lines.append({"a": c["a"], "b": c["b"], "strength": round(c["strength"], 4), **line["shows"],
                              "same_leader": line["same_leader"],
                              "layers": {k: [round(v["aligned"], 3), round(v["oppositional"], 3)] for k, v in layers.items()}})

    # A kept connection that the engine does not hold (a chapter, a claim or the interpreter's memory brought it): a row
    # with no score, in no list of the engine.
    engine_pairs = {(c["a"], c["b"]) for c in conns if c["grain"] == "record"}
    for (me, other), k in sorted(kept.items()):
        if tuple(sorted((me, other))) not in engine_pairs and me in titles and other in titles:
            per_conn.setdefault(me, {"records": [], "tracks": []})["records"].append({
                "other": other, "strength": 0.0, "direction": "aligned", "aligned": 0.0, "oppositional": 0.0,
                "shows": {"aligned": False, "oppositional": False}, "same_leader": False, "layers": {}, "lines": {}, "factors": [],
                **curated_of(me, other)})
    map_curated = {}
    for (me, other), k in sorted(kept.items()):
        a, b = sorted((me, other))
        if a in titles and b in titles:
            m = map_curated.setdefault((a, b), {"a": a, "b": b, "kept": {"a": None, "b": None}, "memory": True, "engine": (a, b) in engine_pairs})
            m["kept"]["a" if me == a else "b"] = k["list"]
            # `memory`: every record that keeps the pair keeps it on memory alone (trane-a113): the board says so.
            m["memory"] = m["memory"] and k["basis"] == "memory"

    # ---- records.json and one file per record
    listing, search = [], []
    for r in records:
        rid = r["id"]
        rtracks = by_record.get(rid, [])
        rtags = [g for g in taggings if g["record"] == rid]
        rconn = per_conn.get(rid, {"records": [], "tracks": []})
        listing.append({"id": rid, "title": r["title"], "artist": r["artist"], "year": r["year"], "recorded_on": r["recorded_on"],
                        "label": r["label"], "featured": r["featured"], "tracks": len(rtracks),
                        "connections": len(rconn["records"]), "cover": cover_map.get(rid)})
        personnel: dict = {}
        for c in credits:
            if c["record"] != rid:
                continue
            p = personnel.setdefault(c["tag"], {"tag": c["tag"], "name": tags[c["tag"]]["name"], "roles": [], "tracks": set(),
                                                "whole": False, "facts": []})
            if c["role"] and c["role"] not in p["roles"]:
                p["roles"].append(c["role"])
            if c["track"]:
                p["tracks"].add(c["track"])
            else:
                p["whole"] = True
            if c["fact"] not in p["facts"]:
                p["facts"].append(c["fact"])
        track_works: dict = {}
        for w in works:
            if w["track"].startswith(rid + "/"):
                track_works.setdefault(w["track"], []).append({"mbid": w["mb_work"], "title": w["title"], "tag": tune_of.get(w["mb_work"])})
        rtag_ids = sorted({g["tag"] for g in rtags}, key=lambda i: (tags[i]["type"], tags[i]["name"].lower()))
        out[f"record/{rid}.json"] = {
            "record": {k: r[k] for k in ("id", "title", "artist", "year", "recorded", "recorded_on", "label", "featured",
                                          "jellyfin_id", "mb_release_group", "mb_release", "seed", "came_from")},
            "cover": cover_map.get(rid),
            "tracks": [{k: t[k] for k in ("id", "slug", "disc", "position", "title", "duration", "jellyfin_id", "mb_recording")}
                       | {"works": track_works.get(t["id"], [])} for t in rtracks],
            "personnel": [{**{k: v for k, v in p.items() if k not in ("tracks", "whole")}, "portrait": faces.get(p["tag"]),
                           "tracks": None if p["whole"] and not p["tracks"] else sorted(p["tracks"])}
                          for p in sorted(personnel.values(), key=lambda p: p["name"].lower())],
            "tags": [{**tag_brief(tags[i]), "targets": [target(g) for g in rtags if g["tag"] == i],
                      "named": named([g for g in rtags if g["tag"] == i]) if tags[i]["type"] in ("era", "style") else None}
                     for i in rtag_ids if any(not g["dissent"] for g in rtags if g["tag"] == i)],
            "quotes": [quote_view(q) for q in quotes.values() if q["record"] == rid],
            "texts": [text_view(t) for t in texts if t["record"] == rid],
            "connections": {"records": len(rconn["records"]), "tracks": len(rconn["tracks"])},
        }
        out[f"connections/{rid}.json"] = {"record": rid, **rconn}
        out[f"strips/{rid}.json"] = {"record": rid, "tracks": {t["slug"]: strip(t["id"], t["duration"]) for t in rtracks}}
        search.append({
            "id": rid,
            # Who plays or produces, with the plain roles: "Elvin Jones", "drums".
            "people": [{"name": p["name"], "role": _plain_roles(p["roles"])}
                       for p in sorted(personnel.values(), key=lambda p: p["name"].lower())
                       if not p["roles"] or any(not STAFF.match(x) for x in p["roles"])],
            "tags": [{"type": tags[i]["type"], "name": tags[i]["name"], "aliases": store.loads(tags[i]["aliases"]) or []}
                     for i in rtag_ids if tags[i]["type"] in SEARCH_TAGS and any(not g["dissent"] for g in rtags if g["tag"] == i)],
        })
    out["records.json"] = {"records": listing}

    # ---- the eras (trane-a120)
    named_on: dict = {}
    for tid, gs in tag_rows.items():
        if tags[tid]["type"] in ("era", "style"):
            for rid in {g["record"] for g in gs}:
                n = named([g for g in gs if g["record"] == rid])
                if n and n["sources"]:   # a quote that only refuses the name gives no name
                    named_on.setdefault(rid, []).append({"tag": tid, "name": tags[tid]["name"], "sources": n["sources"], "record": n["record"]})
    for names in named_on.values():
        names.sort(key=lambda x: (-x["sources"], x["name"].lower()))
    out[ERAS] = eras.views(conn, named_on, era_texts.views(conn, claim_cite))
    out[SEARCH] = {"records": search}

    # ---- the people of the Players page (trane-a112)
    people = []
    for p in wall or []:
        years = [titles[r]["year"] for r in p["records"] if titles[r]["year"]]
        people.append({**{k: p[k] for k in ("tag", "name", "sort", "band", "instrument", "family", "records")},
                       "from": min(years, default=None), "to": max(years, default=None),
                       "profile": p["tag"] in panels or bool(tags[p["tag"]]["body"].strip()), "portrait": faces.get(p["tag"])})
    out[PEOPLE] = {"people": people}

    # ---- the paths (trane-a99): the list, and one file per path
    steps_of: dict = {}
    for s in _rows(conn, "SELECT * FROM path_steps ORDER BY path, position"):
        steps_of.setdefault(s["path"], []).append(s)
    path_list = []
    for p in _rows(conn, "SELECT * FROM paths WHERE status = 'shown' ORDER BY id"):
        mine = [t for t in texts if t["kind"] == "path" and t["path"] == p["id"]]
        intro = next((t for t in mine if not t["track"]), None)
        line = {t["track"]: t["body"] for t in mine if t["track"]}
        data = store.loads(p["data"]) or {}
        grew = bool(p["changed_at"]) and p["changed_at"] != p["created_at"]
        steps = []
        for st in steps_of.get(p["id"], []):
            r = titles[st["track"].split("/")[0]]
            steps.append({"track": st["track"], "slug": st["track"].split("/", 1)[1], "title": track_titles.get(st["track"], ""),
                          "record": r["id"], "record_title": r["title"], "artist": r["artist"], "year": r["year"],
                          "start": st["start"], "end": st["end"], "line": line.get(st["track"], ""),
                          "why": st["why"] or (store.loads(st["ground"]) or {}).get("words", ""),
                          "factor": st["factor"], "tag": (store.loads(st["ground"]) or {}).get("tag"),
                          "added": st["added_at"], "new": grew and st["added_at"] == p["changed_at"]})
        head = {"id": p["id"], "title": p["title"], "kind": p["kind"], "subject": p["subject"],
                "tag": p["subject"] if p["subject"] in tags else None, "name": data.get("name") or "",
                "created": p["created_at"], "changed": p["changed_at"], "grew": grew}
        out[f"path/{p['id']}.json"] = {"path": head, "steps": steps,
                                       "intro": {"body": intro["body"], "sources": foot(store.loads(intro["sources"]))} if intro else None}
        years = [x["year"] for x in steps if x["year"]]
        path_list.append(head | {"steps": len(steps), "records": [x["record"] for x in steps], "tracks": [x["track"] for x in steps],
                                 "from": min(years) if years else None, "to": max(years) if years else None,
                                 "intro": intro["body"] if intro else ""})
    # The path that changed last stands first; then by title.
    path_list.sort(key=lambda x: x["title"].lower())
    path_list.sort(key=lambda x: x["changed"] or "", reverse=True)
    out[PATHS] = {"paths": path_list}
    places = layout.place(records, map_pairs(map_lines, list(map_curated.values())), old_map)
    # `points`: the seed of the next build (`old_places`). The app draws the arrangements (trane-a109).
    out[MAP] = {"points": [{"id": r["id"], "x": places[r["id"]][0], "y": places[r["id"]][1]} for r in records],
                **layout.arrange(records, places),
                "lines": sorted(map_lines, key=lambda m: (-m["strength"], m["a"], m["b"])),
                # The curated lists (trane-a108): each pair that a record keeps, and in which list each side keeps it.
                "curated": [map_curated[k] for k in sorted(map_curated)]}
    out[AUDIO] = {"tracks": {t["id"]: content.shelf_path(titles[t["record"]]["folder"], t["file"])
                             for t in tracks if titles[t["record"]]["folder"] and t["file"]},
                  "folders": {r["id"]: r["folder"] for r in records if r["folder"]}}
    out[ABOUT] = _about(out, records, tracks, credits, tags, sources, quotes, kept, stories)
    return out


def _lane_players(track: dict, credits: list, tags: dict) -> dict:
    """Lane → the names of the people who sound in it on one track. A person with a credit on single tracks of the
    record plays on those tracks only (the rule of `personnel` in the record file). The horn lane holds every stem
    that is no piano, bass or drums: the horns, the voice, the guitar (`LANES`, Evidence, `lanes`)."""
    mine = [c for c in credits if c["record"] == track["record"]]
    named = {c["tag"] for c in mine if c["track"]}
    who: dict = {k: [] for k in LANES}
    for c in mine:
        if c["tag"] not in tags or (c["track"] != track["id"] if c["tag"] in named else bool(c["track"])):
            continue
        for inst in portraits.instruments(c["role"] or ""):
            lane = portraits.family(inst.lower())
            lane = lane if lane in who else "horn"
            if tags[c["tag"]]["name"] not in who[lane]:
                who[lane].append(tags[c["tag"]]["name"])
    return {k: sorted(v) for k, v in who.items()}


def _about(out: dict, records: list, tracks: list, credits: list, tags: dict, sources: dict, quotes: dict, kept: dict, stories: dict) -> dict:
    """`about.json`: what the About page reads (trane-a114). `out` holds the files made so far."""
    from trane.v2.ingest import stages      # the ingest imports this module inside its build stage: no cycle at load
    ids = {r["id"] for r in records}
    strip_of = lambda t: out[f"strips/{t['record']}.json"]["tracks"].get(t["slug"])

    # The strip: a track with stems. By rule: all four lanes sound and two people at least share the horn lane.
    with_strip = [t for t in tracks if strip_of(t)]
    pick = next((t for t in with_strip if t["id"] == ABOUT_PREFER["strip"]), None) \
        or next((t for t in with_strip if all(strip_of(t)[k] for k in LANES) and len(_lane_players(t, credits, tags)["horn"]) > 1), None) \
        or next(iter(with_strip), None)
    strip = {"record": pick["record"], "track": pick["slug"], "who": _lane_players(pick, credits, tags)} if pick else None

    # The quote: a found quote about a record, whose source has a stance. About the track of the strip first, then its record.
    def fits(q: dict) -> bool:
        stance = sources.get(q["source"], {}).get("stance", "unset")
        return q["record"] in ids and stance not in ("unset", "reference") and ABOUT_QUOTE[0] <= len(q["quote"].split()) <= ABOUT_QUOTE[1]
    near = lambda q: (q["track"] != (pick or {}).get("id"), q["record"] != (pick or {}).get("record"), q["id"])
    q = quotes.get(ABOUT_PREFER["quote"])
    q = q if q and q["record"] in ids else min((x for x in quotes.values() if fits(x)), key=near, default=None)

    # The lists: the record with the most kept connections.
    count: dict = {}
    for (me, other) in kept:
        if me in ids and other in ids:
            count[me] = count.get(me, 0) + 1
    lists = ABOUT_PREFER["lists"] if count.get(ABOUT_PREFER["lists"]) else min(count, key=lambda r: (-count[r], r), default=None)

    # The story: a text that states a memory sentence beside sentences with a ground; one memory sentence is best.
    marks = {k: sum(1 for s in v["sentences"] if s.get("memory")) for k, v in stories.items() if k[0] in ids and k[1] in ids}
    mixed = [k for k, n in marks.items() if 0 < n < len(stories[k]["sentences"])]
    prefer = tuple(sorted(ABOUT_PREFER["story"]))
    story = prefer if prefer in mixed else min(mixed, key=lambda k: (marks[k], k), default=None) or min(marks, default=None)
    # The file of a record holds the text of a pair only when that record keeps it: name the keeper first.
    story = story and next((k for k in sorted(kept) if tuple(sorted(k)) == story), story)

    # The chip: a style or an era, the one on the most records.
    named = [t for t in out["tags.json"]["tags"] if t["type"] in ("style", "era") and t["records"]]
    chip = next((t for t in named if t["id"] == ABOUT_PREFER["tag"]), None) or min(named, key=lambda t: (-t["records"], t["id"]), default=None)

    jobs = sorted(((int(r["came_from"][7:]), r) for r in records if r["came_from"].startswith("ingest:") and r["came_from"][7:].isdigit()),
                  key=lambda x: (-x[0], x[1]["id"]))
    return {
        "numbers": {"records": len(records), "tracks": len(tracks),
                    "sources": sum(1 for s in sources.values() if s.get("text_file")),
                    "connections": len(marks), "paths": len(out[PATHS]["paths"]),
                    "sentences": sum(len(stories[k]["sentences"]) for k in marks), "memory": sum(marks.values())},
        "ingested": {"count": len(jobs), "last": [{"id": r["id"], "seed": r["seed"]} for _, r in jobs[:ABOUT_LAST]]},
        "stages": [name for name, _ in stages.STAGES],
        "examples": {"strip": strip, "quote": {"record": q["record"], "id": q["id"]} if q else None, "lists": lists,
                     "story": {"a": story[0], "b": story[1]} if story else None,
                     "tag": {"id": chip["id"], "name": chip["name"]} if chip else None},
    }


def map_pairs(lines: list, curated: list) -> list:
    """What pulls two records together on the board: `[(a, b, strength)]` for `layout.place` (trane-a116).

    The board draws the pairs that the curated lists keep, so the layout places the records by them. A kept pair pulls
    with 1 for each record that keeps it, plus half of the engine's strength when the engine holds a connection of the
    pair. A record that no kept pair names (the curator has not reached it) keeps its connections of the engine, so it
    has a place. A store with no curated list gives the engine's connections."""
    engine = {(m["a"], m["b"]): m["strength"] for m in lines}
    out = {(c["a"], c["b"]): sum(1.0 for k in c["kept"].values() if k) + 0.5 * engine.get((c["a"], c["b"]), 0.0) for c in curated}
    named = {rid for pair in out for rid in pair}
    for (a, b), strength in engine.items():
        if (a, b) not in out and (a not in named or b not in named):
            out[(a, b)] = strength
    return [(a, b, s) for (a, b), s in sorted(out.items())]


def _plain_roles(roles: list) -> str:
    """The roles of a person as the search list says them: each plain role once, in the order of the credits. One
    credit may name several roles ("tenor saxophone, percussion"); a role with a bracket repeats a plain one."""
    out = []
    for role in roles:
        for part in (x.strip() for x in role.split(",")):
            if part and "(" not in part and part not in out:
                out.append(part)
    return ", ".join(out) or ", ".join(roles)


def old_places(out: Path | None = None) -> dict:
    """The places of the map of the present bundle: `{record id: [x, y]}`, or empty."""
    try:
        points = json.loads(((out or BUILD) / MAP).read_text()).get("points") or []
        return {p["id"]: [float(p["x"]), float(p["y"])] for p in points}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def build(out: Path | None = None, db: Path | None = None, check: bool = True, fresh: bool = False) -> dict:
    """Write the whole bundle. With `check`, a problem raises BuildError and writes nothing. The map starts from
    the places of the present bundle, so a new record moves it little; `fresh` lays it out from nothing."""
    out = out or BUILD
    path = db or store.DB
    with _LOCK:
        if check:
            errs, _ = checker.problems(path)
            if errs:
                raise BuildError("\n".join(errs))
        conn = store.reader(path)
        try:
            schema = conn.execute("PRAGMA user_version").fetchone()[0]
            records = _rows(conn, "SELECT id FROM records")
            out.parent.mkdir(parents=True, exist_ok=True)
            tmp = Path(tempfile.mkdtemp(prefix=".build-v2-", dir=out.parent))
            try:
                cover_map, files = legacy_build.write_covers(tmp, out, records)
                wall = portraits.wall(conn)
                faces, face_files = portraits.write(tmp, out, [p["tag"] for p in wall])
                files |= face_files
                data = views(conn, cover_map, None if fresh else old_places(out), wall, faces)
                br = legacy_build.BR_DEPLOY if check else legacy_build.BR_LIVE
                digest = hashlib.sha1()
                for p in sorted(data):
                    files[p] = legacy_build._dump(tmp / p, data[p], br)
                    digest.update(p.encode() + b"\0" + (tmp / p).read_bytes())
                for p in sorted(f for f in files if f.startswith(("cover/", "portrait/"))):
                    digest.update(p.encode())
                manifest = {
                    "built": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                    "commit": legacy_build._commit(),
                    "schema": schema,
                    "version": digest.hexdigest()[:12],
                    "files": files,
                }
                legacy_build._dump(tmp / MANIFEST, manifest)
                old = out.with_name(out.name + ".old")
                if old.exists():
                    shutil.rmtree(old)
                if out.exists():
                    out.rename(old)
                tmp.rename(out)
                if old.exists():
                    shutil.rmtree(old)
            finally:
                if tmp.exists():
                    shutil.rmtree(tmp)
        finally:
            conn.close()
        return files


def version(out: Path | None = None) -> str:
    """The version in the bundle's manifest, or an empty string with no bundle."""
    m = (out or BUILD) / MANIFEST
    try:
        return json.loads(m.read_text()).get("version", "")
    except (OSError, ValueError):
        return ""


_READ: dict = {}


def _read(name: str, out: Path | None = None) -> dict:
    """One JSON file of the bundle, parsed once per write of the file. An absent or broken file reads as empty."""
    f = (out or BUILD) / name
    try:
        stamp = f.stat().st_mtime_ns
    except OSError:
        return {}
    hit = _READ.get(str(f))
    if hit is None or hit[0] != stamp:
        try:
            hit = (stamp, json.loads(f.read_text()))
        except ValueError:
            hit = (stamp, {})
        _READ[str(f)] = hit
    return hit[1]


def audio_files(out: Path | None = None) -> dict:
    """Track id (`<record>/<slug>`) → the audio file under the music root, for every track of the bundle."""
    return _read(AUDIO, out).get("tracks") or {}


def folder_map(records: dict, files: list) -> dict:
    """Every folder that stands for a record → the record id: the folder of the record, and each folder that holds
    its audio files (trane-a115). Jellyfin names an album by the folder of its files, which can lie below the folder
    of the record; an album with a folder per disc it names by the folder above. Never a part of a path alone: one
    top folder can hold several albums. `records`: id → folder. `files`: (record id, path under the music root)."""
    out = {rel.rsplit("/", 1)[0]: rid for rid, rel in files if "/" in rel}
    return out | {folder: rid for rid, folder in records.items()}


def folders(out: Path | None = None) -> dict:
    """The folders of the bundle's records → the record id (trane-a98): how the library search knows that Trane
    holds an album. Both sides have the folder; most records carry no Jellyfin id."""
    return folder_map(_read(AUDIO, out).get("folders") or {},
                      [(tid.split("/", 1)[0], rel) for tid, rel in audio_files(out).items()])


def record_ids(out: Path | None = None) -> list:
    """The ids of the records of the bundle."""
    return [r["id"] for r in _read("records.json", out).get("records") or []]


def path_marks(out: Path | None = None) -> set:
    """The ids a listened mark of the kind `path` may have: `<path>/<track>`, one per clip of a path of the bundle.
    The id names no place in the path, so a mark stays on its clip when the path changes around it (trane-a99)."""
    return {f"{p['id']}/{t}" for p in _read(PATHS, out).get("paths") or [] for t in p.get("tracks") or []}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Compile the v2 store into the v2 bundle.")
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--db", type=Path, default=None)
    ap.add_argument("--no-check", action="store_true", help="skip trane.v2.check")
    ap.add_argument("--fresh", action="store_true", help="lay the map out from nothing, not from the places of the present bundle")
    args = ap.parse_args(argv)
    try:
        files = build(args.out, args.db, check=not args.no_check, fresh=args.fresh)
    except BuildError as e:
        print(e)
        print(f"{len(str(e).splitlines())} problem(s): nothing written", file=sys.stderr)
        sys.exit(1)
    total = sum(files.values())
    ncov = sum(1 for f in files if f.startswith("cover/"))
    nface = sum(1 for f in files if f.startswith("portrait/"))
    print(f"{len(files)} files ({ncov} covers, {nface} portraits), {total / 1024:.0f} KB, in {os.path.relpath(args.out or BUILD, content.ROOT)}")


if __name__ == "__main__":
    main()
