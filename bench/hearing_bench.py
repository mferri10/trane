"""The section map of the hearing reader: its truth test and its repeat test (trane-a87).

Run from the repo root with the app's venv:
    TRANE_HEARING_BUDGET_USD=6 uv run python bench/hearing_bench.py hear [--version 2] [--sends 3] [track-id ...]
    uv run python bench/hearing_bench.py score [--version 2]
    uv run python bench/hearing_bench.py library            # the repeat test on the 16 long tracks of the writing bench

`hear` sends each whole track `--sends` times to the hearing reader, with the prompt of the `hearing` stage
(trane/evidence/hearing.py). The maps go to data/bench/hearing/<version>/<track>.<send>.json and every call
writes a line in data/bench/hearing/ledger.jsonl. No call starts once the ledger holds the budget.

Tracks: the nine whole tracks with truth of the reader bench (clips.py full: five dataset tracks, four
JazzSAMBA songs), and the four tracks with no truth (two free, two without a dataset), for the repeat test only.

`score` writes data/bench/hearing_scores.json:
  truth    who: the share of the time where the map names the true leader (a `theme` section is the head).
           who_fam: the same with every horn and the head as one family.
           chg_3s: the share of true changes of leader with a section start within 3 s; chg_err: the median miss.
           share_err: half the summed difference between the true share of each leader and the share in the map
           (0: the same shares; 1: nothing in common). This is the error of the `lead_share` measure.
  repeat   between two hearings of one track: leader: the share of the time with the same leader;
           bounds: the share of the leader changes of one hearing found within 3 s in the other;
           share_diff: the difference of the lead shares, as share_err; sections: the two counts.
  opening  how many sections start in the first two minutes, and how many true changes of leader lie there.
"""

import argparse
import itertools
import json
import sys
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "bench")]

import clips  # noqa: E402
from common import BENCH, DATA, MUSIC, load_truth, write_json  # noqa: E402
from listen_score import FAMILY, inst  # noqa: E402

from trane.ask import model  # noqa: E402
from trane.evidence import hearing  # noqa: E402
from trane.v2 import ledger as ledger_mod  # noqa: E402

OUT = DATA / "hearing"
LEDGER = OUT / "ledger.jsonl"
WJ = {"tp": "trumpet", "as": "alto saxophone", "ts": "tenor saxophone", "ss": "soprano saxophone", "bs": "baritone saxophone",
      "tb": "trombone", "cl": "clarinet", "p": "piano", "b": "bass", "dr": "drums", "g": "guitar", "vib": "vibraphone"}
NAMES = {"sax": "saxophone"}


def tracks() -> list[dict]:
    """id, audio (an mp3 or the source file), dur, instruments, truth (the clip truth, or None)."""
    import re

    cat = yaml.safe_load((BENCH / "tracks.yaml").read_text())
    by_id = {t["id"]: t for t in cat["tracks"] + cat["samba"] + cat.get("free", [])}
    out = []
    for c in clips.full_manifest():
        t, truth = by_id[c["track"]], clips.clip_truth(c["id"])
        if c["kind"] == "dataset":
            codes = re.findall(r"\((\w+)\)", load_truth(c["track"])["lineup_wjazzd"])
            names = [WJ[x] for x in codes if x in WJ]
        else:
            d = clips.SAMBA / "async" / "songs" / t["dir"] / "preferred"
            names = sorted({f.stem.replace("_left", "").replace("_right", "").replace("saxophone_", "") + (" saxophone" if "saxophone" in f.stem else "")
                            for f in d.glob("*.flac") if f.stem != "mixture" and ".derived" not in f.name})
        out.append({"id": c["track"], "audio": clips.CLIPS / f"{c['id']}.mp3", "dur": c["dur"], "truth": truth,
                    "instruments": hearing.instruments(names)})
    for t in [x for x in cat["tracks"] if x.get("no_truth")] + cat.get("free", []):
        import subprocess
        src = MUSIC / t["audio"]
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(src)],
                                   capture_output=True, text=True, check=True).stdout)
        out.append({"id": t["id"], "audio": src, "dur": dur, "truth": None,
                    "instruments": hearing.instruments([NAMES.get(x, x) for x in t["lineup"]])})
    return out


