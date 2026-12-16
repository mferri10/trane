"""The measured features (trane-a87): the measures on made signals, the paid stage, the section map, the store rows.
No torch, no model call."""

import json

import numpy as np
import pytest

import trane.evidence.core as core
import trane.evidence.stages  # noqa: F401  (registers the real stages before a test swaps the registry)
from trane.evidence import features as F
from trane.evidence import hearing
from trane.v2 import features as v2_features
from trane.v2 import store


def strokes(beat: float, ratio: float, n: int = 200) -> np.ndarray:
    """A ride pattern: a stroke on every beat and an offbeat stroke in every second beat, at a long-short ratio."""
    out = []
    for k in range(n):
        out.append(k * beat)
        if k % 2:
            out.append(k * beat + beat * ratio / (1 + ratio))
    return np.array(out)


# ---- the swing ratio and the beat level ---------------------------------------------------------------------

@pytest.mark.parametrize("ratio", [1.0, 1.5, 2.0, 3.0])
def test_swing_ratio_reads_a_made_pattern(ratio):
    beats = np.arange(200) * 0.5
    m = F.swing_ratio(None, beats, 100.0, onsets=strokes(0.5, ratio))
    assert m["value"] == pytest.approx(ratio, abs=0.02) and m["n"] >= F.SWING_MIN_N
    assert m["curve"]["step"] == F.WINDOW and m["curve"]["values"][0] == pytest.approx(ratio, abs=0.02)


def test_swing_ratio_is_absent_without_a_pattern():
    rng = np.random.default_rng(1)
    random_strokes = np.sort(rng.uniform(0, 100, 600))
    m = F.swing_ratio(None, np.arange(200) * 0.5, 100.0, onsets=random_strokes)
    assert m["value"] is None and m["absent"]  # absent with a reason, never zero
    assert F.swing_ratio(None, np.arange(8) * 0.5, 4.0, onsets=strokes(0.5, 2.0))["absent"] == "no beat"
    quarter_notes = F.swing_ratio(None, np.arange(200) * 0.5, 100.0, onsets=np.arange(200) * 0.5)
    assert quarter_notes["value"] is None and quarter_notes["absent"] == "too few offbeat cymbal strokes"


def test_beat_level_doubles_a_half_tempo_swing_only():
    onsets = strokes(0.25, 2.0, 400)                      # a swing tune at 240 beats a minute
    half = np.arange(200) * 0.5                           # the tracker follows it at 120
    beats, factor, why = F.beat_level(half, onsets)
    assert factor == 2 and len(beats) == 2 * len(half) - 1 and "swing pairs" in why
    assert F.pulse(beats, 100.0)["tempo"]["value"] == pytest.approx(240, abs=0.5)
    assert F.beat_level(np.arange(400) * 0.25, onsets)[1] == 1            # the right tempo stays
    straight = strokes(0.5, 1.0)                                          # even eighths at 120
    assert F.beat_level(np.arange(200) * 0.5, straight)[1] == 1           # even pairs at half the beat: no doubling


def test_one_level_mends_a_tracker_that_changes_level():
    b = np.r_[np.arange(0, 20, 0.5), np.arange(20, 40, 1.0), np.arange(40, 60.01, 0.5)]
    fixed = F.one_level(b)
    assert np.allclose(np.diff(fixed), 0.5)
    b = np.r_[np.arange(0, 40, 0.5), np.arange(40, 50, 0.25), np.arange(50, 90.01, 0.5)]
    assert np.allclose(np.diff(F.one_level(b)), 0.5)


# ---- the bass, the pulse, the harmony, the lead ---------------------------------------------------------------

def test_bass_facts_and_states():
    walk = [40, 42, 43, 45, 47, 45, 43, 42] * 2
    assert F.bass_facts(walk) == (1.0, 0.25) and F.bass_state(1.0, 0.25) == "walk"
    assert F.bass_facts([40] * 16) == (0.0, 1.0) and F.bass_state(0.0, 1.0) == "pedal"
    assert F.bass_state(0.5, 0.5) == "other"
    assert F.bass_facts([40, None] * 3 + [None] * 10) is None  # under half of the beats have a pitch: no fact


