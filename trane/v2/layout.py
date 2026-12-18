"""The map of the records (trane-a98): a place for every record, computed by code at build time.

Two connected records sit near each other; the stronger the connection, the nearer. No axis means anything
(pre-brief q2 A: "Free. The connections alone place the records"). The build stores the places in the bundle
(`map.json`), so the map is the same on every visit. An ingest moves it, as little as possible: the layout starts
from the old places.

The method is stress majorization (SMACOF) over the lengths of the paths between records. It has no random part:
the same records and connections give the same map.

- `place(records, pairs, old)` returns `{record id: [x, y]}`. Both axes have one scale; the longer side runs from 0
  to 1 (x, on a map laid out from nothing). The app stretches each axis to its box.
- A group of records with no connection to the largest group sits at the rim of that group. A record with no
  connection at all is a group of one; the layout pulls it toward the records of its years, so it has a place.
- With `old` places (the map of the bundle before this build), the layout starts from them, and the result is
  turned back onto them. Without, it starts from a place that each record id gives, and the map is turned so that
  its long side is horizontal and the early records are on the left.
"""

import hashlib
import math

import numpy as np

# The page is wider than high (a phone shows the map turned): the layout aims at this box.
ASPECT = 0.62
# Two points are at least this far apart, as a share of the long side: a cover never hides another.
LEAST = 0.05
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


def _spread(x: np.ndarray, least: float) -> np.ndarray:
    """Push apart the points that sit on each other, in the order of the records."""
    pts = [[float(a), float(b)] for a, b in x]            # plain floats: the loop is long for numpy scalars
    for _ in range(300):
        moved = False
        for i in range(len(pts)):
            for j in range(i + 1, len(pts)):
                dx, dy = pts[j][0] - pts[i][0], pts[j][1] - pts[i][1]
                dist = math.hypot(dx, dy)
                if dist < least - 1e-9:
                    moved = True
                    ux, uy = (dx / dist, dy / dist) if dist > 1e-9 else (0.6, 0.8)
                    push = (least - dist) / 2
                    pts[i][0] -= ux * push
                    pts[i][1] -= uy * push
                    pts[j][0] += ux * push
                    pts[j][1] += uy * push
        if not moved:
            break
    return np.array(pts)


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

    # Spread in the box of the page, then back: the stored places keep one scale on both axes.
    lo, span = x.min(axis=0), np.ptp(x, axis=0)
    span = np.where(span > 0, span, 1.0)
    box = np.array([1.0, ASPECT])
    fitted = _spread((x - lo) / span * box, LEAST)
    x = fitted / box * span + lo
    lo, span = x.min(axis=0), float(np.ptp(x, axis=0).max()) or 1.0
    x = (x - lo) / span
    return {rid: [round(float(x[i, 0]), 4), round(float(x[i, 1]), 4)] for i, rid in enumerate(ids)}
