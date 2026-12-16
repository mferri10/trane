"""What do the nearest neighbours of an embedding follow: the year, the line-up or the player? (trane-a87)

Run from the repo root with the app's venv:
    uv run python bench/embed_score.py [tag ...]
A tag is a folder of data/bench/embed/: `mert`, `muq`, `clap` (the mix of each library track), or
`<model>@<separator>` (one vector per family of stems). candidates/embed.py makes them.
Writes data/bench/embed_scores.json and prints one block per tag and part.

An embedding is a list of numbers that a neural network computes from audio. Two tracks with close lists sound
alike to that network. Nobody knows what "alike" means inside jazz, so the bench asks what the closeness follows.
The facts come from the store of the new version: the recording year of the record, the players of the track
(its credits) and its instruments.

Per part (the mix, or a family of stems), with the mean vector of the library taken off and the cosine as the
closeness:
  nearest neighbour of each track among the tracks of the other records, against chance (the mean over every
  track of the other records):
    same_artist    the neighbour's record has the same artist
    shared_player  the neighbour shares a player with the track
    lineup         the overlap of the two instrument lists (Jaccard, 0 to 1)
    year_gap       the years between the two records (the median)
  between records (the mean vector of the tracks of each), over every pair of records: the rank correlation of the
  distance with
    years          the years between them
    lineup         one minus the overlap of their instrument lists
    no_player      1 when they share no player, else 0
  and `explained`: the share of the variance of the distance ranks that each fact explains alone, and all three
  together (a linear fit on ranks).
  inside_record: how often the nearest neighbour of a track, among all other tracks, is on its own record.
"""

import json
import re
import sys
from pathlib import Path

import numpy as np
from scipy.stats import rankdata, spearmanr

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "bench")]

from common import DATA, write_json  # noqa: E402

from trane.evidence import hearing  # noqa: E402
from trane.v2 import store  # noqa: E402

EMBED = DATA / "embed"


def facts() -> dict:
    """track id -> {record, artist, year, players (person tags), instruments (names)}."""
    conn = store.reader()
    recs = {r["id"]: dict(r) for r in conn.execute("SELECT id, artist, year FROM records")}
    staff = hearing.NOT_INSTRUMENTS
    out = {}
    for t in conn.execute("SELECT id, record FROM tracks"):
        on_track, on_record = set(), set()
        for c in conn.execute("SELECT tag, role, track FROM credits WHERE record = ? AND (track IS NULL OR track = ?)", (t["record"], t["id"])):
            if not (c["role"] or "").strip().lower().startswith(staff):
                (on_record if c["track"] is None else on_track).add(c["tag"])
        players = on_track if len(on_track) >= 3 else on_track | on_record
        inst = {re.sub(r"^\d+ × ", "", x.strip()) for x in hearing.track_instruments(conn, t["id"]).split(",")}
        out[t["id"]] = {"record": t["record"], "artist": recs[t["record"]]["artist"], "year": recs[t["record"]]["year"],
                        "players": players, "instruments": inst - {"not known"}}
    return out


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


def load(tag: str) -> dict[str, dict[str, np.ndarray]]:
    """part -> {track id: vector}."""
    out = {}
    for p in sorted((EMBED / tag).glob("*/*.json")):
        tid = f"{p.parent.name}/{p.stem}"
        for part, v in json.loads(p.read_text())["parts"].items():
            if v.get("vector"):
                out.setdefault(part, {})[tid] = np.array(v["vector"], dtype=np.float32)
    return out


def unit(m: np.ndarray) -> np.ndarray:
    return m / (np.linalg.norm(m, axis=1, keepdims=True) + 1e-9)


def r2(y: np.ndarray, xs: list[np.ndarray]) -> float:
    a = np.c_[np.ones(len(y)), *xs]
    res = y - a @ np.linalg.lstsq(a, y, rcond=None)[0]
    return float(1 - res.var() / y.var())


