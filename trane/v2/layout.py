"""The map of the records (trane-a98): a place for every record, computed by code at build time.

Two connected records sit near each other; the stronger the connection, the nearer. No axis means anything
(pre-brief q2 A: "Free. The connections alone place the records"). The build stores the places in the bundle
(`map.json`), so the map is the same on every visit. An ingest moves it, as little as possible: the layout starts
from the old places.

The method is stress majorization (SMACOF) over the lengths of the paths between records. It has no random part:
the same records and connections give the same map.

- `place(records, pairs, old)` returns `{record id: [x, y]}`. Both axes have one scale; the longer side runs from 0
  to 1 (x, on a map laid out from nothing). These places are the seed of the next build, not what the app draws.
- `arrange(records, places)` turns the places into the arrangements of the board (trane-a109). On the board a
  record is a card, and the app computes no layout: every arrangement gives each card its place in the px of the
  board at zoom 1, and no two cards of one arrangement stand nearer than a card with its air.
- A group of records with no connection to the largest group sits at the rim of that group. A record with no
  connection at all is a group of one; the layout pulls it toward the records of its years, so it has a place.
- With `old` places (the map of the bundle before this build), the layout starts from them, and the result is
  turned back onto them. Without, it starts from a place that each record id gives, and the map is turned so that
  its long side is horizontal and the early records are on the left.
"""

import hashlib
import math

import numpy as np

# The card of a record on the board, in px at zoom 1: a square cover of CARD_W and a plate under it. AIR_X and AIR_Y:
# the room two cards keep between them. The app draws the card at this size (`map.json` carries it).
CARD_W, CARD_H = 160, 224
AIR_X, AIR_Y = 96, 84
# The board is this many times wider than high, and holds this many times the room its cards need.
WIDE, ROOM = 2.07, 1.5
# By year: the width of the column of a year with a record, and of a year with none; the air sideways there.
YEAR_W, EMPTY_W, YEAR_AIR = 212, 44, 30
# By year, a card keeps its height on the board, by this share: the columns stay short.
YEAR_Y = 0.5
# The length of a connection of strength s is 1 / (SOFT + s): a weak one is long, and none is endless.
SOFT = 0.35
# Two records with no path between them: this far, as a multiple of the longest path, with this share of a
# connected pair's weight. Records made within YEARS of each other are wanted a little nearer.
FAR, LOOSE, YEARS = 1.25, 0.12, 12.0
# How far a small group stands from the rim of the largest one, as a share of the median distance.
GAP = 0.35
ROUNDS = 400
STILL = 1e-7


def when(recorded_on: str | None, year: int | None) -> float:
    """A first session date as a year with a fraction; a record with no date sits in 1960."""
    if recorded_on:
        try:
            y, m, d = (int(x) for x in recorded_on.split("-"))
            return y + (m - 1) / 12 + (d - 1) / 365
        except ValueError:
            pass
    return float(year or 1960)


def _paths(length: np.ndarray) -> np.ndarray:
    """The shortest path between every two records (Floyd and Warshall); `inf` where there is none."""
    d = np.where(length > 0, length, np.inf)
    np.fill_diagonal(d, 0)
    for k in range(len(d)):
        d = np.minimum(d, d[:, k, None] + d[None, k, :])
    return d


def _wanted(n: int, pairs: list, dates: list) -> tuple[np.ndarray, np.ndarray]:
    """The wanted distance of every two records, and the weight of that wish."""
    length = np.zeros((n, n))
    for a, b, strength in pairs:
        length[a, b] = length[b, a] = 1.0 / (SOFT + max(strength, 0.0))
    d = _paths(length)
    joined = np.isfinite(d)
    longest = d[joined].max() if n > 1 and d[joined].max() > 0 else 1.0
    t = np.array(dates, dtype=float)
    gap = np.minimum(np.abs(t[:, None] - t[None, :]), YEARS) / YEARS
    d = np.where(joined, d, longest * FAR * (0.55 + 0.45 * gap))
    np.fill_diagonal(d, 0)
    with np.errstate(divide="ignore"):
        weight = np.where(d > 0, d ** -2.0, 0.0) * np.where(joined, 1.0, LOOSE)
    np.fill_diagonal(weight, 0)
    return d, weight


def _smacof(d: np.ndarray, weight: np.ndarray, x: np.ndarray) -> np.ndarray:
    v = -weight.copy()
    np.fill_diagonal(v, weight.sum(axis=1))
    vinv = np.linalg.pinv(v)
    last = None
    for _ in range(ROUNDS):
        delta = x[:, None, :] - x[None, :, :]
        dist = np.sqrt((delta ** 2).sum(-1))
        stress = float((weight * (dist - d) ** 2).sum())
        if last is not None and abs(last - stress) <= STILL * max(last, 1e-12):
            break
        last = stress
        np.fill_diagonal(dist, 1.0)
        b = -weight * d / np.maximum(dist, 1e-9)
        np.fill_diagonal(b, 0)
        np.fill_diagonal(b, -b.sum(axis=1))
        x = vinv @ (b @ x)
    return x