def test_pulse_tells_a_steady_beat_from_a_free_one():
    steady = F.pulse(np.arange(400) * 0.5, 200.0)
    assert steady["tempo"]["value"] == 120 and steady["beat_steady"]["value"] == 1 and steady["grid_share"]["value"] > 0.95
    assert steady["tempo_drift"]["value"] == 0 and steady["tempo_spread"]["value"] == 0
    rng = np.random.default_rng(2)
    free = F.pulse(np.cumsum(rng.uniform(0.2, 1.2, 400)), 280.0)
    assert free["beat_steady"]["value"] < 0.5 and free["grid_share"]["value"] < 0.1 and free["tempo_spread"]["value"] > 0.3
    assert free["tempo"]["value"] is None and free["tempo"]["absent"] == "no steady beat"   # tracked beats on a free track are no tempo
    assert free["tempo_spread"]["value"] <= 1.0 and not F.has_tempo(np.cumsum(rng.uniform(0.2, 1.2, 400)))
    wander = np.cumsum(np.r_[np.full(200, 0.5), np.full(200, 1.3)])       # every beat steady, and the tempo wanders: no tempo
    assert F.steady_beats(wander).mean() > 0.9 and not F.has_tempo(wander) and F.has_tempo(np.arange(400) * 0.5)
    assert F.no_tempo(wander) == F.NO_ONE_TEMPO and F.pulse(wander, 360.0)["tempo"]["absent"] == F.NO_ONE_TEMPO  # not a free track
    assert F.no_tempo(np.arange(400) * 0.5) is None and F.no_tempo([]) == "no beat"
    short = np.cumsum(np.tile(np.r_[np.full(10, 0.5), np.full(10, 1.1)], 20))  # most beats near their neighbours, never 16 in a row
    assert F.steady_beats(short).mean() >= F.STEADY_MIN and F.no_tempo(short) == F.NO_STEADY
    assert F.no_tempo(np.cumsum(rng.uniform(0.2, 1.2, 400))) == F.NO_STEADY
    none = F.pulse([], 100.0)
    assert none["tempo"]["value"] is None and none["tempo"]["absent"] == "no beat" and none["grid_share"]["value"] == 0


def test_decode_changes_chord_only_on_evidence():
    scores = np.zeros((12, 24))
    scores[:6, 0] = 10
    scores[6:, 7] = 10
    scores[3, 5] = 11                                   # one stray beat does not make a chord change
    assert list(F.decode(scores, F.HARMONY_STAY)) == [0] * 6 + [7] * 6


def test_lead_share_from_a_section_map():
    secs = [{"start": 0, "lead": "Tenor Saxophone"}, {"start": 30, "lead": "piano"}, {"start": 50, "lead": ""}]
    assert F.lead_share(secs, 60) == {"tenor saxophone": 0.5, "piano": 0.333, "band": 0.167}
    assert F.lead_share([], 60) == {}


def test_only_proven_measures_ship():
    assert F.proven("swing_ratio") and F.proven("bass_move") and not F.proven("no_such_measure")
    assert F.about("tempo")["method"].startswith(f"features@{F.VERSION}: ") and F.about("tempo")["source"] == "beats"
    assert not F.proven("density.horn")                                   # failed its bench: it stays out of the stage
    kept = F.shipped("harmony_rate", {"value": 0.4, "curve": {"step": 20.0, "values": [0.4]}, "n": 9})
    assert "curve" not in kept and kept["value"] == 0.4 and kept["source"]      # the value ranks tracks; its curve is not proven
    assert "curve" in F.shipped("swing_ratio", {"value": 2.0, "curve": {"step": 20.0, "values": [2.0]}})


# ---- the stage cache: wanted and paid stages -----------------------------------------------------------------

