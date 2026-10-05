"""Who plays now, from Demucs stems; bass roots per bar, from the bass stem.

Run from bench/: uv run python candidates/stem_lanes.py [track-id ...]
Needs data/bench/stems/<track>/ (candidates/stems.py) and pred/beat_this/ for the bars.

Writes three candidates:
  stems        lanes per stem (0.5 s), a leader per moment, sections where the leader changes
  bassroot     bass stem -> pYIN pitch -> one root per bar (beat_this downbeats)
  bassroot-mix the same on the full mix, to measure what the stem adds
  bassroot-truthbars  the bass stem on the truth bars: pitch accuracy alone
  basscqt      low-register chroma of the bass stem per bar (no pitch tracker); also -truthbars

The leader rule is plain: a horn (other + vocals + guitar) that sounds above its own quiet level
leads; else the piano; else the louder of bass and drums. Stems cannot tell sax from trumpet,
so the leader is 'horn'. score.py reports who_acc_h, which treats sax, trumpet and head as horn.
"""

import sys
import time
from pathlib import Path

import librosa
import numpy as np
from scipy.ndimage import median_filter

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import DATA, PRED, SR, load_audio, load_pred, load_truth, tracks, write_json  # noqa: E402

STEP = 0.5
STEMS = DATA / "stems"


def stem_rms(tid: str) -> dict[str, np.ndarray]:
    out = {}
    for name in ["drums", "bass", "piano", "other", "vocals", "guitar"]:
        y, _ = librosa.load(STEMS / tid / f"{name}.wav", sr=SR, mono=True)
        hop = int(STEP * SR)
        out[name] = librosa.feature.rms(y=y, frame_length=2 * hop, hop_length=hop)[0]
    n = min(len(v) for v in out.values())
    out = {k: v[:n] for k, v in out.items()}
    out["horn"] = np.sqrt(out.pop("other") ** 2 + out.pop("vocals") ** 2 + out.pop("guitar") ** 2)
    return out


