"""The Jellyfin link (trane-a95): the client against a fake Jellyfin, the home process, the play queue, the routes."""

import json
import time

import pytest
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route
from starlette.testclient import TestClient

import trane.home as home
import trane.homelink as homelink
import trane.jellyfin as jellyfin
import trane.server as server
import trane.users as users
from trane.v2 import store

ROOT = "/music"
TOKEN = "t" * 40
USER_ID = "a" * 32
ALBUM_ID = "b" * 32
JPEG = b"\xff\xd8\xff\xe0fake picture"
ITEM_ONE, ITEM_TWO, ITEM_OTHER = "c" * 32, "d" * 32, "e" * 32


class FakeJellyfin:
    """The routes trane calls, with a record of every call."""

    def __init__(self):
        self.calls = []
        self.items = [
            {"Id": ITEM_ONE, "Name": "Side One!", "Path": f"{ROOT}/Tester__1960__Alpha/01 side one.mp3", "AlbumId": ALBUM_ID,
             "IndexNumber": 1, "RunTimeTicks": 100 * jellyfin.TICKS},
            {"Id": ITEM_TWO, "Name": "Side Two", "Path": f"{ROOT}/Tester__1960__Alpha/02 side two.mp3", "AlbumId": ALBUM_ID,
             "IndexNumber": 2, "RunTimeTicks": 200 * jellyfin.TICKS},
            {"Id": ITEM_OTHER, "Name": "Elsewhere", "Path": "/elsewhere/x.mp3", "AlbumId": None},
        ]
        self.app = Starlette(routes=[
            Route("/Users", self.users_),
            Route("/Artists", lambda r: JSONResponse({"Items": []})),
            Route("/Library/VirtualFolders", lambda r: JSONResponse([{"CollectionType": "music", "Locations": [ROOT]}])),
            Route("/Items", self.items_),
            Route("/Items/{item}/Images/Primary", self.image_),
            Route("/Users/{user}/Items/{item}", self.user_item),
            Route("/System/Configuration", lambda r: JSONResponse({"MaxResumePct": 90})),
            Route("/Sessions/Playing", self.record, methods=["POST"]),
            Route("/Sessions/Playing/Stopped", self.record, methods=["POST"]),
            Route("/Sessions/Playing/Progress", self.record, methods=["POST"]),
            Route("/Users/Me", lambda r: JSONResponse({"Id": USER_ID})),
            Route("/UserPlayedItems/{item}", self.record, methods=["POST"]),
        ])
        self.http = TestClient(self.app)

    def image_(self, r: Request):
        if r.path_params["item"] != ALBUM_ID:
            return Response(status_code=404)
        assert r.query_params["maxWidth"] == "160"
        return Response(JPEG, media_type="image/jpeg")

    def users_(self, r):
        return JSONResponse([{"Id": USER_ID, "Name": "Marco"}])

    def items_(self, r: Request):
        q = r.query_params
        if q.get("includeItemTypes") == "MusicAlbum" or q.get("ids") == ALBUM_ID:
            album = {"Id": ALBUM_ID, "Name": "Alpha", "AlbumArtist": "Tester", "ProductionYear": 1960,
                     "Path": f"{ROOT}/Tester__1960__Alpha", "ChildCount": 2}
            hit = q.get("ids") == ALBUM_ID or "alpha" in q.get("searchTerm", "").lower()
            return JSONResponse({"Items": [album] if hit else [], "TotalRecordCount": int(hit)})
        start, limit = int(q.get("startIndex", 0)), int(q.get("limit", 1000))
        items = [i for i in self.items if q.get("parentId") in (None, i["AlbumId"])]
        return JSONResponse({"Items": items[start:start + limit], "TotalRecordCount": len(items)})

    def user_item(self, r):
        it = next(i for i in self.items if i["Id"] == r.path_params["item"])
        return JSONResponse({**it, "UserData": {"Played": False, "PlayCount": 0}})

    async def record(self, r: Request):
        body = await r.body()
        self.calls.append((r.url.path, dict(r.query_params), json.loads(body) if body else None))
        return Response(status_code=204)

    def transport(self, method, url, headers, body, timeout):
        token = headers["Authorization"].split('Token="')[1].rstrip('"')
        assert token in ("key", "session")
        path = url.split("8096", 1)[1]
        # Only the user session reports plays; only the API key marks them.
        assert token == "session" or not path.startswith("/Sessions"), path
        assert token == "key" or not path.startswith("/UserPlayedItems"), path
        res = self.http.request(method, path, headers=headers, content=body)
        return res.status_code, res.content