def test_the_lanes_name_the_separator_of_their_stems(tmp_path):
    from trane.evidence import stages

    t = core.Track("x/y", tmp_path / "a.mp3", tmp_path)
    assert stages.made_by(t) == "demucs"  # no stems file: the stems of before trane-a87
    (tmp_path / "stems.json").write_text(json.dumps({"model": "bs-roformer-sw"}))
    assert stages.made_by(t) == "bs-roformer-sw"
    (tmp_path / "stems.json").write_text(json.dumps({"model": "htdemucs_6s"}))
    assert stages.made_by(t) == "demucs"


@pytest.fixture
def paid_stages(monkeypatch):
    calls = {"free": 0, "paid": 0, "user": 0}
    monkeypatch.setattr(core, "STAGES", {})

    def make(name):
        def fn(t):
            calls[name] += 1
            return {"n": calls[name], "saw_paid": core.load(t, "paid") is not None}
        return fn
    core.stage("free", 1)(make("free"))
    core.stage("paid", 1, paid=True)(make("paid"))
    core.stage("user", 1, needs=("free",), wants=("paid",))(make("user"))
    return calls


def test_a_paid_stage_runs_only_when_named(paid_stages):
    t = core.track("alpha", "side-one")
    assert core.run(t, log=lambda *_: None) == ["free", "user"]           # every stage that costs nothing
    assert core.load(t, "user")["saw_paid"] is False
    assert core.run(t, ["user"], force=True, log=lambda *_: None) == ["user"]
    assert paid_stages["paid"] == 0                                       # wanted, never pulled in
    assert core.run(t, ["paid"], log=lambda *_: None) == ["paid"]
    assert core.run(t, log=lambda *_: None) == ["user"]                   # the one that wants it went stale
    assert core.load(t, "user")["saw_paid"] is True
    assert core.run(t, log=lambda *_: None) == []
    assert paid_stages == {"free": 1, "paid": 1, "user": 3}


def test_the_hearing_stage_refuses_without_a_budget(monkeypatch):
    monkeypatch.delenv("TRANE_HEARING_BUDGET_USD", raising=False)
    with pytest.raises(core.Stop, match="TRANE_HEARING_BUDGET_USD"):
        core.run(core.track("alpha", "side-one"), ["hearing"], log=lambda *_: None)
    assert core.STAGES["hearing"].paid and "hearing" not in core.STAGES["features"].needs


# ---- the section map -----------------------------------------------------------------------------------------

def test_hear_keeps_to_the_budget_and_cleans_the_answer(tmp_path, monkeypatch):
    sent = []

    def fake_chat(model_id, messages, **kw):
        sent.append(messages[0]["content"][0]["text"])
        answer = {"sections": [{"start": "31.26", "kind": "solo", "lead": "piano", "change": ["lead", "bogus"], "what": " The piano leads. "},
                               {"start": 0, "kind": "nonsense", "lead": "band", "change": ["theme"], "what": "The band plays."},
                               {"start": 999, "kind": "solo", "lead": "x"}]}
        return {"message": {"content": json.dumps(answer)}, "finish": "stop", "usage": {"prompt_tokens": 10, "completion_tokens": 5}, "cost": 0.6}
    ledger = tmp_path / "ledger.jsonl"
    m = hearing.hear(tmp_path / "x.mp3", 100.0, "piano, bass", ledger=ledger, cap=1.0, key="alpha/side-one", mp3=b"audio", chat=fake_chat)
    assert [s["start"] for s in m["sections"]] == [0.0, 31.3] and m["sections"][0]["kind"] == "" and m["sections"][0]["change"] == []
    assert m["sections"][1] == {"start": 31.3, "kind": "solo", "lead": "piano", "change": ["lead"], "what": "The piano leads."}
    assert "piano, bass" in sent[0] and "alpha" not in sent[0].lower()          # the instruments, and no title
    assert hearing.spent(ledger) == 0.6
    hearing.hear(tmp_path / "x.mp3", 100.0, "piano", ledger=ledger, cap=1.0, mp3=b"audio", chat=fake_chat)
    with pytest.raises(hearing.BudgetSpent):                                     # 1.2 USD in the ledger: no third call
        hearing.hear(tmp_path / "x.mp3", 100.0, "piano", ledger=ledger, cap=1.0, mp3=b"audio", chat=fake_chat)
    assert len(sent) == 2


