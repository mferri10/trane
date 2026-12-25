"""Paths: short chains of track clips that follow one thing across records (trane-a99).

A path is an ordered chain of MIN_STEPS to MAX_STEPS clips, one track per record. Code finds every chain; a model
picks the chains to keep, names each one and writes its intro and one line per step (`trane.v2.write`). The model
adds no track and no step.

Four kinds, each with one subject. The kind and the subject are the id of a path, so a path keeps its id:

    player    one player across records of other leaders, by date       player-max-roach
    term      one term at a stored moment of each track, by date        term-melodic-drumming
    measure   one measure that rises (or falls) step by step            measure-tempo
    tune      one tune across the years                                 tune-<work id>

What joins two neighbours (Marco, pre-brief of 2026-12-19, q1 B):

    a connection   a connection between the two tracks (`trane.v2.connect`). The step points at one of its factors.
    a term         the same term on both tracks, each at a stored moment: the moment of a critic's passage about that
                   passage, or the window of a measurement. The step keeps the references of its own moment (`ground`).

A step with no clip does not enter a path. A player path passes MIN_LEADERS leaders and has no step between two
records of one leader. In every other path, at most SAME_LEADER_SHARE of the steps join two records of one leader:
more is a discography (`docs/connections-review.md`).

At each ingest the finder runs again (`run`). A stored path keeps its steps and their order. A track enters a stored
path only when its record is new to the store and its links score as high as the weakest step of the path. The path
then gets a new `changed_at` and its texts are written again; its title stays. A chain that the model refused, or
whose text failed the check, is offered again only when its tracks change.

    uv run python -m trane.v2.paths find                  the candidate chains; no model call, no write
    uv run python -m trane.v2.paths run --budget USD      find, pick, write the texts, store
    uv run python -m trane.v2.paths show [<path id>]      the stored paths
"""

import argparse
import collections
import dataclasses
import datetime
import json
import math
import re
from pathlib import Path

from trane.v2 import ledger as ledger_mod
from trane.v2 import curate, store
from trane.v2.connect import clips, social
from trane.v2.connect import settings as S
from trane.v2.connect.core import Library
from trane.v2.connect.sound import Sound

# ---------------------------------------------------------------- the settings

VERSION = 1
MADE_BY = f"paths@{VERSION}"
LEDGER = store.DIR / "paths-ledger.jsonl"

MIN_STEPS = 4            # clips of a path, at least
MAX_STEPS = 9            # and at most
MIN_LEADERS = 3          # a player path passes this many leaders
SAME_LEADER_SHARE = 1 / 3   # of the steps of a path, at most, between two records of one leader
SAME_LEADER = -0.6       # what such a step costs while the finder builds a chain
GROUND_MIN = 0.3         # measure: the common ground of two neighbours (the aligned layers but the date), at least
SPAN = 3.0               # measure: what a chain gets for the whole range of the library, from the lowest to the highest
SPAN_MIN = 0.5           # measure: a chain covers this share of the range, at least
QUOTE_SECONDS = 30.0     # the clip of a moment that a quote names: from the moment on
MIN_CLIP = 15.0          # seconds: a shorter clip shows nothing, and its track does not enter a path
OVERLAP = 0.7            # two chains that share this share of their tracks say one thing: the better one stays
CANDIDATES = 24          # chains shown to the pick call, the best first
MAX_NEW = 12             # chains that one pick call may keep
LIMITS = {"title": 8, "intro": 80, "line": 30}   # words
# What a link is worth, from 0 to 1.
W = {"own": 0.5, "ground": 0.3, "clip": 0.2,         # a connection: its factor, its common ground, a clip of its own
     "about": 1.5, "unlike": 1.2,                    # player: a factor about the player's instrument; an oppositional one
     "lead": 0.3,                                    # player: a track where the player's instrument leads for a stretch
     "term": 0.3, "term_connected": 0.3,             # term: the shared term; the two tracks are also a connection
     "quote": 0.6, "measured": 0.4,                  # term: a moment from a critic's passage; from a measured window
     "measure": 0.4, "measure_ground": 0.4, "measure_own": 0.2}   # measure: a step up; ground; a factor of that measure
# One path per family of measures: the four bass measures say one thing in a path too.
NO_MEASURE_PATH = ("harmony_rate",)   # no clip (`clips.of_measure`)


# ---------------------------------------------------------------- the shapes

@dataclasses.dataclass
class Link:
    """What joins two neighbours. `factor` is a factor id of their connection; `clips` are (of the first, of the second)."""
    score: float
    why: str = ""
    factor: int | None = None
    clips: tuple | None = None
    same_leader: bool = False
    back: str = ""                   # `why` for a chain that is read from its end (a measure that falls)


@dataclasses.dataclass
class Step:
    track: str
    clip: dict | None = None
    factor: int | None = None        # the factor that leads to this step from the one before
    ground: dict = dataclasses.field(default_factory=dict)   # a term step: {tag, refs: the origins of its moment}
    why: str = ""                    # what joins it with the step before, made by code
    score: float = 0.0               # the score of that link, with the worth of the track
    added_at: str | None = None
    back: str = ""                   # `why` read from the end; not stored


