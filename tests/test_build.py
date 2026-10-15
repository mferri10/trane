"""The content bundle: what `trane.build` writes, and how the server keeps it current."""

import json
import os
import time

import pytest

from trane import build, content


def files(out):
    return sorted(str(p.relative_to(out)) for p in out.rglob("*.json"))


def test_build_writes_every_view(library):
    out = library / "data" / "build"
    written = build.build(out, check=False)
    assert files(out) == [
        "concept/chorus.json", "landing.json", "library.json", "manifest.json",
        "record/alpha.json", "record/beta.json",
        "stop/alpha.json", "stop/delta.json",
        "text/early.json", "text/intro.json", "text/late.json",
        "timeline.json",
    ]
    assert set(written) == set(files(out)) - {"manifest.json"}
    m = json.loads((out / "manifest.json").read_text())
    assert set(m) == {"built", "commit", "content", "overrides", "files"} and m["files"] == written
    assert build.stamps() == {"content": m["content"], "overrides": m["overrides"]}


def test_stop_file(library):
    records = library / "content" / "records.yaml"
    records.write_text(records.read_text().replace("role: also,", "role: also, stop_of: alpha,").replace("featured: side-one,", "featured: side-one, pairing: pair,"))
    out = library / "data" / "build"
    build.build(out, check=False)
    stop = json.loads((out / "stop" / "alpha.json").read_text())
    assert stop["id"] == "alpha" and stop["classic"]["id"] == "alpha" and stop["cousin"]["id"] == "beta"
    assert [r["id"] for r in stop["others"]] == ["gamma"]
    assert stop["pairing"] == {"id": "pair", "title": "A pair"}
    assert stop["albums"] == {
        "alpha": {"id": "alpha", "title": "Alpha", "artist": "Tester", "year": 1960, "record": "alpha",
                  "tracks": [{"id": "side-one", "title": "Side One!"}, {"id": "custom", "title": "Side Two"}]},
        "beta": {"id": "beta", "title": "Beta", "artist": "Tester", "year": 1964, "record": "beta", "tracks": [{"id": "only", "title": "Only"}]},
    }
    # Every record field, the state and the cousin; not the folder matcher.
    assert stop["classic"]["state"] == "draft" and stop["classic"]["cousin"] == "beta" and stop["classic"]["history"] == ""
    assert "match" not in stop["classic"] and "folder" not in stop["classic"] and "heard" not in stop["classic"]
    delta = json.loads((out / "stop" / "delta.json").read_text())
    assert delta["cousin"] is None and delta["others"] == [] and delta["pairing"] is None and delta["albums"] == {}


def test_text_files(library):
    out = library / "data" / "build"
    build.build(out, check=False)
    late = json.loads((out / "text" / "late.json").read_text())
    assert late["kind"] == "era" and late["title"] == "Late" and late["from"] == 1960 and late["to"] is None
    assert late["body"] == "" and late["places"] == []


LANDING = """\
---
pairing: pair
strip: {album: alpha, track: side-one, note: early}
thread: t
---
One lead.

## One
Body one.

## Two
Body **two**.

## Three
Body three.

## Four
Body four.
"""


def test_landing_file(library):
    out = library / "data" / "build"
    (library / "content" / "landing.md").write_text(LANDING)
    build.build(out, check=False)
    landing = json.loads((out / "landing.json").read_text())
    assert landing["pairing"] == "pair" and landing["thread"] == "t"
    assert landing["strip"] == {"album": "alpha", "track": "side-one", "note": "early"}
    assert landing["lead"] == "One lead." and landing["words"] == 10
    assert [p["id"] for p in landing["panes"]] == ["pairing", "strip", "thread", "board"]
    assert landing["panes"][1] == {"id": "strip", "title": "Two", "body": "Body **two**."}


def test_landing_missing_is_empty(library):
    out = library / "data" / "build"
    build.build(out, check=False)
    assert json.loads((out / "landing.json").read_text()) == {"pairing": None, "strip": None, "thread": None, "lead": "", "panes": [], "words": 0}


