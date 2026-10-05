"""Lead-line transcription with basic-pitch (Spotify, ONNX backend), scored on the WJazzD solos.

Run from bench/ in the ML venv: .venvs/ml/bin/python candidates/transcribe.py [track-id ...]

Writes two candidates, each reduced to one line (the loudest note at a time, horn range):
  notes-stem  basic-pitch on the horn stem (Demucs other + vocals)
  notes-mix   basic-pitch on the full mix
Only the WJazzD solo spans are transcribed: that is where the note truth lives.
"""

import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import DATA, PRED, load_truth, tracks, write_json  # noqa: E402

STEMS = DATA / "stems"
SR = 22050


def one_line(events) -> list[dict]:
    """Keep the loudest note where notes overlap. Horn range MIDI 40..96."""
    ev = sorted([e for e in events if 40 <= e[2] <= 96], key=lambda e: -e[3])
    taken, out = [], []
    for s, e, p, amp, _ in ev:
        if any(s < te and e > ts for ts, te in taken):
            continue
        taken.append((s, e))
        out.append({"t": round(float(s), 3), "dur": round(float(e - s), 3), "pitch": int(p)})
    return sorted(out, key=lambda n: n["t"])


def main(ids):
    import librosa
    from basic_pitch import ICASSP_2022_MODEL_PATH
    from basic_pitch.inference import Model, predict

    model = Model(Path(ICASSP_2022_MODEL_PATH).with_suffix(".onnx"))
    for t in tracks():
        tid = t["id"]
        if ids and tid not in ids:
            continue
        try:
            solos = load_truth(tid)["solos"]
        except FileNotFoundError:
            continue
        if not solos or not (STEMS / tid / "run.json").exists():
            continue
        horn = sum(librosa.load(STEMS / tid / f"{s}.wav", sr=SR, mono=True)[0] for s in ("other", "vocals"))
        from common import load_audio
        mix = load_audio(t)
        for name, y in (("notes-stem", horn), ("notes-mix", mix)):
            t0, notes = time.time(), []
            for so in solos:
                a, b = max(0, so["start"] - 1), so["end"] + 1
                with tempfile.NamedTemporaryFile(suffix=".wav") as f:
                    sf.write(f.name, y[int(a * SR):int(b * SR)], SR)
                    _, _, events = predict(f.name, model, onset_threshold=0.5, frame_threshold=0.3,
                                           minimum_note_length=60, minimum_frequency=80, maximum_frequency=1500)
                notes += [{**n, "t": round(n["t"] + a, 3)} for n in one_line(events)]
            rt = round(time.time() - t0, 1)
            write_json(PRED / name / f"{tid}.json", {"notes": notes, "runtime_s": rt})
            print(f"{tid} {name}: {len(notes)} notes, {rt}s", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