def lanes(rms: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """Activity 0..1 per stem: loudness in dB between the stem's 10th and 95th percentile."""
    act = {}
    for k, v in rms.items():
        db = 20 * np.log10(v + 1e-6)
        lo, hi = np.percentile(db, 10), np.percentile(db, 95)
        act[k] = np.clip((db - lo) / (hi - lo + 1e-6), 0, 1)
    return act


def leader(act: dict[str, np.ndarray]) -> list[str]:
    sm = {k: median_filter(v, size=9) for k, v in act.items()}  # 4.5 s smoothing
    n = len(sm["horn"])
    lead = []
    for i in range(n):
        if sm["horn"][i] > 0.55:
            lead.append("horn")
        elif sm["piano"][i] > 0.55:
            lead.append("piano")
        elif sm["drums"][i] > sm["bass"][i]:
            lead.append("drums")
        else:
            lead.append("bass")
    # Drop runs shorter than 8 s: a horn breath is not a new section.
    runs, start = [], 0
    for i in range(1, n + 1):
        if i == n or lead[i] != lead[start]:
            runs.append([start, i, lead[start]])
            start = i
    changed = True
    while changed and len(runs) > 1:
        changed = False
        for j, (a, b, k) in enumerate(runs):
            if (b - a) * STEP < 8:
                tgt = j - 1 if j > 0 else j + 1
                runs[tgt][0], runs[tgt][1] = min(runs[tgt][0], a), max(runs[tgt][1], b)
                runs.pop(j)
                changed = True
                break
        merged = []
        for r in runs:
            if merged and merged[-1][2] == r[2]:
                merged[-1][1] = r[1]
            else:
                merged.append(r)
        runs = merged
    return [{"start": round(a * STEP, 2), "kind": k} for a, b, k in runs]


def roots(y: np.ndarray, downbeats: list[float]) -> list[dict]:
    """pYIN on a bass signal. Per bar, each frame votes for its pitch class with its voicing
    probability; frames on beat 1 count double. Fast walking lines leave few fully
    voiced frames, so soft votes over the whole bar beat hard votes on two beats."""
    hop = 256
    f0, _, prob = librosa.pyin(y, fmin=35, fmax=330, sr=SR, hop_length=hop, frame_length=2048, fill_na=None)
    t = librosa.times_like(f0, sr=SR, hop_length=hop)
    pc = np.round(librosa.hz_to_midi(f0)).astype(int) % 12
    out = []
    d = list(downbeats)
    for i, b0 in enumerate(d):
        b1 = d[i + 1] if i + 1 < len(d) else b0 + (b0 - d[i - 1] if i else 2.0)
        beat = (b1 - b0) / 4
        m = (t >= b0) & (t < b1)
        if not m.any():
            out.append({"t": round(b0, 3), "root": None})
            continue
        w = prob[m] * np.where((t[m] - b0) < beat, 2.0, 1.0)  # beat 1 double; beat 3 is often the fifth
        votes = np.bincount(pc[m], weights=w, minlength=12)
        out.append({"t": round(b0, 3), "root": int(votes.argmax()) if votes.sum() > 0.5 else None})
    return out


def roots_cqt(y: np.ndarray, downbeats: list[float]) -> list[dict]:
    """Low-register chroma (CQT, E1 to D#3) per bar, beat 1 double. No pitch tracker to fail."""
    hop = 256
    C = np.abs(librosa.cqt(y, sr=SR, hop_length=hop, fmin=librosa.note_to_hz("E1"), n_bins=24))
    ch = np.zeros((12, C.shape[1]))
    for i in range(24):
        ch[(4 + i) % 12] += C[i]
    t = librosa.times_like(C, sr=SR, hop_length=hop)
    out, d = [], list(downbeats)
    for i, b0 in enumerate(d):
        b1 = d[i + 1] if i + 1 < len(d) else b0 + (b0 - d[i - 1] if i else 2.0)
        m = (t >= b0) & (t < b1)
        if not m.any():
            out.append({"t": round(b0, 3), "root": None})
            continue
        w = np.where((t[m] - b0) < (b1 - b0) / 4, 2.0, 1.0)
        out.append({"t": round(b0, 3), "root": int((ch[:, m] * w).sum(axis=1).argmax())})
    return out


def main(ids):
    for t in tracks():
        tid = t["id"]
        if ids and tid not in ids:
            continue
        if not (STEMS / tid / "run.json").exists():
            print(f"{tid}: no stems yet")
            continue
        t0 = time.time()
        act = lanes(stem_rms(tid))
        secs = leader(act)
        rt = round(time.time() - t0, 1)
        write_json(PRED / "stems" / f"{tid}.json", {
            "sections": secs, "runtime_s": rt, "step": STEP,
            "lanes": {k: np.round(v, 2).tolist() for k, v in act.items()},
        })
        try:
            tb = load_truth(tid)["downbeats"]
        except FileNotFoundError:
            tb = []
        if tb:  # truth bars isolate the pitch tracking from bar errors
            y = librosa.load(STEMS / tid / "bass.wav", sr=SR, mono=True)[0]
            write_json(PRED / "bassroot-truthbars" / f"{tid}.json", {"roots": roots(y, tb)})
            write_json(PRED / "basscqt-truthbars" / f"{tid}.json", {"roots": roots_cqt(y, tb)})
        bt = load_pred("beat_this", tid)
        if bt:
            t0 = time.time()
            y = librosa.load(STEMS / tid / "bass.wav", sr=SR, mono=True)[0]
            write_json(PRED / "basscqt" / f"{tid}.json", {"roots": roots_cqt(y, bt["downbeats"]),
                                                          "runtime_s": round(time.time() - t0, 1)})
            for name, src in (("bassroot", "stem"), ("bassroot-mix", "mix")):
                t0 = time.time()
                y = librosa.load(STEMS / tid / "bass.wav", sr=SR, mono=True)[0] if src == "stem" else load_audio(t)
                if src == "mix":  # the mix, low-passed to the bass register
                    y = librosa.effects.preemphasis(y, coef=-0.95)
                write_json(PRED / name / f"{tid}.json", {"roots": roots(y, bt["downbeats"]),
                                                         "runtime_s": round(time.time() - t0, 1)})
        print(f"{tid}: {len(secs)} sections, lanes {rt}s", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
