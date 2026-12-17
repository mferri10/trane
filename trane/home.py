"""The home process (trane-a95): the only door from a trane server to Jellyfin.

A small Starlette app on loopback, apart from the home service on port 7070 (which runs with the login off). One
Funnel path on jellyfin leads the cloud host here; the home service calls it on loopback. Every route but `/health`
needs `Authorization: Bearer <TRANE_HOME_TOKEN>`. With no token set, every such route answers 503.

    uv run python -m trane.home        # TRANE_HOME_PORT, 7071 by default; always 127.0.0.1

Routes, all under the prefix `/trane-home` (the Funnel path keeps it):

    GET  /health               {"ok": true}; no token
    GET  /search?q=<words>     albums in the Jellyfin library
    GET  /album/<id>           one album and its tracks
    POST /plays                {"events": [...]} from a server's play queue; answers {"stored": [uids]}
    POST /ingest               {"album", "seed", "user"}: an ingest request, stored for the ingest job (trane-a96)
    GET  /ingest/<id>          the request and its status

`data/home.sqlite` (`TRANE_HOME_DB`) holds the plays and the ingest requests. A sender thread delivers the plays to
Jellyfin in order (`deliver`) and keeps each as a log line; a play that fails five times stays as `failed`.
"""

import contextlib
import hmac
import logging
import os
import sqlite3
import threading
import time
from pathlib import Path

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route

from trane import jellyfin
from trane.content import ROOT

PREFIX = "/trane-home"
MAX_TRIES = 5
log = logging.getLogger("trane.home")

SCHEMA = """
CREATE TABLE IF NOT EXISTS plays (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL,           -- the server that sent it: cloud, home
    uid TEXT NOT NULL,              -- the event's random id, from that server's queue
    source_id INTEGER,              -- its id in that server's queue, for the log
    user TEXT NOT NULL,             -- the trane user
    jellyfin TEXT NOT NULL,         -- the Jellyfin user, a name or an id
    event TEXT NOT NULL,            -- start, progress, stop
    path TEXT,                      -- the file under the music root
    item TEXT,                      -- the Jellyfin item, when the sender knew it
    position REAL NOT NULL,
    duration REAL,
    at REAL NOT NULL,               -- when it happened, Unix seconds
    received REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued',   -- queued, sent, counted, skipped, failed
    tries INTEGER NOT NULL DEFAULT 0,
    note TEXT,
    UNIQUE (source, uid)
);
CREATE TABLE IF NOT EXISTS ingest_requests (
    id INTEGER PRIMARY KEY,
    album TEXT NOT NULL,            -- the Jellyfin album id
    title TEXT NOT NULL DEFAULT '',
    artist TEXT NOT NULL DEFAULT '',
    folder TEXT,                    -- the album folder under the music root
    seed TEXT NOT NULL DEFAULT '',  -- the words that bring the record in
    user TEXT NOT NULL,
    source TEXT NOT NULL,
    at REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued',
    job TEXT                        -- the ingest job, once trane-a96 takes it
);
"""

_lock = threading.Lock()


def db_path() -> Path:
    return Path(os.environ.get("TRANE_HOME_DB") or ROOT / "data" / "home.sqlite")


