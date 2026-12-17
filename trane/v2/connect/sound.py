"""The sound layer: what the `features` stage measured on the two tracks, or on the tracks of the two records.

Only a measure that met a truth makes a factor (`settings.MEASURES`, the lead shares and the embeddings).

**A measure.** Each track has a place in the library for each measure: the share of the tracks with a lower
value. A place in the lowest or the highest fifth is a *tail*; the *depth* runs from 0 at the edge of the tail to
1 at the end. A value in the middle makes no factor: two tracks with a usual tempo share nothing worth a line.
  aligned       both tracks sit in the same tail: "both have almost no steady beat"
  oppositional  one sits in the low tail and one in the high tail: "a steady beat all through" against "almost none"
The strength is the smaller of the two depths. A value counts only when it is `NOISE_K` times its noise away
from the middle of the library, so "close" and "far" are wider than what a second encoding moves.
An absent value (NULL in the store) makes no factor, and its absence makes none. What the bass does is absent
too on a track with no bass: the stage stores 0 there, and "a bass that does not walk" would be false.

**A record** keeps the spread of its tracks: its depth is the mean of the depths of its tracks. Tracks in the
middle pull it to zero. A record sits in a tail only when half of its tracks do (`RECORD_SHARE`): else the line
"a bass that does not walk" would stand beside a middle track that walks. A record with tracks in both tails (more
than `RECORD_BOTH` of the larger side on the smaller side) has no depth: it goes both ways, and it makes no factor.

**A lead share** makes an aligned factor only: the same instrument leads most of both tracks.

**An embedding** makes an aligned factor only, and it has no words: each of the two is among the nearest `k`
of the other, on other records, for one part (horn, piano, drums, the mix).

Measures of one family (four bass measures) say one thing: the layer counts the strongest of a family.
The onset rates, the densities and the harmony rate follow the tempo (`TEMPO_ECHO`): beside a tempo factor in the
same direction they join its family, so "slow against fast" counts once and not five times.
"""

import collections
import json

import numpy as np

from trane.v2.connect import clips
from trane.v2.connect import settings as S
from trane.v2.connect.core import Library, factor, title

LAYER = "sound"


def places(values: np.ndarray) -> np.ndarray:
    """The place of each value among those present, from 0 to 1; equal values share the middle of their places."""
    out = np.full(len(values), np.nan)
    have = np.flatnonzero(~np.isnan(values))
    if len(have) == 0:
        return out
    v = values[have]
    order = np.argsort(v, kind="stable")
    ranks = np.empty(len(v))
    i = 0
    while i < len(v):
        j = i
        while j + 1 < len(v) and v[order[j + 1]] == v[order[i]]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2 + 0.5
        i = j + 1
    out[have] = ranks / len(v)
    return out


def depths(values: np.ndarray, noise: float, high_floor: float | None = None) -> np.ndarray:
    """The signed depth of each value in a tail: -1 (the lowest) to 0 (the middle three fifths) to 1 (the highest)."""
    q = places(values)
    d = np.zeros(len(values))
    low, high = q < S.TAIL, q > 1 - S.TAIL
    d[low] = -(S.TAIL - q[low]) / S.TAIL
    d[high] = (q[high] - (1 - S.TAIL)) / S.TAIL
    if np.any(~np.isnan(values)):
        middle = np.nanmedian(values)
        d[np.abs(values - middle) < S.NOISE_K * noise] = 0.0
    if high_floor is not None:
        d[(d > 0) & (values < high_floor)] = 0.0
    d[np.isnan(values)] = np.nan
    return d


def _pairs(d: np.ndarray, high_only: bool):
    """(aligned, oppositional) strength matrices of one measure from its depth vector. NaN counts as no depth."""
    z = np.nan_to_num(d)
    mag = np.minimum.outer(np.abs(z), np.abs(z))
    sign = np.sign(z)
    same = np.outer(sign, sign) > 0
    if high_only:
        same &= np.outer(sign > 0, sign > 0)
    return np.where(same, mag, 0.0), np.where(np.outer(sign, sign) < 0, mag, 0.0)