@dataclasses.dataclass
class Chain:
    kind: str
    subject: str
    name: str                        # the subject in words: "Max Roach", "pedal point", "the tempo"
    steps: list
    score: float = 0.0
    data: dict = dataclasses.field(default_factory=dict)

    @property
    def id(self) -> str:
        return path_id(self.kind, self.subject)

    @property
    def tracks(self) -> list:
        return [s.track for s in self.steps]


def path_id(kind: str, subject: str) -> str:
    """`player`, `person:max-roach` → `player-max-roach`. A file name of the bundle and a part of a URL."""
    slug = re.sub(r"[^a-z0-9]+", "-", subject.split(":", 1)[-1].lower()).strip("-")
    return f"{kind}-{slug}"[:80]


@dataclasses.dataclass
class Space:
    """Everything the finder needs for one subject: the tracks, their order, and what joins two of them."""
    kind: str
    subject: str
    name: str
    nodes: dict                      # track -> {score, clip, ground, words}
    key: object                      # track -> its place in the order
    link: object                     # (u, v) -> Link | None, u before v
    start: object = None             # track -> a bonus for the first step
    end: object = None               # track -> a bonus for the last step
    data: dict = dataclasses.field(default_factory=dict)


# ---------------------------------------------------------------- the store as the finder reads it

class World:
    def __init__(self, conn):
        self.lib = lib = Library(conn)
        self.sound = Sound(lib)
        self.who = social.people(lib)
        self.factors = {}
        for r in conn.execute("SELECT * FROM factors WHERE grain = 'track'"):
            f = dict(r)
            for k in ("clip_a", "clip_b", "data", "evidence"):
                f[k] = json.loads(f[k]) if f[k] else None
            self.factors[f["id"]] = f
        self.conns = {}
        self.adj = collections.defaultdict(set)
        for r in conn.execute("SELECT * FROM connections WHERE grain = 'track'"):
            c = dict(r)
            c["layers"], c["factors"] = json.loads(c["layers"]), [i for i in json.loads(c["factors"]) if i in self.factors]
            self.conns[(c["a"], c["b"])] = c
            self.adj[c["a"]].add(c["b"])
            self.adj[c["b"]].add(c["a"])
        self.leaders = {}
        for rid, rec in lib.records.items():
            lead = {tag for tag, p in self.who.get(rid, {}).items() if p["cls"] == "leader"}
            self.leaders[rid] = frozenset(lead or {"artist:" + rec["artist"].lower()})
        self._clip: dict = {}

    def rec(self, track: str) -> str:
        return self.lib.record_of(track)

    def date(self, track: str) -> tuple:
        r = self.lib.records[self.rec(track)]
        return (r["recorded_on"] or (f"{r['year']}-12-31" if r["year"] else "9999"), r["id"])

    def conn(self, u: str, v: str) -> dict | None:
        return self.conns.get((u, v) if u < v else (v, u))

    def one_leader(self, u: str, v: str) -> bool:
        return bool(self.leaders[self.rec(u)] & self.leaders[self.rec(v)])

    def ground(self, c: dict) -> float:
        """The common ground of a connection: its aligned layers but the date, up to 1."""
        return min(1.0, sum(v.get("aligned", 0.0) for layer, v in c["layers"].items() if layer not in S.CONTEXT))

    def factor_clips(self, f: dict, u: str, v: str) -> tuple | None:
        """(clip of u, clip of v) of a factor; None for a factor with no clips. `clip_a` belongs to `f["a"]`."""
        if not f["clip_a"] or not f["clip_b"]:
            return None
        return (f["clip_a"], f["clip_b"]) if f["a"] == u else (f["clip_b"], f["clip_a"])

    def measure_clip(self, track: str, name: str, high: bool) -> dict | None:
        k = (track, name, high)
        if k not in self._clip:
            self._clip[k] = clips.of_measure(self.lib, track, name, high)
        return self._clip[k]

    def title(self, track: str) -> str:
        return self.lib.tracks[track]["title"]


# ---------------------------------------------------------------- the four kinds

def _about(roles: list, kind: str) -> bool:
    """True when a sound factor measures the instrument of these roles: Roach and the drums."""
    if not kind.startswith("measure:"):
        return False
    m, text = kind.split(":", 1)[1], " ".join(roles).lower()
    if m.startswith("lead_share."):
        return m.split(".", 1)[1] in text
    if m.endswith(".drums"):
        return "drum" in text
    if m.endswith(".piano"):
        return "piano" in text
    return m.startswith("bass_") and "bass" in text and not any(h in text for h in S.NOT_RHYTHM)


def _long(clip: dict | None) -> bool:
    return bool(clip) and clip["end"] - clip["start"] >= MIN_CLIP


def _lead(w: World, track: str, tag: str) -> tuple:
    """(instrument, clip) where the instrument of one player leads on a track; (None, None) when the section map names
    no such stretch, or when a second player of that instrument is on the track."""
    persons = w.who.get(w.rec(track), {})
    on = lambda p: not (p["tracks"] and not p["whole"] and track not in p["tracks"])   # noqa: E731
    mine = list(dict.fromkeys(social._show(r) for r in persons[tag]["roles"] if r))
    others = {social._show(r) for other, p in persons.items() if other != tag and p["cls"] and on(p) for r in p["roles"] if r}
    for inst in mine:
        names = [inst] + [x for x in ("double bass", "bass") if inst in ("double bass", "bass") and x != inst]
        if any(n in others for n in names):
            continue
        for n in names:
            cl = w.measure_clip(track, f"lead_share.{n}", True)
            if _long(cl):
                return inst, cl
    return None, None


