"""Score the measured features against their truth (trane-a87).

Run from the repo root with the app's venv:
    uv run python bench/feature_score.py [source ...]
Reads data/bench/pred/features@<source>/<track>.json (candidates/features.py). Writes
data/bench/feature_scores.json and prints one line per measure and source.

The truth of each measure, per 20 s window (the step of a curve) and per track:
  swing_ratio     JazzSAMBA: the ride strokes of the true drum MIDI (`drums.mid`, ground truth), read with the
                  same rule as the audio: three strokes in a row that span one beat
  density.piano, density.drums
                  JazzSAMBA: the notes of the true MIDI per beat of the click; notes within 30 ms count once
  rate.piano, rate.drums
                  the same notes per second
  density.horn    the dataset tracks: the hand-transcribed solo notes (WJazzD) per truth beat, inside the solos
  bass_move, bass_hold
                  the dataset tracks: the hand-transcribed bass pitch of each beat (WJazzD), inside the solos.
                  JazzSAMBA: the notes that the dataset transcribed by machine from the true bass stem (weak)
  bass_out        JazzSAMBA: when the true bass stem is silent (below -48 dBFS)
  harmony_rate    chord changes per four beats: JazzSAMBA `chords.csv`; the dataset tracks: JAAH and WJazzD chords
  tempo           JazzSAMBA: the tempo of the click. The dataset tracks: the median truth beat
  grid_share      the share of the track that the truth beats cover

Also writes data/bench/feature_stability.json: the difference of each measure between three runs of a separator,
and between a track and its second encoding (`stability`).

Scores: `mae` is the mean absolute error, `rank` the Spearman rank correlation, over the windows (`w_`) or
over the tracks (`t_`). `n` counts what was scored.
"""

import csv
import json
import re
import sys
from pathlib import Path

import mido
import numpy as np
import yaml
from scipy.stats import spearmanr

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "bench")]

from common import BENCH, DATA, PRED, TRUTH, read_json, write_json  # noqa: E402

from trane.evidence import features as F  # noqa: E402

SAMBA = DATA / "datasets" / "jazzsamba" / "JazzSAMBA"
RIDE = (45, 51, 53, 59)  # the ride voices of the JazzSAMBA drum MIDI: 45 carries the time


def chord_key(sym: str):
    m = re.match(r"([A-G][#b]?)(.*)", sym or "")
    if not m:
        return None
    q = m.group(2).lstrip(":")
    return m.group(1), q.startswith(("-", "min")) or (q.startswith("m") and not q.startswith("maj"))


def midi_notes(p: Path) -> list[tuple[float, float, int]]:
    """(start, end, pitch) of every note."""
    t, on, out = 0.0, {}, []
    for msg in mido.MidiFile(p):
        t += msg.time
        if msg.type == "note_on" and msg.velocity > 0:
            on[msg.note] = t
        elif msg.type in ("note_off", "note_on") and msg.note in on:
            out.append((on.pop(msg.note), t, msg.note))
    return sorted(out)


def merged(times, gap: float = 0.03) -> np.ndarray:
    out = []
    for t in sorted(times):
        if not out or t - out[-1] > gap:
            out.append(t)
    return np.array(out)


def per_window(dur: float, fn) -> list:
    return [fn(a, b) for a, b in F.windows(dur)]


def count_per_beat(times, beats, a, b):
    k = int(((beats >= a) & (beats < b)).sum())
    return float(((times >= a) & (times < b)).sum() / k) if k >= 4 else None


def harmony_truth(events, beats, a, b, lo, hi):
    """Chord changes per four beats in [a, b), or None outside the span [lo, hi] that the chords cover."""
    if a < lo or b > hi:
        return None
    bars = ((beats >= a) & (beats < b)).sum() / 4
    idx = [i for i in range(1, len(events)) if a <= events[i][0] < b]
    return float(sum(events[i][1] != events[i - 1][1] for i in idx) / bars) if bars >= 4 else None


def bass_truth(pitch_at, beats, a, b):
    w = [pitch_at.get(round(float(x), 3)) for x in beats[(beats >= a) & (beats < b)]]
    return F.bass_facts(w) if len(w) >= 8 and sum(p is not None for p in w) >= 0.9 * len(w) else None


