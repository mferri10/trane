"""The login gate: every route needs a session, the invite sets the password, failures lock the address."""

import re

import pytest
from starlette.testclient import TestClient

import trane.content as content
import trane.server as server
import trane.users as users


@pytest.fixture(autouse=True)
def gate_on(monkeypatch):
    monkeypatch.setenv("TRANE_AUTH", "1")
    monkeypatch.setattr(users, "_fails", {})
    monkeypatch.setattr(users, "_cache", {})


@pytest.fixture
def anon():
    return TestClient(server.app, follow_redirects=False)


def _invite_token(name="marco"):
    return users.add(name)


def _set_password(client, token, pw="a long enough password"):
    return client.post("/login", data={"invite": token, "password": pw, "password2": pw, "next": ""})


@pytest.fixture
def marco(anon):
    r = _set_password(anon, _invite_token())
    assert r.status_code == 303
    return anon


@pytest.mark.parametrize("path", ["/api/owned", "/api/analysis/alpha/side-one", "/api/evidence/alpha/side-one",
                                  "/content/manifest.json", "/audio/alpha/side-one", "/api/cover/alpha", "/api/me"])
def test_api_needs_a_session(anon, path):
    r = anon.get(path)
    assert r.status_code == 401
    assert r.json() == {"error": "login"}


@pytest.mark.parametrize("method, path", [("post", "/api/mark/album/alpha"), ("delete", "/api/mark/album/alpha"), ("post", "/api/edit/alpha/side-one/late"),
                                          ("post", "/api/ask")])
def test_writes_need_a_session(anon, method, path):
    assert (anon.post(path, json={}) if method == "post" else anon.request(method, path)).status_code == 401


@pytest.mark.parametrize("path", ["/", "/index.html", "/anything", "/downloads"])
def test_pages_go_to_login(anon, path):
    r = anon.get(path)
    assert r.status_code == 303
    assert r.headers["location"] == "/login"


def test_login_page_is_public(anon):
    r = anon.get("/login")
    assert r.status_code == 200
    assert 'name="password"' in r.text
    assert r.headers["cache-control"] == "no-store"
    # No outside host: the page must load in China.
    assert not re.search(r"https?://", r.text)


def test_invite_sets_password_and_logs_in(anon):
    token = _invite_token()
    page = anon.get(f"/login?invite={token}")
    assert page.status_code == 200 and "marco" in page.text and "password2" in page.text
    r = _set_password(anon, token)
    assert r.status_code == 303 and r.headers["location"] == "/"
    cookie = r.headers["set-cookie"]
    assert "trane_session=" in cookie and "HttpOnly" in cookie and "SameSite=lax" in cookie
    assert anon.get("/api/me").json() == {"auth": True, "name": "marco", "marks": {"stop": {}, "clip": {}, "album": {}, "record": {}, "path": {}}, "library": False}
    assert anon.get("/api/owned").status_code == 200
    # Single use.
    assert anon.get(f"/login?invite={token}").status_code == 410
    assert _set_password(anon, token).status_code == 410


def test_invite_rejects_short_or_unequal(anon):
    token = _invite_token()
    assert _set_password(anon, token, "short").status_code == 400
    r = anon.post("/login", data={"invite": token, "password": "a long enough password", "password2": "another one entirely"})
    assert r.status_code == 400 and "differ" in r.text
    assert users.invitee(token) == "marco"  # still usable


def test_login_and_logout(marco):
    marco.cookies.clear()
    assert marco.get("/api/owned").status_code == 401
    r = marco.post("/login", data={"name": "Marco", "password": "a long enough password", "next": "#/album/alpha?p=x"})
    assert r.status_code == 303 and r.headers["location"] == "/#/album/alpha?p=x"
    assert marco.get("/api/owned").status_code == 200
    assert marco.get("/audio/alpha/side-one").status_code == 200
    r = marco.get("/logout")
    assert r.status_code == 303 and r.headers["location"] == "/login"
    assert marco.get("/api/owned").status_code == 401


def test_next_never_leaves_the_app(marco):
    marco.cookies.clear()
    for nxt in ("https://evil.example", "//evil.example", "/x"):
        r = marco.post("/login", data={"name": "marco", "password": "a long enough password", "next": nxt})
        assert r.headers["location"] == "/"


def test_wrong_password_and_lockout(marco):
    marco.cookies.clear()
    for _ in range(users.MAX_FAILS):
        assert marco.post("/login", data={"name": "marco", "password": "wrong password!"}).status_code == 401
    r = marco.post("/login", data={"name": "marco", "password": "a long enough password"})
    assert r.status_code == 429
    assert marco.get("/api/owned").status_code == 401


def test_lockout_follows_the_forwarded_address(marco):
    marco.cookies.clear()
    # The test client's address is not loopback, so the header is ignored: the lock holds whatever it says.
    for i in range(users.MAX_FAILS):
        marco.post("/login", data={"name": "marco", "password": "nope nope nope"}, headers={"x-forwarded-for": f"10.0.0.{i}"})
    assert marco.post("/login", data={"name": "marco", "password": "a long enough password"}).status_code == 429


def test_unknown_user_is_a_plain_failure(anon):
    assert anon.post("/login", data={"name": "nobody", "password": "whatever at all"}).status_code == 401


def test_new_invite_ends_sessions_on_accept(marco):
    assert marco.get("/api/owned").status_code == 200
    token = users.invite("marco")
    other = TestClient(server.app, follow_redirects=False)
    _set_password(other, token, "a brand new password")
    users._cache.clear()
    assert marco.get("/api/owned").status_code == 401
    assert other.get("/api/owned").status_code == 200


def test_removed_user_loses_access(marco):
    users.remove("marco")
    users._cache.clear()
    assert marco.get("/api/owned").status_code == 401


def test_fonts_pass_the_gate(anon, tmp_path, monkeypatch):
    dist = tmp_path / "dist"
    (dist / "media").mkdir(parents=True)
    (dist / "media" / "oswald-latin-ABCD1234.woff2").write_bytes(b"wOF2")
    (dist / "index.html").write_text("<app-root></app-root>")
    monkeypatch.setattr(server, "DIST", dist)
    r = anon.get("/media/oswald-latin-ABCD1234.woff2")
    assert r.status_code == 200 and "immutable" in r.headers["cache-control"]
    assert anon.get("/media/../index.html").status_code in (303, 404)


def test_gate_off(monkeypatch, anon):
    monkeypatch.setenv("TRANE_AUTH", "0")
    assert anon.get("/api/owned").status_code == 200
    # Home, login off: the marks are the default listener's (trane-a76).
    assert anon.get("/api/me").json()["name"] == "marco"


def test_cli_add_prints_a_link(capsys, monkeypatch):
    monkeypatch.setenv("TRANE_URL", "https://trane.example")
    users.main(["add", "ann"])
    out = capsys.readouterr().out
    token = re.search(r"https://trane\.example/login\?invite=(\S+)", out).group(1)
    assert users.invitee(token) == "ann"
    with pytest.raises(SystemExit):
        users.main(["add", "ann"])
    users.main(["list"])
    assert "NOT SET" in capsys.readouterr().out


def test_db_is_private():
    users.add("marco")
    assert users.db_path().stat().st_mode & 0o077 == 0


def test_shelf_file(tmp_path, monkeypatch):
    shelf = tmp_path / "shelf.txt"
    shelf.write_text("Tester__1960__Alpha\nOther__1958__Folder\n\n")
    monkeypatch.setenv("TRANE_SHELF", str(shelf))
    content.forget()
    assert content.music_folders() == ["Other__1958__Folder", "Tester__1960__Alpha"]
