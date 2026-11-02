"""Round trips on a long link: the versioned bundle, the shell's preloads, the track data's cache."""

import json
import re

import pytest

import trane.build as build
import trane.server as server


@pytest.fixture
def shell(tmp_path, monkeypatch):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html><head><title>Trane</title></head><body><app-root></app-root></body></html>")
    monkeypatch.setattr(server, "DIST", dist)


def test_versioned_content_is_immutable(client):
    client.get("/content/library.json")  # builds
    v = server.version()
    r = client.get(f"/content/library.json?v={v}")
    assert r.status_code == 200 and r.headers["cache-control"] == "max-age=31536000, immutable"
    assert client.get("/content/library.json").headers["cache-control"] == "no-cache"
    assert client.get("/content/library.json?v=old").headers["cache-control"] == "no-cache"


def test_an_edit_moves_the_version(client):
    client.get("/content/library.json")
    v0 = server.version()
    v1 = client.post("/api/edit/alpha/side-one/early", json={"t": 4.5}).json()["v"]
    assert v1 != v0 and v1 == server.version()
    assert client.get(f"/content/library.json?v={v0}").headers["cache-control"] == "no-cache"


def test_shell_carries_version_and_preloads(client, shell):
    r = client.get("/")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-cache"
    v = re.search(r'<meta name="trane-v" content="([0-9a-f]{12})">', r.text).group(1)
    assert v == server.version()
    stops = json.loads(re.search(r"S=(\[[^\]]*\])", r.text).group(1))
    assert stops == sorted(p.stem for p in (build.BUILD / "stop").glob("*.json")) and stops
    assert r.text.index("trane-v") < r.text.index("</head>")
    # A second read with the ETag costs no body.
    assert client.get("/", headers={"if-none-match": r.headers["etag"]}).status_code == 304
    # Same shell for an app path.
    assert "trane-v" in client.get("/anything").text


def test_track_data_is_fresh_for_an_hour(client):
    p = server.ANALYSIS / "alpha" / "side-one.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("{}")
    r = client.get("/api/analysis/alpha/side-one")
    assert r.status_code == 200 and r.headers["cache-control"] == "max-age=3600"


def test_evidence_revalidates(client):
    d = server.EVIDENCE / "alpha" / "side-one"
    d.mkdir(parents=True)
    (d / "beats.json").write_text(json.dumps({"beats": [1, 2], "downbeats": [1], "tempo": 120, "meter": 4, "source": "x"}))
    r = client.get("/api/evidence/alpha/side-one")
    assert r.status_code == 200 and r.headers["cache-control"] == "max-age=3600"
    assert client.get("/api/evidence/alpha/side-one", headers={"if-none-match": r.headers["etag"]}).status_code == 304
