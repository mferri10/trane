"""beat_this (CPJKU, 2024): a transformer beat and downbeat tracker. CPU, no DBN post-processing.

Run from bench/ in the ML venv: .venvs/ml/bin/python candidates/beat_this_run.py [track-id ...]
Chorus starts use the shared grid rule (candidates/grid.py) on beat_this's own downbeats.
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from candidates.grid import chorus_starts  # noqa: E402
from common import PRED, audio_path, tracks, write_json  # noqa: E402


def main(ids):
    from beat_this.inference import File2Beats

    f2b = File2Beats(checkpoint_path="final0", device="cpu", dbn=False)
    for t in tracks():
        if ids and t["id"] not in ids:
            continue
        t0 = time.time()
        beats, downbeats = f2b(str(audio_path(t)))
        rt = round(time.time() - t0, 1)
        beats, downbeats = [round(float(x), 3) for x in beats], [round(float(x), 3) for x in downbeats]
        write_json(PRED / "beat_this" / f"{t['id']}.json", {
            "beats": beats, "downbeats": downbeats,
            "chorus_starts": chorus_starts(t["id"], downbeats, t.get("form_bars")),
            "runtime_s": rt,
        })
        print(f"{t['id']}: {rt}s, {len(beats)} beats, {len(downbeats)} downbeats", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