def player_spaces(w: World) -> list:
    """One player on records of several leaders, by date. A step is a connection with a factor that has clips; a factor
    about the player's instrument counts more, and so does an oppositional one: the settings must be unlike.

    The clip of a step is where the player is heard: the stretch of the section map where the player's instrument
    leads, when the player is the only one on that instrument on the track. Otherwise it is the clip of the factor."""
    on = collections.defaultdict(dict)   # person -> {track: roles}
    for rid, persons in w.who.items():
        for tag, p in persons.items():
            if not p["cls"]:
                continue
            mine = sorted(p["tracks"]) if p["tracks"] and not p["whole"] else w.lib.by_record[rid]
            for t in mine:
                if t in w.adj:
                    on[tag][t] = p["roles"]
    out = []
    for tag, tracks in sorted(on.items()):
        recs = {w.rec(t) for t in tracks}
        if len(recs) < MIN_STEPS or len(_groups([w.leaders[r] for r in recs])) < MIN_LEADERS:
            continue

        def link(u, v, tracks=tracks):
            c = w.conn(u, v)
            if not c or w.one_leader(u, v):
                return None
            best = None
            for fid in c["factors"]:
                f = w.factors[fid]
                cl = w.factor_clips(f, u, v)
                if not cl or not _long(cl[0]) or not _long(cl[1]):
                    continue
                rank = f["strength"] * (W["about"] if _about(tracks[u] + tracks[v], f["kind"]) else 1) * \
                    (W["unlike"] if f["direction"] == "oppositional" else 1)
                if best is None or rank > best[0]:
                    best = (rank, f, cl)
            if not best:
                return None
            _, f, cl = best
            return Link(round(W["own"] * f["strength"] + W["ground"] * w.ground(c) + W["clip"], 4), f["line"], f["id"], cl)

        name = w.lib.tags[tag]["name"]
        nodes = {}
        for t in tracks:
            inst, cl = _lead(w, t, tag)
            nodes[t] = ({"score": W["lead"], "clip": cl, "ground": {"lead": inst, "words": f"the {inst} {'lead' if inst.endswith('s') else 'leads'} in this clip: {name} is the only player of the {inst} on the track"}}
                        if cl else {"score": 0.0})
        out.append(Space("player", tag, name, nodes, w.date, link,
                         data={"roles": sorted({social._show(r) for rs in tracks.values() for r in rs if r})}))
    return out


def term_spaces(w: World, conn) -> list:
    """One term at a stored moment of each track, by date: the moment of a quote about that passage, or the window of a
    measurement. The term joins two neighbours; the clip of a step is its moment."""
    quotes = {r["id"]: dict(r) for r in conn.execute("SELECT q.id, q.quote, q.why, q.source, s.author, s.year FROM quotes q "
                                                      "LEFT JOIN sources s ON s.id = q.source WHERE q.found = 1")}
    measured = {}
    from trane.v2 import tags as tags_mod   # the words of a measured term

    for tag, (_, _, words) in tags_mod.TERM_MEASURES.items():
        measured[tag] = words
    by = collections.defaultdict(lambda: collections.defaultdict(list))   # tag -> track -> taggings with a moment
    for g in w.lib.taggings:
        if g["track"] and g["t_start"] is not None and not g.get("dissent") and w.lib.tags[g["tag"]]["type"] == "term":
            by[g["tag"]][g["track"]].append(g)
    out = []
    for tag, tracks in sorted(by.items()):
        nodes = {}
        for t, gs in tracks.items():
            dur = w.lib.tracks[t]["duration"]
            qs = sorted((g for g in gs if g["origin"] == "quote" and g["origin_ref"][6:] in quotes), key=lambda g: (g["t_start"], g["origin_ref"]))
            ms = [g for g in gs if g["origin"] == "measurement" and g["t_end"] is not None]
            if qs:
                at = qs[0]["t_start"]
                same = [g for g in qs if g["t_start"] == at]
                q = quotes[same[0]["origin_ref"][6:]]
                nodes[t] = {"score": W["quote"], "clip": clips.clip(at, at + QUOTE_SECONDS, dur), "origin": "quote",
                            "ground": {"tag": tag, "refs": [g["origin_ref"] for g in same]}, "words": q["why"] or "",
                            "quotes": [quotes[g["origin_ref"][6:]] for g in same]}
            elif ms:
                g = ms[0]
                nodes[t] = {"score": W["measured"], "clip": clips.clip(g["t_start"], g["t_end"], dur), "origin": "measurement",
                            "ground": {"tag": tag, "refs": [g["origin_ref"]]}, "words": measured.get(tag, ""), "quotes": []}
        nodes = {t: n for t, n in nodes.items() if _long(n["clip"])}
        if len({w.rec(t) for t in nodes}) < MIN_STEPS:
            continue
        name = w.lib.tags[tag]["name"]
        for n in nodes.values():
            n["ground"]["words"] = f"{name}: {n['words']}".rstrip(": ")   # what the moment shows, for the first step too

        def link(u, v, nodes=nodes, name=name):
            same = w.one_leader(u, v)
            score = W["term"] + (W["term_connected"] if w.conn(u, v) else 0) + (SAME_LEADER if same else 0)
            return Link(round(score, 4), nodes[v]["ground"]["words"], None, None, same)

        out.append(Space("term", tag, name, nodes, w.date, link))
    return out