class Sound:
    def __init__(self, lib: Library):
        self.lib = lib
        self.items = {"track": sorted(lib.tracks), "record": sorted(lib.records)}
        self.index = {g: {x: i for i, x in enumerate(xs)} for g, xs in self.items.items()}
        self.record_ix = np.array([self.index["record"][lib.record_of(t)] for t in self.items["track"]])
        self.measures = self._measures()
        self.depth = {"track": {}, "record": {}}
        self.values = {}
        for name, m in self.measures.items():
            v = np.array([lib.values[name].get(t, (None, np.nan))[1] for t in self.items["track"]], dtype=float)
            if name in S.NEEDS_A_BASS and "bass_out" in lib.values:
                out = np.array([lib.values["bass_out"].get(t, (None, 0.0))[1] for t in self.items["track"]], dtype=float)
                v[out >= S.BASS_OUT_MAX] = np.nan   # no bass on the track: nothing to say about what the bass does
            self.values[name] = v
            d = depths(v, m["noise"], S.LEAD_MIN_SHARE if m["lead"] else None)
            if m["lead"]:
                d[d < 0] = 0.0
            self.depth["track"][name] = d
            self.depth["record"][name] = self._record_depth(d)
        self.embed = {g: self._embed(g) for g in ("track", "record")}
        self._clips: dict = {}
        self._scores: dict = {}
        self._tempos: dict = {}

    # ---------------------------------------------------------------- the measures

    def _measures(self) -> dict:
        out = {}
        for name, (family, noise, low, high, show) in S.MEASURES.items():
            if name in self.lib.values:
                out[name] = {"family": family, "noise": noise, "low": low, "high": high, "show": show, "lead": False,
                             "high_only": name in S.HIGH_ONLY}
        for name, rows in sorted(self.lib.values.items()):
            if not name.startswith("lead_share."):
                continue
            strong = [t for t, (_, v) in rows.items() if v >= S.LEAD_MIN_SHARE]
            if len(strong) >= S.LEAD_MIN_TRACKS and len({self.lib.record_of(t) for t in strong}) >= S.LEAD_MIN_RECORDS:
                who = name.split(".", 1)[1]
                high = "nobody leads for most of the track: the band plays as one" if who == "band" else f"the {who} leads most of the track"
                out[name] = {"family": "lead", "noise": S.LEAD_NOISE, "low": "", "high": high, "show": ("{:.2f}", "of the track"),
                             "lead": True, "high_only": True}
        return out

    def _record_depth(self, d: np.ndarray) -> np.ndarray:
        """The depth of each record: the mean depth of its tracks that have the measure; NaN with too few of them."""
        out = np.full(len(self.items["record"]), np.nan)
        for r in range(len(out)):
            mine = d[self.record_ix == r]
            have = mine[~np.isnan(mine)]
            if len(mine) and len(have) >= max(1, S.RECORD_COVER * len(mine)):
                low, high = int((have < 0).sum()), int((have > 0).sum())
                both = min(low, high) > S.RECORD_BOTH * max(low, high)   # tracks in both tails: the record goes both ways
                most = max(low, high) >= S.RECORD_SHARE * len(have)      # one track in a tail does not speak for the record
                m = float(have.mean())
                out[r] = m if abs(m) >= S.RECORD_MIN and most and not both else 0.0
        return out

    # ---------------------------------------------------------------- the embeddings

    def _embed(self, grain: str) -> dict:
        """part -> {cos, rank, ids}: the cosine between items, and the place of each among the other's neighbours
        on other records (1: the nearest). An item with no vector has no neighbours."""
        out = {}
        tracks = self.items["track"]
        for part in S.EMBED_PARTS:
            vecs, ids = {}, {}
            for r in self.lib.conn.execute("SELECT id, track, data FROM features WHERE name = ?", (f"embed.{part}",)):
                v = (json.loads(r["data"]) if r["data"] else {}).get("vector")
                if v and r["track"] in self.index["track"]:
                    vecs[r["track"]], ids[r["track"]] = np.asarray(v, dtype=float), r["id"]
            if len(vecs) < 3:
                continue
            mean = np.mean(list(vecs.values()), axis=0)
            unit = {t: (v - mean) / (np.linalg.norm(v - mean) or 1.0) for t, v in vecs.items()}
            if grain == "track":
                names, rec = tracks, self.record_ix
                M = np.array([unit.get(t, np.full(len(mean), np.nan)) for t in tracks])
                fid = {t: [ids[t]] for t in ids}
            else:
                names, rows, fid = self.items["record"], [], {}
                for rid in names:
                    mine = [t for t in self.lib.by_record[rid] if t in unit]
                    if len(mine) >= max(1, S.RECORD_COVER * len(self.lib.by_record[rid])):
                        v = np.mean([unit[t] for t in mine], axis=0)
                        rows.append(v / (np.linalg.norm(v) or 1.0))
                        fid[rid] = [ids[t] for t in mine[:3]]
                    else:
                        rows.append(np.full(len(mean), np.nan))
                M, rec = np.array(rows), np.arange(len(names))
            have = ~np.isnan(M).any(axis=1)
            cos = np.full((len(names), len(names)), -np.inf)
            cos[np.ix_(have, have)] = np.nan_to_num(M[have]) @ np.nan_to_num(M[have]).T
            cos[rec[:, None] == rec[None, :]] = -np.inf
            order = np.argsort(-cos, axis=1, kind="stable")
            rank = np.empty_like(order)
            rank[np.arange(len(names))[:, None], order] = np.arange(1, len(names) + 1)[None, :]
            rank = np.where(np.isfinite(cos), rank, 10 ** 9)
            out[part] = {"cos": cos, "rank": rank, "ids": fid}
        return out

    def _embed_strength(self, grain: str, part: str) -> np.ndarray:
        e, k = self.embed[grain][part], S.EMBED_K[grain]
        worst = np.maximum(e["rank"], e["rank"].T)
        return np.where(worst <= k, S.EMBED * (1 - (worst - 1) / k), 0.0)

    # ---------------------------------------------------------------- scores of every pair

    def scores(self, grain: str) -> tuple:
        """(aligned, oppositional): the score of the layer for every pair, as matrices over `items[grain]`."""
        if grain not in self._scores:
            n = len(self.items[grain])
            fam_al, fam_op = collections.defaultdict(lambda: np.zeros((n, n))), collections.defaultdict(lambda: np.zeros((n, n)))
            t_al, t_op = self._tempo(grain)
            for name, m in self.measures.items():
                al, op = _pairs(self.depth[grain][name], m["high_only"])
                if m["lead"]:
                    op[:] = 0.0
                if name in S.TEMPO_ECHO:   # with a tempo factor in the same direction, it says the tempo again
                    fam_al["tempo"] = np.maximum(fam_al["tempo"], np.where(t_al > 0, al, 0.0))
                    fam_op["tempo"] = np.maximum(fam_op["tempo"], np.where(t_op > 0, op, 0.0))
                    al, op = np.where(t_al > 0, 0.0, al), np.where(t_op > 0, 0.0, op)
                fam_al[m["family"]] = np.maximum(fam_al[m["family"]], al)
                fam_op[m["family"]] = np.maximum(fam_op[m["family"]], op)
            for part in self.embed[grain]:
                fam_al["embed"] = np.maximum(fam_al["embed"], self._embed_strength(grain, part))

            def total(fams):
                keep = np.ones((n, n))
                for fam, m in fams.items():
                    keep *= 1.0 - np.where(m >= S.FACTOR_MIN, m, 0.0) * S.FAMILY_WEIGHT.get(fam, 1.0)
                return 1.0 - keep

            al, op = total(fam_al), total(fam_op)
            rec = self.record_ix if grain == "track" else np.arange(n)
            same = rec[:, None] == rec[None, :]
            al[same], op[same] = 0.0, 0.0
            self._scores[grain] = (al, op)
        return self._scores[grain]

    def _tempo(self, grain: str) -> tuple:
        """(aligned, oppositional) strengths of the tempo factor for every pair; zeros with no tempo measure."""
        if grain not in self._tempos:
            n = len(self.items[grain])
            if "tempo" not in self.measures:
                self._tempos[grain] = (np.zeros((n, n)), np.zeros((n, n)))
            else:
                al, op = _pairs(self.depth[grain]["tempo"], self.measures["tempo"]["high_only"])
                self._tempos[grain] = (np.where(al >= S.FACTOR_MIN, al, 0.0), np.where(op >= S.FACTOR_MIN, op, 0.0))
        return self._tempos[grain]

    # ---------------------------------------------------------------- the factors of one pair

    def _clip(self, track: str, name: str, high: bool):
        key = (track, name, high)
        if key not in self._clips:
            self._clips[key] = clips.of_measure(self.lib, track, name, high)
        return self._clips[key]

    def _side(self, grain: str, item: str, name: str) -> dict:
        """What one side of a measure factor shows: its value, its place, and for a record the spread."""
        i = self.index[grain][item]
        d = float(self.depth[grain][name][i])
        if grain == "track":
            v = self.values[name]
            q = places(v)
            return {"value": round(float(v[i]), 3), "place": round(float(q[i]), 3), "depth": round(d, 3)}
        mine = [(t, self.values[name][self.index["track"][t]]) for t in self.lib.by_record[item]]
        have = [(t, float(v)) for t, v in mine if not np.isnan(v)]
        vals = sorted(v for _, v in have)
        return {"median": round(float(np.median(vals)), 3), "low": round(vals[0], 3), "high": round(vals[-1], 3), "tracks": len(have),
                "of": len(mine), "depth": round(d, 3)}

    def _evidence(self, grain: str, item: str, name: str) -> list:
        if grain == "track":
            return [f"feature:{self.lib.values[name][item][0]}"]
        d = self.depth["track"][name]
        mine = [(abs(float(d[self.index['track'][t]])), t) for t in self.lib.by_record[item]
                if t in self.lib.values[name] and not np.isnan(d[self.index['track'][t]])]
        return [f"feature:{self.lib.values[name][t][0]}" for _, t in sorted(mine, key=lambda x: (-x[0], x[1]))[:3]]

    def _numbers(self, m: dict, grain: str, sx: dict, sy: dict) -> str:
        if not m["show"]:
            return ""
        fmt, unit = m["show"]
        key = "value" if grain == "track" else "median"
        mid = "" if grain == "track" else "the middle track: "
        return f" ({mid}{fmt.format(sx[key])} and {fmt.format(sy[key])} {unit})"

    def pair(self, grain: str, x: str, y: str) -> list:
        """The sound factors between two tracks of two records, or between two records."""
        lib, out = self.lib, []
        i, j = self.index[grain][x], self.index[grain][y]
        t_al, t_op = self._tempo(grain)
        for name, m in self.measures.items():
            dx, dy = self.depth[grain][name][i], self.depth[grain][name][j]
            if np.isnan(dx) or np.isnan(dy) or dx == 0 or dy == 0:
                continue
            strength = float(min(abs(dx), abs(dy)))
            if strength < S.FACTOR_MIN:
                continue
            aligned = dx * dy > 0
            if aligned and m["high_only"] and dx < 0:
                continue
            if not aligned and m["lead"]:
                continue
            sx, sy = self._side(grain, x, name), self._side(grain, y, name)
            if aligned:
                words = m["high"] if dx > 0 else m["low"]
                line = (f"on both, {words}" if m["lead"] else f"both have {words}") + self._numbers(m, grain, sx, sy)
            else:
                wx, wy = (m["high"], m["low"]) if dx > 0 else (m["low"], m["high"])
                line = f"{title(lib, grain, x)} has {wx}; {title(lib, grain, y)} has {wy}" + self._numbers(m, grain, sx, sy)
            pick = (self._clip(x, name, dx > 0), self._clip(y, name, dy > 0)) if grain == "track" else None
            echo = name in S.TEMPO_ECHO and (t_al if aligned else t_op)[i, j] > 0
            out.append(factor(LAYER, grain, x, y, f"measure:{name}", strength, self._evidence(grain, x, name) + self._evidence(grain, y, name),
                              line, direction="aligned" if aligned else "oppositional", family="tempo" if echo else m["family"],
                              data={"measure": name, "tail": ("high" if dx > 0 else "low") if aligned else "apart"} | ({"echo": "tempo"} if echo else {}),
                              sides=(sx, sy), clips=pick if pick and all(pick) else None, audible=True))
        k = S.EMBED_K[grain]
        for part, e in self.embed[grain].items():
            strength = float(self._embed_strength(grain, part)[i, j])
            if strength < S.FACTOR_MIN:
                continue
            what = "the two sound alike as a whole" if part == "mix" else f"the {part} parts sound alike"
            out.append(factor(LAYER, grain, x, y, f"embed:{part}", strength, [f"feature:{f}" for f in e["ids"][x] + e["ids"][y]],
                              f"{what} to the embedding network: each is among the nearest {k} of the other",
                              family="embed", data={"part": part, "cosine": round(float(e["cos"][i, j]), 3)},
                              sides=(int(e["rank"][i, j]), int(e["rank"][j, i]))))
        return out

    def candidates(self, grain: str, least: float) -> list:
        """The pairs whose layer score reaches `least` in one direction: [(x, y)] with x < y."""
        al, op = self.scores(grain)
        names = self.items[grain]
        hit = np.argwhere(np.triu(np.maximum(al, op) >= least, k=1))
        return [(names[i], names[j]) for i, j in hit]


def factors(lib: Library, sound: Sound | None = None) -> list:
    """The sound factors between records. The factors between tracks come pair by pair (`Sound.pair`): the
    aggregate asks only for the pairs that can pass the floor."""
    sound = sound or Sound(lib)
    out = []
    for x, y in sound.candidates("record", S.FACTOR_MIN):
        out += sound.pair("record", x, y)
    return out
