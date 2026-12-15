"""Doctored audio: change one known thing in a clip, and the truth moves with it.

Four edits. Each has an audio function (mono float array at SR) and a truth function.
  cut    remove the first N seconds: every time moves by -N
  speed  play the clip faster by a factor: the tempo rises by that factor, every time shrinks
  mute   silence one instrument inside a span: it leaves the answer for that span
  swap   swap the two parts of the clip at a point: the section map swaps

The speed change resamples the audio, like a tape that runs fast. The pitch rises with it:
a factor of 1.05 raises it by 0.84 semitone. No time-stretch algorithm touches the sound.

The mute subtracts a stem from the mix. A true multitrack stem leaves nothing behind.
A Demucs stem leaves bleed behind: the instrument is quieter, not gone.

A truth is a dict of things on the clip's timeline (see clips.py):
  dur, beats [t], chords [{t, chord}], bass_notes [{t, pitch}], lead [{start, end, kind}],
  playing {instrument: [[a, b], ...]}, disputed, beat_spans and bass_spans [[a, b]], and facts with
  no time (lineup, pulse, meter).
A time map is a list of pieces (src_start, src_end, dst_start, rate). A source time t inside a
piece lands on dst_start + (t - src_start) / rate. Times outside every piece are dropped.

Run: uv run python doctor.py {cut|speed|swap} <in.wav> <out.wav> <value>     (a check by ear or eye)
"""

import copy
import sys

import numpy as np

SR = 44100
RAMP = 0.03  # seconds of fade at every joint and gate edge


# ------------------------------------------------------------------ audio

def cut(y: np.ndarray, n: float) -> np.ndarray:
    return y[int(n * SR):].copy()


def speed(y: np.ndarray, factor: float) -> np.ndarray:
    import librosa

    return librosa.resample(y, orig_sr=int(round(SR * factor)), target_sr=SR, res_type="soxr_hq")


def swap(y: np.ndarray, at: float) -> np.ndarray:
    k, r = int(at * SR), int(RAMP * SR)
    a, b = y[k:].copy(), y[:k].copy()
    fade = np.linspace(0, 1, r)
    a[-r:] *= fade[::-1]
    b[:r] *= fade
    return np.concatenate([a, b])


def mute(y: np.ndarray, stem: np.ndarray, a: float, b: float) -> np.ndarray:
    """Subtract `stem` (the instrument alone, same length and gain as in y) between a and b."""
    n = min(len(y), len(stem))
    gate = np.zeros(n)
    i, j, r = int(a * SR), min(int(b * SR), n), int(RAMP * SR)
    gate[i:j] = 1
    gate[i:i + r] = np.linspace(0, 1, r)[: max(0, min(r, n - i))]
    gate[max(i, j - r):j] = np.linspace(1, 0, r)[-(j - max(i, j - r)):]
    out = y[:n].copy()
    out -= stem[:n] * gate
    return out


# ------------------------------------------------------------------ truth

def _map_t(t: float, pieces) -> float | None:
    for s0, s1, d0, rate in pieces:
        if s0 <= t < s1:
            return d0 + (t - s0) / rate
    return None


def _map_span(a: float, b: float, pieces) -> list[list[float]]:
    out = []
    for s0, s1, d0, rate in pieces:
        lo, hi = max(a, s0), min(b, s1)
        if hi > lo:
            out.append([d0 + (lo - s0) / rate, d0 + (hi - s0) / rate])
    return sorted(out)


def _r(x: float) -> float:
    return round(float(x), 3)


def remap(truth: dict, pieces) -> dict:
    """Move every timed item of a truth through a time map."""
    t = copy.deepcopy(truth)
    t["dur"] = _r(sum((s1 - s0) / rate for s0, s1, _, rate in pieces))
    for key in ("beats",):
        if truth.get(key):
            t[key] = sorted(_r(m) for m in (_map_t(x, pieces) for x in truth[key]) if m is not None)
    for key in ("chords", "bass_notes"):
        if truth.get(key):
            rows = [dict(row, t=_map_t(row["t"], pieces)) for row in truth[key]]
            t[key] = sorted(({**row, "t": _r(row["t"])} for row in rows if row["t"] is not None), key=lambda r: r["t"])
    if truth.get("lead"):
        t["lead"] = sorted(({**s, "start": _r(a), "end": _r(b)} for s in truth["lead"]
                            for a, b in _map_span(s["start"], s["end"], pieces)), key=lambda s: s["start"])
    if truth.get("playing"):
        t["playing"] = {k: sorted([_r(a), _r(b)] for s in spans for a, b in _map_span(s[0], s[1], pieces))
                        for k, spans in truth["playing"].items()}
    for key in ("disputed", "beat_spans", "bass_spans"):
        if truth.get(key):
            t[key] = sorted([_r(a), _r(b)] for s in truth[key] for a, b in _map_span(s[0], s[1], pieces))
    return t


def cut_truth(truth: dict, n: float) -> dict:
    t = remap(truth, [(n, truth["dur"], 0.0, 1.0)])
    t["edit"] = {"kind": "cut", "seconds": n}
    return t


def speed_truth(truth: dict, factor: float) -> dict:
    t = remap(truth, [(0.0, truth["dur"], 0.0, factor)])
    t["edit"] = {"kind": "speed", "factor": factor, "method": "resample"}
    return t


def swap_truth(truth: dict, at: float) -> dict:
    d = truth["dur"]
    t = remap(truth, [(at, d, 0.0, 1.0), (0.0, at, d - at, 1.0)])
    # The joint breaks the bar grid and may break the beat: the tempo is not scored across it.
    t["edit"] = {"kind": "swap", "at": at, "joint": _r(d - at)}
    return t


def _minus(spans, a, b):
    out = []
    for s, e in spans:
        if e <= a or s >= b:
            out.append([s, e])
            continue
        if s < a:
            out.append([s, a])
        if e > b:
            out.append([b, e])
    return out


def mute_truth(truth: dict, instrument: str, a: float, b: float, exact: bool) -> dict:
    """`exact` is true for a true multitrack stem, false for a separated stem that bleeds."""
    t = copy.deepcopy(truth)
    if t.get("playing") and instrument in t["playing"]:
        t["playing"][instrument] = _minus(t["playing"][instrument], a, b)
    if instrument == "bass" and t.get("bass_notes"):
        t["bass_notes"] = [n for n in t["bass_notes"] if not a <= n["t"] < b]
    # A leader that is muted leads nothing: that span of the lead truth is not scored.
    lead = []
    for s in t.get("lead", []):
        if s["kind"] == instrument or (s["kind"] in ("head", "trade", "collective") and instrument in ("sax", "trumpet")):
            for x, y in _minus([[s["start"], s["end"]]], a, b):
                lead.append({**s, "start": x, "end": y})
            t.setdefault("disputed", []).append([max(a, s["start"]), min(b, s["end"])])
        else:
            lead.append(s)
    t["lead"] = [s for s in lead if s["end"] > s["start"]]
    t["disputed"] = [d for d in t.get("disputed", []) if d[1] > d[0]]
    t["edit"] = {"kind": "mute", "instrument": instrument, "span": [a, b], "exact": exact}
    return t


if __name__ == "__main__":
    import soundfile as sf

    kind, src, dst, val = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4])
    y, sr = sf.read(src, dtype="float32", always_2d=True)
    assert sr == SR, f"{src}: {sr} Hz, want {SR}"
    sf.write(dst, {"cut": cut, "speed": speed, "swap": swap}[kind](y.mean(axis=1), val), SR)
