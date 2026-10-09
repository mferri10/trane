"""The heavy stages. Runs only inside the ML venv (Python 3.12, torch), as a subprocess.

    <ml python> -m trane.evidence._ml stems <audio> <out_dir>
    <ml python> -m trane.evidence._ml beats <audio> <out.json>
    <ml python> -m trane.evidence._ml notes <out.json> <stem.opus> [<stem.opus> ...]

Imports nothing from the rest of trane: the ML venv has none of the server's dependencies.
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

DEMUCS_MODEL = "htdemucs_6s"


def stems(audio: str, out: str) -> None:
    """Demucs htdemucs_6s on CPU. Writes <out>/<stem>.wav: drums, bass, piano, guitar, vocals, other.
    WAV, never mp3: the mp3 encoder is slower than the separation."""
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=Path(out).parent) as tmp:  # same disk: a rename, not a copy
        subprocess.run(
            [sys.executable, "-m", "demucs", "-n", DEMUCS_MODEL, "-d", "cpu",
             "-o", tmp, "--filename", "{stem}.{ext}", audio],
            check=True,
        )
        Path(out).mkdir(parents=True, exist_ok=True)
        for f in (Path(tmp) / DEMUCS_MODEL).glob("*.wav"):
            f.replace(Path(out) / f.name)


def beats(audio: str, out: str) -> None:
    """beat_this (CPJKU 2024), final0 checkpoint, no DBN."""
    from beat_this.inference import File2Beats

    b, d = File2Beats(checkpoint_path="final0", device="cpu", dbn=False)(audio)
    Path(out).write_text(json.dumps({
        "beats": [round(float(x), 3) for x in b],
        "downbeats": [round(float(x), 3) for x in d],
    }))


def one_line(events) -> list[dict]:
    """Keep the loudest note where notes overlap. Horn range MIDI 40..96."""
    ev = sorted([e for e in events if 40 <= e[2] <= 96], key=lambda e: -e[3])
    taken, kept = [], []
    for s, e, p, _amp, _ in ev:
        if any(s < te and e > ts for ts, te in taken):
            continue
        taken.append((s, e))
        kept.append({"t": round(float(s), 3), "dur": round(float(e - s), 3), "pitch": int(p)})
    return sorted(kept, key=lambda n: n["t"])


def notes(out: str, *paths: str) -> None:
    """basic-pitch (ONNX) on the sum of the given stems, reduced to one line."""
    import soundfile as sf
    from basic_pitch import ICASSP_2022_MODEL_PATH
    from basic_pitch.inference import Model, predict

    y, sr = None, None
    for p in paths:
        x, sr = sf.read(p, dtype="float32", always_2d=True)
        x = x.mean(axis=1)
        y = x if y is None else y[: len(x)] + x[: len(y)]
    model = Model(Path(ICASSP_2022_MODEL_PATH).with_suffix(".onnx"))
    with tempfile.NamedTemporaryFile(suffix=".wav") as f:
        sf.write(f.name, y, sr)
        _, _, events = predict(f.name, model, onset_threshold=0.5, frame_threshold=0.3,
                               minimum_note_length=60, minimum_frequency=80, maximum_frequency=1500)
    Path(out).write_text(json.dumps({"notes": one_line(events)}))


if __name__ == "__main__":
    {"stems": stems, "beats": beats, "notes": notes}[sys.argv[1]](*sys.argv[2:])