def _db() -> sqlite3.Connection:
    p = db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(p, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


# ---- the token

def _authorized(request) -> None:
    want = jellyfin.setting("TRANE_HOME_TOKEN")
    if not want:
        raise HTTPException(503, "no TRANE_HOME_TOKEN at home")
    got = request.headers.get("authorization", "")
    if not hmac.compare_digest(got.encode(), f"Bearer {want}".encode()):
        raise HTTPException(401, "bad token")


def _source(request) -> str:
    return (request.headers.get("x-trane-source") or "unknown")[:40]


CLIENT: jellyfin.Client | None = None


def client() -> jellyfin.Client:
    global CLIENT
    if CLIENT is None:
        CLIENT = jellyfin.Client()
    return CLIENT


def _jf(fn, *args):
    try:
        return fn(*args)
    except jellyfin.JellyfinError as e:
        raise HTTPException(502, str(e)) from None


# ---- routes

async def health(request):
    return JSONResponse({"ok": True})


def search(request):
    _authorized(request)
    return JSONResponse({"albums": _jf(client().search, request.query_params.get("q", ""))})


def album(request):
    _authorized(request)
    if not jellyfin.ITEM_ID.match(request.path_params["id"]):
        raise HTTPException(404)
    a = _jf(client().album, request.path_params["id"])
    if a is None:
        raise HTTPException(404)
    return JSONResponse({"album": a, "tracks": _jf(client().tracks, a["id"])})


async def plays(request):
    _authorized(request)
    body = await request.json()
    events = body.get("events") if isinstance(body, dict) else None
    if not isinstance(events, list):
        raise HTTPException(400, "body: {events: [...]}")
    stored = await run_in_threadpool(store_plays, _source(request), events)
    SENDER.poke()
    return JSONResponse({"stored": stored})


def store_plays(source: str, events: list) -> list:
    """Store the events. Returns the uids taken, a duplicate among them: the sender may drop them all."""
    out = []
    now = time.time()
    with _lock, _db() as conn:
        for e in events:
            try:
                uid = str(e["uid"])
                if not uid or e["event"] not in ("start", "progress", "stop") or not (e.get("path") or e.get("item")) or not e.get("jellyfin"):
                    continue
                conn.execute(
                    "INSERT OR IGNORE INTO plays (source, uid, source_id, user, jellyfin, event, path, item, position, duration, at, received) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (source, uid, e.get("id"), str(e.get("user") or ""), str(e["jellyfin"]), e["event"], e.get("path"), e.get("item"),
                     float(e.get("position") or 0), e.get("duration"), float(e.get("at") or now), now),
                )
                out.append(uid)
            except (KeyError, TypeError, ValueError):
                continue
    return out


async def ingest(request):
    _authorized(request)
    body = await request.json()
    if not isinstance(body, dict) or not jellyfin.ITEM_ID.match(str(body.get("album") or "")) or not body.get("user"):
        raise HTTPException(400, "body: {album, seed, user}")
    a = await run_in_threadpool(_jf, client().album, str(body["album"]))
    if a is None:
        raise HTTPException(404, "no such album in Jellyfin")
    with _lock, _db() as conn:
        rid = conn.execute(
            "INSERT INTO ingest_requests (album, title, artist, folder, seed, user, source, at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (a["id"], a["title"], a["artist"], a["folder"], str(body.get("seed") or "")[:4000], str(body["user"]),
             _source(request), time.time()),
        ).lastrowid
    return JSONResponse(_request_row(rid), status_code=201)


def _request_row(rid: int) -> dict | None:
    with _db() as conn:
        row = conn.execute("SELECT * FROM ingest_requests WHERE id = ?", (rid,)).fetchone()
    return dict(row) if row else None


def ingest_status(request):
    _authorized(request)
    row = _request_row(int(request.path_params["id"]))
    if row is None:
        raise HTTPException(404)
    return JSONResponse(row)


# ---- the sender: plays to Jellyfin

