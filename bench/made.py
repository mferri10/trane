"""Clips with a made truth, for the measures that the datasets cannot prove (trane-a87).

Run from bench/ in the ML venv: <ml python> made.py
Writes data/bench/made/<id>.wav (44.1 kHz mono, 90 s) and data/bench/made/made.json: the list of clips with
the truth of each. candidates/stems.py separates them like any track; candidates/features.py measures them.

Every clip starts from the true stems of a JazzSAMBA song, so the bass, the piano and the horns are real.

  swing-<song>-<ratio>   The drums are replaced by one ride stroke, cut from the true drum stem of the song and
                         placed by code: one stroke on every beat of the click, and an offbeat stroke in the
                         second and the fourth beat of each bar, at the made long-short ratio (1.0 to 3.5).
                         Each stroke moves by up to 6 ms at random. Truth: the ratio.
                         The eight JazzSAMBA songs hold only ratios near 1.1 and near 2.0.
  pedal-<song>           The bass is replaced by one bass note, cut from the true bass stem, struck again on
                         every beat: a pedal. Truth: the bass holds one pitch (hold 1, move 0).
  two-<song>             The same with two notes a fifth apart that change every two beats: an ostinato.
                         Truth: hold 0.5, move 0.5. Neither a walk nor a pedal.
  mute-<song>            The bass is silent from 30 s to 60 s. Truth: the bass is out in that span.
"""

import csv
import random
from pathlib import Path

import librosa
import mido
import numpy as np
import soundfile as sf

from common import DATA, write_json

SAMBA = DATA / "datasets" / "jazzsamba" / "JazzSAMBA"
OUT = DATA / "made"
SR = 44100
DUR = 90.0
START = 30.0
RATIOS = (1.0, 1.25, 1.5, 1.75, 2.0, 2.5, 3.0, 3.5)
SONGS = {"freddie": "14-freddie_freeloader", "take-five": "41-take_five", "impressions": "20-impressions"}
RIDE = (45, 51, 53, 59)


def load(d: Path, names: tuple, a: float = START, dur: float = DUR) -> np.ndarray:
    """The mono signal of some stems as it sits in the mono mix, cut to the clip."""
    y = None
    for f in sorted(d.glob("*.flac")):
        if f.stem == "mixture" or ".derived" in f.name or not f.stem.startswith(names):
            continue
        x, sr = sf.read(f, dtype="float32", always_2d=True)
        x = x[int(a * sr): int((a + dur) * sr), 0] * (0.5 if f.stem.endswith(("_left", "_right")) else 1.0)
        y = x if y is None else y[: len(x)] + x[: len(y)]
    return librosa.resample(y, orig_sr=sr, target_sr=SR, res_type="soxr_hq")


def midi_notes(p: Path) -> list[tuple[float, float, int, int]]:
    t, on, out = 0.0, {}, []
    for msg in mido.MidiFile(p):
        t += msg.time
        if msg.type == "note_on" and msg.velocity > 0:
            on[msg.note] = (t, msg.velocity)
        elif msg.type in ("note_off", "note_on") and msg.note in on:
            s, v = on.pop(msg.note)
            out.append((s, t, msg.note, v))
    return sorted(out)


def ride_stroke(d: Path) -> np.ndarray:
    """One ride stroke of the true drum stem: the loudest one with no other drum note within 150 ms before
    and 250 ms after. 250 ms long, with a fade at the end."""
    notes = midi_notes(d / "drums.mid")
    times = np.array([n[0] for n in notes])
    best = None
    for s, _, p, v in notes:
        near = times[(times > s - 0.15) & (times < s + 0.25)]
        if p in RIDE and len(near) == 1 and (best is None or v > best[1]):
            best = (s, v)
    y = load(d, ("drums",), best[0] - 0.005, 0.25)
    y[-int(0.05 * SR):] *= np.linspace(1, 0, int(0.05 * SR))
    return y


