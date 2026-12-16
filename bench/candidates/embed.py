"""Embeddings of the library tracks, for the embedding bench (trane-a87).

Run on the machine with the graphics card, in an environment that has torch, transformers and muq:
    python candidates/embed.py --model mert|muq|clap --list tracks.tsv [--stems DIR --families drums,bass,piano,horn]

`tracks.tsv` has one line per track: `<record>/<slug>` TAB the audio path under TRANE_MUSIC. The store at home
writes it (see bench/README.md). The embedding code is trane/evidence/_ml.py, the code of the `embed` stage.
Writes data/bench/embed/<model>/<record>/<slug>.json: {parts: {mix: {vector, windows, of}, <family>: ...}}.
With --stems, each family is the sum of its stems under DIR/<record>/<slug>/ (stems.py names them).
"""

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "bench")]

from candidates.stems import SEPARATORS  # noqa: E402

from trane.evidence import _ml  # noqa: E402

MUSIC = Path(os.environ.get("TRANE_MUSIC", "/mnt/media1/Music"))
OUT = ROOT / "data" / "bench" / "embed"


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--model", required=True, choices=sorted(_ml.EMBEDDERS))
    ap.add_argument("--list", required=True)
    ap.add_argument("--stems", help="a folder of stems: <record>/<slug>/<stem>.flac")
    ap.add_argument("--separator", help="the separator that made the stems, for its families")
    a = ap.parse_args(argv)
    for line in Path(a.list).read_text().splitlines():
        tid, rel = line.split("\t")
        tag = a.model + (f"@{a.separator}" if a.stems else "")
        dest = OUT / tag / f"{tid}.json"
        if dest.exists():
            continue
        parts = {}
        if not a.stems:
            parts["mix"] = _ml.embed_file(a.model, str(MUSIC / rel))
        else:
            d = Path(a.stems) / tid
            for fam in ("drums", "bass", "piano", "horn"):
                names = SEPARATORS[a.separator]["families"].get(fam)
                if not names or not all((d / f"{s}.flac").exists() for s in names):
                    continue
                ys = [sf.read(d / f"{s}.flac", dtype="float32", always_2d=True) for s in names]
                n = min(len(y) for y, _ in ys)
                with tempfile.NamedTemporaryFile(suffix=".wav") as f:
                    sf.write(f.name, np.sum([y[:n, 0] for y, _ in ys], axis=0), ys[0][1])
                    parts[fam] = _ml.embed_file(a.model, f.name)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps({"model": a.model, "parts": parts}))
        print(tid, {k: v["windows"] for k, v in parts.items()}, flush=True)


if __name__ == "__main__":
    main()
