"""Tiny Starlette app: JSON API over the content, audio streaming, static frontend.

A handler that reads the content tree is a plain `def`: Starlette runs it in its threadpool, so one parse never
holds the event loop and requests run side by side. Only the Ask routes and the app shell stay `async def`.
"""

import asyncio
import contextlib
import datetime
import json
import os
import time
import uuid

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.middleware.gzip import GZipMiddleware
from starlette.responses import FileResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response, StreamingResponse
from starlette.routing import Route

from trane import content, covers
from trane.ask import agent as ask_agent, index as ask_index
from trane.analyze import OUT as ANALYSIS
from trane.evidence.core import EVIDENCE, slim
from trane.content import (
    MUSIC_ROOT,
    ROOT,
    concept_uses,
    literature_notes,
    load_albums,
    load_literature,
    load_records,
    load_threads,
    load_trace,
    load_yaml,
    mark_heard,
    music_folders,
    record_folder,
    save_override,
    stop_id,
    timeline,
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


def library(request):
    albums = [
        {k: a[k] for k in ("id", "title", "artist", "year", "companion", "blurb", "record") if k in a}
        | {"tracks": [{"id": t["id"], "title": t["title"]} for t in a["tracks"]]}
        for a in load_albums().values()
    ]
    return JSONResponse(
        {
            "albums": albums,
            "concepts": load_yaml("concepts.yaml"),
            "pairings": load_yaml("pairings.yaml"),
            "threads": load_threads(),
        }
    )


def album(request):
    a = _album(request.path_params["album"])
    a.pop("allTracks", None)
    a["literature"] = load_literature(a["id"])
    records = load_records()
    record = next((r for r in records if r["id"] == a["record"]), None)
    a["stop"] = stop_id(record, records) if record else None
    for t in a["tracks"]:
        t["notes"] = sorted(t["notes"] + literature_notes(a["literature"], t["id"]), key=lambda n: (n.get("t", 0), n.get("kind") == "literature"))
    return JSONResponse(a)


def analysis(request):
    p = ANALYSIS / request.path_params["album"] / f"{request.path_params['track']}.json"
    if not p.exists():
        raise HTTPException(404, "not analyzed yet — run `uv run python -m trane.analyze`")
    return FileResponse(p, media_type="application/json")


def evidence(request):
    a = _album(request.path_params["album"])
    t = _track(a, request.path_params["track"])
    data = slim(EVIDENCE / a["id"] / t["id"])
    if data is None:
        raise HTTPException(404, "no evidence yet — run `uv run python -m trane.evidence`")
    return JSONResponse(data)


def audio(request):
    a = _album(request.path_params["album"])
    t = _track(a, request.path_params["track"])
    path = MUSIC_ROOT / a["dir"] / t["file"]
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
    return JSONResponse({"ok": True, "saved": fields})


def owned(request):
    return JSONResponse({"folders": music_folders()})


def timeline_(request):
    return JSONResponse(timeline())


def heard(request):
    """The player calls this when a full track ends. It marks the track and its album's record. The trace keeps the first date.

    The path without a track marks the record only. A browser that still runs an older page posts it.
    """
    album_id, track_id = request.path_params["album"], request.path_params.get("track")
    albums = load_albums()
    record = next((r for r in load_records() if r["album"] == album_id), None)
    if album_id not in albums or (track_id is None and record is None):
        raise HTTPException(404)
    if track_id is not None:
        _track(albums[album_id], track_id)
    key = f"{album_id}/{track_id}" if track_id else None
    data = mark_heard(record["id"] if record else None, datetime.date.today().isoformat(), key)
    return JSONResponse({"record": record["id"] if record else None, "heard": data["records"].get(record["id"]) if record else None,
                         "track": key, "trackHeard": data["tracks"].get(key) if key else None})


def trace(request):
    return JSONResponse(load_trace())


def concept(request):
    concepts = load_yaml("concepts.yaml", []) or []
    c = next((x for x in concepts if x["id"] == request.path_params["concept"]), None)
    if c is None:
        raise HTTPException(404)
    return JSONResponse({"concept": c} | concept_uses(c["id"]))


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
    """The app: a built file when the path names one, else index.html for the hash router."""
    rel = request.path_params.get("path", "")
    if rel:
        f = (DIST / rel).resolve()
        if f.is_relative_to(DIST.resolve()) and f.is_file():
            return FileResponse(f)
    page = DIST / "index.html"
    if not page.is_file():
        return PlainTextResponse(NO_BUILD, status_code=503)
    # The shell is never cached: a new build's hashed files are picked up on the next load.
    return FileResponse(page, headers={"Cache-Control": "no-cache"})


@contextlib.asynccontextmanager
async def lifespan(app):
    await run_in_threadpool(content.warm)
    yield


# Responses of 1 KB and more go out gzipped. Starlette skips audio, images and the Ask event stream by itself.
# Level 6 packs the timeline as tightly as level 9 in two thirds of the time.
app = Starlette(
    lifespan=lifespan,
    middleware=[Middleware(GZipMiddleware, minimum_size=1024, compresslevel=6)],
    routes=[
        Route("/api/library", library),
        Route("/api/album/{album}", album),
        Route("/api/analysis/{album}/{track}", analysis),
        Route("/api/evidence/{album}/{track}", evidence),
        Route("/api/edit/{album}/{track}/{item}", edit, methods=["POST"]),
        Route("/api/owned", owned),
        Route("/api/timeline", timeline_),
        Route("/api/cover/{record}", cover),
        Route("/api/heard/{album}", heard, methods=["POST"]),
        Route("/api/heard/{album}/{track}", heard, methods=["POST"]),
        Route("/api/trace", trace),
        Route("/api/concept/{concept}", concept),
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
