"""What every layer of the connection engine shares: the factor, the library as the layers read it, small rules."""

import collections
import dataclasses
import json
import math

from trane.v2.connect import settings as S


@dataclasses.dataclass
class Factor:
    """One link between two records or two tracks on one layer. `a < b`, as the store wants it.

    `kind` says what makes it (`person:<slug>`, `measure:grid_share`, `work:<mbid>`): with the pair and the layer it is
    the key of the factor, so a factor keeps its id when the engine runs again. `family` groups factors that say the
    same thing twice (a date and an era; four bass measures): a layer counts the strongest of a family.
    """

    layer: str
    grain: str
    a: str
    b: str
    kind: str
    direction: str
    strength: float
    evidence: list
    line: str
    family: str = ""
    data: dict = dataclasses.field(default_factory=dict)
    clip_a: dict | None = None
    clip_b: dict | None = None
    audible: bool = False

    @property
    def pair(self) -> tuple:
        return (self.a, self.b)


def factor(layer: str, grain: str, x: str, y: str, kind: str, strength: float, evidence: list, line: str, *,
           direction: str = "aligned", family: str = "", data: dict | None = None, sides: tuple | None = None,
           clips: tuple | None = None, audible: bool = False) -> Factor:
    """A factor between `x` and `y` in any order. `sides` and `clips` are (of x, of y); they land on the right side."""
    swap = y < x
    a, b = (y, x) if swap else (x, y)
    data = dict(data or {})
    if sides:
        data["a"], data["b"] = (sides[1], sides[0]) if swap else sides
    ca, cb = ((clips[1], clips[0]) if swap else clips) if clips else (None, None)
    seen = list(dict.fromkeys(evidence))
    return Factor(layer, grain, a, b, kind, direction, round(min(1.0, max(0.0, strength)), 4), seen, line,
                  family or kind, data, ca, cb, audible)


def rarity(n: int, total: int) -> float:
    """How rare a thing is that `n` of `total` records have: 1 for two records, 0 when every record has it."""
    if total <= 2 or n <= 2:
        return 1.0
    return max(0.0, min(1.0, math.log(total / n) / math.log(total / 2)))


def noisy_or(xs) -> float:
    """The sum of strengths that stays under 1: two factors of 0.5 give 0.75."""
    p = 1.0
    for x in xs:
        p *= 1.0 - max(0.0, min(1.0, x))
    return 1.0 - p


def layer_score(factors: list, direction: str) -> float:
    """The score of one layer in one direction, from 0 to 1: the strongest factor of each family, summed under 1."""
    best: dict = {}
    for f in factors:
        if f.direction == direction:
            w = S.FAMILY_WEIGHT.get(f.family, 1.0)
            best[f.family] = max(best.get(f.family, 0.0), f.strength * w)
    return round(noisy_or(best.values()), 4)


def tune_alone(grain: str, layers: dict) -> bool:
    """True for a pair of records whose tune layer reaches `TUNE_ALONE`: a connection by itself (trane-a103).
    `layers` maps a layer to its scores, as a connection holds them."""
    return grain == "record" and (layers.get("tune") or {}).get("aligned", 0.0) >= S.TUNE_ALONE


def passes(grain: str, direction: str, value: float, layers: dict) -> bool:
    """True when a connection shows in one direction: its sum reaches the floor, or a strong tie on the tunes
    carries it (aligned only)."""
    return value >= S.FLOOR[grain][direction] or (direction == "aligned" and tune_alone(grain, layers))


def listing(names: list, most: int = 3) -> str:
    """“A, B and C”, or “A, B, C and 2 more”."""
    names = list(names)
    if len(names) > most:
        return ", ".join(names[:most]) + f" and {len(names) - most} more"
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def title(lib, grain: str, item: str) -> str:
    """How a line names a record or a track."""
    if grain == "record":
        return f"*{lib.records[item]['title']}*"
    return f"“{lib.tracks[item]['title']}”"


class Library:
    """The store as the layers read it: loaded once, read only."""

    def __init__(self, conn):
        self.conn = conn
        rows = lambda sql, *a: [dict(r) for r in conn.execute(sql, a)]  # noqa: E731
        self.records = {r["id"]: r for r in rows("SELECT * FROM records ORDER BY id")}
        self.tracks = {t["id"]: t for t in rows("SELECT * FROM tracks ORDER BY record, disc, position")}
        self.by_record = collections.defaultdict(list)
        for t in self.tracks.values():
            self.by_record[t["record"]].append(t["id"])
        self.tags = {t["id"]: t for t in rows("SELECT id, type, name, aliases, mbid FROM tags")}
        self.taggings = rows("SELECT * FROM taggings ORDER BY id")
        self.credits = rows("SELECT rowid, * FROM credits ORDER BY rowid")
        self.sources = {s["id"]: s for s in rows("SELECT id, kind, title, author, venue, year, stance FROM sources")}
        self.quotes = rows("SELECT * FROM quotes WHERE found = 1 ORDER BY id")
        self.works = collections.defaultdict(list)
        for w in rows("SELECT * FROM track_works ORDER BY track, mb_work"):
            self.works[w["track"]].append(w)
        self.writers = collections.defaultdict(list)   # work -> [{tag, role, fact}]
        for w in rows("SELECT * FROM work_credits ORDER BY mb_work, tag, role"):
            self.writers[w["mb_work"]].append(w)
        # features with a number: name -> {track: (feature id, value)}
        self.values = collections.defaultdict(dict)
        for f in rows("SELECT id, track, name, value FROM features WHERE value IS NOT NULL ORDER BY id"):
            self.values[f["name"]][f["track"]] = (f["id"], f["value"])

    @property
    def n(self) -> int:
        return len(self.records)

    def record_of(self, item: str) -> str:
        return item.split("/")[0]

    def feature(self, track: str, name: str) -> dict | None:
        """One feature row with its `data` parsed: {id, value, data}; None with no row."""
        r = self.conn.execute("SELECT id, value, data FROM features WHERE track = ? AND name = ?", (track, name)).fetchone()
        return {"id": r["id"], "value": r["value"], "data": json.loads(r["data"]) if r["data"] else {}} if r else None

    def tagged(self, type_: str, origin: str | None = None) -> dict:
        """tag id -> {record: [tagging ids]} for the tags of one type. A tagging whose quote refuses the name (`dissent`)
        puts no tag on a record."""
        out = collections.defaultdict(lambda: collections.defaultdict(list))
        for g in self.taggings:
            if self.tags[g["tag"]]["type"] == type_ and (origin is None or g["origin"] == origin) and not g.get("dissent"):
                out[g["tag"]][g["record"]].append(g["id"])
        return out
