"""From factors to connections, and into the store.

**The sum.** Each layer gives a score from 0 to 1 in each direction (`core.layer_score`), so no layer wins by its
unit. A connection keeps two sums:
  aligned        the sum of the aligned scores of its layers
  oppositional   the sum of the oppositional scores (the contrast), times `CONTRAST_WEIGHT`, plus the common
                 ground (the aligned sum, up to `GROUND_CAP`). It counts only with common ground of `GROUND_MIN`
                 and a contrast of `CONTRAST_MIN` on the sound layer: one audible measure that is far apart
A connection needs `MIN_LAYERS` layers with a score of `LAYER_MIN` or more: one shared player alone is none. One
exception: a pair of records whose tune layer reaches `TUNE_ALONE` is a connection by itself, and passes the aligned
floor (`core.tune_alone`, trane-a103). Its aligned sum stays the sum of its layers.
A direction belongs to a factor. The `direction` of a connection only says which of its two sums is the reading
to show first: oppositional when it passes its floor and the sound layer says "apart" more than "alike".

**The date is context.** The historical layer adds to the sum, but it is no reason by itself: the other layers must
reach `REASON_MIN`, and the common ground of an oppositional connection does not count the date. A contrast that a
critic states makes a connection oppositional also with no far measure (`CONTRAST_BY_CRITIC`).

**Records and tracks.** A track connection joins two tracks of two records. It needs factors of its own (sound,
tune, a quote on the track) that reach `TRACK_OWN_MIN`. The social, historical and critical layers of its two
records count as its other layers: the players and the dates belong to the records.

**The floor.** A connection is kept when one of its sums reaches `FLOOR`. Every kept connection shows.

**Again at each ingest.** `run()` computes everything from the store and writes it in one transaction. A factor
keeps its id (the key is the pair, the layer and the kind), so a path can point at it. It takes seconds.
"""

import collections
import dataclasses
import json

import numpy as np

from trane.v2 import store
from trane.v2.connect import critical, historical, social, sound, text_credits, texts, tune
from trane.v2.connect import settings as S
from trane.v2.connect.core import Library, layer_score, passes, tune_alone

MADE_BY = f"connect@{S.VERSION}"
# The layers of the two records that a pair of tracks counts. Not the tune: a tune belongs to two tracks, and a
# pair of other tracks of the same two records does not play it.
INHERITED = ("social", "historical", "critical")


@dataclasses.dataclass
class Connection:
    grain: str
    a: str
    b: str
    layers: dict          # layer -> {aligned, oppositional, own}
    aligned: float
    oppositional: float
    contrast: float
    strength: float
    direction: str
    lines: dict
    factors: list         # its own factors
    same_leader: bool = False   # one person leads both records: true, and obvious

    @property
    def pair(self) -> tuple:
        return (self.a, self.b)

    def shows(self, direction: str) -> bool:
        return passes(self.grain, direction, getattr(self, direction), self.layers)


@dataclasses.dataclass
class Result:
    factors: list
    connections: list
    ranks: list
    featured: dict
    counts: dict

    def of(self, grain: str, item: str, direction: str) -> list:
        """The connections of one record or track that show in one direction, the strongest first."""
        mine = [c for c in self.connections if c.grain == grain and item in c.pair and c.shows(direction)]
        return sorted(mine, key=lambda c: (-getattr(c, direction), c.pair))


def _scores(factors: list) -> dict:
    by = collections.defaultdict(list)
    for f in factors:
        by[f.layer].append(f)
    return {layer: {"aligned": layer_score(fs, "aligned"), "oppositional": layer_score(fs, "oppositional"), "own": True}
            for layer, fs in by.items()}


def _line(factors: list, direction: str) -> str:
    """One line for a layer: its strongest factor in the direction shown, and how many more there are."""
    mine = sorted(factors, key=lambda f: (f.direction != direction, f.kind.startswith("embed:"), -f.strength, f.kind))
    more = len({f.family for f in factors}) - 1
    return mine[0].line + (f" (and {more} more)" if more > 0 else "")