def measure_spaces(w: World) -> list:
    """One measure that rises step by step. Two neighbours are a connection with common ground, and the second is
    higher by more than the noise of the measure. The clip of a step is where the track shows its value."""
    out = []
    for name, m in sorted(w.sound.measures.items()):
        if m["lead"] or name in NO_MEASURE_PATH:
            continue
        vals = w.sound.values[name]
        have = {t: float(vals[i]) for t, i in w.sound.index["track"].items() if not math.isnan(vals[i])}
        if len(have) < MIN_STEPS:
            continue
        ranked = sorted(have.values())
        share = {t: sum(1 for x in ranked if x < v) / len(ranked) for t, v in have.items()}
        nodes = {}
        for t in sorted(have):
            if t in w.adj:
                cl = w.measure_clip(t, name, share[t] >= 0.5)
                if _long(cl):
                    nodes[t] = {"score": 0.0, "clip": cl, "value": have[t], "share": round(share[t], 4)}
        gap = S.NOISE_K * m["noise"]
        show = m["show"]

        def said(t, have=have, show=show):
            return show[0].format(have[t]) if show else ""

        def link(u, v, name=name, have=have, gap=gap, show=show, said=said, m=m):
            c = w.conn(u, v)
            if not c or have[v] - have[u] < gap:
                return None
            ground = w.ground(c)
            if ground < GROUND_MIN:
                return None
            own = next((i for i in c["factors"] if w.factors[i]["kind"] == f"measure:{name}"), None)
            fid = own if own is not None else max(c["factors"], key=lambda i: w.factors[i]["strength"], default=None)
            if fid is None:
                return None
            same = w.one_leader(u, v)
            if show:
                why, back = f"{said(u)} and {said(v)} {show[1]}", f"{said(v)} and {said(u)} {show[1]}"
            else:
                why, back = f"a step from {m['low']} towards {m['high']}", f"a step from {m['high']} towards {m['low']}"
            score = W["measure"] + W["measure_ground"] * ground + (W["measure_own"] if own is not None else 0) + (SAME_LEADER if same else 0)
            return Link(round(score, 4), why, fid, None, same, back)

        out.append(Space("measure", f"measure:{name}", f"from {m['low']} to {m['high']}", nodes, lambda t, have=have: (have[t], t), link,
                         start=lambda t, share=share: -SPAN * share[t], end=lambda t, share=share: SPAN * share[t],
                         data={"measure": name, "family": m["family"], "low": m["low"], "high": m["high"], "unit": show[1] if show else ""}))
    return out


def tune_spaces(w: World) -> list:
    """One tune across the years: the tracks that play one MusicBrainz work. A step is a connection that holds the
    factor of the tune; the clip is the first statement of the theme."""
    by = collections.defaultdict(dict)
    for t, works in w.lib.works.items():
        for x in works:
            by[x["mb_work"]][t] = x["title"]
    out = []
    for work, tracks in sorted(by.items()):
        if len({w.rec(t) for t in tracks}) < MIN_STEPS:
            continue
        nodes = {t: {"score": 0.0, "clip": cl if _long(cl := clips.of_theme(w.lib, t)) else None} for t in tracks if t in w.adj}

        def link(u, v, work=work):
            c = w.conn(u, v)
            fid = next((i for i in (c or {}).get("factors", []) if w.factors[i]["kind"] == f"work:{work}"), None)
            if fid is None:
                return None
            f = w.factors[fid]
            same = w.one_leader(u, v)
            return Link(round(W["own"] * f["strength"] + W["ground"] * w.ground(c) + W["clip"] + (SAME_LEADER if same else 0), 4),
                        f["line"], fid, w.factor_clips(f, u, v), same)

        out.append(Space("tune", f"work:{work}", sorted(tracks.values())[0], nodes, w.date, link, data={"work": work}))
    return out


def spaces(w: World, conn) -> list:
    return player_spaces(w) + term_spaces(w, conn) + measure_spaces(w) + tune_spaces(w)


# ---------------------------------------------------------------- the chain of one subject

def _groups(sets: list) -> list:
    """The leader sets that share nobody: how many leaders a chain passes."""
    out = []
    for s in sets:
        s = set(s)
        hit = [g for g in out if g & s]
        for g in hit:
            s |= g
            out.remove(g)
        out.append(s)
    return out


def best_chain(w: World, sp: Space) -> Chain | None:
    """The best chain of one subject: the tracks in rising order of `key`, one per record, each step a link, MAX_STEPS
    at most. The same store gives the same chain: every tie goes to the earlier track id."""
    order = sorted(sp.nodes, key=lambda t: (sp.key(t), t))
    best = {}   # (track, length) -> (score, [(track, link)])
    for i, t in enumerate(order):
        here = sp.nodes[t]["score"]
        best[(t, 1)] = (here + (sp.start(t) if sp.start else 0.0), [(t, None)])
        for u in order[:i]:
            if sp.key(u) >= sp.key(t) or w.rec(u) == w.rec(t):
                continue
            ln = None
            for n in range(1, MAX_STEPS):
                prev = best.get((u, n))
                if not prev or any(w.rec(x) == w.rec(t) for x, _ in prev[1]):
                    continue
                ln = ln or sp.link(u, t)
                if not ln:
                    break
                score = prev[0] + ln.score + here
                if (t, n + 1) not in best or score > best[(t, n + 1)][0]:
                    best[(t, n + 1)] = (score, prev[1] + [(t, ln)])
    done = [(score + (sp.end(t) if sp.end else 0.0), -n, t, chain) for (t, n), (score, chain) in best.items() if n >= MIN_STEPS]
    for _, _, _, chain in sorted(done, key=lambda d: (-d[0], d[1], d[2])):
        c = _chain(w, sp, chain)
        if c:
            return c
    return None