def _from_id(record_id: str) -> list:
    h = hashlib.sha1(record_id.encode()).digest()
    return [(h[0] * 256 + h[1]) / 65535 - 0.5, (h[2] * 256 + h[3]) / 65535 - 0.5]


def _groups(n: int, pairs: list) -> list:
    """The groups of records that connections join, the largest first, then by their first record."""
    near = {i: set() for i in range(n)}
    for a, b, _ in pairs:
        near[a].add(b)
        near[b].add(a)
    seen, out = set(), []
    for i in range(n):
        if i in seen:
            continue
        group, todo = [], [i]
        seen.add(i)
        while todo:
            k = todo.pop()
            group.append(k)
            for m in sorted(near[k] - seen):
                seen.add(m)
                todo.append(m)
        out.append(sorted(group))
    return sorted(out, key=lambda g: (-len(g), g[0]))


def _rim(x: np.ndarray, groups: list, gap: float) -> np.ndarray:
    """Bring every small group to the rim of the largest one, in the direction where the layout put it."""
    x = x.copy()
    main = groups[0]
    centre = x[main].mean(axis=0)
    for g in groups[1:]:
        c = x[g].mean(axis=0)
        way = c - centre
        norm = float(np.hypot(*way))
        way = way / norm if norm > 1e-9 else np.array([1.0, 0.0])
        reach = float(((x[main] - centre) @ way).max())
        own = float(np.hypot(*(x[g] - c).T).max())
        x[g] += centre + way * (reach + own + gap) - c
    return x


def _orient(x: np.ndarray, dates: list) -> np.ndarray:
    """The long side horizontal, the early records on the left and at the top."""
    x = x - x.mean(axis=0)
    _, _, vt = np.linalg.svd(x, full_matrices=False)
    x = x @ vt.T
    t = np.array(dates, dtype=float)
    if t.std() > 0:
        for axis in (0, 1):
            if x[:, axis].std() > 0 and np.corrcoef(x[:, axis], t)[0, 1] < 0:
                x[:, axis] *= -1
    return x


def _onto(x: np.ndarray, old: np.ndarray, known: list) -> np.ndarray:
    """Turn and move `x` so that the records that had a place sit as near to it as a rigid move allows."""
    if len(known) < 3:
        return x
    a, b = x[known], old[known]
    ca, cb = a.mean(axis=0), b.mean(axis=0)
    u, _, vt = np.linalg.svd((a - ca).T @ (b - cb))
    return (x - ca) @ (u @ vt) + cb


