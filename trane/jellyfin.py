"""The Jellyfin client: library search, the tracks of an album, the path map, and play reports (trane-a95).

Only the home machine talks to Jellyfin. The cloud host reaches it through the home process (`trane/home.py`).

Settings by name, from the environment or the home `.env`:

    TRANE_JELLYFIN_URL    the server, `http://127.0.0.1:8096` by default
    TRANE_JELLYFIN_KEY    an API key named `trane` (Dashboard, API Keys): reads the library, marks late plays
    TRANE_JELLYFIN_USER_TOKEN  a session of Marco's Jellyfin user, device `trane` (made with Quick Connect, approved
                          by the API key): reports live plays, so Jellyfin counts them and Playback Reporting logs them
    TRANE_JELLYFIN_ROOT   the music root as Jellyfin sees it; by default the locations of Jellyfin's music libraries
                          (jellyfin reads the home music root as `/media/music/Music`)

    uv run python -m trane.jellyfin users              # the Jellyfin users and their ids
    uv run python -m trane.jellyfin search <words>     # albums
    uv run python -m trane.jellyfin map [--db PATH]    # fill jellyfin_id in the v2 store; print the misses

A path is the file's path under the music root, `<folder>/<file>`. It is the key that joins a trane track to its
Jellyfin item: trane plays the same files that Jellyfin indexes.
"""

import argparse
import datetime
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path, PurePosixPath

from trane.content import ROOT, shelf_path

TICKS = 10_000_000  # Jellyfin counts time in 100 ns ticks.
CLIENT = 'MediaBrowser Client="trane", Device="trane", DeviceId="trane-home", Version="1"'
MAP_TTL_S = 3600
ITEM_ID = re.compile(r"^[0-9a-fA-F-]{1,64}$")


class JellyfinError(Exception):
    pass


def setting(name: str, default: str = "") -> str:
    v = os.environ.get(name)
    if v is None:
        v = _dotenv().get(name, default)
    return v.strip()


_dotenv_cache: dict | None = None


def _dotenv() -> dict:
    """The home `.env`, read once. The environment wins."""
    global _dotenv_cache
    if _dotenv_cache is None:
        _dotenv_cache = {}
        f = ROOT / ".env"
        if f.is_file():
            for line in f.read_text().splitlines():
                k, sep, v = line.partition("=")
                if sep and not k.startswith("#"):
                    _dotenv_cache[k.strip()] = v.strip().strip('"').strip("'")
    return _dotenv_cache


def _urllib(method: str, url: str, headers: dict, body: bytes | None, timeout: float) -> tuple[int, bytes]:
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


