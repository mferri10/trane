"""Score each separator against the true stems of the JazzSAMBA songs (trane-a87).

Run from bench/ in the ML venv: <ml python> sep_score.py [separator ...]
Needs data/bench/stems/<separator>/<song>/ (candidates/stems.py) for the `samba` songs of tracks.yaml.
Writes data/bench/sep_scores.json and prints one table per metric.

A JazzSAMBA song is recorded one instrument at a time, and its mixture is the plain sum of its stems. So the
true signal of each family is known. Per family and song:
  sdr      signal-to-distortion ratio in dB: 10 log10(|s|^2 / |s - e|^2), the true signal s against the estimate e
  si_sdr   the same after the best gain on the true signal: a level error costs nothing
  onset_f  onset F-measure (50 ms window): onsets of the estimate against onsets of the true stem, both from
           librosa's spectral flux. It asks if the attacks survive, which the SDR does not ("Beyond SDR",
           arXiv 2609.04224)

Families: drums, bass, piano, horn (saxophone + trumpet), melody (horn + piano: what a separator with no
piano stem gives as one part), sax and trumpet (only for a separator that splits the horns).
"""

import sys

import librosa
import mir_eval
import numpy as np
import soundfile as sf
import yaml

from candidates.stems import OUT as STEMS, SEPARATORS
from common import BENCH, DATA, write_json

SAMBA = DATA / "datasets" / "jazzsamba" / "JazzSAMBA" / "async" / "songs"
SR = 44100
TRUE = {"drums": ["drums"], "bass": ["bass"], "piano": ["piano"], "horn": ["saxophone", "trumpet"],
        "melody": ["saxophone", "trumpet", "piano"], "sax": ["saxophone"], "trumpet": ["trumpet"]}
METRICS = ["sdr", "si_sdr", "onset_f"]


def true_family(d, names: list[str]) -> np.ndarray:
    """The mono signal of a family as it sits in the mono mix: a left or right file counts half."""
    y = None
    for f in sorted(d.glob("*.flac")):
        if f.stem == "mixture" or ".derived" in f.name or not f.stem.startswith(tuple(names)):
            continue
        x, sr = sf.read(f, dtype="float32", always_2d=True)
        x = x[:, 0] * (0.5 if f.stem.endswith(("_left", "_right")) else 1.0)
        y = x if y is None else y[: len(x)] + x[: len(y)]
    return librosa.resample(y, orig_sr=sr, target_sr=SR, res_type="soxr_hq")


def estimate(sep: str, tid: str, family: str) -> np.ndarray | None:
    fam = SEPARATORS[sep]["families"]
    if family == "melody":
        stems = fam["horn"] + fam.get("piano", [])
    elif family == "trumpet":
        stems = fam.get("brass")
    else:
        stems = fam.get(family)
    if not stems:
        return None
    y = None
    for s in stems:
        x, sr = sf.read(STEMS / sep / tid / f"{s}.flac", dtype="float32", always_2d=True)
        assert sr == SR, (sep, tid, s, sr)
        y = x[:, 0] if y is None else y[: len(x)] + x[: len(y), 0]
    return y


def sdr(s: np.ndarray, e: np.ndarray) -> float:
    return float(10 * np.log10(np.sum(s ** 2) / (np.sum((s - e) ** 2) + 1e-12) + 1e-12))


def si_sdr(s: np.ndarray, e: np.ndarray) -> float:
    target = np.dot(e, s) / (np.dot(s, s) + 1e-12) * s
    return float(10 * np.log10(np.sum(target ** 2) / (np.sum((e - target) ** 2) + 1e-12) + 1e-12))


def onsets(y: np.ndarray) -> np.ndarray:
    return librosa.onset.onset_detect(y=y, sr=SR, hop_length=256, units="time", backtrack=False)


def main(seps) -> None:
    songs = yaml.safe_load((BENCH / "tracks.yaml").read_text())["samba"]
    seps = seps or [s for s in SEPARATORS if (STEMS / s).exists()]
    res, true_cache = {}, {}
    for t in songs:
        d = SAMBA / t["dir"] / "preferred"
        true_cache = {fam: true_family(d, names) for fam, names in TRUE.items()}
        true_on = {fam: onsets(y) for fam, y in true_cache.items()}
        for sep in seps:
            if not (STEMS / sep / t["id"] / "run.json").exists():
                continue
            row = {}
            for fam, s in true_cache.items():
                e = estimate(sep, t["id"], fam)
                if e is None:
                    continue
                n = min(len(s), len(e))
                row[fam] = {"sdr": round(sdr(s[:n], e[:n]), 2), "si_sdr": round(si_sdr(s[:n], e[:n]), 2),
                            "onset_f": round(float(mir_eval.onset.f_measure(true_on[fam], onsets(e[:n]), window=0.05)[0]), 3)}
            res.setdefault(sep, {})[t["id"]] = row
            print(sep, t["id"], {k: v["sdr"] for k, v in row.items()}, flush=True)
    write_json(DATA / "sep_scores.json", res)
    for m in METRICS:
        print(f"\n{m}: median over the songs")
        print(f"{'':18s}" + "".join(f"{f:>9s}" for f in TRUE))
        for sep, rows in res.items():
            cells = []
            for fam in TRUE:
                vals = [r[fam][m] for r in rows.values() if fam in r]
                cells.append(f"{np.median(vals):9.2f}" if vals else f"{'':>9s}")
            print(f"{sep:18s}" + "".join(cells))


if __name__ == "__main__":
    main(sys.argv[1:])