def connection(grain: str, a: str, b: str, factors: list, ground: Connection | None = None) -> Connection | None:
    """The connection of one pair from its own factors, or None when the rules refuse it. `ground` is the
    connection of the two records, for a pair of tracks."""
    layers = _scores(factors)
    lines = {}
    if grain == "track":
        own = sum(max(v["aligned"], v["oppositional"]) for v in layers.values())
        if own < S.TRACK_OWN_MIN:
            return None
        for layer in INHERITED:
            if layer not in layers and ground and layer in ground.layers:
                layers[layer] = {**ground.layers[layer], "own": False}
                lines[layer] = ground.lines.get(layer, "")
    present = [k for k, v in layers.items() if max(v["aligned"], v["oppositional"]) >= S.LAYER_MIN]
    alone = tune_alone(grain, layers)   # a strong tie on the tunes is a connection by itself
    if len(present) < S.MIN_LAYERS and not alone:
        return None
    aligned = sum(layers[k]["aligned"] for k in present)
    contrast = sum(layers[k]["oppositional"] for k in present)
    reason = sum(layers[k]["aligned"] + layers[k]["oppositional"] for k in present if k not in S.CONTEXT)
    if reason < S.REASON_MIN:
        return None   # the date alone, with a trace of something else, is no connection
    common = sum(layers[k]["aligned"] for k in present if k not in S.CONTEXT) if S.REASON_MIN else aligned
    apart = layers.get("sound", {}).get("oppositional", 0.0)
    said = S.CONTRAST_BY_CRITIC and layers.get("critical", {}).get("oppositional", 0.0) >= S.CONTRAST_MIN[grain] \
        and layers.get("critical", {}).get("own", True)
    eligible = (apart >= S.CONTRAST_MIN[grain] or said) and common >= S.GROUND_MIN
    oppositional = S.CONTRAST_WEIGHT * contrast + min(aligned, S.GROUND_CAP) if eligible else 0.0
    floor = S.FLOOR[grain]
    if aligned < floor["aligned"] and oppositional < floor["oppositional"] and not alone:
        return None
    first = "oppositional" if oppositional >= floor["oppositional"] and (apart > layers.get("sound", {}).get("aligned", 0.0) or (said and not apart)) \
        else "aligned"
    if first == "aligned" and aligned < floor["aligned"] and not alone:
        first = "oppositional"
    by = collections.defaultdict(list)
    for f in factors:
        by[f.layer].append(f)
    for layer, fs in by.items():
        lines[layer] = _line(fs, first if layer == "sound" else "aligned")
    layers = {k: {**v, "aligned": round(v["aligned"], 4), "oppositional": round(v["oppositional"], 4)} for k, v in layers.items() if k in present}
    return Connection(grain, a, b, layers, round(aligned, 4), round(oppositional, 4), round(contrast, 4),
                      round(oppositional if first == "oppositional" else aligned, 4), first,
                      {k: v for k, v in lines.items() if k in present}, sorted(factors, key=lambda f: (f.layer, -f.strength, f.kind)),
                      ground.same_leader if grain == "track" and ground else same_leader(factors))


def same_leader(factors: list) -> bool:
    """True when one person leads both records. Such a connection is true and obvious ("more by this artist"): the
    engine keeps it and tags it, and the app may list it apart (Marco, 2026-12-17)."""
    return any(f.layer == "social" and f.kind.startswith("person:") and (f.data.get("a") or {}).get("role") == "leader"
               and (f.data.get("b") or {}).get("role") == "leader" for f in factors)


def _unique(factors: list) -> list:
    """One factor per key (grain, pair, layer, kind): the strongest."""
    best = {}
    for f in factors:
        k = (f.grain, f.a, f.b, f.layer, f.kind)
        if k not in best or f.strength > best[k].strength:
            best[k] = f
    return [f for f in best.values() if f.strength >= S.FACTOR_MIN]


def ranks(lib: Library, snd: sound.Sound) -> list:
    """The place of every measured value in the library: [{track, name, value, place, of, share, feature, clip}].
    `place` 1 is the highest value. A value in a tail carries the window where it holds."""
    out = []
    tracks = snd.items["track"]
    for name, m in snd.measures.items():
        if m["lead"]:
            continue
        v = snd.values[name]
        q = sound.places(v)
        d = snd.depth["track"][name]
        have = np.flatnonzero(~np.isnan(v))
        order = sorted(have, key=lambda i: (-v[i], tracks[i]))
        place = {i: n for n, i in enumerate(order, 1)}
        for i in have:
            t = tracks[i]
            pick = snd._clip(t, name, d[i] > 0) if d[i] != 0 else None
            out.append({"track": t, "name": name, "value": round(float(v[i]), 4), "place": place[i], "of": len(have),
                        "share": round(float(q[i]), 4), "depth": round(float(d[i]), 4), "feature": lib.values[name][t][0],
                        "t_start": pick["start"] if pick else None, "t_end": pick["end"] if pick else None})
    return out


