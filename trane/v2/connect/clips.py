"""Clips: about 30 s of a track where a factor can be heard. Code picks every clip; none has a text.

    of_measure()   the place where a measured value holds: for a sound factor, and for the rank of an outlier
    of_theme()     the first statement of the theme: for a tune factor

A measure with a curve (windows of 20 s) gives the window whose value is nearest to the value of the track, with
5 s on each side. The bass state, the steady beat and the lead share have no curve: their clip comes from the bass
states, from the tracked beats and from the section map. `harmony_rate` and the embeddings give no clip.
A clip that cannot be picked is None. A connection with no audible factor carries no clips.
"""

import json

from trane.evidence import core as evidence
from trane.evidence import features as measured
from trane.v2.connect import settings as S

RUN_BEATS = 16   # as `features.grid_seconds`: a run of this many steady beats is on a grid


def clip(start: float, end: float, duration: float | None) -> dict | None:
    """A clip inside the track, at most CLIP_SECONDS long, to a tenth of a second."""
    if duration:
        end = min(end, duration)
    start = max(0.0, start)
    if end - start > S.CLIP_SECONDS:
        mid = (start + end) / 2
        start, end = mid - S.CLIP_SECONDS / 2, mid + S.CLIP_SECONDS / 2
    if end - start < 5:
        return None
    return {"start": round(start, 1), "end": round(end, 1)}


def _middle(a: float, b: float, duration) -> dict | None:
    """CLIP_SECONDS from the middle of a span, or the whole span when it is shorter."""
    if b - a <= S.CLIP_SECONDS:
        return clip(a, b, duration)
    mid = (a + b) / 2
    return clip(mid - S.CLIP_SECONDS / 2, mid + S.CLIP_SECONDS / 2, duration)


def _curve(data: dict, value: float, duration) -> dict | None:
    curve = (data or {}).get("curve") or {}
    vals, step = curve.get("values") or [], curve.get("step") or measured.WINDOW
    have = [(abs(v - value), i) for i, v in enumerate(vals) if v is not None]
    if not have:
        return None
    i = min(have)[1]
    return clip(i * step - S.CLIP_PAD, (i + 1) * step + S.CLIP_PAD, duration)


def _runs(spans: list, want) -> list:
    """[(start, end)] of the joined spans that `want(label)` takes, longest first."""
    out = []
    for a, b, label in spans:
        if want(label):
            if out and abs(out[-1][1] - a) < 1e-6:
                out[-1] = (out[-1][0], b)
            else:
                out.append((a, b))
    return sorted(out, key=lambda r: -(r[1] - r[0]))


def _states(lib, track: str, state: str, high: bool, duration) -> dict | None:
    row = lib.feature(track, "states")
    states = (row or {}).get("data", {}).get("states") or []
    if not states or not duration:
        return None
    spans = [(t, nxt, s) for (t, s), nxt in zip(states, [x[0] for x in states[1:]] + [duration])]
    runs = _runs(spans, (lambda s: s == state) if high else (lambda s: s not in (state, "out")))
    return _middle(*runs[0], duration) if runs else None


def beat_runs(track: str) -> list | None:
    """The runs of 16 or more steady beats, each as the times of its beats at one level; None with no beats file."""
    path = evidence.EVIDENCE / track / "beats.json"
    if not path.exists():
        return None
    b = measured.one_level(json.loads(path.read_text()).get("beats") or [])
    if len(b) < RUN_BEATS:
        return []
    ok = measured.steady_beats(b)
    out, i = [], 0
    while i < len(ok):
        j = i
        while j < len(ok) and ok[j]:
            j += 1
        if j - i >= RUN_BEATS:
            out.append([float(x) for x in b[i:j + 1]])
        i = max(j, i + 1)
    return out


def steady_runs(track: str) -> list | None:
    """[(start, end)] of the runs of 16 or more steady beats, from the tracked beats; None with no beats file."""
    runs = beat_runs(track)
    return None if runs is None else [(r[0], r[-1]) for r in runs]


def _grid(track: str, high: bool, duration) -> dict | None:
    runs = steady_runs(track)
    if runs is None or not duration:
        return None
    if high:
        return _middle(*max(runs, key=lambda r: r[1] - r[0]), duration) if runs else None
    edges = [0.0] + [t for r in sorted(runs) for t in r] + [duration]
    gaps = [(edges[i], edges[i + 1]) for i in range(0, len(edges), 2) if edges[i + 1] - edges[i] > 0]
    return _middle(*max(gaps, key=lambda g: g[1] - g[0]), duration) if gaps else None


def _sections(lib, track: str) -> list:
    row = lib.feature(track, "sections")
    secs = sorted((row or {}).get("data", {}).get("sections") or [], key=lambda s: s["start"])
    duration = lib.tracks[track]["duration"] or (row or {}).get("data", {}).get("duration")
    if not secs or not duration:
        return []
    return [(s["start"], nxt, s) for s, nxt in zip(secs, [x["start"] for x in secs[1:]] + [duration])]


def of_measure(lib, track: str, name: str, high: bool) -> dict | None:
    """The clip of one measure of one track. `high` says which end of the measure the track is at."""
    duration = lib.tracks[track]["duration"]
    if name in ("grid_share", "tempo"):
        return _grid(track, True if name == "tempo" else high, duration)
    if name in ("bass_walk", "bass_pedal"):
        return _states(lib, track, name.split("_")[1], high, duration)
    if name.startswith("lead_share."):
        who = name.split(".", 1)[1]
        runs = _runs([(a, b, (s.get("lead") or "band").strip().lower() or "band") for a, b, s in _sections(lib, track)], lambda lead: lead == who)
        return clip(runs[0][0], min(runs[0][1], runs[0][0] + S.CLIP_SECONDS), duration) if runs else None
    row = lib.feature(track, name)
    if not row or row["value"] is None:
        return None
    return _curve(row["data"], row["value"], duration)


def of_theme(lib, track: str) -> dict | None:
    """The first statement of the theme: the first `theme` section of the section map, 30 s of it at most."""
    for a, b, s in _sections(lib, track):
        if s.get("kind") == "theme":
            return clip(a, min(b, a + S.CLIP_SECONDS), lib.tracks[track]["duration"])
    return None
