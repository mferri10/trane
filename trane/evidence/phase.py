"""Bar 1 from a known chord chart, without an ear.

For a span of a tune with a chart of one chord per bar, try every bar grid the beats allow
(each beat phase k of a `meter`-beat bar) and every chorus rotation r. Score each by the mean
cosine between the bar's chroma and the chord template of chart bar (i + r) mod N. The best
pair gives bar 1 of each chorus in the span. `margin` is the lead of the best over the second
best; a small margin means the chart does not decide.
"""

import re

import numpy as np

_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def parse_chord(sym: str) -> tuple[int, np.ndarray] | None:
    """Root pitch class and a weighted 12-bin template. None for N.C. or an unreadable symbol."""
    s = (sym or "").replace("♭", "b").replace("♯", "#").replace("Δ", "maj").strip()
    m = re.match(r"([A-G])([#b]?)(.*)", s)
    if not m:
        return None
    root = (_PC[m[1]] + {"#": 1, "b": -1, "": 0}[m[2]]) % 12
    q = m[3].lstrip(":").split("/")[0]
    third, fifth, seventh = 4, 7, None
    if q.startswith(("maj", "M")):
        seventh = 11 if "7" in q or "9" in q else None
    elif q.startswith(("m7b5", "min7b5", "-7b5", "ø", "hdim")):
        third, fifth, seventh = 3, 6, 10
    elif q.startswith(("dim", "o")):
        third, fifth, seventh = 3, 6, 9 if "7" in q else None
    elif q.startswith(("m", "min", "-")):
        third, seventh = 3, 10 if re.search(r"7|9|11", q) else None
    elif q.startswith(("aug", "+")):
        fifth = 8
    elif re.search(r"7|9|11|13", q):
        seventh = 10
    if "6" in q and seventh is None:
        seventh = 9
    v = np.zeros(12)
    for iv, w in ((0, 1.0), (third, 0.8), (fifth, 0.6), (seventh, 0.5)):
        if iv is not None:
            v[(root + iv) % 12] += w
    return root, v / np.linalg.norm(v)


def bar_chroma_source(y: np.ndarray, sr: int, hop: int = 512) -> tuple[np.ndarray, np.ndarray]:
    import librosa

    ch = librosa.feature.chroma_cqt(y=y, sr=sr, hop_length=hop)
    return ch.T, librosa.times_like(ch, sr=sr, hop_length=hop)


def bar_chroma(chroma: np.ndarray, ct: np.ndarray, starts: np.ndarray) -> np.ndarray:
    out = np.zeros((max(len(starts) - 1, 0), 12))
    for i in range(len(starts) - 1):
        m = (ct >= starts[i]) & (ct < starts[i + 1])
        if m.any():
            v = chroma[m].mean(axis=0)
            out[i] = v / (np.linalg.norm(v) + 1e-9)
    return out


def spans_from_sections(sections: list, anchor: float | None) -> list[tuple[float, float]]:
    starts = sorted({float(s["start"]) for s in sections} | ({float(anchor)} if anchor is not None else set()))
    return [(a, starts[i + 1] if i + 1 < len(starts) else float("inf")) for i, a in enumerate(starts)]


def candidates(chroma, ct, beats, meter: int, chart: list[str], spans) -> list[dict]:
    parsed = [parse_chord(c) for c in chart]
    n = len(chart)
    T = np.array([p[1] if p else np.zeros(12) for p in parsed])
    beats = np.asarray(beats)
    out = []
    for a, b in spans:
        sb = beats[(beats >= a - 0.25) & (beats < b)]
        results = []
        for k in range(meter):
            starts = sb[k::meter]
            X = bar_chroma(chroma, ct, starts)
            if len(X) < 2:
                continue
            idx = np.arange(len(X))
            for r in range(n):
                score = float((X * T[(idx + r) % n]).sum(axis=1).mean())
                first = int((-r) % n)
                if first < len(starts):
                    results.append((score, k, r, starts, first))
        if not results:
            continue
        results.sort(key=lambda x: -x[0])
        score, k, r, starts, first = results[0]
        out.append({
            "start": round(a, 2), "end": None if b == float("inf") else round(b, 2),
            "bar1": round(float(starts[first]), 3),
            "chorusStarts": [round(float(x), 3) for x in starts[first::n]],
            "score": round(score, 3),
            "margin": round(score - results[1][0], 3) if len(results) > 1 else None,
            "alternatives": [{"bar1": round(float(s[3][s[4]]), 3), "score": round(s[0], 3)} for s in results[1:3]],
        })
    return out