def featured(lib: Library, connections: list, packs: dict | None = None) -> dict:
    """record -> its featured track. The source pack names it (`trane.v2.pack.featured`: the track with the most
    independent sources). With no pack, or a pack that names no track: the track with the most connections."""
    packs = packs or {}
    count, weight = collections.Counter(), collections.Counter()
    for c in connections:
        if c.grain == "track":
            for t in c.pair:
                count[t] += 1
                weight[t] += c.strength
    out = {}
    for rid in lib.records:
        slug = packs.get(rid)
        if slug and f"{rid}/{slug}" in lib.tracks:
            out[rid] = (f"{rid}/{slug}", "pack")
            continue
        mine = [t for t in lib.by_record[rid] if count[t]]
        if mine:
            order = lib.by_record[rid]
            out[rid] = (max(mine, key=lambda t: (count[t], weight[t], -order.index(t))), "connections")
    return out


def compute(lib: Library, classes: dict | None = None, packs: dict | None = None, db=None, links: dict | None = None,
            log=lambda m: None) -> Result:
    """Everything, from the library alone. `classes` are the stored classes of a model for the critical layer, or
    None to run with none. `db` is an open Ask index (None opens the stored one, when it exists)."""
    names = texts.Names(lib)
    own_db = db is None
    db = db or texts.open_index()
    try:
        links = critical.pool(lib, names, db) if links is None else links
        tunes = tune.factors(lib, names, db) if db is not None else tune.discography(lib)
    finally:
        if own_db and db is not None:
            db.close()
    snd = sound.Sound(lib)
    crit = critical.factors(lib, classes, links)
    flat = _unique(social.factors(lib) + historical.factors(lib) + crit + tunes + sound.factors(lib, snd))
    log(f"{len(flat)} factors between records and from the tune and critical layers between tracks")

    by_pair = collections.defaultdict(list)
    for f in flat:
        by_pair[(f.grain, f.a, f.b)].append(f)
    connections, kept = [], []
    record_conn = {}
    for (grain, a, b), fs in sorted(by_pair.items()):
        if grain != "record":
            continue
        c = connection("record", a, b, fs)
        if c:
            record_conn[(a, b)] = c
            connections.append(c)
            kept += fs
    # The ground of a pair of tracks is every layer of its two records, also when the records make no connection
    # of their own above the floor.
    ground = {}
    for (grain, a, b), fs in by_pair.items():
        if grain == "record":
            layers = _scores(fs)
            lines = {}
            by = collections.defaultdict(list)
            for f in fs:
                by[f.layer].append(f)
            for layer, lf in by.items():
                lines[layer] = _line(lf, "aligned")
            ground[(a, b)] = Connection("record", a, b, layers, 0, 0, 0, 0, "aligned", lines, fs, same_leader(fs))

    # ---- tracks: the pairs with a factor of their own
    own = collections.defaultdict(list)
    for (grain, a, b), fs in by_pair.items():
        if grain == "track":
            own[(a, b)] += fs
    al, op = snd.scores("track")
    ix = snd.index["track"]
    cands = set(snd.candidates("track", S.TRACK_OWN_MIN)) | {p for p in own if lib.record_of(p[0]) != lib.record_of(p[1])}
    floor = S.FLOOR["track"]
    n_tracks = 0
    for a, b in sorted(cands):
        ra, rb = sorted((lib.record_of(a), lib.record_of(b)))
        g = ground.get((ra, rb))
        # a quick bound before the factors are made: the sound scores and the most the other layers can give
        other = sum(1.0 for _ in {f.layer for f in own.get((a, b), [])})
        base = sum(v["aligned"] for k, v in g.layers.items() if k in INHERITED) if g else 0.0
        i, j = ix[a], ix[b]
        if al[i, j] + other + base < floor["aligned"] and S.CONTRAST_WEIGHT * (op[i, j] + other) + S.GROUND_CAP < floor["oppositional"]:
            continue
        fs = _unique(own.get((a, b), []) + snd.pair("track", a, b))
        c = connection("track", a, b, fs, g)
        if c:
            connections.append(c)
            kept += fs
            n_tracks += 1
    log(f"{len(record_conn)} connections between records, {n_tracks} between tracks")
    rk = ranks(lib, snd)
    feat = featured(lib, connections, packs)
    counts = {"factors": len(kept), "records": len(record_conn), "tracks": n_tracks, "ranks": len(rk),
              "linking_texts": sum(len(v) for v in links.values()), "classes": len(classes or {}),
              "unread": sum(1 for (_, a, b), v in links.items() for i in v if critical.key(a, b, i["text"]) not in (classes or {}))}
    return Result(kept, connections, rk, feat, counts)


