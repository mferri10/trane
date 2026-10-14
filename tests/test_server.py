import json

import pytest
from starlette.testclient import TestClient

from trane import content, server


def test_library(client):
    body = client.get("/content/library.json").json()
    assert [a["id"] for a in body["albums"]] == ["alpha", "beta"]
    alpha = body["albums"][0]
    assert alpha["tracks"] == [
        {"id": "side-one", "title": "Side One!"},
        {"id": "custom", "title": "Side Two"},
    ]
    assert "dir" not in alpha and "blurb" not in body["albums"][1]
    assert alpha["record"] == "alpha"
    assert body["concepts"] == [{"id": "chorus", "name": "The chorus"}]
    assert body["pairings"] == [{"id": "pair", "title": "A pair"}]


def test_record(client):
    body = client.get("/content/record/alpha.json").json()
    assert body["title"] == "Alpha"
    assert "allTracks" not in body
    assert body["tracks"][0]["notes"][0]["id"] == "early"
    assert body["stop"] == "alpha"
    assert client.get("/content/record/beta.json").json()["stop"] == "alpha"


def test_library_threads(client, library):
    assert client.get("/content/library.json").json()["threads"] == []
    (library / "content" / "threads.yaml").write_text(
        "- {id: t, title: T, concept: chorus, clips: [{album: alpha, track: side-one, start: 0, end: 10}]}\n")
    th = client.get("/content/library.json").json()["threads"][0]
    assert th["intro"] == "" and th["clips"][0]["line"] == "" and th["clips"][0]["label"] == ""


def test_concept_page(client, library):
    (library / "content" / "albums" / "alpha.yaml").write_text(
        (library / "content" / "albums" / "alpha.yaml").read_text().replace("title: Late}", "title: Late, concepts: [chorus]}"))
    (library / "content" / "literature").mkdir()
    (library / "content" / "literature" / "alpha.yaml").write_text(
        "- {id: q, source: s, quote: A quote, why: Why, track: side-one, concepts: [chorus]}\n- {id: r, source: s, quote: Other, why: W}\n")
    body = client.get("/content/concept/chorus.json").json()
    assert body["concept"]["name"] == "The chorus"
    assert [(n["album"], n["track"], n["id"], n["t"], n["trackTitle"], n["year"]) for n in body["notes"]] == [("alpha", "side-one", "late", 50, "Side One!", 1960)]
    assert [(e["id"], e["album"], e["trackTitle"]) for e in body["excerpts"]] == [("q", "alpha", "Side One!")]
    assert client.get("/content/concept/nope.json").status_code == 404


@pytest.mark.parametrize(
    "path",
    [
        "/content/record/nope.json",
        "/api/edit/nope/side-one/early",
        "/api/edit/alpha/nope/early",
        "/api/edit/alpha/side-one/nope",
    ],
)
def test_unknown_album_track_item_404(client, path):
    if path.startswith("/api/edit"):
        r = client.post(path, json={"t": 1})
    else:
        r = client.get(path)
    assert r.status_code == 404
    assert not content.OVERRIDES.exists()


def test_analysis(client):
    r = client.get("/api/analysis/alpha/side-one")
    assert r.status_code == 200
    assert r.json() == {"tempo": 120}


def test_analysis_missing_404(client):
    assert client.get("/api/analysis/alpha/custom").status_code == 404


def test_edit_saves_only_editable_fields(client):
    r = client.post(
        "/api/edit/alpha/side-one/early",
        json={"t": "4.5", "start": 1, "anchor": 2, "beatsPerBar": 3, "end": 9},
    )
    assert r.status_code == 200
    saved = {"t": 4.5, "start": 1.0, "anchor": 2.0, "beatsPerBar": 3.0}
    assert r.json() == {"ok": True, "saved": saved}
    assert json.loads(content.OVERRIDES.read_text()) == {"alpha/side-one/early": saved}


def test_edit_form_and_section_round_trip(client):
    assert client.post("/api/edit/alpha/side-one/form", json={"anchor": 2.5}).status_code == 200
    assert client.post("/api/edit/alpha/side-one/solo", json={"start": 31}).status_code == 200
    # The save rewrote the record file in place; the bundle's timeline did not move.
    track = client.get("/content/record/alpha.json").json()["tracks"][0]
    assert track["form"][0]["anchor"] == 2.5 and track["form"][0]["edited"] is True
    solo = next(s for s in track["sections"] if s["id"] == "solo")
    assert solo["start"] == 31.0 and solo["edited"] is True


@pytest.mark.xfail(strict=True, reason="server.edit casts with float() and 500s on bad input")
def test_edit_non_numeric_is_400():
    c = TestClient(server.app, raise_server_exceptions=False)
    assert c.post("/api/edit/alpha/side-one/early", json={"t": "abc"}).status_code == 400


def test_owned_lists_folders_only(client):
    assert client.get("/api/owned").json() == {"folders": ["Other__Folder", "Tester__1960__Alpha"]}


