"""Evidence: the stage cache, the bar rule, the chart phase, the digest, the endpoint. No torch."""

import json

import numpy as np
import pytest

import trane.analyze as analyze
import trane.evidence.core as core
import trane.listen as listen
import trane.evidence.stages  # noqa: F401  (registers the real stages before a test swaps the registry)
from trane.evidence import phase


@pytest.fixture
def fake_stages(monkeypatch):
    """Two cheap stages in place of the real registry. `calls` counts runs per stage."""
    calls = {"a": 0, "b": 0}
    reg = {}
    monkeypatch.setattr(core, "STAGES", reg)

    def a(t):
        calls["a"] += 1
        return {"n": calls["a"]}

    def b(t):
        calls["b"] += 1
        return {"from_a": core.load(t, "a")["n"]}

    core.stage("a", 1)(a)
    core.stage("b", 1, needs=("a",))(b)
    return calls


def test_stage_cache_and_dependents(fake_stages):
    t = core.track("alpha", "side-one")
    assert core.run(t, log=lambda *_: None) == ["a", "b"]
    assert core.run(t, log=lambda *_: None) == []
    assert core.run(t, ["b"], force=True, log=lambda *_: None) == ["b"]
    assert fake_stages == {"a": 1, "b": 2}
    core.STAGES["a"].version = 2  # a new version re-runs the stage, and so its dependents
    assert core.run(t, log=lambda *_: None) == ["a", "b"]
    assert core.load(t, "b") == {"from_a": 2}
    m = core.manifest(t)
    assert m["b"]["inputs"]["a"] == m["a"]["at"]


def test_select():
    keys = [t.key for t in core.select(["alpha"])]
    assert keys == ["alpha/side-one", "alpha/custom"]
    assert [t.key for t in core.select(["alpha/custom"])] == ["alpha/custom"]
    assert [t.key for t in core.select(["alph"])] == []
    t = core.track("alpha", "side-one")
    assert t.form["bars"] == 12 and t.audio.name == "01 side one.mp3"


def test_ml_stage_without_venv():
    with pytest.raises(core.MLUnavailable):
        core.ml("beats", "x", "y")


def test_bar_starts_uses_downbeats_when_they_fit():
    beats = [i * 0.5 for i in range(40)]
    downbeats = [i * 2.0 for i in range(10)]
    form = {"anchor": 4.0, "beatsPerBar": 4}
    assert listen.bar_starts(form, beats, downbeats, 4)[:3] == [4.0, 6.0, 8.0]
    # A downbeat tracker that skips a bar: the downbeats win when they fit.
    skip = [0.0, 2.0, 4.0, 6.0, 10.0]
    assert listen.bar_starts(form, beats, skip, 4) == [4.0, 6.0, 10.0]
    # Anchor one beat after the tracked phase: the tracked bars move by that beat.
    off = {"anchor": 4.5, "beatsPerBar": 4}
    assert listen.bar_starts(off, beats, downbeats, 4)[:3] == [4.5, 6.5, 8.5]
    assert listen.bar_starts(off, beats, skip, 4) == [4.5, 6.5, 10.5]
    # Beats per bar unlike the tracked meter: count beats.
    two = {"anchor": 4.0, "beatsPerBar": 2}
    assert listen.bar_starts(two, beats, downbeats, 4)[:3] == [4.0, 5.0, 6.0]


@pytest.mark.parametrize("sym,root,tones", [
    ("B♭7", 10, {10, 2, 5, 8}),
    ("Bb:7", 10, {10, 2, 5, 8}),
    ("Eb:maj7", 3, {3, 7, 10, 2}),
    ("C-7", 0, {0, 3, 7, 10}),
    ("F#m7b5", 6, {6, 9, 0, 4}),
    ("G", 7, {7, 11, 2}),
    ("A:min", 9, {9, 0, 4}),
])
def test_parse_chord(sym, root, tones):
    r, v = phase.parse_chord(sym)
    assert r == root and set(np.nonzero(v)[0]) == tones


def test_parse_chord_none():
    assert phase.parse_chord("N") is None and phase.parse_chord("") is None


