"""Tiny Starlette app: JSON API over the content, audio streaming, static frontend."""

import json
import os

from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from trane.analyze import OUT as ANALYSIS
from trane.content import MUSIC_ROOT, ROOT, load_albums, load_yaml, save_override

EDITABLE = {"t", "start", "anchor", "beatsPerBar"}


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
        {k: a[k] for k in ("id", "title", "artist", "year", "companion", "blurb") if k in a}
        | {"tracks": [{"id": t["id"], "title": t["title"]} for t in a["tracks"]]}
        for a in load_albums().values()
    ]
    return JSONResponse(
        {
            "albums": albums,
            "concepts": load_yaml("concepts.yaml"),
            "pairings": load_yaml("pairings.yaml"),
        }
    )


async def album(request):
    a = _album(request.path_params["album"])
    a.pop("allTracks", None)
    return JSONResponse(a)


async def analysis(request):
    p = ANALYSIS / request.path_params["album"] / f"{request.path_params['track']}.json"
    if not p.exists():
        raise HTTPException(404, "not analyzed yet — run `uv run python -m trane.analyze`")
    return FileResponse(p, media_type="application/json")


async def audio(request):
    a = _album(request.path_params["album"])
    t = _track(a, request.path_params["track"])
    path = MUSIC_ROOT / a["dir"] / t["file"]
    return FileResponse(path, media_type="audio/mpeg")


async def edit(request):
    body = await request.json()
    a = _album(request.path_params["album"])
    t = _track(a, request.path_params["track"])
    item_id = request.path_params["item"]
    items = t["notes"] + t["sections"] + ([t["form"]] if t.get("form") else [])
    if not any(i["id"] == item_id for i in items):
        raise HTTPException(404)
    fields = {k: float(v) for k, v in body.items() if k in EDITABLE}
    save_override(f"{a['id']}/{t['id']}/{item_id}", fields)
    return JSONResponse({"ok": True, "saved": fields})


async def owned(request):
    folders = sorted(p.name for p in MUSIC_ROOT.iterdir() if p.is_dir())
    return JSONResponse({"folders": folders})


async def downloads(request):
    return FileResponse(ROOT / "web" / "downloads.html")


async def index(request):
    return FileResponse(ROOT / "web" / "index.html")


app = Starlette(
    routes=[
        Route("/api/library", library),
        Route("/api/album/{album}", album),
        Route("/api/analysis/{album}/{track}", analysis),
        Route("/api/edit/{album}/{track}/{item}", edit, methods=["POST"]),
        Route("/api/owned", owned),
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
