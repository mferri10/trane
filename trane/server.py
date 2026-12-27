"""Tiny Starlette app: the content bundle, the live API (audio, covers, analysis, evidence, listened marks, edits, Ask,
play reports and the Jellyfin library through home), the app.

Every route sits behind the login (`trane/login.py`) unless `TRANE_AUTH=0`.

The content itself is served from the bundle `trane.build` writes (`/content/`), never parsed at request time.
A handler that reads the content tree is a plain `def`: Starlette runs it in its threadpool, so one parse never
holds the event loop and requests run side by side. Only the Ask routes and the app shell stay `async def`.
"""

import asyncio
import base64
import contextlib
import hashlib
import json
import os
import re
import time
import uuid

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.middleware.gzip import GZipMiddleware
from starlette.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response, StreamingResponse
from starlette.routing import Route

from trane import build, content, covers, homelink, login, users
from trane.v2 import build as v2_build
from trane.v2 import marks as v2_marks
from trane.ask import agent as ask_agent, index as ask_index
from trane.analyze import OUT as ANALYSIS
from trane.evidence.core import EVIDENCE, slim
from trane.content import (
    MUSIC_ROOT,
    ROOT,
    load_albums,
    load_records,
    mark_ids,
    music_folders,
    record_folder,
    save_override,
)

EDITABLE = {"t", "start", "anchor", "beatsPerBar"}
AUDIO_TYPES = {
    ".mp3": "audio/mpeg",
    ".flac": "audio/flac",
    ".m4a": "audio/mp4",
    ".mp4": "audio/mp4",
    ".ogg": "audio/ogg",
    ".opus": "audio/ogg",
    ".wav": "audio/wav",
    ".aiff": "audio/aiff",
}


def _album(album_id):
    albums = load_albums()
    if album_id not in albums:
        raise HTTPException(404)
    return albums[album_id]


def _track(album, track_id):
    for t in album["tracks"]:
        if t["id"] == track_id:
            return t
    raise HTTPException(404)


def _store_file(album_id, track_id) -> str | None:
    """The audio file, under the music root, of a track that only the new version holds (trane-a97): the v2 bundle
    lists it (`trane.v2.build.AUDIO`). None for an unknown track. The path never leaves the music root."""
    rel = v2_build.audio_files().get(f"{album_id}/{track_id}")
    if not rel or not (MUSIC_ROOT / rel).resolve().is_relative_to(MUSIC_ROOT.resolve()):
        return None
    return rel


def _audio_file(album_id, track_id) -> str:
    """`<folder>/<file>` under the music root: a legacy track first, else a track of the new version. 404 for neither."""
    album = load_albums().get(album_id)
    t = next((t for t in album["tracks"] if t["id"] == track_id), None) if album else None
    if t is not None:
        return f"{album['dir']}/{t['file']}"
    rel = _store_file(album_id, track_id)
    if rel is None:
        raise HTTPException(404)
    return rel


IMMUTABLE = "max-age=31536000, immutable"
# A track's analysis and evidence change only when a push brings a new run: fresh for an hour, then revalidated.
TRACK_DATA = "max-age=3600"
# A file of the app build with the builder's hash in its name: `main-POI4WLSP.js`, `media/oswald-latin-ABCD1234.woff2`.
HASHED = re.compile(r"-[A-Z0-9]{8}\.[a-z0-9]+$")
CONTENT_TYPES = {".json": "application/json", ".webp": "image/webp"}


def _accepts(request, coding: str) -> bool:
    return coding in {c.split(";")[0].strip() for c in request.headers.get("accept-encoding", "").split(",")}


def version() -> str:
    """The bundle's version: a short hash of the stamps the build recorded. It moves on every rebuild, an Edit's too."""
    m = build._built(build.BUILD)
    return hashlib.sha1(f"{m.get('content')}|{m.get('overrides')}|{m.get('covers')}".encode()).hexdigest()[:12]


def content_file(request):
    """One file of the bundle. The bundle follows the content: a changed YAML rebuilds it before the read.

    A JSON file goes out as its `.br` or `.gz` twin when the client accepts the coding. Asked with `?v=` equal to the
    bundle's version (the app does, from the shell), it is immutable for a year: a warm load reads it from the cache
    with no round trip. Without it, or with an old `v`, it is `no-cache`: every read is a revalidation and the ETag
    turns most of them into a 304. A cover carries a content hash in its name and is immutable for a year.
    """
    build.ensure()
    return _bundle_file(request, build.BUILD, version())