def test_chart_phase_finds_bar_one():
    """Synthetic chroma: bar i sounds chart bar (i + 5) mod 12, one beat late. Bar 1 is then
    the bar with i + 5 = 12, i.e. bar 7, at 7 bars of 2 s plus one 0.5 s beat."""
    chart = ["B♭7", "E♭7", "B♭7", "B♭7", "E♭7", "E♭7", "B♭7", "B♭7", "F7", "E♭7", "B♭7", "F7"]
    beats = np.arange(0, 120, 0.5)
    ct = np.arange(0, 120, 0.05)
    T = np.array([phase.parse_chord(c)[1] for c in chart])
    bar = np.floor((ct - 0.5) / 2.0).astype(int)
    chroma = np.where((bar >= 0)[:, None], T[(bar + 5) % 12], 0.0)
    out = phase.candidates(chroma, ct, beats, 4, chart, [(0.0, float("inf"))])
    assert out[0]["bar1"] == 7 * 2.0 + 0.5
    assert out[0]["chorusStarts"][:2] == [14.5, 38.5]
    assert out[0]["margin"] > 0


def write_evidence(t, **stages):
    t.dir.mkdir(parents=True, exist_ok=True)
    for name, data in stages.items():
        t.path(name).write_text(json.dumps(data))


def sample(t):
    beats = [round(0.5 * i, 3) for i in range(200)]
    n = 200
    write_evidence(
        t,
        beats={"beats": beats, "downbeats": beats[::4], "tempo": 120.0, "meter": 4, "source": "beat_this"},
        curves={"duration": 100.0, "curveStep": 0.5, "energy": [0.5] * n, "pulse": [0.9] * n},
        lanes={"step": 0.5, "source": "demucs", "leader": [{"start": 0, "kind": "drums"}, {"start": 30, "kind": "horn"}],
               "lanes": {"horn": [0.0] * 60 + [0.9] * 140, "piano": [0.0] * n, "bass": [0.8] * n, "drums": [0.8] * n}},
        notes={"notes": [{"t": 31.0, "dur": 0.2, "pitch": 60}, {"t": 31.5, "dur": 0.2, "pitch": 67}]},
    )


def test_digest_rows_per_bar():
    t = core.track("alpha", "side-one")  # form: 12 bars, anchor 2.0
    sample(t)
    out = listen.digest(t, 0, 40)
    lines = out.splitlines()
    assert lines[0].startswith("# alpha/side-one  0.0-40.0 s of 100.0 s")
    rows = [l for l in lines if not l.startswith("#")][1:]
    assert rows[0].split()[:2] == ["0.0", "-"]  # before bar 1: a 2 s row
    assert rows[1].split()[:3] == ["2.0", "c1.01", "drums"]
    r = next(l for l in rows if l.split()[0] == "30.0")
    assert r.split()[1:4] == ["c2.03", "horn", "horn,bass,drums"]
    assert "2 C4-G4" in r
    assert "S:Solo@30.0" in r


def test_digest_without_form_rows_every_2s():
    t = core.track("alpha", "custom")
    sample(t)
    rows = [l for l in listen.digest(t, 10, 20).splitlines() if not l.startswith("#")][1:]
    assert [r.split()[0] for r in rows] == ["10.0", "12.0", "14.0", "16.0", "18.0"]


def test_evidence_endpoint(client):
    assert client.get("/api/evidence/alpha/side-one").status_code == 404
    assert client.get("/api/evidence/nope/side-one").status_code == 404
    sample(core.track("alpha", "side-one"))
    r = client.get("/api/evidence/alpha/side-one")
    assert r.status_code == 200
    d = r.json()
    assert d["lanes"]["step"] == 0.5 and len(d["lanes"]["horn"]) == 200
    assert d["beats"]["meter"] == 4 and d["beats"]["downbeats"][:2] == [0.0, 2.0]
    assert "truth" not in d


def test_analysis_pack():
    curves = {"duration": 10.0, "peaks": [1], "curveStep": 0.5, "localTempo": [], "pulse": [], "percussive": [],
              "energy": [], "boundaries": [], "librosaTempo": 60.0, "librosaBeats": [1.0, 2.0]}
    beats = {"beats": [0.5, 1.0], "downbeats": [0.5], "tempo": 120.0, "meter": 4}
    a = analyze.pack(curves, beats)
    assert (a["beats"], a["downbeats"], a["meter"], a["beatsSource"]) == ([0.5, 1.0], [0.5], 4, "beat_this")
    b = analyze.pack(curves, None)
    assert (b["beats"], b["tempo"], b["beatsSource"], b["downbeats"]) == ([1.0, 2.0], 60.0, "librosa", [])
