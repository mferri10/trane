"""Stem separation with Demucs (htdemucs_6s: drums, bass, piano, guitar, vocals, other) on CPU.

Run from bench/ in the ML venv: .venvs/ml/bin/python candidates/stems.py [track-id ...]
Writes data/bench/stems/<track>/<stem>.wav and the run time to data/bench/stems/<track>/run.json.
Sax and trumpet land in 'other' or 'vocals'.
"""

import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import DATA, audio_path, tracks  # noqa: E402

OUT = DATA / "stems"
MODEL = "htdemucs_6s"


def run(t: dict) -> None:
    dest = OUT / t["id"]
    if (dest / "run.json").exists():
        return
    tmp = OUT / "_tmp"
    t0 = time.time()
    subprocess.run(
        [sys.executable, "-m", "demucs", "-n", MODEL, "-d", "cpu",
         "-o", str(tmp), "--filename", "{stem}.{ext}", str(audio_path(t))],
        check=True,
    )
    secs = round(time.time() - t0, 1)
    dest.mkdir(parents=True, exist_ok=True)
    for f in (tmp / MODEL).glob("*.wav"):
        f.rename(dest / f.name)
    (dest / "run.json").write_text(json.dumps({"model": MODEL, "runtime_s": secs}))
    print(f"{t['id']}: {secs}s", flush=True)


if __name__ == "__main__":
    ids = sys.argv[1:]
    for t in tracks():
        if not ids or t["id"] in ids:
            run(t)
