"""beat_this downbeats with one anchor per section (simulated form spans, trane-a5).

Run from bench/: uv run python candidates/grid_spans.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from candidates.grid import span_chorus_starts  # noqa: E402
from common import PRED, load_pred, tracks, write_json  # noqa: E402

for t in tracks():
    bt = load_pred("beat_this", t["id"])
    if not bt or t.get("no_truth"):
        continue
    write_json(PRED / "beat_this-spans" / f"{t['id']}.json",
               {"chorus_starts": span_chorus_starts(t["id"], bt["downbeats"], t.get("form_bars"))})
