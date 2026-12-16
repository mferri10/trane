"""Score candidate predictions against bench/truth.

Run: uv run python score.py [candidate ...]     (default: every directory in data/bench/pred)
Writes data/bench/scores.json and prints one table per metric.

Metrics, all on our timeline:
  beat_f        beat F-measure, 70 ms window, inside the truth beat spans
  beat_amlt     beat accuracy allowing double, half and off-beat levels (AMLt). High amlt with a
                low beat_f means the right pulse at the wrong metrical level
  down_f        downbeat F-measure, 70 ms window, where the truth bar phase is known
  bar1_hit      share of truth chorus starts with a predicted chorus start within half a beat
  bar1_err      median |error| in beats from each truth chorus start to the nearest prediction
  sect_f        section boundary F-measure, 3 s window. A section is a change of part or soloist
  who_acc       share of time where the predicted section kind matches the truth kind
  who_acc_h     the same, with sax, trumpet, head and trade folded into 'horn' (instrument family)
  who_split     inside the truth solos of a saxophone or a trumpet: share of time where the prediction
                names that same horn. Only a prediction that splits the horns has it
  root_acc      share of truth bars where the predicted bass root pitch class is right
  note_f        note F-measure (onset 50 ms, pitch within 50 cents) inside the WJazzD solos
  note_f_al     the same after the best constant time shift of the predicted notes (-60 to +60 ms, steps of
                5 ms), with that shift as note_shift_ms. A constant delay of a decoder or of a transcriber
                costs nothing here: the hand-made notes sit about 25 ms after basic-pitch's onsets, and
                Demucs alone decodes an mp3 25 ms late, which flattered it in note_f (trane-a87)
"""

import sys

import mir_eval
import numpy as np

from common import PRED, DATA, load_pred, load_truth, tracks, write_json



def _in(x, spans):
    x = np.asarray(x, dtype=float)
    if not len(spans):
        return np.zeros(len(x), bool)
    return np.any([(x >= s) & (x <= e) for s, e in spans], axis=0)


def _clip(x, spans):
    x = np.asarray(sorted(x), dtype=float)
    return x[_in(x, spans)] if len(x) else x


def _ibi(beats):
    return float(np.median(np.diff(beats))) if len(beats) > 2 else 0.5


def section_bounds(secs, key=("kind",)):
    """Boundaries where the leading part changes. Chorus-level splits are merged."""
    out, prev = [], None
    for s in sorted(secs, key=lambda s: s["start"]):
        sig = tuple(s.get(k) for k in key)
        if sig != prev:
            out.append(s["start"])
            prev = sig
    return out


def kind_at(secs, t):
    cur = None
    for s in sorted(secs, key=lambda s: s["start"]):
        if s["start"] <= t:
            cur = s.get("kind")
    return cur


# who_acc_h: the instrument family only. A horn leads the head, a horn solo and a trade.
HORN = {"head": "horn", "sax": "horn", "trumpet": "horn", "horn": "horn", "trade": "horn", "collective": "horn",
        "piano": "piano", "bass": "bass", "drums": "drums"}

# Truth kinds and prediction kinds use one vocabulary.
KIND = {"trade": "trade", "head": "head", "theme": "head", "sax": "sax", "trumpet": "trumpet", "piano": "piano", "bass": "bass",
        "drums": "drums", "intro": "intro", "outro": "outro", "collective": "collective"}