def _chain(w: World, sp: Space, pairs: list) -> Chain | None:
    """A chain with its clips, or None when it breaks a rule of the module."""
    steps = []
    for i, (t, ln) in enumerate(pairs):
        node = sp.nodes[t]
        clip = node.get("clip")
        if not clip and ln and ln.clips:
            clip = ln.clips[1]
        if not clip and i + 1 < len(pairs) and pairs[i + 1][1].clips:
            clip = pairs[i + 1][1].clips[0]
        if not clip:
            return None
        if not _long(clip):
            return None
        steps.append(Step(t, clip, ln.factor if ln else None, node.get("ground") or {}, ln.why if ln else "",
                          round((ln.score if ln else 0.0) + node["score"], 4), None, (ln.back or ln.why) if ln else ""))
    links = [ln for _, ln in pairs[1:]]
    if sum(ln.same_leader for ln in links) > SAME_LEADER_SHARE * len(links):
        return None
    recs = [w.rec(t) for t, _ in pairs]
    if sp.kind == "player" and len(_groups([w.leaders[r] for r in recs])) < MIN_LEADERS:
        return None
    data = dict(sp.data)
    if sp.kind == "measure":
        lo, hi = sp.nodes[pairs[0][0]]["share"], sp.nodes[pairs[-1][0]]["share"]
        if hi - lo < SPAN_MIN:
            return None
        data |= {"from": sp.nodes[pairs[0][0]]["value"], "to": sp.nodes[pairs[-1][0]]["value"]}
    score = sum(ln.score for ln in links) / len(links) + sum(sp.nodes[t]["score"] for t, _ in pairs) / len(pairs)
    return Chain(sp.kind, sp.subject, sp.name, steps, round(score, 4), data)


def find(conn, w: World | None = None) -> list:
    """Every candidate chain of the store, the best first: one per subject, one per family of measures, and of two
    chains that share most of their tracks the better one."""
    w = w or World(conn)
    chains = [c for c in (best_chain(w, sp) for sp in spaces(w, conn)) if c]
    chains.sort(key=lambda c: (-c.score, c.id))
    out, families = [], set()
    for c in chains:
        fam = c.data.get("family")
        if c.kind == "measure" and fam in families:
            continue
        if any(len(set(c.tracks) & set(o.tracks)) / len(set(c.tracks) | set(o.tracks)) >= OVERLAP for o in out):
            continue
        out.append(c)
        if c.kind == "measure":
            families.add(fam)
    return out


# ---------------------------------------------------------------- a stored path grows

def stored(conn, status: str | None = "shown") -> dict:
    """{id: {…, steps: [Step]}} of the paths of the store."""
    out = {}
    for p in conn.execute("SELECT * FROM paths ORDER BY id"):
        p = dict(p)
        if status and p["status"] != status:
            continue
        p["data"] = json.loads(p["data"])
        p["steps"] = [Step(s["track"], {"start": s["start"], "end": s["end"]}, s["factor"], json.loads(s["ground"]), s["why"], s["score"], s["added_at"])
                      for s in conn.execute("SELECT * FROM path_steps WHERE path = ? ORDER BY position", (p["id"],))]
        out[p["id"]] = p
    return out


def _split(steps: list) -> tuple:
    """A chain as its tracks and the links between them: ([Step with no link], [{factor, why, back, score}])."""
    nodes = [dataclasses.replace(st, factor=None, why="", back="") for st in steps]
    links = [{"factor": st.factor, "why": st.why, "back": st.back or st.why, "score": st.score} for st in steps[1:]]
    return nodes, links


def _join(nodes: list, links: list) -> list:
    """The steps again: each step from the second on carries the link that leads to it."""
    out = [dataclasses.replace(nodes[0], factor=None, why="", back="")]
    for st, ln in zip(nodes[1:], links):
        out.append(dataclasses.replace(st, factor=ln["factor"], why=ln["why"], back=ln["back"], score=ln["score"]))
    return out


def _turned(steps: list) -> list:
    """A chain read from its end: the same links, each with the line that reads backwards."""
    nodes, links = _split(steps)
    return _join(nodes[::-1], [ln | {"why": ln["back"], "back": ln["why"]} for ln in links[::-1]])


