"""The measured features in the store of the new version (trane-a87).

The evidence stages `features`, `hearing` and `embed` write one JSON per track under data/evidence/. This module
copies them into the `features` table, where the connection engine (`trane-a91`) reads them.

    uv run python -m trane.v2.features load [<record> ...]      # the stage files into the table
    uv run python -m trane.v2.features spread [<record> ...]    # the spread of each record, printed

One row per measure of a track: `name`, `value`, `data` (JSON: the curve, the count, the source, and `absent`
with its reason when the value cannot be measured) and `method`. A value that cannot be measured is NULL, never
zero. More rows:
  lead_share.<instrument>   the share of the track that the instrument leads (from the section map)
  sections                  the section map of the hearing model, whole, in `data`
  embed.<part>              the embedding of the mix or of a family of stems, in `data.vector`

A load updates the row of a track and a name in place, so `feature:<id>` references stay good. It never deletes:
a row whose measure left the stage stays until an action removes it, and `load` lists such rows.

A record keeps the spread of its tracks, not only a mean: `spread()` gives, per measure, the mean, the lowest and
the highest track, and the standard deviation. *A Love Supreme* has four unlike movements.
"""

import argparse
import json
import statistics

from trane.evidence import core
from trane.v2 import store

HEARING_METHOD = "hearing@{version}: {hearer} at {effort} reasoning, prompt {prompt}, no title"
EMBED_METHOD = "embed@{version}: {model} ({hub}), the mean over windows that sound"


def rows_of(track_dir) -> list[dict]:
    """The rows of one track, from its stage files: [{name, value, data, method}]."""
    def get(name):
        p = track_dir / f"{name}.json"
        return json.loads(p.read_text()) if p.exists() else None
    out = []
    feats, hear, emb = get("features"), get("hearing"), get("embed")
    for name, m in ((feats or {}).get("measures") or {}).items():
        data = {k: v for k, v in m.items() if k not in ("value", "method")}
        out.append({"name": name, "value": m.get("value"), "data": data, "method": m["method"]})
        if name == "lead_share":
            for who, share in (m.get("shares") or {}).items():
                out.append({"name": f"lead_share.{who}", "value": share, "data": {"source": m.get("source")}, "method": m["method"]})
    if hear:
        out.append({"name": "sections", "value": None, "data": {k: hear[k] for k in ("sections", "instruments", "duration") if k in hear},
                    "method": HEARING_METHOD.format(version=core.STAGES["hearing"].version, **hear)})
    if emb:
        for part, v in emb["parts"].items():
            data = v if v.get("vector") else {"absent": "the part is silent on the whole track", "windows": 0, "of": v.get("of")}
            out.append({"name": f"embed.{part}", "value": None, "data": data,
                        "method": EMBED_METHOD.format(version=core.STAGES["embed"].version, model=emb["model"], hub=emb.get("hub", ""))})
    return out


def load(records: list[str] | None = None, log=print) -> dict:
    """Copy the stage files of every track of the store (or of the records named) into the table."""
    from trane.evidence import stages  # noqa: F401  (registers the stages: their versions go into `method`)

    counts = {"tracks": 0, "rows": 0, "new": 0, "left": []}
    with store.writer() as conn:
        tracks = [r["id"] for r in conn.execute("SELECT id, record FROM tracks ORDER BY id") if not records or r["record"] in records]
        for tid in tracks:
            rows = rows_of(core.EVIDENCE / tid)
            if not rows:
                continue
            counts["tracks"] += 1
            have = {r["name"]: r["id"] for r in conn.execute("SELECT id, name FROM features WHERE track = ?", (tid,))}
            for r in rows:
                args = (r["value"], json.dumps(r["data"], separators=(",", ":"), ensure_ascii=False), r["method"])
                if r["name"] in have:
                    conn.execute("UPDATE features SET value = ?, data = ?, method = ?, computed_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') "
                                 "WHERE id = ?", (*args, have[r["name"]]))
                else:
                    conn.execute("INSERT INTO features (track, name, value, data, method) VALUES (?, ?, ?, ?, ?)", (tid, r["name"], *args))
                    counts["new"] += 1
                counts["rows"] += 1
            counts["left"] += [f"{tid}: {n}" for n in sorted(set(have) - {r["name"] for r in rows})]
    log(f"{counts['tracks']} tracks, {counts['rows']} rows ({counts['new']} new)")
    for line in counts["left"][:20]:
        log(f"  left in the table, no longer in the stage files: {line}")
    return counts


def spread(conn, record: str) -> dict:
    """Per measure with a number: {n, of, mean, sd, low: [track, value], high: [track, value]} over the tracks
    of the record. `of` counts every track of the record; `n` the ones where the measure has a value."""
    of = conn.execute("SELECT count(*) FROM tracks WHERE record = ?", (record,)).fetchone()[0]
    by = {}
    for r in conn.execute("SELECT f.track, f.name, f.value FROM features f JOIN tracks t ON t.id = f.track "
                          "WHERE t.record = ? AND f.value IS NOT NULL ORDER BY f.name, f.track", (record,)):
        by.setdefault(r["name"], []).append((r["track"], r["value"]))
    out = {}
    for name, vals in by.items():
        xs = [v for _, v in vals]
        low, high = min(vals, key=lambda x: x[1]), max(vals, key=lambda x: x[1])
        out[name] = {"n": len(xs), "of": of, "mean": round(statistics.fmean(xs), 3), "sd": round(statistics.pstdev(xs), 3),
                     "low": [low[0], round(low[1], 3)], "high": [high[0], round(high[1], 3)]}
    return out


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("load", "spread"))
    ap.add_argument("records", nargs="*")
    a = ap.parse_args(argv)
    if a.cmd == "load":
        load(a.records or None)
        return
    conn = store.reader()
    for (rid,) in conn.execute("SELECT id FROM records ORDER BY recorded_on, id").fetchall():
        if a.records and rid not in a.records:
            continue
        print(rid)
        for name, s in spread(conn, rid).items():
            if not name.startswith(("lead_share.", "embed.")):
                print(f"  {name:16s} {s['n']:2d} of {s['of']:2d}  mean {s['mean']:7.3f}  sd {s['sd']:6.3f}  low {s['low'][1]:7.3f} {s['low'][0].split('/')[1][:24]:24s} "
                      f"high {s['high'][1]:7.3f} {s['high'][0].split('/')[1][:24]}")


if __name__ == "__main__":
    main()