class Client:
    """One Jellyfin server. `transport(method, url, headers, body, timeout) -> (status, bytes)` is urllib by default;
    the tests pass a fake."""

    def __init__(self, url: str | None = None, key: str | None = None, root: str | None = None, transport=None):
        self.url = (url or setting("TRANE_JELLYFIN_URL", "http://127.0.0.1:8096")).rstrip("/")
        self.key = key if key is not None else setting("TRANE_JELLYFIN_KEY")
        root = root or setting("TRANE_JELLYFIN_ROOT")
        self._roots = [PurePosixPath(root)] if root else None
        self.transport = transport or _urllib
        self._map: dict | None = None
        self._map_at = 0.0
        self._lock = threading.Lock()

    def configured(self) -> bool:
        return bool(self.key)

    def call(self, method: str, path: str, params: dict | None = None, body=None, timeout: float = 30):
        if not self.key:
            raise JellyfinError("TRANE_JELLYFIN_KEY is not set")
        q = urllib.parse.urlencode({k: v for k, v in (params or {}).items() if v is not None}, doseq=True)
        url = f"{self.url}{path}" + (f"?{q}" if q else "")
        headers = {"Authorization": f'{CLIENT}, Token="{self.key}"', "Accept": "application/json"}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        try:
            status, raw = self.transport(method, url, headers, data, timeout)
        except OSError as e:
            raise JellyfinError(f"{method} {path}: {e}") from None
        if status >= 400:
            raise JellyfinError(f"{method} {path}: HTTP {status} {raw[:200]!r}")
        if not raw:
            return None
        try:
            return json.loads(raw)
        except ValueError:
            return None

    # ---- reading the library

    def users(self) -> list:
        return [{"id": u["Id"], "name": u["Name"]} for u in self.call("GET", "/Users") or []]

    def user_id(self, name_or_id: str) -> str | None:
        """A Jellyfin user id from a name (any case) or an id."""
        for u in self.users():
            if name_or_id in (u["id"], u["name"]) or name_or_id.lower() == u["name"].lower():
                return u["id"]
        return None

    @property
    def roots(self) -> list:
        """The music root as Jellyfin sees it: `TRANE_JELLYFIN_ROOT`, else the locations of its music libraries."""
        if self._roots is None:
            folders = self.call("GET", "/Library/VirtualFolders") or []
            self._roots = [PurePosixPath(loc) for f in folders if f.get("CollectionType") == "music" for loc in f.get("Locations") or []]
        return self._roots

    def rel(self, path: str | None) -> str | None:
        """A Jellyfin path as a path under the music root, or None when it lies outside."""
        if not path:
            return None
        p = PurePosixPath(path)
        for root in self.roots:
            try:
                return str(p.relative_to(root))
            except ValueError:
                continue
        return None

    def _album(self, it: dict) -> dict:
        return {
            "id": it["Id"],
            "title": it.get("Name") or "",
            "artist": it.get("AlbumArtist") or ", ".join(it.get("Artists") or []),
            "year": it.get("ProductionYear"),
            "folder": self.rel(it.get("Path")),
            "tracks": it.get("ChildCount"),
        }

    def search(self, words: str, limit: int = 50) -> list:
        """Albums whose title matches the words, then the albums of the artists whose name matches them, as
        Jellyfin's search finds them. Artist, then year."""
        words = (words or "").strip()
        if not words:
            return []
        fields = {"includeItemTypes": "MusicAlbum", "recursive": "true", "fields": "Path,ChildCount", "limit": limit}
        found = (self.call("GET", "/Items", {**fields, "searchTerm": words}) or {}).get("Items", [])
        artists = (self.call("GET", "/Artists", {"searchTerm": words, "limit": 10}) or {}).get("Items", [])
        if artists:
            found += (self.call("GET", "/Items", {**fields, "albumArtistIds": ",".join(a["Id"] for a in artists)}) or {}).get("Items", [])
        seen, out = set(), []
        for it in found:
            if it["Id"] not in seen:
                seen.add(it["Id"])
                out.append(self._album(it))
        out.sort(key=lambda a: (a["artist"].lower(), a["year"] or 0, a["title"].lower()))
        return out[:limit]

    def album(self, album_id: str) -> dict | None:
        res = self.call("GET", "/Items", {"ids": album_id, "fields": "Path,ChildCount"}) or {}
        items = res.get("Items") or []
        return self._album(items[0]) if items else None

    def image(self, item_id: str, width: int = 160) -> tuple[str, bytes] | None:
        """The primary picture of an item, at most `width` px wide: its media type and its bytes. None: the item
        has no picture, or Jellyfin gave something that is no picture."""
        if not self.key:
            raise JellyfinError("TRANE_JELLYFIN_KEY is not set")
        path = f"/Items/{item_id}/Images/Primary"
        url = f"{self.url}{path}?" + urllib.parse.urlencode({"maxWidth": width, "quality": 80})
        try:
            status, raw = self.transport("GET", url, {"Authorization": f'{CLIENT}, Token="{self.key}"'}, None, 20)
        except OSError as e:
            raise JellyfinError(f"GET {path}: {e}") from None
        if 400 <= status < 500:                       # no such item, or an item with no picture
            return None
        if status >= 500:
            raise JellyfinError(f"GET {path}: HTTP {status}")
        kind = ("image/jpeg" if raw[:2] == b"\xff\xd8" else "image/png" if raw[:8] == b"\x89PNG\r\n\x1a\n"
                else "image/webp" if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP" else None)
        return (kind, raw) if kind else None

    def tracks(self, album_id: str) -> list:
        """The tracks of an album in disc and track order: item id, title, disc, number, seconds, path."""
        res = self.call("GET", "/Items", {
            "parentId": album_id, "includeItemTypes": "Audio", "recursive": "true", "fields": "Path",
            "sortBy": "ParentIndexNumber,IndexNumber,SortName",
        }) or {}
        return [{
            "id": it["Id"], "title": it.get("Name") or "", "disc": it.get("ParentIndexNumber") or 1,
            "number": it.get("IndexNumber"), "seconds": (it.get("RunTimeTicks") or 0) / TICKS,
            "path": self.rel(it.get("Path")),
        } for it in res.get("Items", [])]

    def audio_items(self, page: int = 2000) -> dict:
        """{path under the music root: (item id, album id)} for every audio item Jellyfin holds."""
        out, start = {}, 0
        while True:
            res = self.call("GET", "/Items", {
                "includeItemTypes": "Audio", "recursive": "true", "fields": "Path", "startIndex": start, "limit": page,
            }, timeout=120) or {}
            items = res.get("Items") or []
            for it in items:
                r = self.rel(it.get("Path"))
                if r:
                    out[r] = (it["Id"], it.get("AlbumId"))
            start += len(items)
            if not items or start >= (res.get("TotalRecordCount") or 0):
                return out

    def audio_paths(self) -> dict:
        """{path under the music root: item id}."""
        return {p: v[0] for p, v in self.audio_items().items()}

    def item_for(self, path: str) -> str | None:
        """The item id of a path. The map is cached for an hour; a miss reads it again once."""
        with self._lock:
            fresh = self._map is not None and time.monotonic() - self._map_at < MAP_TTL_S
            if not fresh or path not in self._map:
                if fresh and time.monotonic() - self._map_at < 60:
                    return None
                self._map = self.audio_paths()
                self._map_at = time.monotonic()
            return self._map.get(path)

    def user_data(self, user: str, item: str) -> dict:
        """Played, play count and last played date of an item for a user."""
        it = self.call("GET", f"/Users/{user}/Items/{item}") or {}
        d = it.get("UserData") or {}
        return {"played": d.get("Played"), "play_count": d.get("PlayCount"), "last_played": d.get("LastPlayedDate"),
                "runtime": (it.get("RunTimeTicks") or 0) / TICKS}

    # ---- play reports

    def report_start(self, item: str, position: float = 0.0) -> None:
        self.call("POST", "/Sessions/Playing", body={
            "ItemId": item, "PositionTicks": int(position * TICKS), "PlayMethod": "DirectPlay", "CanSeek": True,
            "IsPaused": False})

    def report_progress(self, item: str, position: float) -> None:
        self.call("POST", "/Sessions/Playing/Progress", body={"ItemId": item, "PositionTicks": int(position * TICKS), "IsPaused": False})

    def me(self) -> str | None:
        """The user id of a user session token."""
        return (self.call("GET", "/Users/Me") or {}).get("Id")

    def report_stop(self, item: str, position: float) -> None:
        self.call("POST", "/Sessions/Playing/Stopped", body={"ItemId": item, "PositionTicks": int(position * TICKS)})

    def mark_played(self, user: str, item: str, when: float) -> None:
        """Mark an item played on a date. Jellyfin adds one to the play count and sets the last played date."""
        date = datetime.datetime.fromtimestamp(when, datetime.UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        self.call("POST", f"/UserPlayedItems/{item}", {"userId": user, "datePlayed": date})


def store_map(client: Client, db: Path | None = None) -> dict:
    """Fill `jellyfin_id` on the v2 tracks by their paths, and on the records by the album of their tracks.
    Returns the counts and the tracks with no item."""
    from trane.v2 import store

    items = client.audio_items()
    got = {"tracks": 0, "records": 0, "missing": []}
    with store.writer(db) as conn:
        albums: dict = {}
        for t in conn.execute("SELECT t.id, t.record, t.file, r.folder FROM tracks t JOIN records r ON r.id = t.record").fetchall():
            hit = items.get(shelf_path(t["folder"], t["file"])) if t["folder"] and t["file"] else None
            conn.execute("UPDATE tracks SET jellyfin_id = ? WHERE id = ?", (hit[0] if hit else None, t["id"]))
            if hit:
                got["tracks"] += 1
                if hit[1]:
                    albums.setdefault(t["record"], {}).setdefault(hit[1], 0)
                    albums[t["record"]][hit[1]] += 1
            else:
                got["missing"].append(t["id"])
        for r in conn.execute("SELECT id FROM records").fetchall():
            # The album most of the record's tracks belong to.
            votes = albums.get(r["id"]) or {}
            album = max(votes, key=votes.get) if votes else None
            conn.execute("UPDATE records SET jellyfin_id = ? WHERE id = ?", (album, r["id"]))
            got["records"] += bool(album)
    return got


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="trane.jellyfin", description="Trane's Jellyfin client.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("users")
    s = sub.add_parser("search")
    s.add_argument("words", nargs="+")
    m = sub.add_parser("map")
    m.add_argument("--db", type=Path, default=None)
    args = ap.parse_args(argv)
    c = Client()
    try:
        if args.cmd == "users":
            for u in c.users():
                print(f"{u['name']:<20} {u['id']}")
        elif args.cmd == "search":
            for a in c.search(" ".join(args.words)):
                print(f"{a['id']}  {a['artist']} — {a['title']} ({a['year']})  {a['folder']}")
        else:
            got = store_map(c, args.db)
            print(f"tracks {got['tracks']}, records {got['records']}, missing {len(got['missing'])}")
            for t in got["missing"]:
                print(f"  {t}")
    except JellyfinError as e:
        print(e, file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