def content_v2_file(request):
    """One file of the v2 bundle (`data/build-v2/`, written by `trane.v2.build`). Same rules as `/content/`, but the
    server never rebuilds it: the store changes only through a job or an import, and each ends with a build."""
    if request.path_params["path"] in v2_build.PRIVATE:   # the server's own file: where each track's audio is
        raise HTTPException(404)
    return _bundle_file(request, v2_build.BUILD, v2_build.version())


def _bundle_file(request, root, current: str):
    f = (root / request.path_params["path"]).resolve()
    if not f.is_relative_to(root.resolve()) or not f.is_file() or f.suffix not in CONTENT_TYPES:
        raise HTTPException(404)
    media_type = CONTENT_TYPES[f.suffix]
    if f.suffix == ".webp":
        return FileResponse(f, media_type=media_type, headers={"Cache-Control": IMMUTABLE})
    coding = next((c for c in ("br", "gzip") if _accepts(request, c) and f.with_name(f.name + {"br": ".br", "gzip": ".gz"}[c]).is_file()), None)
    sent = f.with_name(f.name + {"br": ".br", "gzip": ".gz"}[coding]) if coding else f
    st = sent.stat()
    etag = '"' + hashlib.md5(f"{st.st_mtime_ns}-{st.st_size}".encode(), usedforsecurity=False).hexdigest() + '"'
    fresh = bool(current) and request.query_params.get("v") == current
    headers = {"Cache-Control": IMMUTABLE if fresh else "no-cache", "ETag": etag, "Vary": "Accept-Encoding"}
    if coding:
        headers["Content-Encoding"] = coding
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return FileResponse(sent, media_type=media_type, headers=headers)


def analysis(request):
    p = ANALYSIS / request.path_params["album"] / f"{request.path_params['track']}.json"
    if not p.exists():
        raise HTTPException(404, "not analyzed yet — run `uv run python -m trane.analyze`")
    return FileResponse(p, media_type="application/json", headers={"Cache-Control": TRACK_DATA})


def evidence(request):
    album_id, track_id = request.path_params["album"], request.path_params["track"]
    _audio_file(album_id, track_id)   # 404 for a track that neither version holds
    d = EVIDENCE / album_id / track_id
    stamp = "|".join(f"{p.name}:{p.stat().st_mtime_ns}" for p in sorted(d.glob("*.json"))) if d.is_dir() else ""
    etag = '"' + hashlib.md5(stamp.encode(), usedforsecurity=False).hexdigest() + '"'
    headers = {"Cache-Control": TRACK_DATA, "ETag": etag}
    if stamp and request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    data = slim(d)
    if data is None:
        raise HTTPException(404, "no evidence yet — run `uv run python -m trane.evidence`")
    return JSONResponse(data, headers=headers)


def audio(request):
    path = MUSIC_ROOT / _audio_file(request.path_params["album"], request.path_params["track"])
    if not path.is_file():
        raise HTTPException(404)
    return FileResponse(path, media_type=AUDIO_TYPES.get(path.suffix.lower(), "application/octet-stream"))


async def edit(request):
    body = await request.json()
    return await run_in_threadpool(_edit, request.path_params, body)


def _edit(params, body):
    a = _album(params["album"])
    t = _track(a, params["track"])
    item_id = params["item"]
    items = t["notes"] + t["sections"] + t["form"]
    if not any(i["id"] == item_id for i in items):
        raise HTTPException(404)
    fields = {k: float(v) for k, v in body.items() if k in EDITABLE}
    save_override(f"{a['id']}/{t['id']}/{item_id}", fields)
    # The saved times show in the bundle at once: the record and stop files are rewritten in place.
    build.ensure()
    return JSONResponse({"ok": True, "saved": fields, "v": version()})


def owned(request):
    return JSONResponse({"folders": music_folders()})