def score_track(tr: dict, pr: dict) -> dict:
    out = {}
    spans = tr.get("beat_spans", [])
    tb = np.array(tr.get("beats", []))
    ibi = _ibi(tb)

    if len(tb) and pr.get("beats"):
        pb = _clip(pr["beats"], [[s - 0.1, e + 0.1] for s, e in spans])
        out["beat_f"] = mir_eval.beat.f_measure(tb, pb)
        # AMLt over the longest continuous span only: continuity metrics need one stretch.
        s0, e0 = max(spans, key=lambda s: s[1] - s[0])
        tbs, pbs = _clip(tb, [[s0, e0]]), _clip(pr["beats"], [[s0 - 0.1, e0 + 0.1]])
        if len(tbs) > 4 and len(pbs) > 4:
            out["beat_amlt"] = mir_eval.beat.continuity(tbs - s0 + 5.01, pbs - s0 + 5.01)[3]

    td = np.array(tr.get("downbeats", []))
    if len(td) and pr.get("downbeats") is not None and "downbeats" in pr:
        known = [[s, e] for s, e in spans]
        unc = tr.get("downbeat_uncertain", [])
        td_k = td[_in(td, known) & ~_in(td, unc)]
        pd = np.array(sorted(pr["downbeats"]))
        pd_k = pd[_in(pd, [[s - 0.1, e + 0.1] for s, e in known]) & ~_in(pd, unc)] if len(pd) else pd
        if len(td_k):
            out["down_f"] = mir_eval.beat.f_measure(td_k, pd_k, f_measure_threshold=0.07) if len(pd_k) else 0.0

    tc = np.array(tr.get("chorus_starts", []))
    if len(tc) and "chorus_starts" in pr:
        pc = np.array(sorted(pr["chorus_starts"]))
        if len(pc):
            err = np.abs(tc[:, None] - pc[None, :]).min(axis=1) / ibi
            out["bar1_hit"] = float((err <= 0.5).mean())
            out["bar1_err"] = float(np.median(err))
        else:
            out["bar1_hit"] = 0.0

    if tr.get("sections") and pr.get("sections"):
        rb = np.array(section_bounds(tr["sections"]))
        pbnd = np.array(sorted({round(s["start"], 2) for s in pr["sections"]}))
        lo, hi = 1.0, tr["duration"] - 1.0
        rb, pbnd = rb[(rb > lo) & (rb < hi)], pbnd[(pbnd > lo) & (pbnd < hi)]
        dis = [[a - 1.5, b + 1.5] for a, b in tr.get("disputed", [])]
        rb, pbnd = rb[~_in(rb, dis)], pbnd[~_in(pbnd, dis)]
        if len(rb):
            ref = np.c_[rb, np.r_[rb[1:], tr["duration"]]]
            est = np.c_[pbnd, np.r_[pbnd[1:], tr["duration"]]] if len(pbnd) else np.zeros((0, 2))
            if len(est):
                out["sect_f"] = mir_eval.segment.detection(ref, est, window=3.0, trim=False)[2]
            else:
                out["sect_f"] = 0.0
        if any("kind" in s for s in pr["sections"]):
            grid = np.arange(0, tr["duration"], 0.5)
            grid = grid[~_in(grid, tr.get("disputed", []))]
            hits = [KIND.get(kind_at(tr["sections"], g)) == KIND.get(kind_at(pr["sections"], g)) for g in grid
                    if kind_at(tr["sections"], g) is not None]
            out["who_acc"] = float(np.mean(hits)) if hits else None
            hits_h = [HORN.get(kind_at(tr["sections"], g)) == HORN.get(kind_at(pr["sections"], g)) for g in grid
                      if kind_at(tr["sections"], g) is not None]
            out["who_acc_h"] = float(np.mean(hits_h)) if hits_h else None
            if any(s.get("kind") in ("sax", "trumpet") for s in pr["sections"]):
                split = [kind_at(pr["sections"], g) == kind_at(tr["sections"], g) for g in grid
                         if kind_at(tr["sections"], g) in ("sax", "trumpet")]
                out["who_split"] = float(np.mean(split)) if split else None

    if tr.get("bars") and pr.get("roots"):
        pt = np.array([r["t"] for r in pr["roots"]])
        pv = [r["root"] for r in pr["roots"]]
        ok = []
        for b in tr["bars"]:
            if b["root"] is None:
                continue
            i = np.searchsorted(pt, b["t"] + 0.05) - 1
            if i >= 0:
                ok.append(pv[i] == b["root"])
        out["root_acc"] = float(np.mean(ok)) if ok else None

    if tr.get("solo_notes") and pr.get("notes"):
        sp = [[s["start"] - 1, s["end"] + 1] for s in tr.get("solos", [])]
        rn = [n for n in tr["solo_notes"] if _in([n["t"]], sp)[0]]
        en = [n for n in pr["notes"] if _in([n["t"]], sp)[0]]
        if rn and en:
            ri = np.array([[n["t"], n["t"] + max(n["dur"], 0.05)] for n in rn])
            rp = mir_eval.util.midi_to_hz(np.array([n["pitch"] for n in rn], float))
            ei = np.array([[n["t"], n["t"] + max(n.get("dur", 0.1), 0.05)] for n in en])
            ep = mir_eval.util.midi_to_hz(np.array([n["pitch"] for n in en], float))
            f_at = lambda d: mir_eval.transcription.precision_recall_f1_overlap(ri, rp, ei + d, ep, offset_ratio=None)[2]  # noqa: E731
            out["note_f"] = f_at(0.0)
            shifts = [d / 1000 for d in range(-60, 61, 5)]
            fs = [f_at(d) for d in shifts]
            out["note_f_al"], out["note_shift_ms"] = max(fs), shifts[int(np.argmax(fs))] * 1000
    return {k: (round(float(v), 3) if v is not None else None) for k, v in out.items()}


METRICS = ["beat_f", "beat_amlt", "down_f", "bar1_hit", "bar1_err", "sect_f", "who_acc", "who_acc_h", "who_split", "root_acc", "note_f", "note_f_al", "note_shift_ms", "runtime_s"]


def main(cands):
    cands = cands or sorted(p.name for p in PRED.iterdir() if p.is_dir())
    res = {}
    for c in cands:
        for t in tracks():
            try:
                tr = load_truth(t["id"])
            except FileNotFoundError:
                continue
            pr = load_pred(c, t["id"])
            if pr is None:
                continue
            res.setdefault(c, {})[t["id"]] = score_track(tr, pr) | {"runtime_s": pr.get("runtime_s")}
    write_json(DATA / "scores.json", res)
    ids = [t["id"] for t in tracks()]
    for m in METRICS:
        rows = [(c, [res[c].get(i, {}).get(m) for i in ids]) for c in res]
        if not any(v is not None for _, vs in rows for v in vs):
            continue
        print(f"\n{m}")
        print(f"{'':16s}" + "".join(f"{i[:11]:>12s}" for i in ids))
        for c, vs in rows:
            print(f"{c:16s}" + "".join(f"{'' if v is None else v:>12}" for v in vs))


if __name__ == "__main__":
    main(sys.argv[1:])