def test_audio(client):
    r = client.get("/audio/alpha/side-one")
    assert r.status_code == 200
    assert r.content == b"ID3fake"
    assert r.headers["content-type"] == "audio/mpeg"


@pytest.mark.parametrize("ext, kind", [(".flac", "audio/flac"), (".m4a", "audio/mp4"), (".xyz", "application/octet-stream")])
def test_audio_type_follows_extension(library, client, ext, kind):
    alpha = library / "content" / "albums" / "alpha.yaml"
    alpha.write_text(alpha.read_text().replace("01 side one.mp3", f"01 side one{ext}"))
    (library / "music" / "Tester__1960__Alpha" / f"01 side one{ext}").write_bytes(b"fLaC")
    assert client.get("/audio/alpha/side-one").headers["content-type"] == kind


def test_provenance_passes_through(library, client):
    alpha = library / "content" / "albums" / "alpha.yaml"
    alpha.write_text(alpha.read_text().replace("title: Late}", "title: Late, source: dataset, checked: true}"))
    late = client.get("/content/record/alpha.json").json()["tracks"][0]["notes"][1]
    assert late["source"] == "dataset" and late["checked"] is True


@pytest.mark.parametrize("path", ["/audio/nope/side-one", "/audio/alpha/nope"])
def test_audio_unknown_404(client, path):
    assert client.get(path).status_code == 404


def test_downloads_redirects_to_timeline(client):
    r = client.get("/downloads", follow_redirects=False)
    assert r.status_code == 301
    assert r.headers["location"] == "/#/"


@pytest.fixture
def dist(tmp_path, monkeypatch):
    """A fake Angular build, so no test needs `ng build`."""
    d = tmp_path / "dist" / "browser"
    d.mkdir(parents=True)
    (d / "index.html").write_text("<app-root></app-root>")
    (d / "main-abc.js").write_text("console.log(1)")
    monkeypatch.setattr(server, "DIST", d)
    return d


@pytest.mark.parametrize("path", ["/", "/album/alpha/side-one", "/stop/alpha", "/static/app.css"])
def test_index_catch_all(client, dist, path):
    r = client.get(path)
    assert r.status_code == 200
    assert r.text == "<app-root></app-root>"
    assert r.headers["cache-control"] == "no-cache"


def test_built_file_is_served(client, dist):
    r = client.get("/main-abc.js")
    assert r.status_code == 200
    assert r.text == "console.log(1)"


def test_path_outside_dist_falls_back_to_index(client, dist, tmp_path):
    (tmp_path / "secret.txt").write_text("no")
    r = client.get("/%2E%2E/%2E%2E/secret.txt")
    assert r.status_code == 200
    assert r.text == "<app-root></app-root>"


@pytest.mark.parametrize("path", ["/", "/album/alpha"])
def test_missing_build_is_503(client, monkeypatch, tmp_path, path):
    monkeypatch.setattr(server, "DIST", tmp_path / "nope")
    r = client.get(path)
    assert r.status_code == 503
    assert "npm run build" in r.text


BLURB = "x" * 3000


def test_api_json_is_gzipped(client, library):
    alpha = library / "content" / "albums" / "alpha.yaml"
    alpha.write_text(alpha.read_text().replace("blurb: The first album.", f"blurb: {BLURB}"))
    r = client.get("/content/library.json", headers={"Accept-Encoding": "gzip"})
    assert r.status_code == 200
    assert r.headers["content-encoding"] == "gzip"
    assert r.json()["albums"][0]["blurb"] == BLURB
    plain = client.get("/content/library.json", headers={"Accept-Encoding": "identity"})
    assert "content-encoding" not in plain.headers


def test_audio_is_not_gzipped(client, library):
    (library / "music" / "Tester__1960__Alpha" / "01 side one.mp3").write_bytes(b"ID3" + b"\0" * 4000)
    r = client.get("/audio/alpha/side-one", headers={"Accept-Encoding": "gzip"})
    assert r.status_code == 200
    assert "content-encoding" not in r.headers
    assert len(r.content) == 4003


def test_ask_stream_is_not_gzipped(client, monkeypatch):
    import asyncio

    live = {"events": [{"type": "step", "text": "y" * 2000}], "done": True, "wake": asyncio.Event(), "at": 0}
    monkeypatch.setitem(server.ASK_RUNS, "fake", live)
    with client.stream("GET", "/api/ask/fake", headers={"Accept-Encoding": "gzip"}) as r:
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/event-stream")
        assert "content-encoding" not in r.headers
        body = b"".join(r.iter_bytes())
    assert body.endswith(b"event: end\ndata: {}\n\n")


def test_content_file_revalidates(client):
    r = client.get("/content/timeline.json")
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-cache" and r.headers["content-type"].startswith("application/json")
    etag = r.headers["etag"]
    again = client.get("/content/timeline.json", headers={"If-None-Match": etag})
    assert again.status_code == 304 and again.headers["etag"] == etag and again.content == b""


def test_content_path_outside_bundle_404(client):
    client.get("/content/timeline.json")
    assert client.get("/content/%2E%2E/trace.json").status_code == 404
    assert client.get("/content/").status_code == 404
