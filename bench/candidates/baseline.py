"""Baseline predictions: today's pipeline.

- librosa: trane.analyze alone. Beats from the librosa tracker, sections from its novelty boundaries.
  It has no downbeats and no chorus starts: the app needs a human anchor for those.
- current: what the app shows today. The YAML form anchor plus the analysis beats give the bar
  grid (the same rule as barStarts in web/app.js). Sections come from the YAML.
  Only tracks with YAML markers get a 'current' prediction.

Run from bench/: uv run python candidates/baseline.py
"""

import sys
import time
from pathlib import Path

import numpy as np
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import PRED, ROOT, audio_path, tracks, write_json  # noqa: E402

sys.path.insert(0, str(ROOT))
from trane import analyze as A  # noqa: E402

# Bench track id -> (album yaml, track id in the yaml)
YAML = {
    "blue-7": ("saxophone-colossus", "blue-7"),
    "st-thomas": ("saxophone-colossus", "st-thomas"),
    "ghosts": ("spiritual-unity", "ghosts-first-variation"),
}


def yaml_track(album: str, tid: str) -> dict:
    a = yaml.safe_load((ROOT / "content" / "albums" / f"{album}.yaml").read_text())
    for t in a["tracks"]:
        if t.get("id") == tid or _slug(t["title"]) == tid:
            return t
    raise KeyError(tid)


def _slug(s: str) -> str:
    import re

    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def bar_starts(form: dict, beats: list[float]) -> list[float]:
    bpb = max(1, round(form["beatsPerBar"]))
    i0 = int(np.abs(np.array(beats) - form["anchor"]).argmin())
    return [form["anchor"]] + [beats[i] for i in range(i0 + bpb, len(beats), bpb)]


def main():
    for t in tracks():
        t0 = time.time()
        an = A.analyze(audio_path(t))
        rt = round(time.time() - t0, 1)
        lib = {
            "beats": an["beats"],
            "downbeats": [],
            "chorus_starts": [],
            "sections": [{"start": b} for b in [0.0] + an["boundaries"]],
            "tempo": an["tempo"],
            "runtime_s": rt,
        }
        write_json(PRED / "librosa" / f"{t['id']}.json", lib)
        print(f"{t['id']}: librosa {rt}s, tempo {an['tempo']}")
        if t["id"] in YAML:
            yt = yaml_track(*YAML[t["id"]])
            cur = {"beats": an["beats"], "downbeats": [], "chorus_starts": [], "runtime_s": rt}
            if "form" in yt:
                f = yt["form"]
                bs = bar_starts(f, an["beats"])
                cur["downbeats"] = bs
                cur["chorus_starts"] = bs[:: f["bars"]]
            cur["sections"] = [{"start": s["start"], "kind": s["kind"]} for s in yt.get("sections", [])]
            write_json(PRED / "current" / f"{t['id']}.json", cur)


if __name__ == "__main__":
    main()