def mark(request):
    """POST sets the user's listened mark on a stop, a thread clip, an album, a record of the new version or a clip of
    a path; DELETE takes it off (trane-a76). A record that legacy holds as an album shares the mark of that album
    (trane-a97, `trane/v2/marks.py`). A path clip is `<path>/<track>` (trane-a99, `build.path_marks`). Returns the
    user's marks. 404 for an unknown kind or id, 403 with no user."""
    user = login.listener(request)
    if user is None:
        raise HTTPException(403)
    kind, id_ = request.path_params["kind"], request.path_params["id"]
    if kind == v2_marks.KIND:
        kept = v2_marks.target(id_)
        if kept is None:
            raise HTTPException(404)
        kind, id_ = kept
    elif kind == "path":
        if id_ not in v2_build.path_marks():
            raise HTTPException(404)
    elif id_ not in mark_ids().get(kind, ()):
        raise HTTPException(404)
    if request.method == "DELETE":
        users.clear_mark(user, kind, id_)
    else:
        users.set_mark(user, kind, id_)
    return JSONResponse({"marks": v2_marks.view(users.marks(user))}, headers={"Cache-Control": "no-store"})


def cover(request):
    record = next((r for r in load_records() if r["id"] == request.path_params["record"]), None)
    if record is None:
        raise HTTPException(404)
    albums = load_albums()
    if record["album"] in albums:
        folder = MUSIC_ROOT / albums[record["album"]]["dir"]
    else:
        name = record_folder(record, music_folders())
        folder = MUSIC_ROOT / name if name else None
    found = covers.cover(record, folder)
    if found is None:
        return Response(covers.placeholder(record), media_type="image/svg+xml", headers={"Cache-Control": "no-cache"})
    data, kind = found
    return Response(data, media_type=kind, headers={"Cache-Control": "max-age=86400"})


# Jellyfin (trane-a95) ----------------------------------------------------------------------------------------------
# A play of a full track reports a start and a stop. Clips never report. Only a user mapped to a Jellyfin user
# reports; the rest get a 204 and nothing is kept. The event waits in the queue until home takes it.

def _jellyfin_user(request) -> tuple[str, str]:
    user = login.listener(request)
    jf = users.jellyfin_user(user)
    if not jf:
        raise HTTPException(403, "this user has no Jellyfin user")
    return user, jf


def _num(v, name):
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise HTTPException(400, f"{name} must be a number") from None
    if not 0 <= x < 86400:
        raise HTTPException(400, f"{name} is out of range")
    return x


async def play(request):
    """POST {album, track, event, position, duration} for a legacy track, or {record, track, ...} for a v2 track
    (`track` is then the v2 track id). 202 when queued, 204 when the user reports no plays."""
    try:
        body = await request.json()
    except ValueError:
        raise HTTPException(400, "body must be JSON")
    if not isinstance(body, dict) or body.get("event") not in users.EVENTS:
        raise HTTPException(400, "event must be start or stop")
    user = login.listener(request)
    jf = await run_in_threadpool(users.jellyfin_user, user)
    if not jf:
        return Response(status_code=204)
    position = _num(body.get("position", 0), "position")
    duration = _num(body["duration"], "duration") if body.get("duration") is not None else None
    path, item = await run_in_threadpool(_play_target, body)
    await run_in_threadpool(users.queue_play, user, jf, body["event"], position, duration, path, item)
    homelink.FORWARDER.poke()
    return JSONResponse({"queued": True}, status_code=202)


def _play_target(body) -> tuple[str | None, str | None]:
    """The file under the music root of a track (`{album, track}`: a legacy track, or a track of the new version by
    its record and slug), or the Jellyfin item of a v2 track (`{record, track}` with the v2 track id)."""
    if body.get("record"):
        f = (v2_build.BUILD / "record" / f"{body['record']}.json")
        if not f.resolve().is_relative_to(v2_build.BUILD.resolve()) or not f.is_file():
            raise HTTPException(404)
        rec = json.loads(f.read_text())
        t = next((t for t in rec.get("tracks", []) if t["id"] == body.get("track")), None)
        if t is None:
            raise HTTPException(404)
        if not t.get("jellyfin_id"):
            raise HTTPException(409, "this track has no Jellyfin item: run `python -m trane.jellyfin map`")
        return None, t["jellyfin_id"]
    # A legacy track, or a track of the new version by its file (trane-a97): the app sends one shape for both.
    return _audio_file(str(body.get("album", "")), str(body.get("track", ""))), None