def grow(w: World, sp: Space, path: dict, today: str) -> list | None:
    """The steps of a stored path with the tracks that score into it, or None when nothing enters.

    Only a track of a record that the path has not seen can enter (`data.seen`: the records of the store at its last
    run). It enters between the two steps where the order of the subject puts it, when it has a link to each
    neighbour, no link joins two records of one leader, and each link scores as high as the weakest step of the
    path. The old steps keep their order. A path of MAX_STEPS steps takes no more."""
    seen = set(path["data"].get("seen") or [])
    falling = bool(path["data"].get("falling"))
    if any(st.track not in sp.nodes for st in path["steps"]) and sp.kind == "measure":
        return None   # a step lost its value: the order of the path is unknown
    nodes, links = _split(_turned(path["steps"]) if falling else path["steps"])
    floor = min((ln["score"] for ln in links), default=0.0)
    grew = False
    while len(nodes) < MAX_STEPS:
        have = {w.rec(st.track) for st in nodes}
        keys = [sp.key(st.track) if st.track in sp.nodes else w.date(st.track) for st in nodes]
        best = None
        for t in sorted(sp.nodes):
            if w.rec(t) in have or w.rec(t) in seen:
                continue
            at = sum(1 for k in keys if k < sp.key(t))
            before = sp.link(nodes[at - 1].track, t) if at else None
            after = sp.link(t, nodes[at].track) if at < len(nodes) else None
            if (at and not before) or (at < len(nodes) and not after) or any(ln and ln.same_leader for ln in (before, after)):
                continue
            node = sp.nodes[t]
            mine = [round(ln.score + node["score"], 4) for ln in (before,) if ln]
            nxt = [round(after.score + (sp.nodes.get(nodes[at].track) or {"score": 0.0})["score"], 4)] if after else []
            clip = node.get("clip") or (before.clips[1] if before and before.clips else None) or (after.clips[0] if after and after.clips else None)
            if not _long(clip) or min(mine + nxt) < floor:
                continue
            total = sum(mine + nxt)
            if best is None or total > best[0]:
                best = (total, at, t, before, after, clip, mine, nxt)
        if not best:
            break
        _, at, t, before, after, clip, mine, nxt = best
        node = sp.nodes[t]
        as_link = lambda ln, score: {"factor": ln.factor, "why": ln.why, "back": ln.back or ln.why, "score": round(score, 4)}  # noqa: E731
        nodes.insert(at, Step(t, clip, None, node.get("ground") or {}, "", 0.0, today))
        new = ([as_link(before, mine[0])] if before else []) + ([as_link(after, nxt[0])] if after else [])
        links[max(0, at - 1):at] = new      # the link that joined the two old neighbours goes; an end gets one link more
        grew = True
    if not grew:
        return None
    steps = _join(nodes, links)
    return _turned(steps) if falling else steps


def orient(w: World, c: Chain) -> Chain:
    """A measure chain rises. When its tracks then run back in time, it is read the other way: it falls, and moves
    forward in time."""
    if c.kind != "measure":
        return c
    dates = [w.date(t) for t in c.tracks]
    back = sum(1 for a, b in zip(dates, dates[1:]) if b < a)
    if back * 2 <= len(dates) - 1:
        return c
    name = c.name
    if c.data.get("low") and c.data.get("high"):
        name = f"from {c.data['high']} to {c.data['low']}"
    return dataclasses.replace(c, name=name, steps=_turned(c.steps),
                               data=c.data | {"falling": True, "from": c.data.get("to"), "to": c.data.get("from")})


# ---------------------------------------------------------------- what the writer sees

def _people(w: World, track: str, most: int = 7) -> list:
    """Who plays on a track: [{name, roles}], the leader first."""
    rid = w.rec(track)
    out = []
    for tag, p in w.who.get(rid, {}).items():
        if not p["cls"] or (p["tracks"] and not p["whole"] and track not in p["tracks"]):
            continue
        plays = list(dict.fromkeys(x.strip() for r in p["roles"] if r for x in social._show(r).split(",") if x.strip()))
        out.append((p["cls"] != "leader", w.lib.tags[tag]["name"], plays[:3]))
    return [{"name": n, "roles": r} for _, n, r in sorted(out)[:most]]


def pack(w: World, conn, chain: Chain) -> dict:
    """The pack of one chain, with the keys of a record pack, so the text check reads it unchanged (`textcheck.check`).

    `facts.steps` holds what the writer may name: each track, its record, its artist, its year, its players and its
    clip. `claims` holds one claim per reason that code found: the line of a link, and the words of a critic on a
    link or on a moment, each with its source."""
    lib = w.lib
    srcs, claims, steps = {}, [], []

    def source(sid: str) -> None:
        s = lib.sources.get(sid)
        if s and sid not in srcs:
            srcs[sid] = {"author": s["author"] or "", "title": s["title"] or "", "venue": s["venue"] or "", "year": s["year"],
                         "kind": s["kind"], "stance": s["stance"], "cite": "", "url": ""}

    def claim(step: int, role: str, text: str, support: list) -> None:
        if text or support:
            claims.append({"id": f"c{len(claims) + 1}", "about": "track", "track": lib.tracks[chain.steps[step].track]["title"], "step": step + 1,
                           "role": role, "moment": "", "topic": "", "kind": "", "weight": max(1, len({s["source"] for s in support})),
                           "text": text, "support": support})

    for i, s in enumerate(chain.steps):
        t, r = lib.tracks[s.track], lib.records[w.rec(s.track)]
        steps.append({"n": i + 1, "track": s.track, "title": t["title"], "record": r["title"], "artist": r["artist"], "year": r["year"],
                      "recorded_on": r["recorded_on"] or "", "clip": [s.clip["start"], s.clip["end"]], "players": _people(w, s.track),
                      "why": s.why})
        said, shown = [], []   # the words of critics on the link, and on the clip
        f = w.factors.get(s.factor) if s.factor else None
        for p in ((f or {}).get("data") or {}).get("passages") or []:
            if p.get("source") in lib.sources and p.get("text"):
                source(p["source"])
                said.append({"quote": p["text"], "source": p["source"], "lift": True, "family": p["source"], "speaker": ""})
        for ref in (s.ground or {}).get("refs") or []:
            q = conn.execute("SELECT quote, why, source FROM quotes WHERE id = ? AND found = 1", (ref[6:],)).fetchone() if ref.startswith("quote:") else None
            if q and q["source"] in lib.sources:
                source(q["source"])
                shown.append({"quote": q["quote"], "source": q["source"], "lift": True, "family": q["source"], "speaker": ""})
        words = (s.ground or {}).get("words", "")
        claim(i, "clip", words, shown)
        if s.why != words:
            claim(i, "link", s.why, said)
    people = {}
    for st in steps:
        for p in st["players"]:
            people.setdefault(p["name"], {"name": p["name"], "roles": []})
            people[p["name"]]["roles"] = sorted(set(people[p["name"]]["roles"]) | set(p["roles"]))
    words = [chain.name, chain.data.get("low", ""), chain.data.get("high", ""), chain.data.get("unit", "")] + chain.data.get("roles", [])
    facts = {"title": chain.name, "artist": "", "recorded": "", "label": "", "kind": chain.kind, "subject": chain.subject,
             "tracks": [{"title": st["title"], "slug": st["track"], "minutes": 0} for st in steps], "players": list(people.values()),
             "steps": steps, "words": [x for x in words if x], "data": chain.data}
    return {"version": MADE_BY, "record": chain.id, "path": chain.id, "facts": facts, "claims": claims, "sources": srcs}