@pytest.fixture
def fake(monkeypatch):
    f = FakeJellyfin()
    c = jellyfin.Client(url="http://jf:8096", key="key", transport=f.transport)
    monkeypatch.setattr(home, "CLIENT", c)
    monkeypatch.setattr(home, "SENDER", home.Sender())
    f.client = c
    return f


@pytest.fixture
def linked(monkeypatch, fake):
    """The server's home link goes to the home app in this process, with the token on both sides."""
    monkeypatch.setenv("TRANE_HOME_TOKEN", TOKEN)
    monkeypatch.setenv("TRANE_SOURCE", "cloud")
    home_http = TestClient(home.app)

    def call(method, path, params=None, body=None, timeout=20):
        res = home_http.request(method, home.PREFIX + path, params=params, json=body,
                                headers={"Authorization": f"Bearer {homelink.token()}", "X-Trane-Source": homelink.source()})
        if res.status_code >= 400:
            raise homelink.HomeError(f"home answered {res.status_code}", res.status_code if res.status_code < 500 else 502)
        return res.json()

    monkeypatch.setattr(homelink, "call", call)
    return home_http


# ---- the client -----------------------------------------------------------------------------------------------

def test_search_and_tracks_give_paths_under_the_root(fake):
    [a] = fake.client.search("alpha")
    assert a == {"id": ALBUM_ID, "title": "Alpha", "artist": "Tester", "year": 1960, "folder": "Tester__1960__Alpha", "tracks": 2}
    assert [t["path"] for t in fake.client.tracks(ALBUM_ID)] == ["Tester__1960__Alpha/01 side one.mp3", "Tester__1960__Alpha/02 side two.mp3"]
    assert fake.client.search("  ") == []


def test_the_path_map_pages_and_leaves_out_files_outside_the_root(fake):
    m = fake.client.audio_items(page=1)
    assert m == {"Tester__1960__Alpha/01 side one.mp3": (ITEM_ONE, ALBUM_ID), "Tester__1960__Alpha/02 side two.mp3": (ITEM_TWO, ALBUM_ID)}
    assert fake.client.item_for("Tester__1960__Alpha/02 side two.mp3") == ITEM_TWO


def test_no_key_is_an_error_not_a_call():
    c = jellyfin.Client(key="", transport=lambda *a: pytest.fail("called"))
    with pytest.raises(jellyfin.JellyfinError):
        c.users()


def test_the_map_fills_the_v2_store(fake, library, monkeypatch):
    monkeypatch.setattr(store, "DB", library / "data" / "v2" / "trane.sqlite")
    with store.writer() as conn:
        conn.execute("INSERT INTO records (id, title, artist, folder, came_from) VALUES ('alpha', 'Alpha', 'Tester', 'Tester__1960__Alpha', 'legacy')")
        for pos, (slug, f) in enumerate([("side-one", "01 side one.mp3"), ("gone", "03 gone.mp3")], 1):
            conn.execute("INSERT INTO tracks (id, record, slug, position, title, file) VALUES (?, 'alpha', ?, ?, ?, ?)",
                         (f"alpha/{slug}", slug, pos, slug, f))
    got = jellyfin.store_map(fake.client)
    assert got == {"tracks": 1, "records": 1, "missing": ["alpha/gone"]}
    with store.reader() as conn:
        assert conn.execute("SELECT jellyfin_id FROM records").fetchone()[0] == ALBUM_ID
        assert dict(conn.execute("SELECT id, jellyfin_id FROM tracks").fetchall()) == {"alpha/side-one": ITEM_ONE, "alpha/gone": None}


