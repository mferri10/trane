"""Shared rule for grid candidates: chorus starts from downbeats, a form length, and one anchor.

Every grid candidate gets the same help the app gets today: the form length and bar 1 of
chorus 1. The anchor is the YAML anchor where one exists, else the first truth chorus start.
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import load_truth  # noqa: E402

YAML_ANCHOR = {"blue-7": 0.5, "st-thomas": 18.88}


def anchor(tid: str) -> float | None:
    if tid in YAML_ANCHOR:
        return YAML_ANCHOR[tid]
    try:
        cs = load_truth(tid)["chorus_starts"]
    except FileNotFoundError:
        return None
    return cs[0] if cs else None


def chorus_starts(tid: str, downbeats: list[float], form_bars: int | None) -> list[float]:
    a = anchor(tid)
    if a is None or not form_bars or not len(downbeats):
        return []
    d = np.asarray(downbeats)
    i0 = int(np.abs(d - a).argmin())
    return [float(x) for x in d[i0::form_bars]]


def span_chorus_starts(tid: str, downbeats: list[float], form_bars: int | None) -> list[float]:
    """Form spans: one anchor per section, as if Marco tapped bar 1 at each section start.
    The anchor is the truth chorus start nearest each truth section start (a simulated tap)."""
    tr = load_truth(tid)
    cs = np.asarray(tr.get("chorus_starts", []))
    if not len(cs) or not form_bars or not len(downbeats):
        return []
    d = np.asarray(downbeats)
    anchors = sorted({float(cs[np.abs(cs - s["start"]).argmin()]) for s in tr.get("sections", [])})
    out = []
    for i, a in enumerate(anchors):
        end = anchors[i + 1] if i + 1 < len(anchors) else float("inf")
        i0 = int(np.abs(d - a).argmin())
        out += [float(x) for x in d[i0::form_bars] if x < end - 0.5]
    return out