def place(records: list, pairs: list, old: dict | None = None) -> dict:
    """`records`: `[{id, recorded_on, year}]`. `pairs`: `[(id, id, strength)]`, one per connected pair of records.
    `old`: the places of an earlier map, `{id: [x, y]}`. Returns `{id: [x, y]}`, rounded to 4 places."""
    records = sorted(records, key=lambda r: r["id"])          # the order of the input must not move the map
    ids = [r["id"] for r in records]
    n = len(ids)
    if n == 0:
        return {}
    if n == 1:
        return {ids[0]: [0.5, 0.0]}
    at = {rid: i for i, rid in enumerate(ids)}
    dates = [when(r.get("recorded_on"), r.get("year")) for r in records]
    edges = sorted({(min(at[a], at[b]), max(at[a], at[b])): s for a, b, s in pairs if a in at and b in at and a != b}.items())
    edges = [(a, b, s) for (a, b), s in edges]
    d, weight = _wanted(n, edges, dates)

    known = [i for i, rid in enumerate(ids) if old and rid in old]
    warm = len(known) >= max(3, n // 2)
    if warm:
        start = np.zeros((n, 2))
        was = np.array([old[ids[i]] for i in known], dtype=float)
        start[known] = was
        near = {i: [] for i in range(n)}
        for a, b, _ in edges:
            near[a].append(b)
            near[b].append(a)
        size = float(np.ptp(was, axis=0).max()) or 1.0
        for i in range(n):
            if i in known:
                continue
            friends = [k for k in near[i] if k in set(known)]
            base = start[friends].mean(axis=0) if friends else was.mean(axis=0) + np.array(_from_id(ids[i])) * size
            start[i] = base + np.array(_from_id(ids[i])) * size * 0.05
        # The old places have the scale of the page, not of the wanted distances: the best scale first.
        delta = start[:, None, :] - start[None, :, :]
        dist = np.sqrt((delta ** 2).sum(-1))
        scale = float((weight * d * dist).sum() / max((weight * dist ** 2).sum(), 1e-12))
        start = start * scale
    else:
        start = np.array([_from_id(rid) for rid in ids])

    x = _smacof(d, weight, start)
    x = _rim(x, _groups(n, edges), GAP * float(np.median(d[d > 0])))
    if warm:
        x = _onto(x, start, known)
    else:
        x = _orient(x, dates)

    lo, span = x.min(axis=0), float(np.ptp(x, axis=0).max()) or 1.0
    x = (x - lo) / span
    return {rid: [round(float(x[i, 0]), 4), round(float(x[i, 1]), 4)] for i, rid in enumerate(ids)}


def _relax(pts: list, air_x: float, only_y: bool = False) -> list:
    """Push the cards apart until each two keep their air. `pts`: `[[x, y], ...]`, changed in place. Two cards that
    stand too near move apart along the side that needs the least; with `only_y`, always up and down. The order of
    the cards decides who moves first, so the same cards in the same order give the same places."""
    mx, my = CARD_W + air_x, CARD_H + AIR_Y
    for _ in range(600):
        moved = False
        for i in range(len(pts)):
            for j in range(i + 1, len(pts)):
                dx, dy = pts[j][0] - pts[i][0], pts[j][1] - pts[i][1]
                ox, oy = mx - abs(dx), my - abs(dy)
                if ox <= 0.5 or oy <= 0.5:
                    continue
                moved = True
                if only_y or oy / my < ox / mx:
                    push = (1 if dy >= 0 else -1) * oy * 0.52
                    pts[i][1] -= push
                    pts[j][1] += push
                else:
                    push = (1 if dx >= 0 else -1) * ox * 0.52
                    pts[i][0] -= push
                    pts[j][0] += push
        if not moved:
            break
    return pts


def _year(r: dict) -> int:
    return int(r["year"]) if r.get("year") else int(when(r.get("recorded_on"), None))


def arrange(records: list, places: dict) -> dict:
    """The arrangements of the board, from the places of `place`. Returns
    `{"card": {"w", "h"}, "places": {"wide": {id: [x, y]}, "tall": {...}, "years": {...}}, "years": [...]}`.

    - `wide`: the constellation on a wide window. The long side of the map runs sideways.
    - `tall`: the constellation on a phone. The long side runs down.
    - `years`: one column per year, from the first year with a record to the last. A card keeps the order it has
      up and down on the wide board. `years` lists the columns, `{year, x, w, has}`: `x` is the middle of the
      column, and a year with no record is narrow.

    Every place is the middle of a card, in px of the board at zoom 1, rounded to one place."""
    records = sorted((r for r in records if r["id"] in places), key=lambda r: r["id"])
    ids = [r["id"] for r in records]
    out = {"card": {"w": CARD_W, "h": CARD_H}, "places": {"wide": {}, "tall": {}, "years": {}}, "years": []}
    if not ids:
        return out
    right, top = max(places[i][0] for i in ids) or 1.0, max(places[i][1] for i in ids) or 1.0
    long = math.sqrt(len(ids) * (CARD_W + AIR_X) * (CARD_H + AIR_Y) * ROOM * WIDE)
    short = long / WIDE
    done = lambda pts: {i: [round(p[0], 1), round(p[1], 1)] for i, p in zip(ids, pts)}   # noqa: E731
    wide = _relax([[places[i][0] / right * long, places[i][1] / top * short] for i in ids], AIR_X)
    out["places"]["wide"] = done(wide)
    out["places"]["tall"] = done(_relax([[places[i][1] / top * short, places[i][0] / right * long] for i in ids], AIR_X))

    year = {r["id"]: _year(r) for r in records}
    has = set(year.values())
    column, edge = {}, 0.0
    for y in range(min(has), max(has) + 1):
        w = YEAR_W if y in has else EMPTY_W
        column[y] = edge + w / 2
        out["years"].append({"year": y, "x": round(edge + w / 2, 1), "w": w, "has": y in has})
        edge += w
    # The cards of one column in the order of their height on the wide board; a column never touches the next.
    order = sorted(range(len(ids)), key=lambda k: (column[year[ids[k]]], wide[k][1], ids[k]))
    pts = _relax([[column[year[ids[k]]], wide[k][1] * YEAR_Y] for k in order], YEAR_AIR, only_y=True)
    out["places"]["years"] = {ids[k]: [round(p[0], 1), round(p[1], 1)] for k, p in zip(order, pts)}
    return out