# ---- the home process -----------------------------------------------------------------------------------------

def test_home_needs_its_token(fake, monkeypatch):
    h = TestClient(home.app)
    assert h.get("/trane-home/health").json() == {"ok": True}
    assert h.get("/trane-home/search", params={"q": "alpha"}).status_code == 503
    monkeypatch.setenv("TRANE_HOME_TOKEN", TOKEN)
    assert h.get("/trane-home/search", params={"q": "alpha"}, headers={"Authorization": "Bearer nope"}).status_code == 401
    ok = h.get("/trane-home/search", params={"q": "alpha"}, headers={"Authorization": f"Bearer {TOKEN}"})
    assert ok.json()["albums"][0]["id"] == ALBUM_ID


def test_a_late_play_counts_once_on_the_date_it_started(fake, linked, monkeypatch):
    monkeypatch.setenv("TRANE_JELLYFIN_USER_TOKEN", "session")
    at = time.time() - 3600
    events = [
        {"id": 1, "uid": "u1", "user": "marco", "jellyfin": "marco", "event": "start", "path": "Tester__1960__Alpha/01 side one.mp3", "position": 0, "duration": 100, "at": at},
        {"id": 2, "uid": "u2", "user": "marco", "jellyfin": "marco", "event": "progress", "path": "Tester__1960__Alpha/01 side one.mp3", "position": 60, "duration": 100, "at": at + 60},
        {"id": 3, "uid": "u3", "user": "marco", "jellyfin": "marco", "event": "stop", "path": "Tester__1960__Alpha/01 side one.mp3", "position": 95, "duration": 100, "at": at + 95},
    ]
    assert home.store_plays("cloud", events) == ["u1", "u2", "u3"]
    # A lost answer brings the same events again: home takes them and keeps one copy.
    assert home.store_plays("cloud", events) == ["u1", "u2", "u3"]
    assert home.SENDER.round() == 3
    with home._db() as conn:
        assert [r["status"] for r in conn.execute("SELECT status FROM plays ORDER BY id")] == ["counted", "skipped", "skipped"]
    # An hour late: no session report, one mark on the date of the start.
    [(path, query, _)] = fake.calls
    assert path == f"/UserPlayedItems/{ITEM_ONE}" and query["userId"] == USER_ID
    assert query["datePlayed"].startswith(time.strftime("%Y-%m-%dT%H:%M", time.gmtime(at)))


def test_a_live_play_goes_through_the_user_session_and_counts_at_the_start(fake, linked, monkeypatch):
    monkeypatch.setenv("TRANE_JELLYFIN_USER_TOKEN", "session")
    now = time.time()
    home.store_plays("home", [
        {"id": 7, "uid": "u7", "user": "marco", "jellyfin": "Marco", "event": "start", "item": ITEM_TWO, "position": 0, "at": now},
        {"id": 8, "uid": "u8", "user": "marco", "jellyfin": "Marco", "event": "progress", "item": ITEM_TWO, "position": 60, "at": now},
        {"id": 9, "uid": "u9", "user": "marco", "jellyfin": "Marco", "event": "stop", "item": ITEM_TWO, "position": 30, "at": now},
        {"id": 10, "uid": "u10", "user": "marco", "jellyfin": "Marco", "event": "stop", "path": "Nowhere/x.mp3", "position": 60, "at": now},
    ])
    home.SENDER.round()
    # No mark: Jellyfin counts the session's start. A short stop changes nothing.
    assert [c[0] for c in fake.calls] == ["/Sessions/Playing", "/Sessions/Playing/Progress", "/Sessions/Playing/Stopped"]
    with home._db() as conn:
        assert [r["status"] for r in conn.execute("SELECT status FROM plays ORDER BY id")] == ["counted", "sent", "sent", "skipped"]