def hear(args) -> None:
    cap = hearing.budget()
    if cap <= 0:
        sys.exit("set TRANE_HEARING_BUDGET_USD: no budget, no call")
    for t in tracks():
        if args.ids and t["id"] not in args.ids:
            continue
        mp3 = None
        for send in range(args.sends):
            dest = OUT / args.version / f"{t['id']}.{send}.json"
            if dest.exists():
                continue
            mp3 = mp3 or hearing.mp3_bytes(t["audio"])
            try:
                m = hearing.hear(t["audio"], t["dur"], t["instruments"], ledger=LEDGER, cap=cap, key=f"{t['id']}.{send}",
                                 version=args.version, mp3=mp3)
            except hearing.BudgetSpent as e:
                sys.exit(str(e))
            except (model.ModelError, ledger_mod.ReplyError) as e:
                print(f"{t['id']}.{send}: FAILED {e}", flush=True)
                continue
            write_json(dest, m)
            print(f"{t['id']}.{send}: {len(m['sections'])} sections over {t['dur'] / 60:.1f} min; spent {hearing.spent(LEDGER):.2f} USD", flush=True)


# ------------------------------------------------------------------ scoring

def label(s: dict) -> str:
    return "head" if s["kind"] == "theme" else inst(s["lead"]) if s["lead"].strip().lower() != "band" else "band"


def timeline(m: dict) -> list[tuple[float, str]]:
    """(start, leader) where the leader changes."""
    out = []
    for s in m["sections"]:
        k = label(s)
        if not out or out[-1][1] != k:
            out.append((s["start"], k))
    return out


def at(tl, t):
    k = None
    for t0, kind in tl:
        if t0 <= t:
            k = kind
    return k


def shares(labels: list) -> dict:
    out = {}
    for k in labels:
        out[k] = out.get(k, 0) + 1 / len(labels)
    return out


def share_gap(a: dict, b: dict) -> float:
    return 0.5 * sum(abs(a.get(k, 0) - b.get(k, 0)) for k in set(a) | set(b))


def against_truth(m: dict, t: dict) -> dict:
    tl, lead, dis, dur = timeline(m), t["lead"], t.get("disputed") or [], t["dur"]
    truth_at = lambda g: next((s["kind"] for s in lead if s["start"] <= g < s["end"]), None)  # noqa: E731
    grid = [g for g in np.arange(0.5, dur, 1.0) if not any(a <= g <= b for a, b in dis) and truth_at(g)]
    tk, pk = [truth_at(g) for g in grid], [at(tl, g) for g in grid]
    tb = [s["start"] for s in lead[1:] if 1 < s["start"] < dur - 1 and not any(a - 1.5 <= s["start"] <= b + 1.5 for a, b in dis)]
    pb = [x for x, _ in tl if x > 1]
    err = [min([abs(p - b) for p in pb] or [dur]) for b in tb]
    fam = lambda k: FAMILY.get(k, k)  # noqa: E731
    return {"who": float(np.mean([a == b for a, b in zip(tk, pk)])), "who_fam": float(np.mean([fam(a) == fam(b) for a, b in zip(tk, pk)])),
            "chg_3s": float(np.mean([e <= 3 for e in err])) if err else None, "chg_err": float(np.median(err)) if err else None,
            "share_err": share_gap(shares(tk), shares(pk)), "share_err_fam": share_gap(shares([fam(k) for k in tk]), shares([fam(k) for k in pk])),
            "sections": len(m["sections"]), "lead_changes": len(pb), "true_changes": len(tb),
            "open_sections": sum(s["start"] < 120 for s in m["sections"]), "open_true": 1 + sum(b < 120 for b in tb)}


def between(a: dict, b: dict, dur: float) -> dict:
    la, lb = timeline(a), timeline(b)
    grid = np.arange(0.5, dur, 1.0)
    ka, kb = [at(la, g) for g in grid], [at(lb, g) for g in grid]
    xa, xb = [t for t, _ in la if t > 1], [t for t, _ in lb if t > 1]
    hit = [min([abs(x - y) for y in xb] or [dur]) <= 3 for x in xa] + [min([abs(x - y) for y in xa] or [dur]) <= 3 for x in xb]
    sa, sb = [s["start"] for s in a["sections"] if s["start"] > 1], [s["start"] for s in b["sections"] if s["start"] > 1]
    sec = [min([abs(x - y) for y in sb] or [dur]) <= 3 for x in sa] + [min([abs(x - y) for y in sa] or [dur]) <= 3 for x in sb]
    return {"leader": float(np.mean([x == y for x, y in zip(ka, kb)])), "bounds": float(np.mean(hit)) if hit else 1.0,
            "section_bounds": float(np.mean(sec)) if sec else 1.0,
            "share_diff": share_gap(shares(ka), shares(kb)), "sections": [len(a["sections"]), len(b["sections"])]}


