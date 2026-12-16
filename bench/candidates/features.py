"""The measured features on the bench tracks, from the stems of each separator (trane-a87).

Run from the repo root with the app's venv (the beats need the ML venv too):
    uv run python bench/candidates/features.py [--source NAME ...] [--jobs N] [track-id ...]

A source is a separator of candidates/stems.py whose stems are in data/bench/stems/<separator>/, or `true`:
the true stems of a JazzSAMBA song, or `mix`: no stems, only the measures that read the mix and the beats (the
swing ratio, the tempo, the steadiness). The clips with a made truth (bench/made.py) run too. Writes data/bench/pred/features@<source>/<track>.json; feature_score.py
scores them. The measures are the functions of trane/evidence/features.py, the code of the `features` stage.
The beats are the production `beats` stage on the bench audio (data/bench/evidence/<track>/).

Per track and source:
  beat_level         1, or 2 when the tracked beats were doubled to the quarter note
  swing_ratio        from the mix, which needs no separator; swing_ratio_drums from the drum stem
  density.<family>   onsets per beat of the horn, the piano, the bass and the drums
  bass_*             out, move, hold, walk, pedal, and the timeline of states
  harmony_rate       triad changes per four beats, from the piano stem plus the bass stem (the horn part of
                     a separator with no piano stem stands in, and holds the horns too)
  tempo, tempo_drift, beat_steady, grid_share   from the beats
"""

import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import librosa
import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "bench")]

from candidates.stems import OUT as STEMS, SEPARATORS, catalogue, spec  # noqa: E402
from common import BENCH, DATA, PRED, write_json  # noqa: E402

from trane.evidence import core, features as F  # noqa: E402

SAMBA = DATA / "datasets" / "jazzsamba" / "JazzSAMBA" / "async" / "songs"
TRUE = {"drums": ["drums"], "bass": ["bass"], "piano": ["piano"], "horn": ["saxophone", "trumpet"]}
SR = F.SR


def samba_dir(tid: str) -> Path | None:
    t = next((x for x in yaml.safe_load((BENCH / "tracks.yaml").read_text())["samba"] if x["id"] == tid), None)
    return SAMBA / t["dir"] / "preferred" if t else None


def true_family(d: Path, names: list[str]) -> np.ndarray:
    """The mono signal of a family as it sits in the mono mix: a left or right file counts half."""
    y = None
    for f in sorted(d.glob("*.flac")):
        if f.stem == "mixture" or ".derived" in f.name or not f.stem.startswith(tuple(names)):
            continue
        x = librosa.load(f, sr=SR, mono=True)[0] * (0.5 if f.stem.endswith(("_left", "_right")) else 1.0)
        y = x if y is None else y[: len(x)] + x[: len(y)]
    return y


def families(source: str, tid: str) -> dict[str, np.ndarray] | None:
    if source == "mix":
        return {}
    if source == "true":
        d = samba_dir(tid)
        return {k: true_family(d, v) for k, v in TRUE.items()} if d else None
    if not (STEMS / source / tid / "run.json").exists():
        return None
    out = {}
    for fam in ("drums", "bass", "piano", "horn"):
        names = spec(source)["families"].get(fam)
        if names:
            ys = [librosa.load(STEMS / source / tid / f"{s}.flac", sr=SR, mono=True)[0] for s in names]
            n = min(len(y) for y in ys)
            out[fam] = sum(y[:n] for y in ys)
    return out


def beats_of(tid: str, audio: Path) -> dict:
    t = core.Track(tid, audio, DATA / "evidence" / tid)
    core.run(t, ["beats"], log=lambda m: None)
    return core.load(t, "beats")


def one(job: tuple[str, str, str]) -> str:
    source, tid, audio = job
    dest = PRED / f"features@{source}" / f"{tid}.json"
    if dest.exists():
        return f"{source} {tid}: kept"
    fam = families(source, tid)
    if fam is None:
        return f"{source} {tid}: no stems"
    b = beats_of(tid, Path(audio))
    mix = librosa.load(audio, sr=SR, mono=True)[0]
    n = min([len(mix)] + [len(y) for y in fam.values()])
    mix, fam = mix[:n], {k: y[:n] for k, y in fam.items()}
    dur = n / SR
    m = F.measures(fam, mix, np.array(b["beats"]), dur)
    write_json(dest, {"source": source, "duration": round(dur, 2), "tracked_tempo": b["tempo"], "measures": m})
    val = lambda k: (m.get(k) or {}).get("value")  # noqa: E731
    return f"{source} {tid}: beat x{val('beat_level')}, tempo {val('tempo')}, swing {val('swing_ratio')} " \
           f"(drums {val('swing_ratio_drums')}), move {val('bass_move')}, hold {val('bass_hold')}, harmony {val('harmony_rate')}"


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("ids", nargs="*")
    ap.add_argument("--source", action="append")
    ap.add_argument("--jobs", type=int, default=8)
    a = ap.parse_args(argv)
    sources = a.source or sorted(p.name for p in STEMS.iterdir() if p.name.split(".run")[0] in SEPARATORS) + ["true", "mix"]
    cat = catalogue("all")
    for tid, audio in cat.items():  # the beats first, one at a time: the ML venv uses every core it gets
        if not a.ids or tid in a.ids:
            beats_of(tid, audio)
    jobs = [(s, tid, str(audio)) for s in sources for tid, audio in cat.items() if not a.ids or tid in a.ids]
    # Compile librosa's pitch tracker once, here: workers that compile it at the same time corrupt its cache on disk.
    F.bass_f0(np.sin(2 * np.pi * 80 * np.arange(SR) / SR).astype(np.float32))
    with ProcessPoolExecutor(max_workers=a.jobs) as pool:
        for line in pool.map(one, jobs):
            if not line.endswith(("kept", "no stems")):
                print(line, flush=True)


if __name__ == "__main__":
    main()