def test_with_no_user_session_the_start_is_marked_on_its_date(fake, linked):
    now = time.time()
    home.store_plays("home", [
        {"id": 1, "uid": "u1", "user": "marco", "jellyfin": "Marco", "event": "start", "item": ITEM_TWO, "position": 0, "at": now},
        {"id": 2, "uid": "u2", "user": "marco", "jellyfin": "Marco", "event": "stop", "item": ITEM_TWO, "position": 190, "at": now},
    ])
    home.SENDER.round()
    assert [c[0] for c in fake.calls] == [f"/UserPlayedItems/{ITEM_TWO}"]


def test_an_ingest_request_is_stored(fake, linked):
    res = linked.post("/trane-home/ingest", json={"album": ALBUM_ID, "seed": "the drone", "user": "marco"},
                      headers={"Authorization": f"Bearer {TOKEN}"})
    assert res.status_code == 201
    assert res.json()["folder"] == "Tester__1960__Alpha" and res.json()["status"] == "queued"
    assert linked.post("/trane-home/ingest", json={"album": "../x", "user": "marco"},
                       headers={"Authorization": f"Bearer {TOKEN}"}).status_code == 400


def test_the_status_of_a_request_carries_its_job(fake, linked, client):
    from trane.v2.ingest import job as J
    from trane.v2.ingest import runner

    rid = linked.post("/trane-home/ingest", json={"album": ALBUM_ID, "seed": "the drone", "user": "marco"},
                      headers={"Authorization": f"Bearer {TOKEN}"}).json()["id"]
    auth = {"Authorization": f"Bearer {TOKEN}"}
    assert linked.get(f"/trane-home/ingest/{rid}", headers=auth).json()["job"] is None
    [jid] = runner.take_requests(echo=lambda *a, **k: None)
    J.update(jid, stage="evidence", status="running", started_at=J.now(), cost_usd=0.4)
    got = linked.get(f"/trane-home/ingest/{rid}", headers=auth).json()
    assert got["status"] == "taken" and got["job"]["id"] == jid
    assert (got["job"]["stage"], got["job"]["status"], got["job"]["cost_usd"]) == ("evidence", "running", 0.4)
    # The cloud route passes it through.
    users.set_jellyfin_user("marco", "marco")
    assert client.get(f"/api/library/ingest/{rid}").json()["job"]["stage"] == "evidence"


# ---- the server: the queue, the forwarder, the library routes ------------------------------------------------

def test_an_unmapped_user_reports_nothing(client):
    res = client.post("/api/play", json={"album": "alpha", "track": "side-one", "event": "start", "position": 0})
    assert res.status_code == 204
    assert users.pending_plays() == []
    assert client.get("/api/library/search", params={"q": "alpha"}).status_code == 403


def test_a_play_goes_through_the_queue_to_home(client, linked):
    users.set_jellyfin_user("marco", "marco")
    assert client.post("/api/play", json={"album": "alpha", "track": "side-one", "event": "start", "position": 0, "duration": 100}).status_code == 202
    assert client.post("/api/play", json={"album": "alpha", "track": "side-one", "event": "stop", "position": 99, "duration": 100}).status_code == 202
    assert client.post("/api/play", json={"album": "alpha", "track": "nope", "event": "stop", "position": 1}).status_code == 404
    assert client.post("/api/play", json={"album": "alpha", "track": "side-one", "event": "pause"}).status_code == 400
    [start, stop] = users.pending_plays()
    assert stop["path"] == "Tester__1960__Alpha/01 side one.mp3" and stop["jellyfin"] == "marco"
    assert homelink.flush() == 2
    assert users.pending_plays() == []
    with home._db() as conn:
        assert [(r["source"], r["event"]) for r in conn.execute("SELECT * FROM plays ORDER BY id")] == [("cloud", "start"), ("cloud", "stop")]


