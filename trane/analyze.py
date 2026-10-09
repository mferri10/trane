"""Precompute the per-track analysis the browser draws: waveform peaks, beats, downbeats, curves.

Output: data/analysis/<album>/<track>.json. Run via `uv run python -m trane.analyze`.
It runs the evidence stages `beats` (beat_this, in the ML venv) and `curves` (librosa), then
packs them. Without the ML venv it falls back to librosa beats and says so in `beatsSource`.
"""

import json
import sys

from trane.content import ROOT, load_albums
from trane.evidence import core

OUT = ROOT / "data" / "analysis"


def pack(curves: dict, beats: dict | None) -> dict:
    """The analysis JSON. Shape since trane-a4: `beats` from beat_this, plus `downbeats` and `meter`."""
    out = {k: curves[k] for k in ("duration", "peaks", "curveStep", "localTempo", "pulse", "percussive",
                                  "energy", "boundaries")}
    if beats:
        out |= {"tempo": beats["tempo"], "beats": beats["beats"], "downbeats": beats["downbeats"],
                "meter": beats["meter"], "beatsSource": "beat_this"}
    else:
        out |= {"tempo": curves["librosaTempo"], "beats": curves["librosaBeats"], "downbeats": [],
                "meter": None, "beatsSource": "librosa"}
    return out


def analyze(t: core.Track) -> dict:
    core.run(t, ["curves"])
    try:
        core.run(t, ["beats"])
    except core.MLUnavailable as e:
        print(f"{t.key}: {e}; librosa beats instead", file=sys.stderr)
    return pack(core.load(t, "curves"), core.load(t, "beats"))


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
            data = analyze(core.track(album["id"], track["id"]))
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(json.dumps(data, separators=(",", ":")))


if __name__ == "__main__":
    main(sys.argv[1:])
