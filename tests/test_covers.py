import json
import os
import time
import urllib.error

import pytest

from mutagen.id3 import APIC, ID3

from trane import covers

PNG = b"\x89PNG\r\n\x1a\nfake"
JPEG = b"\xff\xd8\xfffake"


def tag_picture(path, data):
    tags = ID3()
    tags.add(APIC(encoding=3, mime="image/jpeg", type=3, desc="front", data=data))
    tags.save(path)


def test_embedded_picture_served_and_cached(library, client):
    track = library / "music" / "Tester__1960__Alpha" / "01 side one.mp3"
    tag_picture(track, JPEG)
    r = client.get("/api/cover/alpha")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/jpeg"
    assert r.content == JPEG
    assert (covers.COVERS / "alpha.jpg").read_bytes() == JPEG
    track.write_bytes(b"ID3fake")  # the cache answers now
    assert client.get("/api/cover/alpha").content == JPEG


def test_folder_image_for_owned_record_without_album(library, client):
    (library / "music" / "Other__Folder" / "folder.png").write_bytes(PNG)
    r = client.get("/api/cover/gamma")
    assert r.headers["content-type"] == "image/png"
    assert r.content == PNG
    assert (covers.COVERS / "gamma.png").exists()


def test_not_owned_uses_cover_art_archive(monkeypatch, client):
    calls = []

    def fake(url):
        calls.append(url)
        if "musicbrainz.org" in url:
            return json.dumps({"release-groups": [{"id": "rg-1"}]}).encode()
        return JPEG

    monkeypatch.setattr(covers, "_get", fake)
    monkeypatch.setattr(covers, "_mb_last", 0.0)
    r = client.get("/api/cover/delta")
    assert r.content == JPEG
    assert "releasegroup%3A%22Delta%22" in calls[0] and "artist%3A%22Nobody%22" in calls[0]
    assert calls[1] == "https://coverartarchive.org/release-group/rg-1/front-500"
    assert "limit=3" in calls[0]


def test_mbid_pins_the_release_group(monkeypatch):
    calls = []
    monkeypatch.setattr(covers, "_get", lambda url: calls.append(url) or JPEG)
    assert covers.remote({"id": "x", "title": "X", "artist": "Y", "mbid": "abc"}) == JPEG
    assert calls == ["https://coverartarchive.org/release-group/abc/front-500"]


def test_miss_gives_placeholder_and_is_not_retried_for_a_day(monkeypatch, client):
    calls = []

    def fake(url):
        calls.append(url)
        return json.dumps({"release-groups": []}).encode()

    monkeypatch.setattr(covers, "_get", fake)
    monkeypatch.setattr(covers, "_mb_last", 0.0)
    r = client.get("/api/cover/delta")
    assert r.headers["content-type"].startswith("image/svg+xml")
    assert "Delta" in r.text and "Nobody · 1962" in r.text
    client.get("/api/cover/delta")
    assert len(calls) == 1
    miss = covers.COVERS / "delta.miss"
    old = time.time() - covers.MISS_TTL - 1
    os.utime(miss, (old, old))
    monkeypatch.setattr(covers, "_mb_last", 0.0)
    client.get("/api/cover/delta")
    assert len(calls) == 2


def test_network_error_leaves_no_miss_file_and_is_remembered_for_ten_minutes(monkeypatch, library):
    calls = []

    def boom(url):
        calls.append(url)
        raise OSError("offline")

    monkeypatch.setattr(covers, "_get", boom)
    monkeypatch.setattr(covers, "_mb_last", 0.0)
    rec = {"id": "x", "title": "X", "artist": "Y"}
    assert covers.cover(rec, None) is None
    assert not (covers.COVERS / "x.miss").exists()
    # The second request answers at once: no network call while the failure is fresh.
    assert covers.cover(rec, None) is None
    assert len(calls) == 1
    # After the TTL the lookup runs again.
    now = time.monotonic()
    monkeypatch.setattr(covers.time, "monotonic", lambda: now + covers.TRANSIENT_TTL + 1)
    monkeypatch.setattr(covers, "_mb_last", 0.0)
    assert covers.cover(rec, None) is None
    assert len(calls) == 2


def test_network_error_memory_is_per_record_and_cleared_by_a_hit(monkeypatch, library):
    state = {"up": False}

    def flaky(url):
        if not state["up"]:
            raise OSError("offline")
        return JPEG

    monkeypatch.setattr(covers, "_get", flaky)
    monkeypatch.setattr(covers, "_mb_last", 0.0)
    x = {"id": "x", "title": "X", "artist": "Y", "mbid": "mx"}
    y = {"id": "y", "title": "Y", "artist": "Z", "mbid": "my"}
    assert covers.cover(x, None) is None
    state["up"] = True
    assert covers.cover(y, None) == (JPEG, "image/jpeg")  # y was never remembered
    assert covers.cover(x, None) is None  # x still is, until the TTL
    now = time.monotonic()
    monkeypatch.setattr(covers.time, "monotonic", lambda: now + covers.TRANSIENT_TTL + 1)
    assert covers.cover(x, None) == (JPEG, "image/jpeg")
    assert "x" not in covers._transient


def http_error(url, code):
    return urllib.error.HTTPError(url, code, "x", {}, None)


def test_caa_tries_smaller_sizes_then_next_hit(monkeypatch):
    calls = []

    def fake(url):
        calls.append(url)
        if url.endswith("/rg-1/front-500"):
            raise http_error(url, 404)  # rg-1 has no front: next hit
        if url.endswith("/rg-2/front-500"):
            raise http_error(url, 500)  # flaky thumbnail: next size
        return JPEG

    monkeypatch.setattr(covers, "_get", fake)
    monkeypatch.setattr(covers, "_mb_last", 0.0)
    monkeypatch.setattr(covers, "_musicbrainz", lambda url: json.dumps({"release-groups": [{"id": "rg-1"}, {"id": "rg-2"}]}).encode())
    assert covers.remote({"id": "x", "title": "X", "artist": "Y"}) == JPEG
    assert [c.rsplit("/", 2)[-2:] for c in calls] == [["rg-1", "front-500"], ["rg-2", "front-500"], ["rg-2", "front-250"]]


def test_caa_all_sizes_failing_is_transient(monkeypatch):
    def fake(url):
        raise http_error(url, 503)

    monkeypatch.setattr(covers, "_get", fake)
    with pytest.raises(covers.Transient):
        covers.remote({"id": "x", "title": "X", "artist": "Y", "mbid": "m"})


def test_unknown_record_404(client):
    assert client.get("/api/cover/nope").status_code == 404


def test_placeholder_escapes():
    svg = covers.placeholder({"title": "<b>&", "artist": "A", "year": 1})
    assert "&lt;b&gt;&amp;" in svg


def test_a_picture_with_a_stray_byte_before_it_is_still_a_cover(library, client):
    """trane-a98: the tags of *Lawrence of Newark* gave the JPEG with one NUL byte before it."""
    track = library / "music" / "Tester__1960__Alpha" / "01 side one.mp3"
    tag_picture(track, b"\x00" + JPEG)
    r = client.get("/api/cover/alpha")
    assert r.content == JPEG and r.headers["content-type"] == "image/jpeg"
    assert (covers.COVERS / "alpha.jpg").read_bytes() == JPEG
    # A file cached before the fix is read without its stray byte.
    (covers.COVERS / "alpha.jpg").write_bytes(b"\x00" + JPEG)
    assert client.get("/api/cover/alpha").content == JPEG
    assert covers.image(PNG) == PNG and covers.image(b"\x00\x00" + PNG) == PNG and covers.image(b"") is None