def test_an_emptied_queue_gives_its_ids_again_and_home_still_takes_every_play(client, linked):
    users.set_jellyfin_user("marco", "marco")
    for event in ("start", "stop", "start"):
        client.post("/api/play", json={"album": "alpha", "track": "side-one", "event": event, "position": 0})
        assert homelink.flush() == 1
    with home._db() as conn:
        assert [r["event"] for r in conn.execute("SELECT event FROM plays ORDER BY id")] == ["start", "stop", "start"]


def test_plays_wait_in_the_queue_while_home_is_away(client, monkeypatch):
    monkeypatch.setenv("TRANE_HOME_TOKEN", TOKEN)
    monkeypatch.setenv("TRANE_HOME_URL", "http://127.0.0.1:9/trane-home")
    users.set_jellyfin_user("marco", "marco")
    client.post("/api/play", json={"album": "alpha", "track": "side-one", "event": "start", "position": 0})
    with pytest.raises(homelink.HomeError):
        homelink.flush()
    [p] = users.pending_plays()
    assert p["tries"] == 1 and "not reachable" in p["error"]


def test_the_library_routes_go_through_home(client, linked):
    users.set_jellyfin_user("marco", "marco")
    assert client.get("/api/library/search", params={"q": "alpha"}).json()["albums"][0]["folder"] == "Tester__1960__Alpha"
    assert [t["id"] for t in client.get(f"/api/library/album/{ALBUM_ID}").json()["tracks"]] == [ITEM_ONE, ITEM_TWO]
    assert client.get("/api/library/album/not-hex").status_code == 404
    req = client.post("/api/library/ingest", json={"album": ALBUM_ID, "seed": "heard it at a friend's"})
    assert req.status_code == 201
    assert client.get(f"/api/library/ingest/{req.json()['id']}").json()["seed"] == "heard it at a friend's"


def test_the_cover_of_a_library_album_comes_through_home(client, linked):
    assert client.get(f"/api/library/cover/{ALBUM_ID}").status_code == 403        # no Jellyfin user: no library
    users.set_jellyfin_user("marco", "marco")
    res = client.get(f"/api/library/cover/{ALBUM_ID}")
    assert res.status_code == 200 and res.content == JPEG and res.headers["content-type"] == "image/jpeg"
    assert res.headers["cache-control"] == "private, max-age=86400"
    assert client.get(f"/api/library/cover/{ITEM_ONE}").status_code == 404       # an item with no picture
    assert client.get("/api/library/cover/not-hex").status_code == 404
    # Home gives the picture only with the token.
    assert linked.get(f"/trane-home/cover/{ALBUM_ID}").status_code in (401, 403)


def test_the_home_link_off_is_a_503(client):
    users.set_jellyfin_user("marco", "marco")
    assert client.get("/api/library/search", params={"q": "alpha"}).status_code == 503


# ---- the search and the job line of the home screen (trane-a98) ------------------------------------------------

def _request(linked, album=ALBUM_ID):
    return linked.post("/trane-home/ingest", json={"album": album, "seed": "", "user": "marco"},
                       headers={"Authorization": f"Bearer {TOKEN}"}).json()["id"]


def test_the_search_names_the_record_that_trane_holds(client, linked, library):
    from trane.v2 import build as v2_build

    users.set_jellyfin_user("marco", "marco")
    assert client.get("/api/library/search", params={"q": "alpha"}).json()["albums"][0]["record"] is None
    v2_build.BUILD.mkdir(parents=True)
    (v2_build.BUILD / v2_build.AUDIO).write_text(json.dumps({"tracks": {"alpha/side-one": "Tester__1960__Alpha/01 side one.mp3"}}))
    album = client.get("/api/library/search", params={"q": "alpha"}).json()["albums"][0]
    assert album["record"] == "alpha" and album["request"] is None


