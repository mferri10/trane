"""Listened marks (trane-a76): a user's own tap on a stop, a thread clip or an album, kept in data/users.sqlite."""

import pytest
from starlette.testclient import TestClient

import trane.server as server
import trane.users as users
from trane import content

THREADS = """\
- id: keeps-time
  title: Who keeps time
  clips:
    - {album: alpha, track: side-one, start: 12.5, end: 30}
    - {album: beta, track: only, start: 40, end: 52.25}
"""


@pytest.fixture
def threads(library):
    (library / "content" / "threads.yaml").write_text(THREADS)


def test_clip_key_is_stable_and_plain():
    assert content.clip_key({"album": "a", "track": "t", "start": 40}) == "a/t@40"
    assert content.clip_key({"album": "a", "track": "t", "start": 12.5}) == "a/t@12.5"
    assert content.clip_key({"album": "a", "track": "t", "start": 111.36}) == "a/t@111.36"
    assert content.clip_key({"album": "a", "track": "t"}) == "a/t@0"


def test_mark_ids(threads):
    ids = content.mark_ids()
    assert ids["stop"] == {"alpha", "delta"}
    assert ids["album"] == {"alpha", "beta"}
    assert ids["clip"] == {"alpha/side-one@12.5", "beta/only@40"}
    assert all("key" in c for th in content.load_threads() for c in th["clips"])


def test_store_keeps_the_first_day(library):
    assert users.set_mark("ann", "album", "alpha", "2026-01-01") == "2026-01-01"
    assert users.set_mark("ann", "album", "alpha", "2026-02-02") == "2026-01-01"
    users.set_mark("bob", "stop", "alpha", "2026-03-03")
    assert users.marks("ann") == {"stop": {}, "clip": {}, "album": {"alpha": "2026-01-01"}, "record": {}, "path": {}}
    assert users.marks("bob")["stop"] == {"alpha": "2026-03-03"}
    assert users.clear_mark("ann", "album", "alpha") and not users.clear_mark("ann", "album", "alpha")
    assert users.marks("ann")["album"] == {}
    with pytest.raises(ValueError):
        users.set_mark("ann", "track", "x")


def test_remove_drops_marks(library):
    users.add("ann")
    users.set_mark("ann", "stop", "alpha")
    users.remove("ann")
    assert users.marks("ann")["stop"] == {}


def test_api_marks_round_trip(threads, client):
    assert client.get("/api/me").json()["marks"] == {"stop": {}, "clip": {}, "album": {}, "record": {}, "path": {}}
    r = client.post("/api/mark/clip/alpha/side-one@12.5")
    assert r.status_code == 200 and list(r.json()["marks"]["clip"]) == ["alpha/side-one@12.5"]
    client.post("/api/mark/stop/alpha")
    client.post("/api/mark/album/beta")
    me = client.get("/api/me").json()
    assert me["name"] == "marco" and set(me["marks"]["stop"]) == {"alpha"} and set(me["marks"]["album"]) == {"beta"}
    assert me["marks"] == users.marks("marco")
    r = client.delete("/api/mark/stop/alpha")
    assert r.status_code == 200 and r.json()["marks"]["stop"] == {}


@pytest.mark.parametrize("path", ["/api/mark/stop/beta", "/api/mark/album/nope", "/api/mark/clip/alpha/side-one@13",
                                  "/api/mark/track/alpha", "/api/mark/stop/"])
def test_api_mark_unknown_404(threads, client, path):
    assert client.post(path).status_code in (404, 405)
    assert users.marks("marco") == {"stop": {}, "clip": {}, "album": {}, "record": {}, "path": {}}


def test_listener_env_names_the_home_user(monkeypatch, client):
    monkeypatch.setenv("TRANE_LISTENER", "Ann")
    client.post("/api/mark/album/alpha")
    assert set(users.marks("ann")["album"]) == {"alpha"} and users.marks("marco")["album"] == {}


def test_each_user_has_own_marks(monkeypatch):
    monkeypatch.setenv("TRANE_AUTH", "1")
    monkeypatch.setattr(users, "_cache", {})
    clients = {}
    for name in ("ann", "bob"):
        c = TestClient(server.app, follow_redirects=False)
        pw = "a long enough password"
        assert c.post("/login", data={"invite": users.add(name), "password": pw, "password2": pw}).status_code == 303
        clients[name] = c
    clients["ann"].post("/api/mark/album/alpha")
    assert set(clients["ann"].get("/api/me").json()["marks"]["album"]) == {"alpha"}
    assert clients["bob"].get("/api/me").json()["marks"]["album"] == {}
    assert TestClient(server.app).post("/api/mark/album/alpha").status_code == 401
