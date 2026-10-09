"""Propose form spans and their bar-1 anchors from evidence. No ear: datasets and automatic methods only.

    uv run python -m trane.spans <album>/<track>            anchors for the spans in content
    uv run python -m trane.spans <album>/<track> --propose  a span list from the section starts

It prints YAML for the album file. It writes nothing; the author pastes and edits it.
Bar 1 of a grid span comes from the first source that has it:
  1. dataset   a dataset chorus start or JAAH section start inside the span (bench truth; chorus spans only)
  2. chart     the `phase` stage: chord-chart chroma on the tracked bar grid (chorus spans with a chart)
  3. downbeat  the span start, moved to the nearest tracked downbeat
"""

import argparse
import sys

import numpy as np

from trane import content
from trane.evidence import core

# A dataset chorus start this much before a content span start still counts for that span.
EARLY_S = 3.0


def _span_end(sp: dict) -> float:
    return sp["end"] if sp["end"] is not None else float("inf")


def anchor_for(sp: dict, truth: dict, phase: dict, beats: dict) -> tuple[float, str, str] | None:
    """(anchor, anchorBy, note) for one grid span, or None when there is no beat evidence at all."""
    start, end = sp["start"], _span_end(sp)
    if sp["kind"] == "chorus" and truth.get("covered"):
        # JAAH sections start on a chorus line; they cover choruses the solo sets leave out.
        starts = sorted(set(truth.get("chorus_starts") or []) | {s["start"] for s in truth.get("sections") or [] if s.get("source") == "jaah"})
        cs = [x for x in starts if start - EARLY_S <= x < end]
        if cs:
            return round(cs[0], 2), "dataset", f"dataset chorus start ({', '.join(truth.get('sources') or [])})"
    for c in (phase or {}).get("spans") or []:
        if c.get("span") == sp["id"]:
            if abs(c["start"] - start) > 0.01:
                print(f"# warning: phase ran with span {sp['id']} at {c['start']}, content has {start}. "
                      f"Re-run: uv run python -m trane.evidence <album>/<track> --stages phase --force", file=sys.stderr)
                break
            return round(c["bar1"], 2), "chart", f"chart chroma, score {c['score']}, margin {c['margin']}"
    if beats and beats.get("downbeats"):
        d = np.asarray(beats["downbeats"])
        inside = d[(d >= start - 1.0) & (d < end)]
        if len(inside):
            x = float(inside[np.abs(inside - start).argmin()])
            return round(x, 2), "downbeat", "nearest tracked downbeat to the span start"
    return None


def _fmt(d: dict) -> str:
    return "{" + ", ".join(f"{k}: {v}" for k, v in d.items()) + "}"


def report(t: core.Track) -> str:
    truth, phase, beats = core.load(t, "truth") or {}, core.load(t, "phase") or {}, core.load(t, "beats")
    if not t.form:
        return f"# {t.key}: no form spans in content. Use --propose.\n"
    out = [f"# {t.key}: proposed anchors. Paste the fields into the album YAML."]
    for sp in t.form:
        if sp["kind"] not in content.GRID_KINDS:
            out.append(f"- {_fmt({'id': sp['id'], 'kind': sp['kind'], 'start': sp['start']})}   # no grid")
            continue
        got = anchor_for(sp, truth, phase, beats)
        if not got:
            out.append(f"- {_fmt({'id': sp['id'], 'start': sp['start']})}   # no beats: run trane.evidence")
            continue
        a, by, note = got
        src = "dataset" if by == "dataset" else "analysis"
        moved = f", was {sp['anchor']}" if abs(sp["anchor"] - a) > 0.01 else ""
        start = min(sp["start"], a)  # an anchor before the span start moves the start back to it
        out.append(f"- {_fmt({'id': sp['id'], 'start': start, 'anchor': a, 'anchorBy': by, 'source': src})}   # {note}{moved}")
    return "\n".join(out) + "\n"


def propose(t: core.Track) -> str:
    """One chorus span per section start. The first span carries the form fields of the old form and keeps
    the id `form`, so old overrides still move it. Span ids share the override key space with sections and notes."""
    first = dict(t.form[0]) if t.form else {"kind": "chorus", "bars": None}
    out = [f"# {t.key}: one span per section start. Merge spans the form runs through; mark breaks, vamps, free time."]
    for i, s in enumerate(sorted(t.sections, key=lambda x: x["start"])):
        d = {"id": "form" if i == 0 else f"form-{s['id']}", "kind": "chorus", "start": s["start"]}
        if i == 0:
            d |= {k: first[k] for k in content.CHORUS_KEYS if k in first}
        out.append(f"- {_fmt(d)}   # section: {s.get('label', '')}")
    return "\n".join(out) + "\n"


def main(argv=None):
    p = argparse.ArgumentParser(prog="trane.spans")
    p.add_argument("track", help="<album>/<track>")
    p.add_argument("--propose", action="store_true", help="a span list from the section starts")
    o = p.parse_args(argv)
    album, _, track = o.track.partition("/")
    try:
        t = core.track(album, track)
    except (KeyError, StopIteration):
        sys.exit(f"unknown track {o.track}")
    sys.stdout.write(propose(t) if o.propose else report(t))


if __name__ == "__main__":
    main()
