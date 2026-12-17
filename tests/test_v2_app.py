"""What the server does for the screens of the new version (trane-a97): the audio, the evidence and the play report
of a track that only the store holds, and one listened mark per record."""

import json

import pytest

import trane.users as users
from trane.evidence import core as evidence
from trane.v2 import build as v2_build
from trane.v2 import marks as v2_marks


@pytest.fixture
def bundle(library):
    """A v2 bundle written by hand: `alpha` is a legacy album too, `omega` exists only in the new version."""
    out = v2_build.BUILD
    out.mkdir(parents=True)
    (out / "records.json").write_text(json.dumps({"records": [{"id": "alpha"}, {"id": "gamma"}, {"id": "omega"}]}))
    (out / v2_build.AUDIO).write_text(json.dumps({"tracks": {
        "alpha/side-one": "Tester__1960__Alpha/01 side one.mp3",
        "omega/first": "Other__Folder/01 first.flac",
        "omega/gone": "Other__Folder/09 gone.flac",
        "omega/escape": "../outside.mp3",
    }}))
    (library / "music" / "Other__Folder" / "01 first.flac").write_bytes(b"fLaCfake")
    (library / "outside.mp3").write_bytes(b"ID3nope")
    return out


def test_audio_of_a_store_track(bundle, client):
    r = client.get("/audio/omega/first")
    assert r.status_code == 200 and r.content == b"fLaCfake" and r.headers["content-type"] == "audio/flac"
    assert client.get("/audio/alpha/side-one").content == b"ID3fake"   # a legacy track answers as before
    assert client.get("/audio/omega/gone").status_code == 404           # listed, not on the shelf
    assert client.get("/audio/omega/escape").status_code == 404         # never outside the music root
    assert client.get("/audio/omega/nope").status_code == 404


def test_the_audio_list_is_not_served(bundle, client):
    assert client.get("/content/v2/records.json").status_code == 200
    assert client.get(f"/content/v2/{v2_build.AUDIO}").status_code == 404


def test_evidence_of_a_store_track(bundle, client, library):
    d = evidence.EVIDENCE / "omega" / "first"
    d.mkdir(parents=True)
    (d / "lanes.json").write_text(json.dumps({"step": 0.5, "source": "test", "lanes": {"bass": [0, 1]}}))
    r = client.get("/api/evidence/omega/first")
    assert r.status_code == 200 and r.json()["lanes"]["bass"] == [0, 1]
    assert client.get("/api/evidence/alpha/side-one").status_code == 404        # a legacy track with no evidence yet
    assert client.get("/api/evidence/omega/nope").status_code == 404


def test_a_record_shares_the_mark_of_its_album(bundle, client):
    assert v2_marks.albums() == {"alpha": "alpha", "gamma": None, "omega": None}
    assert client.get("/api/me").json()["marks"]["record"] == {}
    # A mark on the legacy album shows on the record.
    client.post("/api/mark/album/alpha")
    marks = client.get("/api/me").json()["marks"]
    assert list(marks["record"]) == ["alpha"] and marks["record"]["alpha"] == marks["album"]["alpha"]
    # Taken off on the record, it is off the album: one mark.
    marks = client.delete("/api/mark/record/alpha").json()["marks"]
    assert marks["album"] == {} and marks["record"] == {}
    # Set on the record, it is the album's mark; nothing is kept under `record` for a legacy album.
    marks = client.post("/api/mark/record/alpha").json()["marks"]
    assert list(marks["album"]) == ["alpha"] and list(marks["record"]) == ["alpha"]
    assert users.marks("marco")["record"] == {}


def test_a_record_of_the_new_version_keeps_its_own_mark(bundle, client):
    marks = client.post("/api/mark/record/omega").json()["marks"]
    assert list(marks["record"]) == ["omega"] and marks["album"] == {}
    assert list(users.marks("marco")["record"]) == ["omega"]
    assert client.delete("/api/mark/record/omega").json()["marks"]["record"] == {}
    assert client.post("/api/mark/record/nope").status_code == 404


def test_no_bundle_no_record_marks(client):
    assert client.get("/api/me").json()["marks"]["record"] == {}
    assert client.post("/api/mark/record/alpha").status_code == 404


def test_a_play_of_a_store_track_is_queued_by_its_file(bundle, client):
    users.set_jellyfin_user("marco", "marco")
    r = client.post("/api/play", json={"album": "omega", "track": "first", "event": "start", "position": 0, "duration": 100})
    assert r.status_code == 202
    assert [p["path"] for p in users.pending_plays()] == ["Other__Folder/01 first.flac"]   # no home link: it waits
    assert client.post("/api/play", json={"album": "omega", "track": "nope", "event": "start", "position": 0}).status_code == 404