# ---------------------------------------------------------------- the store

def classes_of(conn) -> dict:
    """The stored readings of the model: key -> {relation, words, said, model}."""
    return {r["key"]: {"relation": r["relation"], "words": r["words"], "said": r["said"], "model": r["model"]}
            for r in conn.execute("SELECT key, relation, words, said, model FROM classes")}


def write(conn, result: Result) -> dict:
    """Replace the factors, the connections, the ranks and the featured tracks, inside the caller's transaction.
    A factor that exists keeps its id. A factor that is gone is deleted, unless a path step points at it."""
    have = {(r["grain"], r["a"], r["b"], r["layer"], r["kind"]): r["id"] for r in conn.execute("SELECT id, grain, a, b, layer, kind FROM factors")}
    ids, seen = {}, set()
    new = 0
    for f in result.factors:
        k = (f.grain, f.a, f.b, f.layer, f.kind)
        row = (f.direction, f.strength, store.dumps(f.evidence), store.dumps(f.clip_a) if f.clip_a else None,
               store.dumps(f.clip_b) if f.clip_b else None, f.line, MADE_BY + ("+class" if f.data.get("classed") else ""),
               store.dumps(f.data | {"family": f.family, "audible": f.audible}))
        if k in have:
            conn.execute("UPDATE factors SET direction = ?, strength = ?, evidence = ?, clip_a = ?, clip_b = ?, line = ?, made_by = ?, data = ? "
                         "WHERE id = ?", (*row, have[k]))
            ids[k] = have[k]
        else:
            ids[k] = conn.execute("INSERT INTO factors (grain, a, b, layer, kind, direction, strength, evidence, clip_a, clip_b, line, made_by, data) "
                                  "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (*k, *row)).lastrowid
            new += 1
        seen.add(k)
    used = {r[0] for r in conn.execute("SELECT DISTINCT factor FROM path_steps WHERE factor IS NOT NULL")}
    from trane.v2 import curate   # here: the curator reads this package

    used |= curate.used_factors(conn)   # a curated point or a named pair of tracks rests on it (trane-a108)
    gone = [i for k, i in have.items() if k not in seen]
    stay = [i for i in gone if i in used]
    for i in gone:
        if i not in used:
            conn.execute("DELETE FROM factors WHERE id = ?", (i,))
    conn.execute("DELETE FROM connections")
    for c in result.connections:
        conn.execute(
            "INSERT INTO connections (grain, a, b, strength, direction, lines, factors, aligned, oppositional, layers, same_leader) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (c.grain, c.a, c.b, c.strength, c.direction, store.dumps(c.lines),
             json.dumps([ids[(f.grain, f.a, f.b, f.layer, f.kind)] for f in c.factors]), c.aligned, c.oppositional, store.dumps(c.layers),
             int(c.same_leader)))
    conn.execute("DELETE FROM ranks")
    conn.executemany("INSERT INTO ranks (track, name, value, place, of, share, feature, t_start, t_end) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     [(r["track"], r["name"], r["value"], r["place"], r["of"], r["share"], r["feature"], r["t_start"], r["t_end"]) for r in result.ranks])
    for rid, (track, _) in result.featured.items():
        conn.execute("UPDATE records SET featured = ? WHERE id = ?", (track, rid))
    return {"new": new, "updated": len(seen) - new, "deleted": len(gone) - len(stay), "kept_for_a_path": len(stay)}   # or for a curated list


def run(db_path=None, packs: dict | None = None, use_classes: bool | None = None, log=print) -> Result:
    """Compute everything and write it. The engine at each ingest: `uv run python -m trane.v2.connect run`."""
    use = S.USE_CLASSES if use_classes is None else use_classes
    with store.writer(db_path) as conn:
        if use:
            log(f"credits from texts: {text_credits.write(conn, log=log)}")   # before the library is read: the social layer counts them
        lib = Library(conn)
        result = compute(lib, classes_of(conn) if use else None, packs, log=log)
        log(f"store: {write(conn, result)}")
    return result