def score_part(vecs: dict[str, np.ndarray], f: dict) -> dict:
    ids = [i for i in vecs if i in f]
    m = np.stack([vecs[i] for i in ids])
    m = unit(m - m.mean(axis=0))
    sim = m @ m.T
    np.fill_diagonal(sim, -2)
    rec = np.array([f[i]["record"] for i in ids])
    year = np.array([f[i]["year"] or 0 for i in ids], dtype=float)
    inside = float(np.mean(rec[sim.argmax(axis=1)] == rec))
    rows, chance = [], []
    for k, i in enumerate(ids):
        others = np.where(rec != rec[k])[0]
        j = others[sim[k, others].argmax()]
        pair = lambda o: (f[i]["artist"] == f[ids[o]]["artist"], bool(f[i]["players"] & f[ids[o]]["players"]),  # noqa: E731
                          jaccard(f[i]["instruments"], f[ids[o]]["instruments"]), abs(year[k] - year[o]))
        rows.append(pair(j))
        chance.append(np.mean([pair(o) for o in others], axis=0))
    rows, chance = np.array(rows, dtype=float), np.array(chance)
    nn = {"same_artist": [rows[:, 0].mean(), chance[:, 0].mean()], "shared_player": [rows[:, 1].mean(), chance[:, 1].mean()],
          "lineup": [rows[:, 2].mean(), chance[:, 2].mean()], "year_gap": [float(np.median(rows[:, 3])), float(np.median(chance[:, 3]))]}
    # between records
    recs = sorted(set(rec))
    cent = unit(np.stack([m[rec == r].mean(axis=0) for r in recs]))
    first = {r: next(i for i in ids if f[i]["record"] == r) for r in recs}
    players = {r: set().union(*(f[i]["players"] for i in ids if f[i]["record"] == r)) for r in recs}
    insts = {r: set().union(*(f[i]["instruments"] for i in ids if f[i]["record"] == r)) for r in recs}
    d, dy, dl, dp = [], [], [], []
    for a in range(len(recs)):
        for b in range(a + 1, len(recs)):
            d.append(1 - float(cent[a] @ cent[b]))
            dy.append(abs((f[first[recs[a]]]["year"] or 0) - (f[first[recs[b]]]["year"] or 0)))
            dl.append(1 - jaccard(insts[recs[a]], insts[recs[b]]))
            dp.append(0.0 if players[recs[a]] & players[recs[b]] else 1.0)
    rk = [rankdata(x) for x in (d, dy, dl, dp)]
    between = {"years": float(spearmanr(d, dy)[0]), "lineup": float(spearmanr(d, dl)[0]), "no_player": float(spearmanr(d, dp)[0])}
    explained = {"years": r2(rk[0], [rk[1]]), "lineup": r2(rk[0], [rk[2]]), "no_player": r2(rk[0], [rk[3]]), "all": r2(rk[0], rk[1:])}
    rnd = lambda x: [round(float(v), 3) for v in x] if isinstance(x, (list, tuple)) else round(float(x), 3)  # noqa: E731
    return {"tracks": len(ids), "records": len(recs), "inside_record": round(inside, 3), "neighbour": {k: rnd(v) for k, v in nn.items()},
            "between_records": {k: rnd(v) for k, v in between.items()}, "explained": {k: rnd(v) for k, v in explained.items()}}


def main(tags) -> None:
    tags = tags or sorted(p.name for p in EMBED.iterdir() if p.is_dir())
    f, res = facts(), {}
    for tag in tags:
        for part, vecs in load(tag).items():
            if len(vecs) < 20:
                continue
            r = res.setdefault(tag, {})[part] = score_part(vecs, f)
            n, b, e = r["neighbour"], r["between_records"], r["explained"]
            print(f"\n{tag} / {part}: {r['tracks']} tracks of {r['records']} records; the neighbour is on the same record {r['inside_record']:.0%} of the time")
            print(f"  neighbour on another record (chance): same artist {n['same_artist'][0]:.2f} ({n['same_artist'][1]:.2f})  "
                  f"shared player {n['shared_player'][0]:.2f} ({n['shared_player'][1]:.2f})  line-up overlap {n['lineup'][0]:.2f} ({n['lineup'][1]:.2f})  "
                  f"years apart {n['year_gap'][0]:.0f} ({n['year_gap'][1]:.0f})")
            print(f"  between records, rank correlation of the distance with: years {b['years']:.2f}  line-up {b['lineup']:.2f}  no shared player {b['no_player']:.2f}")
            print(f"  variance of the distance ranks explained: years {e['years']:.0%}  line-up {e['lineup']:.0%}  no shared player {e['no_player']:.0%}  all three {e['all']:.0%}")
    write_json(DATA / "embed_scores.json", res)


if __name__ == "__main__":
    main(sys.argv[1:])
