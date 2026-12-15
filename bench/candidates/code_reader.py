"""The code stack as a reader of the clip set: it answers the clips in the shape of a hearing model.

Run from the repo root with the app's venv (it needs the ML venv too):
    uv run python bench/candidates/code_reader.py [clip-id-regex]
Answers go to data/bench/llm/answers/code/<clip>.0.json; listen_score.py scores them like a model.
Evidence per clip lands in data/bench/clip-evidence/<clip>/.

What answers, and from where:
  tempo, beats per bar   the production `beats` stage (beat_this). It gives a tempo for every clip,
                         also when the pulse rule says free
  pulse                  the production `curves` stage: mean pulse steadiness of 0.7 or more is steady
  who leads              the production `lanes` stage: its leader hint. It names a family
                         (horn, piano, bass, drums), never the head, and never sax against trumpet
  instruments, playing   a plain rule on the production stems: a family sounds in a window when its
                         stem is less than 20 dB under the mix
  bass                   a plain rule on the bass stem: absent when the stem is 20 dB under the mix;
                         else pYIN pitch on each beat: walking when 60 % of the beats bring a new
                         note, pedal when one pitch class holds 70 % of them
  chords per bar         a plain rule: the best major or minor triad per half bar (chroma of the
                         mix without the drum stem); the share of half bars with a new triad, times 2
The plain rules are the baseline that trane-a87 improves. Their thresholds were set before any score.
Deterministic: a second run gives the same answer, so one send is enough.
"""

import re
import sys
from pathlib import Path

import librosa
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "bench")]

from clips import CLIPS, manifest  # noqa: E402
from common import DATA, write_json  # noqa: E402

from trane.evidence import core, stages  # noqa: E402

OUT = DATA / "llm" / "answers" / "code"
SR = stages.SR
QUIET_DB = -20.0  # a stem this far under the mix does not sound
FAMILY_STEMS = {"drums": ["drums"], "bass": ["bass"], "piano": ["piano"], "guitar": ["guitar"], "horn": ["other", "vocals"]}
PULSE_STEADY = 0.7


def rms(y: np.ndarray, a: float, b: float) -> float:
    seg = y[int(a * SR):int(b * SR)]
    return float(np.sqrt(np.mean(seg ** 2))) if len(seg) else 0.0


def bass_state(bass: np.ndarray, mix: np.ndarray, beats: np.ndarray, a: float, b: float, f0, times) -> str:
    if 20 * np.log10(rms(bass, a, b) / (rms(mix, a, b) + 1e-9) + 1e-9) < QUIET_DB:
        return "absent"
    bs = beats[(beats >= a) & (beats < b)]
    if len(bs) < 8:
        return "other"
    pitch = []
    for x, y in zip(bs, np.r_[bs[1:], b]):
        seg = f0[(times >= x) & (times < y)]
        seg = seg[~np.isnan(seg)]
        if len(seg) >= 3:
            pitch.append(int(round(float(np.median(librosa.hz_to_midi(seg))))))
    if len(pitch) < 0.5 * len(bs):
        return "other"
    moves = float(np.mean(np.diff(pitch) != 0))
    top = np.bincount(np.array(pitch) % 12, minlength=12).max() / len(pitch)
    return "walking" if moves >= 0.6 else "pedal" if top >= 0.7 else "other"


def chords_per_bar(harm: np.ndarray, beats: np.ndarray, meter: int | None):
    """Share of half bars whose best triad differs from the one before, times 2."""
    if not meter or len(beats) < 4 * meter:
        return None
    half = max(1, meter // 2)
    marks = beats[::half]
    chroma = librosa.feature.chroma_cqt(y=harm, sr=SR, hop_length=512)
    frames = librosa.time_to_frames(marks, sr=SR, hop_length=512)
    seg = librosa.util.sync(chroma, frames, aggregate=np.median)[:, 1:-1]
    major, minor = np.zeros(12), np.zeros(12)
    major[[0, 4, 7]], minor[[0, 3, 7]] = 1, 1
    templates = np.array([np.roll(t, k) for t in (major, minor) for k in range(12)])
    best = (templates @ librosa.util.normalize(seg, axis=0)).argmax(axis=0)
    if len(best) < 4:
        return None
    return round(float(np.mean(np.diff(best) != 0)) * meter / half, 2)


def read(cid: str, dur: float) -> dict:
    t = core.Track(cid, CLIPS / f"{cid}.wav", DATA / "clip-evidence" / cid)
    core.run(t, ["stems", "beats", "curves", "lanes"], log=lambda m: None)
    b, cv, ln = core.load(t, "beats"), core.load(t, "curves"), core.load(t, "lanes")
    stem = {k: librosa.load(stages.stem_file(t, k), sr=SR, mono=True)[0] for k in stages.STEM_NAMES}
    n = min(len(v) for v in stem.values())
    fam = {k: sum(stem[s][:n] for s in names) for k, names in FAMILY_STEMS.items()}
    mix = sum(v[:n] for v in stem.values())
    beats = np.array(b["beats"])
    steady = float(np.mean(cv["pulse"])) >= PULSE_STEADY
    f0, _, _ = librosa.pyin(fam["bass"], fmin=librosa.note_to_hz("E1"), fmax=librosa.note_to_hz("G3"), sr=SR,
                            frame_length=4096, hop_length=1024)
    times = librosa.times_like(f0, sr=SR, hop_length=1024)

    def sounding(a, bb):
        return [k for k, y in fam.items() if 20 * np.log10(rms(y, a, bb) / (rms(mix, a, bb) + 1e-9) + 1e-9) >= QUIET_DB]

    lead = [{"t": s["start"], "lead": s["kind"]} for s in ln["leader"]]
    at = lambda x: next((s["lead"] for s in reversed(lead) if s["t"] <= x), None)
    edges = list(range(0, int(dur), 10)) + [dur]
    if len(edges) > 2 and edges[-1] - edges[-2] < 5:
        edges.pop(-2)
    return {
        "instruments": sounding(0, dur),
        "windows": [{"from": a, "to": bb, "playing": sounding(a, bb), "lead": at((a + bb) / 2),
                     "bass": bass_state(fam["bass"], mix, beats, a, bb, f0, times)} for a, bb in zip(edges, edges[1:])],
        "lead_changes": lead,
        "pulse": "steady" if steady else "free",
        "tempo_bpm": b["tempo"],
        "beats_per_bar": b["meter"],
        "chords_per_bar": chords_per_bar(mix - fam["drums"], beats, b["meter"]),
        "_pulse_steadiness": round(float(np.mean(cv["pulse"])), 3),
    }


def main(pattern: str | None) -> None:
    for c in manifest():
        dest = OUT / f"{c['id']}.0.json"
        if dest.exists() or (pattern and not re.search(pattern, c["id"])):
            continue
        write_json(dest, {"reader": "code", "clip": c["id"], "send": 0, "titled": False, "answer": read(c["id"], c["dur"])})
        print(c["id"], flush=True)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