def test_red_check_writes_nothing(library, capsys):
    out = library / "data" / "build"
    # The fixture has no music file for Beta's track, so the check is red.
    with pytest.raises(build.BuildError):
        build.build(out, check=True)
    assert not out.exists() and not list(library.glob("data/.build-*"))
    with pytest.raises(SystemExit) as e:
        build.main(["--out", str(out)])
    assert e.value.code == 1 and "nothing written" in capsys.readouterr().err


def test_build_replaces_the_old_bundle_whole(library):
    out = library / "data" / "build"
    build.build(out, check=False)
    (out / "stale.json").write_text("{}")
    build.build(out, check=False)
    assert not (out / "stale.json").exists() and (out / "timeline.json").exists()
    assert not out.with_name("build.old").exists()


def test_main_prints_the_count(library, capsys):
    out = library / "data" / "build"
    build.main(["--out", str(out), "--no-check"])
    assert capsys.readouterr().out.startswith("11 files, ")


def _age(path, seconds=2):
    """Push a file's mtime into the past so the next write counts as a change, and the cache's fresh rule is off."""
    t = time.time() - seconds
    os.utime(path, (t, t))


def test_server_rebuilds_when_the_content_changes(library, client):
    assert [r["id"] for r in client.get("/content/timeline.json").json()["records"]] == ["gamma", "alpha", "delta", "beta"]
    records = library / "content" / "records.yaml"
    records.write_text(records.read_text().replace("{id: delta, title: Delta,", "{id: delta, title: Delta Prime,"))
    body = client.get("/content/timeline.json").json()
    assert next(r["title"] for r in body["records"] if r["id"] == "delta") == "Delta Prime"


def test_edit_rewrites_records_only(library, client):
    out = build.BUILD
    client.get("/content/timeline.json")
    before = {p: (out / p).stat().st_mtime_ns for p in ("timeline.json", "record/alpha.json", "stop/alpha.json", "concept/chorus.json")}
    for p in before:
        _age(out / p)
    before = {p: (out / p).stat().st_mtime_ns for p in before}
    assert client.post("/api/edit/alpha/side-one/early", json={"t": 9}).status_code == 200
    after = {p: (out / p).stat().st_mtime_ns for p in before}
    assert after["record/alpha.json"] != before["record/alpha.json"] and after["stop/alpha.json"] != before["stop/alpha.json"]
    assert after["timeline.json"] == before["timeline.json"] and after["concept/chorus.json"] == before["concept/chorus.json"]
    assert client.get("/content/record/alpha.json").json()["tracks"][0]["notes"][0]["t"] == 9
    m = json.loads((out / "manifest.json").read_text())
    assert m["overrides"] == build.stamps()["overrides"]


def test_ensure_is_a_no_op_when_nothing_moved(library):
    out = library / "data" / "build"
    build.ensure(out)
    stamp = (out / "timeline.json").stat().st_mtime_ns
    build.ensure(out)
    assert (out / "timeline.json").stat().st_mtime_ns == stamp


def test_ensure_reads_the_manifest_of_an_existing_bundle(library, monkeypatch):
    out = library / "data" / "build"
    build.build(out, check=False)
    stamp = (out / "timeline.json").stat().st_mtime_ns
    # A new process knows nothing; the manifest tells it the bundle is current.
    monkeypatch.setattr(build, "_BUILT", {"out": None, "content": None, "overrides": None})
    build.ensure(out)
    assert (out / "timeline.json").stat().st_mtime_ns == stamp


def test_record_view_matches_the_album_loader(library):
    out = library / "data" / "build"
    build.build(out, check=False)
    rec = json.loads((out / "record" / "alpha.json").read_text())
    assert rec["tracks"][0]["form"][0]["bars"] == 12 and rec["literature"] == [] and rec["stop"] == "alpha"
    assert "allTracks" not in rec and content.load_albums()["alpha"]["allTracks"]
