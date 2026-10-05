"""Precompute per-track analysis: waveform peaks, beats, tempo, pulse clarity, texture.

Output: data/analysis/<album>/<track>.json. Run via `uv run python -m trane.analyze`.
"""

import json
import sys
from pathlib import Path

import librosa
import numpy as np

from trane.content import MUSIC_ROOT, load_albums

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "analysis"

SR = 22050
HOP = 512
PEAK_BINS = 1600
CURVE_STEP = 0.5  # seconds per point for the slow curves


def _resample_curve(values, frame_times, duration):
    grid = np.arange(0, duration, CURVE_STEP)
    return np.interp(grid, frame_times, values).round(3).tolist()


def analyze(path: Path) -> dict:
    y, sr = librosa.load(path, sr=SR, mono=True)
    duration = len(y) / sr

    # Waveform peaks (max abs per bin), normalised to the loudest bin.
    bins = np.array_split(np.abs(y), PEAK_BINS)
    peaks = np.array([b.max() if len(b) else 0.0 for b in bins])
    peaks = (peaks / (peaks.max() or 1)).round(3).tolist()

    onset_env = librosa.onset.onset_strength(y=y, sr=sr, hop_length=HOP)
    frame_times = librosa.frames_to_time(np.arange(len(onset_env)), sr=sr, hop_length=HOP)

    tempo, beat_frames = librosa.beat.beat_track(
        onset_envelope=onset_env, sr=sr, hop_length=HOP, tightness=120
    )
    beats = librosa.frames_to_time(beat_frames, sr=sr, hop_length=HOP).round(3).tolist()

    # Local tempo from a sliding tempogram (6 s windows).
    win = int(6 * sr / HOP)
    tg = librosa.feature.tempogram(onset_envelope=onset_env, sr=sr, hop_length=HOP, win_length=win)
    local_tempo = librosa.feature.tempo(
        onset_envelope=onset_env, sr=sr, hop_length=HOP, aggregate=None, ac_size=8
    )

    # Pulse steadiness: does the dominant tempo stay put? Take the strongest
    # tempogram lag per frame, fold octaves (so half/double time count as the same
    # pulse), and measure how concentrated that phase is over a 12 s window.
    # Calibrated on this library: Rollins swing ~0.95-1.0, Ayler ~0.4, drum solos
    # that play across the beat dip in between.
    lags_bpm = librosa.tempo_frequencies(tg.shape[0], sr=sr, hop_length=HOP)
    band = (lags_bpm > 60) & (lags_bpm < 300)
    dominant = lags_bpm[band][tg[band].argmax(axis=0)]
    phase = np.exp(2j * np.pi * (np.log2(dominant) % 1))
    w = int(12 * sr / HOP)
    resultant = np.abs(np.convolve(phase, np.ones(w) / w, mode="same"))
    clarity = np.clip((resultant - 0.3) / 0.65, 0, 1)

    # Texture: share of energy in the percussive layer (drum solos spike here).
    S = np.abs(librosa.stft(y, hop_length=HOP))
    H, P = librosa.decompose.hpss(S)
    h_e, p_e = (H**2).sum(axis=0), (P**2).sum(axis=0)
    perc = p_e / (h_e + p_e + 1e-9)
    perc = np.convolve(perc, np.ones(43) / 43, mode="same")
    rms = librosa.feature.rms(S=S, hop_length=HOP)[0]
    rms = np.convolve(rms, np.ones(43) / 43, mode="same")
    rms = rms / (rms.max() or 1)

    # Candidate section boundaries: novelty on a beat-free MFCC self-similarity.
    mfcc = librosa.feature.mfcc(y=y, sr=sr, hop_length=HOP, n_mfcc=13)
    chroma = librosa.feature.chroma_cqt(y=y, sr=sr, hop_length=HOP)
    feats = np.vstack([librosa.util.normalize(mfcc, axis=1), chroma])
    pooled = librosa.util.sync(feats, np.arange(0, feats.shape[1], int(2 * sr / HOP)))
    k = max(4, int(duration // 35))
    bounds = librosa.segment.agglomerative(pooled, k)
    bound_times = (bounds * 2.0).round(1).tolist()

    t = frame_times[: len(clarity)]
    return {
        "duration": round(duration, 3),
        "tempo": round(float(np.atleast_1d(tempo)[0]), 1),
        "peaks": peaks,
        "beats": beats,
        "curveStep": CURVE_STEP,
        "localTempo": _resample_curve(local_tempo[: len(t)], t, duration),
        "pulse": _resample_curve(clarity, t, duration),
        "percussive": _resample_curve(perc[: len(t)], t, duration),
        "energy": _resample_curve(rms[: len(t)], t, duration),
        "boundaries": [b for b in bound_times if b > 0],
    }


def main(only: list[str]):
    for album in load_albums().values():
        for track in album["allTracks"]:
            key = f"{album['id']}/{track['id']}"
            if only and not any(o in key for o in only):
                continue
            dest = OUT / album["id"] / f"{track['id']}.json"
            if dest.exists() and not only:
                continue
            print(f"analyzing {key} …", flush=True)
            data = analyze(MUSIC_ROOT / album["dir"] / track["file"])
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(json.dumps(data, separators=(",", ":")))


if __name__ == "__main__":
    main(sys.argv[1:])