def bass_note(d: Path, beat: float) -> tuple[np.ndarray, int]:
    """One bass note of the true bass stem, one beat long: the longest transcribed note."""
    notes = midi_notes(d / "bass.transcribed.derived.mid")
    s, e, p, _ = max((n for n in notes if n[0] > 5), key=lambda n: n[1] - n[0])
    y = load(d, ("bass",), s - 0.005, beat)
    y[-int(0.02 * SR):] *= np.linspace(1, 0, int(0.02 * SR))
    return y, p


def place(sample: np.ndarray, times, n: int, gain: float = 1.0) -> np.ndarray:
    y = np.zeros(n, dtype=np.float32)
    for t in times:
        i = int(t * SR)
        if 0 <= i < n:
            seg = sample[: n - i]
            y[i: i + len(seg)] += gain * seg
    return y


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rng, clips = random.Random(87), []
    rows = {r["song_subdir_basename"]: r for r in csv.DictReader((SAMBA / "songs.csv").open())}
    for name, folder in SONGS.items():
        d, row = SAMBA / "async" / "songs" / folder / "preferred", rows[folder]
        num, bpm = int(row["time_signature_numerator"]), float(row["bpm"])
        beat = 60 / bpm
        bars = [(float(r["start_time"]), float(r["end_time"])) for r in csv.DictReader((d / "annotations" / "bars.csv").open())]
        grid = [(a + (b - a) * k / num - START, k) for a, b in bars for k in range(num)]
        grid = [(t, k) for t, k in grid if 0 <= t < DUR - beat]
        melody, bass, drums = load(d, ("piano", "saxophone", "trumpet")), load(d, ("bass",)), load(d, ("drums",))
        n = min(len(melody), len(bass), len(drums))
        melody, bass, drums = melody[:n], bass[:n], drums[:n]
        stroke = ride_stroke(d)
        level = float(np.sqrt(np.mean(drums ** 2)))
        common = {"song": name, "tempo": bpm, "meter": num, "dur": round(n / SR, 2), "beats": [round(t, 4) for t, _ in grid]}
        for r in RATIOS:
            times = []
            for t, k in grid:
                times.append(t + rng.uniform(-0.006, 0.006))
                if k % 2 == 1:  # the second and the fourth beat carry the offbeat stroke
                    times.append(t + beat * r / (1 + r) + rng.uniform(-0.006, 0.006))
            ride = place(stroke, times, n)
            ride *= level / (float(np.sqrt(np.mean(ride ** 2))) + 1e-9)
            cid = f"swing-{name}-{r}"
            sf.write(OUT / f"{cid}.wav", melody + bass + ride, SR, subtype="PCM_16")
            clips.append({"id": cid, "kind": "swing", "swing_ratio": r, **common})
        note, pitch = bass_note(d, beat)
        fifth = librosa.effects.pitch_shift(note, sr=SR, n_steps=7)
        blevel = float(np.sqrt(np.mean(bass ** 2)))
        for cid, sig, truth in (
                (f"pedal-{name}", place(note, [t for t, _ in grid], n), {"bass_hold": 1.0, "bass_move": 0.0, "state": "pedal", "pitch": pitch}),
                (f"two-{name}", place(note, [t for i, (t, _) in enumerate(grid) if i % 4 < 2], n)
                 + place(fifth, [t for i, (t, _) in enumerate(grid) if i % 4 >= 2], n), {"bass_hold": 0.5, "bass_move": 0.5, "state": "other"})):
            sig *= blevel / (float(np.sqrt(np.mean(sig ** 2))) + 1e-9)
            sf.write(OUT / f"{cid}.wav", melody + drums + sig, SR, subtype="PCM_16")
            clips.append({"id": cid, "kind": "bass", **truth, **common})
        muted = bass.copy()
        muted[int(30 * SR): int(60 * SR)] = 0
        sf.write(OUT / f"mute-{name}.wav", melody + drums + muted, SR, subtype="PCM_16")
        clips.append({"id": f"mute-{name}", "kind": "mute", "bass_out": [30.0, 60.0], **common})
        print(f"{name}: {len(RATIOS)} swing clips, a pedal, an ostinato and a mute at {bpm:.0f} bpm", flush=True)
    write_json(OUT / "made.json", clips)
    print(f"{len(clips)} clips in {OUT}")


if __name__ == "__main__":
    main()