def test_the_search_names_the_request_of_an_album_until_its_job_ends(client, linked):
    from trane.v2.ingest import job as J
    from trane.v2.ingest import runner

    users.set_jellyfin_user("marco", "marco")
    rid = _request(linked)
    assert client.get("/api/library/search", params={"q": "alpha"}).json()["albums"][0]["request"] == rid
    [jid] = runner.take_requests(echo=lambda *a, **k: None)
    J.update(jid, stage="stems", status="running", started_at=J.now())
    assert client.get("/api/library/search", params={"q": "alpha"}).json()["albums"][0]["request"] == rid
    J.update(jid, stage="", status="done", finished_at=J.now())
    assert client.get("/api/library/search", params={"q": "alpha"}).json()["albums"][0]["request"] is None


def test_the_list_holds_the_open_requests_and_those_of_the_last_day(client, linked):
    from trane.v2.ingest import job as J
    from trane.v2.ingest import runner

    users.set_jellyfin_user("marco", "marco")
    assert client.get("/api/library/ingests").json() == {"requests": []}
    first = _request(linked)
    [jid] = runner.take_requests(echo=lambda *a, **k: None)
    second = _request(linked)
    got = client.get("/api/library/ingests").json()["requests"]
    assert [r["id"] for r in got] == [second, first] and got[0]["job"] is None
    assert got[1]["job"]["stages"][0] == "resolve" and "log" not in got[1]["job"]
    J.update(jid, status="done", finished_at=J.now())
    assert [r["id"] for r in client.get("/api/library/ingests").json()["requests"]] == [second, first]
    J.update(jid, status="done", finished_at="2026-01-01T00:00:00Z")                 # long ago: it leaves the list
    assert [r["id"] for r in client.get("/api/library/ingests").json()["requests"]] == [second]
    # Another user's requests are not this user's.
    assert home.requests("someone-else") == []


def test_the_events_of_a_job_end_with_the_job(client, linked, monkeypatch):
    from trane.v2.ingest import job as J
    from trane.v2.ingest import runner

    users.set_jellyfin_user("marco", "marco")
    monkeypatch.setattr(server, "INGEST_POLL_S", 0.01)
    rid = _request(linked)
    [jid] = runner.take_requests(echo=lambda *a, **k: None)
    J.update(jid, stage="write", status="running", started_at=J.now(), cost_usd=0.5)
    real, calls = homelink.call, []

    def call(method, path, params=None, body=None, timeout=20):
        calls.append(path)
        if len(calls) == 2:
            raise homelink.HomeError("home is not reachable", 504)
        if len(calls) == 3:
            J.update(jid, stage="", status="done", finished_at=J.now(), record="alpha")
        return real(method, path, params, body, timeout)

    monkeypatch.setattr(homelink, "call", call)
    with client.stream("GET", f"/api/library/ingest/{rid}/events") as res:
        assert res.status_code == 200 and res.headers["content-type"].startswith("text/event-stream")
        text = "".join(res.iter_text())
    blocks = [b for b in text.split("\n\n") if b and not b.startswith(":")]
    assert json.loads(blocks[0][6:])["job"]["stage"] == "write"
    assert blocks[1].startswith("event: away")
    assert json.loads(blocks[2][6:])["job"]["status"] == "done" and json.loads(blocks[2][6:])["job"]["record"] == "alpha"
    assert blocks[3].startswith("event: end")
    assert client.get("/api/library/ingest/999/events").status_code == 404


def test_me_says_who_may_use_the_library(client):
    assert client.get("/api/me").json()["library"] is False
    users.set_jellyfin_user("marco", "marco")
    assert client.get("/api/me").json()["library"] is True
