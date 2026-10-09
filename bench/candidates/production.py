"""The production evidence stages (trane/evidence) on the bench tracks, as candidates.

Run from the repo root with the app's venv (it needs the ML venv too):
    uv run python bench/candidates/production.py [track-id ...]
Evidence goes to data/bench/evidence/<track>/, predictions to data/bench/pred/<candidate>/.

Candidates:
  prod-beats   beat_this beats and downbeats; chorus starts by the one-anchor rule (grid.py)
  prod-grid    the app's bar rule (trane.listen.bar_starts = web barStarts) from the one anchor
  prod-lanes   the lanes' leader hint as sections (who, who family, section F)
  prod-notes   basic-pitch on the horn stem, whole track
  chart-phase  bar 1 per truth section from the chord chart (trane/evidence/phase.py); no anchor
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "bench")]

from candidates.grid import anchor, chorus_starts  # noqa: E402
from common import DATA, PRED, audio_path, load_truth, tracks, write_json  # noqa: E402

from trane.evidence import core, phase, stages  # noqa: E402
from trane.listen import bar_starts  # noqa: E402


def chart(tr: dict, n: int) -> list[str]:
    """The tune's chart: the chords of the first truth chorus that has chords, one per bar.
    (A drum intro is a chorus of N.C.; its chart scores every candidate 0.)"""
    for cs in tr["chorus_starts"]:
        bars = [b["chord"] for b in tr["bars"] if b["t"] >= cs - 0.05][:n]
        if any(c != "N" for c in bars):
            return bars
    return []


def main(ids):
    for bt in tracks():
        tid = bt["id"]
        if ids and tid not in ids:
            continue
        t = core.Track(tid, audio_path(bt), DATA / "evidence" / tid)
        core.run(t, ["beats", "lanes", "notes", "curves"])
        b, ln, nt = core.load(t, "beats"), core.load(t, "lanes"), core.load(t, "notes")
        man = core.manifest(t)
        rt = {k: v["runtime_s"] for k, v in man.items()}
        n = bt.get("form_bars")
        write_json(PRED / "prod-beats" / f"{tid}.json", {
            "beats": b["beats"], "downbeats": b["downbeats"],
            "chorus_starts": chorus_starts(tid, b["downbeats"], n), "runtime_s": rt.get("beats")})
        a = anchor(tid)
        if a is not None and n:
            st = bar_starts({"anchor": a, "beatsPerBar": b["meter"], "bars": n}, b["beats"], b["downbeats"], b["meter"])
            write_json(PRED / "prod-grid" / f"{tid}.json", {"chorus_starts": st[::n]})
        write_json(PRED / "prod-lanes" / f"{tid}.json", {"sections": ln["leader"], "runtime_s": rt.get("lanes")})
        write_json(PRED / "prod-notes" / f"{tid}.json", {"notes": nt["notes"], "runtime_s": rt.get("notes")})
        if bt.get("no_truth"):
            print(f"{tid}: evidence only (no truth)", flush=True)
            continue
        tr = load_truth(tid)
        spans = [(s["start"], s["end"]) for s in tr["sections"]]
        ch, ct = phase.bar_chroma_source(stages.load_mix(t), stages.SR)
        cands = phase.candidates(ch, ct, b["beats"], b["meter"] or 4, chart(tr, n), spans)
        write_json(PRED / "chart-phase" / f"{tid}.json", {
            "chorus_starts": sorted(x for c in cands for x in c["chorusStarts"]), "spans": cands})
        print(f"{tid}: done {rt}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
