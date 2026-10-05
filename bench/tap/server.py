"""Tap page for ear truth. Serves the audio, a calibration click track, and A/B click clips.

Run from bench/: uv run python tap/server.py [port]
Taps are saved to bench/truth/taps/<task>.json.
"""

import io
import json
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf
import uvicorn
from starlette.applications import Starlette
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Route

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import SR, TRUTH, audio_path, load_audio, load_truth, track  # noqa: E402

HERE = Path(__file__).resolve().parent
TAPS = TRUTH / "taps"

# A/B windows: the two datasets disagree on bar 1 in St. Thomas.
# "wjazzd" = WJazzD's bar 1. "jaah" = JAAH's own bar 1, before any correction.
AB = {
    "st-thomas-1": {"track": "st-thomas", "from": 54.7, "to": 80.0},
    "st-thomas-2": {"track": "st-thomas", "from": 232.8, "to": 258.0},
}


def _click(sr, freq, dur=0.04):
    t = np.arange(int(dur * sr)) / sr
    return np.sin(2 * np.pi * freq * t) * np.exp(-t * 60)


def _wav(y, sr):
    buf = io.BytesIO()
    sf.write(buf, y, sr, format="WAV", subtype="PCM_16")
    return Response(buf.getvalue(), media_type="audio/wav")


def _ab_bars(key: str, which: str) -> list[float]:
    import truth as T

    w = AB[key]
    tr = load_truth(w["track"])
    if which == "wjazzd":
        bars = [b for b in tr["downbeats"]]
    else:
        # JAAH's own phase: the calibrated JAAH beats, bars counted as JAAH counts them.
        jm = tr["maps"]["jaah"]
        d = T.read_json(T.JAAH / "annotations" / f"{track(w['track'])['jaah']}.json")
        bars = T.jaah_truth(d, jm["a"], jm["b"])["downbeats"]
    return [b for b in bars if w["from"] <= b <= w["to"]]


async def page(request):
    return FileResponse(HERE / "index.html")


async def audio(request):
    return FileResponse(audio_path(track(request.path_params["tid"])), media_type="audio/mpeg")


async def calib(request):
    """20 s of clicks at 100 bpm, from 2 s. The page knows the click times."""
    sr = 22050
    y = np.zeros(22 * sr)
    c = _click(sr, 1500)
    for k in range(33):
        i = int((2 + k * 0.6) * sr)
        y[i : i + len(c)] += 0.6 * c
    return _wav(y, sr)


async def ab(request):
    key, which = request.path_params["key"], request.path_params["which"]
    w = AB[key]
    y = load_audio(track(w["track"]))
    seg = y[int(w["from"] * SR) : int(w["to"] * SR)].copy()
    seg /= np.abs(seg).max() + 1e-9
    c = _click(SR, 2000)
    for b in _ab_bars(key, which):
        i = int((b - w["from"]) * SR)
        seg[i : i + len(c)] += 0.5 * c[: len(seg) - i]
    return _wav(0.8 * seg / (np.abs(seg).max() + 1e-9), SR)


async def save(request):
    task = request.path_params["task"]
    body = await request.json()
    body["saved_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    TAPS.mkdir(parents=True, exist_ok=True)
    (TAPS / f"{task}.json").write_text(json.dumps(body, indent=1))
    return JSONResponse({"ok": True})


async def load(request):
    p = TAPS / f"{request.path_params['task']}.json"
    return JSONResponse(json.loads(p.read_text()) if p.exists() else {})


app = Starlette(routes=[
    Route("/", page),
    Route("/audio/{tid}", audio),
    Route("/calib.wav", calib),
    Route("/ab/{key}/{which}.wav", ab),
    Route("/api/taps/{task}", save, methods=["POST"]),
    Route("/api/taps/{task}", load),
])

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=int(sys.argv[1]) if len(sys.argv) > 1 else 7171)