def test_instruments_name_no_person():
    assert hearing.instruments(["tenor saxophone; leader", "tenor saxophone", "piano (on 1, 2)", "drums, percussion on track 3"]) \
        == "2 × tenor saxophone, piano, drums, percussion"


# ---- the store rows -------------------------------------------------------------------------------------------

@pytest.fixture
def v2(library, monkeypatch):
    monkeypatch.setattr(store, "DB", library / "data" / "v2" / "trane.sqlite")
    with store.writer() as conn:
        conn.execute("INSERT INTO records (id, title, artist, year, came_from) VALUES ('alpha', 'Alpha', 'Tester', 1960, 'legacy')")
        for pos, slug in enumerate(("side-one", "side-two"), start=1):
            conn.execute("INSERT INTO tracks (id, record, slug, position, title) VALUES (?, 'alpha', ?, ?, ?)", (f"alpha/{slug}", slug, pos, slug))
    return library


def write_stage(track: str, name: str, data: dict) -> None:
    p = core.EVIDENCE / track / f"{name}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data))


def test_load_writes_rows_and_keeps_their_ids(v2):
    tempo = {"value": 120.0, "n": 10, "method": "features@1: x", "source": "beats"}
    swing = {"value": None, "absent": "no beat", "method": "features@1: y", "source": "mix"}
    lead = {"value": None, "shares": {"piano": 0.6, "band": 0.4}, "method": "features@1: z", "source": "hearing"}
    write_stage("alpha/side-one", "features", {"measures": {"tempo": tempo, "swing_ratio": swing, "lead_share": lead}})
    write_stage("alpha/side-one", "hearing", {"hearer": "a/model", "effort": "low", "prompt": "2", "duration": 60, "instruments": "piano",
                                              "sections": [{"start": 0, "kind": "theme", "lead": "piano", "change": [], "what": "x"}]})
    write_stage("alpha/side-one", "embed", {"model": "mert", "hub": "m/x", "parts": {"mix": {"vector": [0.1, 0.2], "windows": 2, "of": 2},
                                                                                     "piano": {"vector": None, "windows": 0, "of": 2}}})
    write_stage("alpha/side-two", "features", {"measures": {"tempo": tempo | {"value": 180.0}}})
    assert v2_features.load(log=lambda *_: None)["new"] == 9   # eight rows of side one, one of side two
    conn = store.reader()
    rows = {r["name"]: dict(r) for r in conn.execute("SELECT * FROM features WHERE track = 'alpha/side-one'")}
    assert rows["tempo"]["value"] == 120 and rows["lead_share.piano"]["value"] == 0.6
    assert rows["swing_ratio"]["value"] is None and json.loads(rows["swing_ratio"]["data"])["absent"] == "no beat"   # absent, never zero
    assert json.loads(rows["sections"]["data"])["sections"][0]["lead"] == "piano" and "a/model" in rows["sections"]["method"]
    assert json.loads(rows["embed.mix"]["data"])["vector"] == [0.1, 0.2] and "absent" in json.loads(rows["embed.piano"]["data"])
    before = rows["tempo"]["id"]
    write_stage("alpha/side-one", "features", {"measures": {"tempo": tempo | {"value": 126.0}}})
    counts = v2_features.load(["alpha"], log=lambda *_: None)
    conn = store.reader()
    after = conn.execute("SELECT id, value FROM features WHERE track = 'alpha/side-one' AND name = 'tempo'").fetchone()
    assert (after["id"], after["value"]) == (before, 126.0) and counts["new"] == 0          # a `feature:<id>` reference stays good
    assert "alpha/side-one: swing_ratio" in counts["left"]                                      # never deleted, but listed
    s = v2_features.spread(conn, "alpha")["tempo"]                                              # a record keeps its spread
    assert (s["n"], s["of"], s["mean"], s["low"], s["high"]) == (2, 2, 153.0, ["alpha/side-one", 126.0], ["alpha/side-two", 180.0])
