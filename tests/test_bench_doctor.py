"""bench/doctor.py: the truth of a doctored clip follows the edit."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench"))
import doctor  # noqa: E402

TRUTH = {
    "dur": 60.0, "lineup": ["bass", "drums", "sax"], "pulse": "steady", "meter": 4,
    "beats": [float(x) for x in range(0, 60, 2)],
    "chords": [{"t": 0.0, "chord": "C"}, {"t": 32.0, "chord": "F"}],
    "bass_notes": [{"t": 4.0, "pitch": 36}, {"t": 44.0, "pitch": 41}],
    "lead": [{"start": 0.0, "end": 20.0, "kind": "head"}, {"start": 20.0, "end": 60.0, "kind": "sax"}],
    "playing": {"bass": [[0.0, 60.0]], "sax": [[0.0, 25.0], [40.0, 60.0]]},
    "disputed": [[50.0, 55.0]], "beat_spans": [[0.0, 60.0]],
}


def test_cut_moves_every_time():
    t = doctor.cut_truth(TRUTH, 10.0)
    assert t["dur"] == 50.0
    assert t["lead"] == [{"start": 0.0, "end": 10.0, "kind": "head"}, {"start": 10.0, "end": 50.0, "kind": "sax"}]
    assert t["beats"][0] == 0.0 and len(t["beats"]) == 25
    assert t["chords"] == [{"t": 22.0, "chord": "F"}]  # the chord at 0 s is in the part that is gone
    assert t["bass_notes"] == [{"t": 34.0, "pitch": 41}]
    assert t["playing"]["sax"] == [[0.0, 15.0], [30.0, 50.0]]
    assert t["disputed"] == [[40.0, 45.0]] and t["beat_spans"] == [[0.0, 50.0]]


def test_speed_shrinks_time():
    t = doctor.speed_truth(TRUTH, 1.05)
    assert abs(t["dur"] - 60 / 1.05) < 0.001
    assert abs(t["lead"][1]["start"] - 20 / 1.05) < 0.001
    assert abs((t["beats"][1] - t["beats"][0]) - 2 / 1.05) < 0.002  # the tempo rises by 5 %
    assert t["edit"]["method"] == "resample"


def test_swap_swaps_the_halves():
    t = doctor.swap_truth(TRUTH, 30.0)
    assert [(s["start"], s["end"], s["kind"]) for s in t["lead"]] == [
        (0.0, 30.0, "sax"), (30.0, 50.0, "head"), (50.0, 60.0, "sax")]
    assert t["playing"]["sax"] == [[10.0, 30.0], [30.0, 55.0]]
    assert t["chords"] == [{"t": 2.0, "chord": "F"}, {"t": 30.0, "chord": "C"}]
    assert t["dur"] == 60.0 and t["edit"]["joint"] == 30.0


def test_mute_removes_the_instrument_from_the_span():
    t = doctor.mute_truth(TRUTH, "bass", 20.0, 50.0, exact=True)
    assert t["playing"]["bass"] == [[0.0, 20.0], [50.0, 60.0]]
    assert t["bass_notes"] == [{"t": 4.0, "pitch": 36}]
    assert t["lead"] == TRUTH["lead"]  # the bass did not lead
    t = doctor.mute_truth(TRUTH, "sax", 20.0, 50.0, exact=False)
    assert [(s["start"], s["end"]) for s in t["lead"] if s["kind"] == "sax"] == [(50.0, 60.0)]
    assert [20.0, 50.0] in t["disputed"]  # nobody scores the leader while the leader is muted
    assert t["edit"]["exact"] is False


def test_audio_edits_keep_their_lengths():
    y = np.sin(np.arange(doctor.SR * 4) / 20).astype(np.float32)
    assert len(doctor.cut(y, 1.0)) == doctor.SR * 3
    assert len(doctor.swap(y, 2.0)) == len(y)
    muted = doctor.mute(y, y, 1.0, 3.0)
    assert np.abs(muted[int(1.5 * doctor.SR):int(2.5 * doctor.SR)]).max() < 1e-6
    assert np.allclose(muted[: doctor.SR // 2], y[: doctor.SR // 2])