def _home(method, path, params=None, body=None):
    try:
        return homelink.call(method, path, params, body)
    except homelink.HomeError as e:
        raise HTTPException(e.status, str(e)) from None


def library_search(request):
    """Albums in Marco's Jellyfin library, through home. Only a user mapped to a Jellyfin user may search.
    The server joins the answer with its own bundle (trane-a98): an album that Trane holds names its record
    (`record`), by its folder. Home names the request of an album whose job has not ended (`request`)."""
    _jellyfin_user(request)
    res = _home("GET", "/search", {"q": request.query_params.get("q", "")}) or {}
    held = v2_build.folders()
    albums = [{**a, "record": held.get(a.get("folder") or "")} for a in res.get("albums") or []]
    return JSONResponse({"albums": albums}, headers={"Cache-Control": "no-store"})


JELLYFIN_ID = re.compile(r"^[0-9a-fA-F-]{1,64}$")


def library_album(request):
    _jellyfin_user(request)
    if not JELLYFIN_ID.match(request.path_params["id"]):
        raise HTTPException(404)
    return JSONResponse(_home("GET", f"/album/{request.path_params['id']}"), headers={"Cache-Control": "no-store"})


def library_cover(request):
    """The cover of an album of the library, through home (trane-a109): the search list of the home screen shows it.
    Only a user mapped to a Jellyfin user gets one. The browser keeps it for a day."""
    _jellyfin_user(request)
    if not JELLYFIN_ID.match(request.path_params["id"]):
        raise HTTPException(404)
    res = _home("GET", f"/cover/{request.path_params['id']}") or {}
    try:
        data = base64.b64decode(res.get("data") or "", validate=True)
    except ValueError:
        data = b""
    if not data or res.get("type") not in ("image/jpeg", "image/png", "image/webp"):
        raise HTTPException(404)
    return Response(data, media_type=res["type"], headers={"Cache-Control": "private, max-age=86400"})


async def library_ingest(request):
    """POST {album, seed}: ask home to ingest a Jellyfin album. The ingest job itself is trane-a96."""
    user, _ = await run_in_threadpool(_jellyfin_user, request)
    try:
        body = await request.json()
    except ValueError:
        raise HTTPException(400, "body must be JSON")
    if not isinstance(body, dict) or not JELLYFIN_ID.match(str(body.get("album") or "")):
        raise HTTPException(400, "body: {album, seed}")
    res = await run_in_threadpool(_home, "POST", "/ingest", None, {"album": str(body["album"]), "seed": str(body.get("seed") or ""), "user": user})
    return JSONResponse(res, status_code=201)


def library_ingest_status(request):
    _jellyfin_user(request)
    return JSONResponse(_home("GET", f"/ingest/{request.path_params['id']}"), headers={"Cache-Control": "no-store"})


def library_ingests(request):
    """The user's ingest requests that run, wait or ended in the last day, the newest first (trane-a98): the job
    lines of the home screen come back from here after a reload."""
    user, _ = _jellyfin_user(request)
    return JSONResponse(_home("GET", "/ingest", {"user": user}), headers={"Cache-Control": "no-store"})


# The progress of one ingest job, as server-sent events (trane-a98). The job runs at home; this server reads it
# there every INGEST_POLL_S seconds and sends each change. A job that runs changes on every read (its time).
INGEST_POLL_S = 5.0
INGEST_ENDED = ("done", "failed", "stopped")


async def library_ingest_events(request):
    """`data:` the request with its job, on each change; `event: away` while home does not answer; `event: end`
    after the job ended. The first read answers before the stream starts, so an unknown request is a plain 404."""
    await run_in_threadpool(_jellyfin_user, request)
    path = f"/ingest/{request.path_params['id']}"
    first = await run_in_threadpool(_home, "GET", path)

    async def events():
        row, sent = first, None
        while True:
            if row is not None:
                body = json.dumps(row, ensure_ascii=False)
                yield f"data: {body}\n\n" if body != sent else ": keep-alive\n\n"
                sent = body
                if ((row.get("job") or {}).get("status")) in INGEST_ENDED:
                    yield "event: end\ndata: {}\n\n"
                    return
            await asyncio.sleep(INGEST_POLL_S)
            try:
                row = await run_in_threadpool(homelink.call, "GET", path)
            except homelink.HomeError as e:
                row = None
                yield f"event: away\ndata: {json.dumps({'error': str(e)})}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# Ask runs live in memory: id -> {events, done, wake, at, task}. A run is one question and one answer.
