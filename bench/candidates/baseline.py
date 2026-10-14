"""Baseline predictions: today's pipeline.

- librosa: trane.analyze alone. Beats from the librosa tracker, sections from its novelty boundaries.
  Downbeats and chorus starts use the shared grid rule (candidates/grid.py): one anchor, 4 beats
  per bar, the known form length.
- current: what the app shows today. The YAML form anchor plus the analysis beats give the bar
  grid (the same rule as barStarts in app/src/app/core/viz.ts). Sections come from the YAML.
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
from candidates.grid import anchor, chorus_starts  # noqa: E402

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
        # The librosa grid: the app's barStarts rule with 4 beats per bar from the shared anchor.
        a = anchor(t["id"])
        down = bar_starts({"anchor": a, "beatsPerBar": 4}, an["beats"]) if a is not None else []
        lib = {
            "beats": an["beats"],
            "downbeats": down,
            "chorus_starts": chorus_starts(t["id"], down, t.get("form_bars")),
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