def samba_truth(t: dict, dur: float) -> dict:
    d = SAMBA / "async" / "songs" / t["dir"] / "preferred"
    row = next(r for r in csv.DictReader((SAMBA / "songs.csv").open()) if r["song_subdir_basename"] == t["dir"])
    num, period = int(row["time_signature_numerator"]), 60 / float(row["bpm"])
    bars = [(float(r["start_time"]), float(r["end_time"])) for r in csv.DictReader((d / "annotations" / "bars.csv").open())]
    beats = np.array([a + (b - a) * k / num for a, b in bars for k in range(num)])
    drums = midi_notes(d / "drums.mid")
    pairs = F.swing_pairs(sorted(s for s, _, p in drums if p in RIDE), period)
    pt, pr = np.array([x for x, _ in pairs]), np.array([x for _, x in pairs])

    def swing(a, b):
        w = pr[(pt >= a) & (pt < b)]
        return float(np.median(w)) if len(w) >= 8 else None
    hits, keys = merged(s for s, _, _ in drums), merged(s for s, _, _ in midi_notes(d / "piano.mid"))
    bass = midi_notes(d / "bass.transcribed.derived.mid")
    pitch_at = {}
    for x in beats:  # the bass note that fills most of the first four fifths of the beat
        best = max(bass, key=lambda n: min(n[1], x + 0.8 * period) - max(n[0], x), default=None)
        if best and min(best[1], x + 0.8 * period) - max(best[0], x) > 0.2 * period:
            pitch_at[round(float(x), 3)] = best[2]
    chords = [(float(r["start_time"]), chord_key(r["chord"])) for r in csv.DictReader((d / "annotations" / "chords.csv").open())
              if r["is_no_chord"] != "True"]
    import soundfile as sf
    y, sr = sf.read(d / "bass.flac", dtype="float32")
    hop = sr // 4
    fr = y[: len(y) // hop * hop].reshape(-1, hop)
    loud = 20 * np.log10(np.sqrt((fr ** 2).mean(axis=1)) + 1e-7) > -48

    def out(a, b):
        w = loud[int(a * 4): int(b * 4)]
        return None if not len(w) else 1.0 if w.mean() <= 0.05 else 0.0 if w.mean() >= 0.5 else None
    moves = per_window(dur, lambda a, b: bass_truth(pitch_at, beats, a, b))
    return {"kind": "samba", "swung": row["is_swung"] == "True", "tempo": float(row["bpm"]), "grid_share": min(1.0, (bars[-1][1] - bars[0][0]) / dur),
            "swing_ratio": float(np.median(pr)) if len(pr) >= 30 else None, "w": {
                "swing_ratio": per_window(dur, swing),
                "density.drums": per_window(dur, lambda a, b: count_per_beat(hits, beats, a, b)),
                "density.piano": per_window(dur, lambda a, b: count_per_beat(keys, beats, a, b)),
                "rate.drums": per_window(dur, lambda a, b: float(((hits >= a) & (hits < b)).sum() / (b - a))),
                "rate.piano": per_window(dur, lambda a, b: float(((keys >= a) & (keys < b)).sum() / (b - a)) if ((keys >= a) & (keys < b)).any() else None),
                "bass_move_weak": [m[0] if m else None for m in moves], "bass_hold_weak": [m[1] if m else None for m in moves],
                "bass_out": per_window(dur, out),
                "harmony_rate": per_window(dur, lambda a, b: harmony_truth(chords, beats, a, b, chords[0][0], bars[-1][1]))}}


def dataset_truth(tid: str, dur: float) -> dict:
    tr = read_json(TRUTH / f"{tid}.json")
    beats = np.array(tr["beats"])
    pitch_at = {round(n["t"], 3): n["pitch"] for n in tr.get("bass") or []}
    solos = [(s["start"], s["end"]) for s in tr.get("solos") or []]
    notes = merged(n["t"] for n in tr.get("solo_notes") or [])
    chords = [(c["t"], chord_key(c["chord"])) for c in tr.get("chords") or []]

    def horn(a, b):
        return count_per_beat(notes, beats, a, b) if any(s <= a and e >= b for s, e in solos) else None
    moves = per_window(dur, lambda a, b: bass_truth(pitch_at, beats, a, b))
    spans = tr.get("beat_spans") or []
    return {"kind": "dataset", "tempo": 60 / float(np.median(np.diff(beats))), "grid_share": sum(e - s for s, e in spans) / dur, "w": {
        "density.horn": per_window(dur, horn),
        "bass_move": [m[0] if m else None for m in moves], "bass_hold": [m[1] if m else None for m in moves],
        "harmony_rate": per_window(dur, lambda a, b: harmony_truth(chords, beats, a, b, chords[0][0], beats[-1]) if chords else None)}}


def made_truth(c: dict, dur: float) -> dict:
    """The truth of a made clip (bench/made.py), in the shape of the other truths."""
    out = {"kind": "made", "tempo": c["tempo"], "grid_share": 1.0, "w": {}}
    if c["kind"] == "swing":
        out["swing_made"] = c["swing_ratio"]
    elif c["kind"] == "bass":
        out["made"] = {"bass_hold": c["bass_hold"], "bass_move": c["bass_move"]}
        out["state"] = c["state"]
    else:
        a, b = c["bass_out"]
        out["w"]["bass_out_made"] = [1.0 if x >= a and y <= b else 0.0 if y <= a or x >= b else None for x, y in F.windows(dur)]
    return out


def truths(durations: dict[str, float]) -> dict:
    cat, out = yaml.safe_load((BENCH / "tracks.yaml").read_text()), {}
    made = DATA / "made" / "made.json"
    for c in (json.loads(made.read_text()) if made.exists() else []):
        if c["id"] in durations:
            out[c["id"]] = made_truth(c, durations[c["id"]])
    for t in cat["samba"]:
        if t["id"] in durations:
            out[t["id"]] = samba_truth(t, durations[t["id"]])
    for t in cat["tracks"]:
        if not t.get("no_truth") and t["id"] in durations:
            out[t["id"]] = dataset_truth(t["id"], durations[t["id"]])
    return out


def rank(x, y):
    return round(float(spearmanr(x, y)[0]), 2) if len(x) >= 5 and len(set(x)) > 1 and len(set(y)) > 1 else None


def score_source(preds: dict, truth: dict) -> dict:
    """measure -> {w_n, w_mae, w_rank, t_n, t_mae, t_rank, ...}"""
    pairs_w, pairs_t = {}, {}
    alias = {"bass_move_weak": "bass_move", "bass_hold_weak": "bass_hold", "bass_out_made": "bass_out"}

    def add(store, key, tv, ev):
        if tv is not None and ev is not None:
            store.setdefault(key, []).append((tv, ev))
    for tid, tr in truth.items():
        p = preds.get(tid)
        if not p:
            continue
        m = p["measures"]
        for key, tw in tr["w"].items():
            for name in ([key, key + "_drums"] if key == "swing_ratio" else [key]):
                est = m.get(alias.get(name, name)) or {}
                ew = (est.get("curve") or {}).get("values") or []
                if key == "swing_ratio":
                    pairs_w.setdefault(name + ":windows", []).append((sum(a is not None for a in tw), sum(a is not None and b is not None for a, b in zip(tw, ew))))
                got = [(a, b) for a, b in zip(tw, ew) if a is not None and b is not None]
                for a, b in got:
                    add(pairs_w, name, a, b)
                if key in ("harmony_rate", "density.drums", "density.piano", "density.horn", "rate.drums", "rate.piano") and got:
                    add(pairs_t, name, float(np.mean([a for a, _ in got])), float(np.mean([b for _, b in got])))
        if "swing_made" in tr:
            ev = m["swing_ratio"]["value"]
            add(pairs_t, "swing_ratio_made", tr["swing_made"], ev)
            if ev is None:
                pairs_t.setdefault("swing_ratio_made:missed", []).append(tid)
        for k, tv in (tr.get("made") or {}).items():
            add(pairs_t, k + "_made", tv, (m.get(k) or {}).get("value"))
        if "state" in tr and m.get("bass_walk"):
            share = {"pedal": m["bass_pedal"]["value"], "other": 1 - m["bass_pedal"]["value"] - m["bass_walk"]["value"]}[tr["state"]]
            pairs_t.setdefault("bass_state_made", []).append((1.0, share))
        for name in ("swing_ratio", "swing_ratio_drums"):
            if "swing_ratio" in tr and name in m:
                ev = m[name]["value"]
                if tr["swing_ratio"] is not None:
                    add(pairs_t, name, tr["swing_ratio"], ev)
                    if ev is None:
                        pairs_t.setdefault(name + ":missed", []).append(tid)
        add(pairs_t, "tempo_made" if tr["kind"] == "made" else "tempo", tr["tempo"], m["tempo"]["value"])
        if tr["kind"] != "made":
            add(pairs_t, "grid_share", tr["grid_share"], m["grid_share"]["value"])
    out = {}
    for store, pre in ((pairs_w, "w_"), (pairs_t, "t_")):
        for key, ps in store.items():
            if key.endswith(":missed"):
                out.setdefault(key.split(":")[0], {})["missed"] = ps
                continue
            if key.endswith(":windows"):
                out.setdefault(key.split(":")[0], {})["w_found"] = round(sum(b for _, b in ps) / max(1, sum(a for a, _ in ps)), 2)
                continue
            x, y = np.array([a for a, _ in ps], float), np.array([b for _, b in ps], float)
            row = out.setdefault(key, {})
            row[pre + "n"], row[pre + "mae"], row[pre + "rank"] = len(ps), round(float(np.abs(x - y).mean()), 3), rank(x, y)
            if key in ("density.drums", "density.piano", "density.horn", "rate.drums", "rate.piano"):
                row[pre + "ratio"] = round(float(np.median(y / np.maximum(x, 1e-6))), 2)
            if key in ("tempo", "tempo_made"):
                row["within_4pc"] = round(float(np.mean(np.abs(y - x) / x <= 0.04)), 2)
                row["with_octave"] = round(float(np.mean([any(abs(b * k - a) / a <= 0.04 for k in (0.5, 1, 2)) for a, b in ps])), 2)
            if key in ("bass_out", "bass_out_made"):
                row["agree"] = round(float(np.mean((y >= 0.5) == (x >= 0.5))), 2)
    return out


STABLE = ("tempo", "tempo_spread", "beat_steady", "grid_share", "swing_ratio", "density.piano", "density.drums", "density.horn",
          "rate.piano", "rate.drums",
          "bass_out", "bass_move", "bass_hold", "bass_walk", "bass_pedal", "harmony_rate")


def stability(all_preds: dict) -> dict:
    """Two tests per measure and separator.
      runs    over the tracks that ran three times (<separator>, .run2, .run3): the largest difference between
              two runs, as the mean and the worst track; `flips` counts the tracks where one run has a value and
              another has none
      second  over the tracks with a second encoding (second-<track>): the difference between the two, the same way
    """
    def value(preds, tid, k):
        return ((preds.get(tid) or {}).get("measures", {}).get(k) or {}).get("value")
    out = {}
    for sep in sorted(s for s in all_preds if ".run" not in s and s not in ("true",)):
        runs = [all_preds[sep]] + [all_preds[r] for r in sorted(all_preds) if r.startswith(sep + ".run")]
        row = {}
        for k in STABLE:
            d, flips = [], 0
            if len(runs) >= 3:
                for tid in runs[1]:
                    vals = [value(r, tid, k) for r in runs]
                    if all(v is not None for v in vals):
                        d.append(max(vals) - min(vals))
                    elif any(v is not None for v in vals):
                        flips += 1
            d2, flips2 = [], 0
            for tid in all_preds[sep]:
                if tid.startswith("second-"):
                    a, b = value(all_preds[sep], tid[7:], k), value(all_preds[sep], tid, k)
                    if a is not None and b is not None:
                        d2.append(abs(a - b))
                    elif (a is None) != (b is None):
                        flips2 += 1
            if d or d2 or flips or flips2:
                row[k] = {"runs_n": len(d), "runs_mean": round(float(np.mean(d)), 3) if d else None, "runs_max": round(float(np.max(d)), 3) if d else None,
                          "runs_flips": flips, "second_n": len(d2), "second_mean": round(float(np.mean(d2)), 3) if d2 else None,
                          "second_max": round(float(np.max(d2)), 3) if d2 else None, "second_flips": flips2}
        if row:
            out[sep] = row
    return out


def main(sources) -> None:
    sources = sources or sorted(p.name.split("@", 1)[1] for p in PRED.glob("features@*"))
    res, tr_cache, all_preds = {}, None, {}
    for s in sources:
        preds = all_preds[s] = {p.stem: json.loads(p.read_text()) for p in (PRED / f"features@{s}").glob("*.json")}
        if ".run" in s:
            continue
        if tr_cache is None or set(preds) - set(tr_cache["dur"]):
            dur = {**(tr_cache["dur"] if tr_cache else {}), **{k: v["duration"] for k, v in preds.items()}}
            tr_cache = {"dur": dur, "truth": truths(dur)}
        res[s] = score_source(preds, tr_cache["truth"])
    stab = stability(all_preds)
    write_json(DATA / "feature_scores.json", res)
    write_json(DATA / "feature_stability.json", stab)
    for sep, row in stab.items():
        print(f"\nstability of {sep}: three runs (n, mean, worst, flips) | second encoding (n, mean, worst, flips)")
        for k, v in row.items():
            print(f"  {k:16s} {v['runs_n']:2d} {v['runs_mean']!s:7s} {v['runs_max']!s:7s} {v['runs_flips']}  |  {v['second_n']:2d} {v['second_mean']!s:7s} {v['second_max']!s:7s} {v['second_flips']}")
    keys = sorted({k for r in res.values() for k in r})
    for k in keys:
        print(f"\n{k}")
        for s in sources:
            if k in res[s]:
                print(f"  {s:18s} " + "  ".join(f"{a}={b}" for a, b in res[s][k].items()))


if __name__ == "__main__":
    main(sys.argv[1:])