ASK_RUNS: dict = {}
ASK_KEEP_S = 900
ASK_MAX_CHARS = 500


def _ask_model() -> str:
    return os.environ.get("TRANE_ASK_MODEL") or ask_agent.DEFAULT_MODEL


async def ask(request):
    """Start a run. Body: {question, context}. Returns {run}. The steps and the answer stream from GET /api/ask/{run}."""
    try:
        body = await request.json()
    except ValueError:
        raise HTTPException(400, "body must be JSON")
    question = (body.get("question") or "").strip() if isinstance(body, dict) else ""
    if not question or len(question) > ASK_MAX_CHARS:
        raise HTTPException(400, f"question must be 1 to {ASK_MAX_CHARS} characters")
    if not ask_index.INDEX.exists():
        raise HTTPException(503, "the literature index is not built: run `uv run python -m trane.ask index`")
    now = time.monotonic()
    for k in [k for k, r in ASK_RUNS.items() if r["done"] and now - r["at"] > ASK_KEEP_S]:
        del ASK_RUNS[k]
    run_id = uuid.uuid4().hex[:12]
    live = {"events": [], "done": False, "wake": asyncio.Event(), "at": now}

    def emit(ev):
        live["events"].append(ev)
        live["wake"].set()

    async def go():
        try:
            await ask_agent.run(question, body.get("context") or {}, emit, _ask_model())
        except Exception as e:  # noqa: BLE001 - the listener sees a plain line, the log keeps the rest
            emit({"type": "error", "message": f"the run failed: {e}", "cost": 0})
        finally:
            live["done"] = True
            live["at"] = time.monotonic()
            live["wake"].set()

    live["task"] = asyncio.create_task(go())
    ASK_RUNS[run_id] = live
    return JSONResponse({"run": run_id})


async def ask_stream(request):
    """Server-sent events: one `data:` line per step, then the answer or the error. Replays from the start."""
    live = ASK_RUNS.get(request.path_params["run"])
    if live is None:
        raise HTTPException(404)

    async def events():
        i = 0
        while True:
            # Clear before reading: an event that lands after the read sets the flag again.
            live["wake"].clear()
            while i < len(live["events"]):
                yield f"data: {json.dumps(live['events'][i], ensure_ascii=False)}\n\n"
                i += 1
            if live["done"]:
                yield "event: end\ndata: {}\n\n"
                return
            try:
                await asyncio.wait_for(live["wake"].wait(), timeout=15)
            except asyncio.TimeoutError:
                yield ": keep-alive\n\n"

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


async def downloads(request):
    return RedirectResponse("/#/", status_code=301)


# The Angular build. `ng build` writes it; the deploy runs the build before the restart.
DIST = ROOT / "app" / "dist" / "browser"
NO_BUILD = "The app is not built. Run: cd app && npm ci && npm run build\n"


async def index(request):
    """The app: a built file when the path names one, else index.html for the hash router.

    A file with the builder's hash in its name never changes: it is immutable for a year. The rest (the favicon) is
    revalidated like the shell.
    """
    rel = request.path_params.get("path", "")
    if rel:
        f = (DIST / rel).resolve()
        if f.is_relative_to(DIST.resolve()) and f.is_file():
            return FileResponse(f, headers={"Cache-Control": IMMUTABLE if HASHED.search(f.name) else "no-cache"})
    page = DIST / "index.html"
    if not page.is_file():
        return PlainTextResponse(NO_BUILD, status_code=503)
    await run_in_threadpool(build.ensure)
    doc = _shell(page.read_text(), version())
    etag = '"' + hashlib.md5(doc.encode(), usedforsecurity=False).hexdigest() + '"'
    # The shell is never cached: a new build's hashed files and a new bundle version are picked up on the next load.
    headers = {"Cache-Control": "no-cache", "ETag": etag}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return HTMLResponse(doc, headers=headers)