def corpus_extra(p: dict) -> list:
    """What a path text may name beside the claims: the records, the artists and the years of its steps."""
    out = list(p["facts"]["words"])
    for st in p["facts"]["steps"]:
        out += [st["record"], st["artist"], str(st["year"] or ""), st["recorded_on"], st["why"]]
    return out


# ---------------------------------------------------------------- the run

def _today() -> str:
    return datetime.date.today().isoformat()


def plan(conn, w: World | None = None, today: str | None = None) -> dict:
    """What a run would do, with no model call and no write: {new: [Chain], grown: [(path, steps)], spaces}."""
    w = w or World(conn)
    today = today or _today()
    by_id = {path_id(sp.kind, sp.subject): sp for sp in spaces(w, conn)}
    shown, dropped = stored(conn), stored(conn, "dropped")
    grown = []
    for pid, p in shown.items():
        sp = by_id.get(pid)
        steps = grow(w, sp, p, today) if sp else None
        if steps:
            grown.append((p, steps))
    new = []
    for c in find(conn, w):
        c = orient(w, c)
        if c.id in shown or (c.id in dropped and dropped[c.id]["data"].get("tracks") == c.tracks):
            continue
        if any(len(set(c.tracks) & {s.track for s in p["steps"]}) / len(set(c.tracks) | {s.track for s in p["steps"]}) >= OVERLAP for p in shown.values()):
            continue
        new.append(c)
    return {"new": new[:CANDIDATES], "grown": grown, "world": w}


def run(db_path=None, *, budget: float = 0.0, ledger: Path | None = None, chat=None, log=print, writer: str | None = None,
        today: str | None = None, mark: dict | None = None) -> dict:
    """Find, pick, write and store. The model calls run with no lock on the store; one write transaction then applies
    everything. `budget` is the most USD that the calls of this run may cost: a call starts only while the spend of
    the run is under it. With no budget nothing is picked or written, and the stored paths stay as they are."""
    from trane.v2 import write as writer_mod

    today = today or _today()
    ledger = ledger or LEDGER
    spent0 = ledger_mod.total(ledger_mod.rows(ledger))["all"]["usd"] if ledger_mod.rows(ledger) else 0.0

    def spent() -> float:
        rows = ledger_mod.rows(ledger)
        return round((ledger_mod.total(rows)["all"]["usd"] if rows else 0.0) - spent0, 6)

    conn = store.reader(db_path)
    try:
        todo = plan(conn, today=today)
        w = todo["world"]
        seen = sorted(w.lib.records)
        out = {"candidates": len(todo["new"]), "kept": [], "refused": [], "failed": [], "grown": [], "usd": 0.0}
        kw = {"ledger": ledger, "chat": chat, "mark": mark} | ({"writer": writer} if writer else {})
        new_rows, grown_rows, drops = [], [], []
        if todo["new"] and budget > 0:
            packs = {c.id: pack(w, conn, c) for c in todo["new"]}
            keep = writer_mod.pick_paths(list(packs.values()), most=MAX_NEW, **kw)
            log(f"pick: {len(keep)} of {len(packs)} chains kept")
            for c in todo["new"]:
                if c.id not in keep:
                    drops.append((c, "refused"))
                    out["refused"].append(c.id)
                    continue
                if spent() >= budget:
                    log(f"  {c.id}: the budget is spent; the chain waits for the next run")
                    continue
                text = writer_mod.write_path(packs[c.id], **kw)
                log(f"  {c.id:40} {'ok' if text['ok'] else 'FAILED'} after {text['attempts']} call(s)")
                if text["ok"]:
                    new_rows.append((c, text))
                    out["kept"].append(c.id)
                else:
                    drops.append((c, "text"))
                    out["failed"].append(c.id)
        for p, steps in todo["grown"]:
            if budget <= 0 or spent() >= budget:
                continue
            c = Chain(p["kind"], p["subject"], p["data"].get("name") or p["title"], steps, p["data"].get("score", 0.0), p["data"])
            text = writer_mod.write_path(pack(w, conn, c), title=p["title"], **kw)
            log(f"  {p['id']:40} grows to {len(steps)} steps: {'ok' if text['ok'] else 'FAILED; it stays as it is'}")
            if text["ok"]:
                grown_rows.append((p, c, text))
                out["grown"].append(p["id"])
    finally:
        conn.close()
    out["usd"] = spent()
    with store.writer(db_path) as conn:
        for c, text in new_rows:
            _store(conn, c, text, seen, today, new=True)
        for p, c, text in grown_rows:
            _store(conn, c, text, seen, today, new=False)
        for c, reason in drops:
            conn.execute("DELETE FROM paths WHERE id = ? AND status = 'dropped'", (c.id,))
            conn.execute("INSERT INTO paths (id, title, kind, subject, status, data) VALUES (?, '', ?, ?, 'dropped', ?)",
                         (c.id, c.kind, c.subject, store.dumps({"tracks": c.tracks, "reason": reason, "at": today})))
        # A path that did not grow has now seen every record of the store.
        if budget > 0:
            for p in conn.execute("SELECT id, data FROM paths WHERE status = 'shown'").fetchall():
                data = json.loads(p["data"])
                if data.get("seen") != seen and p["id"] not in out["grown"] and not any(g[0]["id"] == p["id"] for g in todo["grown"]):
                    conn.execute("UPDATE paths SET data = ? WHERE id = ?", (store.dumps(data | {"seen": seen}), p["id"]))
        curate.repin(conn)
    log(f"paths: {len(out['kept'])} new, {len(out['grown'])} grown, {len(out['refused'])} refused, {len(out['failed'])} failed the check, "
        f"{out['usd']:.4f} USD")
    return out