class Sender:
    """One thread. Wakes on new plays or every minute, delivers the queued plays in order."""

    def __init__(self):
        self.wake = threading.Event()
        self.stopping = threading.Event()
        self.thread: threading.Thread | None = None
        self.users: dict = {}
        self.pct: float | None = None
        self._session: tuple | None = None

    def poke(self) -> None:
        self.wake.set()

    def start(self) -> None:
        self.thread = threading.Thread(target=self.loop, name="trane-home-sender", daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.stopping.set()
        self.wake.set()

    def loop(self) -> None:
        while not self.stopping.is_set():
            try:
                self.round()
            except Exception:  # noqa: BLE001 - a bad round never ends the thread
                log.exception("the sender failed a round")
            self.wake.wait(60)
            self.wake.clear()

    def user_id(self, c: jellyfin.Client, name: str) -> str | None:
        if name not in self.users:
            self.users[name] = c.user_id(name)
        return self.users[name]

    def session(self, user: str) -> jellyfin.Client | None:
        """The client on the user session token, when the token belongs to `user`."""
        if self._session is None:
            token = jellyfin.setting("TRANE_JELLYFIN_USER_TOKEN")
            sc = jellyfin.Client(key=token, transport=client().transport) if token else None
            owner = sc.me() if sc else None
            self._session = (sc, owner)
        sc, owner = self._session
        return sc if sc and owner == user else None

    def played_pct(self, c: jellyfin.Client) -> float:
        if self.pct is None:
            conf = c.call("GET", "/System/Configuration") or {}
            self.pct = float(conf.get("MaxResumePct") or jellyfin.PLAYED_PCT)
        return self.pct

    def round(self) -> int:
        """Deliver every queued play, oldest first. Returns the number handled."""
        c = client()
        if not c.configured():
            return 0
        with _db() as conn:
            rows = [dict(r) for r in conn.execute("SELECT * FROM plays WHERE status = 'queued' ORDER BY at, id")]
        n = 0
        for p in rows:
            try:
                status, note = deliver(c, p, self)
            except jellyfin.JellyfinError as e:
                with _lock, _db() as conn:
                    conn.execute("UPDATE plays SET tries = tries + 1, note = ?, status = CASE WHEN tries + 1 >= ? THEN 'failed' ELSE status END "
                                 "WHERE id = ?", (str(e)[:500], MAX_TRIES, p["id"]))
                # Jellyfin is down or refuses: keep the order, try again next round.
                return n
            with _lock, _db() as conn:
                conn.execute("UPDATE plays SET status = ?, note = ?, item = COALESCE(item, ?) WHERE id = ?",
                             (status, note.get("note"), note.get("item"), p["id"]))
            n += 1
        return n


def deliver(c: jellyfin.Client, p: dict, s: "Sender") -> tuple[str, dict]:
    """Send one play to Jellyfin. Returns the status and a note.

    A live play (younger than LIVE_S) of the user who owns the session token goes through that session: start,
    progress, stop. Jellyfin counts the stop by its own rule (MaxResumePct) and Playback Reporting logs the play, as
    for any client. A late play cannot be a session any more: its stop, when it reaches the played share of the
    runtime, marks the item played on the date of the play, which adds one to the play count. A late start or
    progress is dropped.
    """
    item = p["item"] or (c.item_for(p["path"]) if p["path"] else None)
    if not item:
        return "skipped", {"note": f"no Jellyfin item for {p['path']}"}
    user = s.user_id(c, p["jellyfin"])
    if not user:
        return "skipped", {"note": f"no Jellyfin user {p['jellyfin']}", "item": item}
    session = s.session(user)
    live = session is not None and time.time() - p["at"] < LIVE_S
    if p["event"] == "start":
        if live:
            session.report_start(item, p["position"])
        return ("sent" if live else "skipped"), {"item": item, "note": None if live else "late start"}
    if p["event"] == "progress":
        if live:
            session.report_progress(item, p["position"])
        return ("sent" if live else "skipped"), {"item": item, "note": None if live else "late progress"}
    runtime = c.user_data(user, item)["runtime"] or p["duration"] or 0
    played = bool(runtime) and p["position"] >= runtime * s.played_pct(c) / 100
    if live:
        session.report_stop(item, p["position"])
    elif played:
        c.mark_played(user, item, p["at"])
    note = "live" if live else "late: marked played on its date" if played else "late"
    return ("counted" if played else "sent"), {"item": item, "note": f"{note}; stopped at {p['position']:.0f} of {runtime:.0f} s"}


# A play older than this is late: no session report, only the mark on its date.
LIVE_S = 600

SENDER = Sender()


@contextlib.asynccontextmanager
async def lifespan(app):
    _db().close()
    SENDER.start()
    yield
    SENDER.stop()


app = Starlette(
    lifespan=lifespan,
    routes=[Mount(PREFIX, routes=[
        Route("/health", health),
        Route("/search", search),
        Route("/album/{id}", album),
        Route("/plays", plays, methods=["POST"]),
        Route("/ingest", ingest, methods=["POST"]),
        Route("/ingest/{id:int}", ingest_status),
    ])],
)


def main():
    import uvicorn

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("TRANE_HOME_PORT", "7071")))


if __name__ == "__main__":
    main()
