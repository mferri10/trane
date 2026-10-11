"""Tiny Starlette app: JSON API over the content, audio streaming, static frontend."""

import datetime
import json
import os

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.responses import FileResponse, JSONResponse, RedirectResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from trane import covers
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


async def library(request):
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


async def album(request):
    a = _album(request.path_params["album"])
    a.pop("allTracks", None)
    a["literature"] = load_literature(a["id"])
    records = load_records()
    record = next((r for r in records if r["id"] == a["record"]), None)
    a["stop"] = stop_id(record, records) if record else None
    for t in a["tracks"]:
        t["notes"] = sorted(t["notes"] + literature_notes(a["literature"], t["id"]), key=lambda n: (n.get("t", 0), n.get("kind") == "literature"))
    return JSONResponse(a)


async def analysis(request):
    p = ANALYSIS / request.path_params["album"] / f"{request.path_params['track']}.json"
    if not p.exists():
        raise HTTPException(404, "not analyzed yet — run `uv run python -m trane.analyze`")
    return FileResponse(p, media_type="application/json")


async def evidence(request):
    a = _album(request.path_params["album"])
    t = _track(a, request.path_params["track"])
    data = slim(EVIDENCE / a["id"] / t["id"])
    if data is None:
        raise HTTPException(404, "no evidence yet — run `uv run python -m trane.evidence`")
    return JSONResponse(data)


async def audio(request):
    a = _album(request.path_params["album"])
    t = _track(a, request.path_params["track"])
    path = MUSIC_ROOT / a["dir"] / t["file"]
    return FileResponse(path, media_type=AUDIO_TYPES.get(path.suffix.lower(), "application/octet-stream"))


async def edit(request):
    body = await request.json()
    a = _album(request.path_params["album"])
    t = _track(a, request.path_params["track"])
    item_id = request.path_params["item"]
    items = t["notes"] + t["sections"] + t["form"]
    if not any(i["id"] == item_id for i in items):
        raise HTTPException(404)
    fields = {k: float(v) for k, v in body.items() if k in EDITABLE}
    save_override(f"{a['id']}/{t['id']}/{item_id}", fields)
    return JSONResponse({"ok": True, "saved": fields})


async def owned(request):
    return JSONResponse({"folders": music_folders()})


async def timeline_(request):
    return JSONResponse(timeline())


async def heard(request):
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


async def trace(request):
    return JSONResponse(load_trace())


async def concept(request):
    concepts = load_yaml("concepts.yaml", []) or []
    c = next((x for x in concepts if x["id"] == request.path_params["concept"]), None)
    if c is None:
        raise HTTPException(404)
    return JSONResponse({"concept": c} | concept_uses(c["id"]))


async def cover(request):
    record = next((r for r in load_records() if r["id"] == request.path_params["record"]), None)
    if record is None:
        raise HTTPException(404)
    albums = load_albums()
    if record["album"] in albums:
        folder = MUSIC_ROOT / albums[record["album"]]["dir"]
    else:
        name = record_folder(record, music_folders())
        folder = MUSIC_ROOT / name if name else None
    found = await run_in_threadpool(covers.cover, record, folder)
    if found is None:
        return Response(covers.placeholder(record), media_type="image/svg+xml", headers={"Cache-Control": "no-cache"})
    data, kind = found
    return Response(data, media_type=kind, headers={"Cache-Control": "max-age=86400"})


async def downloads(request):
    return RedirectResponse("/#/", status_code=301)


async def index(request):
    return FileResponse(ROOT / "web" / "index.html")


app = Starlette(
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
        Route("/audio/{album}/{track}", audio),
        Route("/downloads", downloads),
        Mount("/static", StaticFiles(directory=ROOT / "web")),
        Route("/{path:path}", index),
    ]
)


def main():
    import uvicorn

    uvicorn.run(app, host=os.environ.get("TRANE_HOST", "0.0.0.0"), port=int(os.environ.get("TRANE_PORT", "7070")))


if __name__ == "__main__":
    main()