# Runs in the shell before the app: it starts the first content reads at once, beside main.js, instead of one round
# trip after another (shell → main.js → library → timeline → stops). The app's fetches pick up the preloads: the same
# URL, the same mode. `S` is the stop ids the page reads; `V` the bundle version. `#/` opens the new version (trane-a123),
# which reads none of the legacy files: only an old link `#/?p=<panes>` still means the page.
PRELOAD = r"""<meta name="trane-v" content="%(v)s"><script>(function(){var V="%(v)s",S=%(stops)s,h=location.hash,u=["library.json"],m;
if((m=/^#\/album\/([^/?]+)/.exec(h)))u.push("record/"+m[1]+".json");
else if(/^#\/?(stops\b|\?(.*&)?p=[^&])/.test(h)){u.push("timeline.json","landing.json");S.forEach(function(i){u.push("stop/"+i+".json")})}
else if(/^#\/threads\b/.test(h))u.push("timeline.json","landing.json");
else if(/^#\/about\b/.test(h))u.push("timeline.json","landing.json","about.json");
u.forEach(function(p){var l=document.createElement("link");l.rel="preload";l.as="fetch";l.crossOrigin="anonymous";l.href="/content/"+p+"?v="+V;document.head.appendChild(l)})})()</script>"""


def _shell(html: str, v: str) -> str:
    stops = sorted(p.stem for p in (build.BUILD / "stop").glob("*.json"))
    return html.replace("</head>", PRELOAD % {"v": v, "stops": json.dumps(stops)} + "</head>", 1)


@contextlib.asynccontextmanager
async def lifespan(app):
    # Parse everything once, then make sure the bundle is there and current: a deploy that forgot the build step
    # costs a couple of seconds here, not a 404 at `/content/`.
    await run_in_threadpool(content.warm)
    await run_in_threadpool(build.ensure)
    homelink.FORWARDER.start()
    homelink.FORWARDER.poke()
    yield
    await homelink.FORWARDER.stop()


# Responses of 1 KB and more go out gzipped. Starlette skips audio, images and the Ask event stream by itself.
# Level 6 packs the timeline as tightly as level 9 in two thirds of the time.
app = Starlette(
    lifespan=lifespan,
    # The gate is outermost: without a session nothing below it runs (trane/login.py).
    middleware=[Middleware(login.Gate), Middleware(GZipMiddleware, minimum_size=1024, compresslevel=6)],
    routes=[
        Route("/login", login.login_page),
        Route("/login", login.login_post, methods=["POST"]),
        Route("/logout", login.logout),
        Route("/api/me", login.me),
        Route("/content/v2/{path:path}", content_v2_file),
        Route("/content/{path:path}", content_file),
        Route("/api/analysis/{album}/{track}", analysis),
        Route("/api/evidence/{album}/{track}", evidence),
        Route("/api/edit/{album}/{track}/{item}", edit, methods=["POST"]),
        Route("/api/owned", owned),
        Route("/api/cover/{record}", cover),
        Route("/api/mark/{kind}/{id:path}", mark, methods=["POST", "DELETE"]),
        Route("/api/play", play, methods=["POST"]),
        Route("/api/library/search", library_search),
        Route("/api/library/album/{id}", library_album),
        Route("/api/library/cover/{id}", library_cover),
        Route("/api/library/ingest", library_ingest, methods=["POST"]),
        Route("/api/library/ingest/{id:int}", library_ingest_status),
        Route("/api/library/ingest/{id:int}/events", library_ingest_events),
        Route("/api/library/ingests", library_ingests),
        Route("/api/ask", ask, methods=["POST"]),
        Route("/api/ask/{run}", ask_stream),
        Route("/audio/{album}/{track}", audio),
        Route("/downloads", downloads),
        Route("/{path:path}", index),
    ]
)


def main():
    import uvicorn

    uvicorn.run(app, host=os.environ.get("TRANE_HOST", "0.0.0.0"), port=int(os.environ.get("TRANE_PORT", "7070")))


if __name__ == "__main__":
    main()