def _store(conn, c: Chain, text: dict, seen: list, today: str, new: bool) -> None:
    """One path with its steps and its texts. A new path is made; a grown one keeps its id, its title and its first day."""
    data = c.data | {"name": c.name, "score": c.score, "seen": seen}
    if new:
        conn.execute("DELETE FROM paths WHERE id = ?", (c.id,))
        conn.execute("INSERT INTO paths (id, title, kind, subject, status, created_at, changed_at, data) VALUES (?, ?, ?, ?, 'shown', ?, ?, ?)",
                     (c.id, text["title"], c.kind, c.subject, today, today, store.dumps(data)))
    else:
        conn.execute("UPDATE paths SET changed_at = ?, data = ?, updated_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE id = ?",
                     (today, store.dumps(data), c.id))
        conn.execute("DELETE FROM path_steps WHERE path = ?", (c.id,))
        conn.execute("DELETE FROM texts WHERE kind = 'path' AND path = ?", (c.id,))
    for i, s in enumerate(c.steps):
        conn.execute("INSERT INTO path_steps (path, position, track, start, end, factor, ground, why, score, added_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     (c.id, i + 1, s.track, s.clip["start"], s.clip["end"], s.factor, store.dumps(s.ground or {}), s.why, s.score,
                      s.added_at or today))
    by = text["written_by"]
    conn.execute("INSERT INTO texts (kind, path, body, sources, written_by) VALUES ('path', ?, ?, ?, ?)",
                 (c.id, text["intro"], store.dumps(text["sources"]), by))
    for s, line in zip(c.steps, text["lines"]):
        if line:
            conn.execute("INSERT INTO texts (kind, path, track, body, sources, written_by) VALUES ('path', ?, ?, ?, '[]', ?)", (c.id, s.track, line, by))


# ---------------------------------------------------------------- the command line

def _print(w: World, c: Chain, log=print) -> None:
    log(f"{c.id}  [{c.kind}] {c.name}  score {c.score}  {len(c.steps)} steps{'  (falling)' if c.data.get('falling') else ''}")
    for s in c.steps:
        r = w.lib.records[w.rec(s.track)]
        log(f"    {r['year'] or '':>4}  “{w.title(s.track)}”, {r['title']} ({r['artist']})  {s.clip['start']:.0f}–{s.clip['end']:.0f} s"
            + (f"  ← {s.why}" if s.why else ""))


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("find")
    r = sub.add_parser("run")
    r.add_argument("--budget", type=float, required=True, help="the most USD that the model calls of this run may cost")
    s = sub.add_parser("show")
    s.add_argument("path", nargs="?")
    a = ap.parse_args(argv)
    if a.cmd == "run":
        run(budget=a.budget)
        return
    conn = store.reader()
    w = World(conn)
    if a.cmd == "find":
        todo = plan(conn, w)
        for c in todo["new"]:
            _print(w, c)
        for p, steps in todo["grown"]:
            print(f"{p['id']} would grow from {len(p['steps'])} to {len(steps)} steps")
        print(f"{len(todo['new'])} new chains, {len(todo['grown'])} stored paths would grow")
        return
    for pid, p in stored(conn).items():
        if a.path and pid != a.path:
            continue
        print(f"{pid}  “{p['title']}”  changed {p['changed_at']}")
        for st in p["steps"]:
            print(f"    “{w.title(st.track)}”  {st.clip['start']:.0f}–{st.clip['end']:.0f} s  {st.why}")


if __name__ == "__main__":
    main()
