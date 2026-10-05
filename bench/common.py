"""Shared paths and helpers for the listening bench."""

import json
import os
from pathlib import Path

import librosa
import numpy as np
import yaml

BENCH = Path(__file__).resolve().parent
ROOT = BENCH.parent
DATA = ROOT / "data" / "bench"
DATASETS = DATA / "datasets"
CACHE = DATA / "cache"
PRED = DATA / "pred"
TRUTH = BENCH / "truth"
MUSIC = Path(os.environ.get("TRANE_MUSIC", "/mnt/media1/Music"))

SR = 22050


def tracks() -> list[dict]:
    return yaml.safe_load((BENCH / "tracks.yaml").read_text())["tracks"]


def track(tid: str) -> dict:
    return next(t for t in tracks() if t["id"] == tid)


def audio_path(t: dict) -> Path:
    return MUSIC / t["audio"]


def load_audio(t: dict, sr: int = SR) -> np.ndarray:
    """Mono audio, cached as .npy so repeated runs skip the mp3 decode."""
    dest = CACHE / f"{t['id']}.{sr}.npy"
    if dest.exists():
        return np.load(dest)
    y, _ = librosa.load(audio_path(t), sr=sr, mono=True)
    dest.parent.mkdir(parents=True, exist_ok=True)
    np.save(dest, y.astype(np.float32))
    return y


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1))


def read_json(path: Path):
    return json.loads(path.read_text())


def load_truth(tid: str) -> dict:
    return read_json(TRUTH / f"{tid}.json")


def load_pred(cand: str, tid: str) -> dict | None:
    p = PRED / cand / f"{tid}.json"
    return read_json(p) if p.exists() else None


PITCH_CLASSES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
_PC = {n: i for i, n in enumerate(PITCH_CLASSES)}
_PC.update({"Db": 1, "D#": 3, "Gb": 6, "G#": 8, "A#": 10, "Cb": 11, "B#": 0, "E#": 5, "Fb": 4})


def root_pc(chord: str) -> int | None:
    """Pitch class of a chord symbol's root ('Eb:maj7', 'C69', 'F#-7'); None for N/NC."""
    if not chord or chord[0] not in "ABCDEFG":
        return None
    name = chord[:2] if len(chord) > 1 and chord[1] in "#b" else chord[:1]
    return _PC[name]