def mean(rows: list[dict], key: str):
    vals = [r[key] for r in rows if r.get(key) is not None]
    return round(float(np.mean(vals)), 3) if vals else None


def score(args) -> None:
    res = {"version": args.version, "tracks": {}}
    truth_rows, repeat_rows = [], {"truth": [], "no_truth": []}
    for t in tracks():
        sends = [json.loads(p.read_text()) for p in sorted((OUT / args.version).glob(f"{t['id']}.*.json"))]
        if not sends:
            continue
        row = {"sends": len(sends)}
        if t["truth"]:
            row["truth"] = [against_truth(m, t["truth"]) for m in sends]
            truth_rows += row["truth"]
        row["repeat"] = [between(a, b, t["dur"]) for a, b in itertools.combinations(sends, 2)]
        repeat_rows["truth" if t["truth"] else "no_truth"] += row["repeat"]
        res["tracks"][t["id"]] = row
        tr = row.get("truth") or [{}]
        print(f"{t['id']:18s} sends {len(sends)}  who {mean(tr, 'who')}  fam {mean(tr, 'who_fam')}  chg3 {mean(tr, 'chg_3s')}  "
              f"share_err {mean(tr, 'share_err')}  | repeat leader {mean(row['repeat'], 'leader')}  bounds {mean(row['repeat'], 'bounds')}  "
              f"share_diff {mean(row['repeat'], 'share_diff')}  sections {[len(m['sections']) for m in sends]}")
    res["truth"] = {k: mean(truth_rows, k) for k in ("who", "who_fam", "chg_3s", "chg_err", "share_err", "share_err_fam", "sections",
                                                     "lead_changes", "true_changes", "open_sections", "open_true")} | {"n": len(truth_rows)}
    res["repeat"] = {name: {k: mean(rows, k) for k in ("leader", "bounds", "section_bounds", "share_diff")} | {"n": len(rows)}
                     for name, rows in repeat_rows.items()}
    rows = [r for r in ledger_mod.rows(LEDGER) if r.get("prompt") == args.version and not r.get("error")]
    if rows:
        res["usd_per_minute"] = round(sum(r["usd"] for r in rows) / (sum(r["audio_s"] for r in rows) / 60), 4)
    write_json(DATA / "hearing_scores.json" if args.version == hearing.VERSION else DATA / f"hearing_scores.{args.version}.json", res)
    print(json.dumps({k: v for k, v in res.items() if k != "tracks"}, indent=1))


def library(args) -> None:
    """The repeat test on long tracks: the maps of the writing bench (bench/writing/hearing/<version>/) against
    the maps of the `hearing` stage for the same tracks (data/evidence/<record>/<slug>/hearing.json)."""
    rows, res = [], {}
    for f in sorted((BENCH / "writing" / "hearing" / args.version).glob("*.json")):
        for slug, old in json.loads(f.read_text()).items():
            p = ROOT / "data" / "evidence" / f.stem / slug / "hearing.json"
            if not p.exists():
                continue
            new = json.loads(p.read_text())
            r = between(old, new, old["duration"])
            rows.append(r)
            res[f"{f.stem}/{slug}"] = r | {"minutes": round(old["duration"] / 60, 1)}
            print(f"{f.stem + '/' + slug:58s} {old['duration'] / 60:5.1f} min  leader {r['leader']:.2f}  bounds {r['bounds']:.2f}  "
                  f"share_diff {r['share_diff']:.2f}  sections {r['sections']}")
    out = {k: mean(rows, k) for k in ("leader", "bounds", "section_bounds", "share_diff")} | {"n": len(rows)}
    write_json(DATA / "hearing_library_repeat.json", {"tracks": res, "all": out})
    print(json.dumps(out))


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    h = sub.add_parser("hear")
    h.add_argument("ids", nargs="*")
    h.add_argument("--version", default=hearing.VERSION)
    h.add_argument("--sends", type=int, default=3)
    s = sub.add_parser("score")
    s.add_argument("--version", default=hearing.VERSION)
    lib = sub.add_parser("library")
    lib.add_argument("--version", default=hearing.VERSION)
    a = ap.parse_args(argv)
    {"hear": hear, "score": score, "library": library}[a.cmd](a)


if __name__ == "__main__":
    main()
