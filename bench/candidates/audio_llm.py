"""Audio language models as a second ear, through OpenRouter.

Run from bench/: OPENROUTER_API_KEY=… uv run python candidates/audio_llm.py {clip|full} [model ...]

clip: three 60 s windows per track, each around a known change of leader. Scored here,
      into data/bench/llm/clip_results.json.
clipdigest: the same clips, plus the text digest of the local evidence (candidates/sheets.py).
full: the whole track. The model returns a section map. Written to pred/llm-<model>/ and
      scored by score.py like any other candidate.

A ledger (data/bench/llm/spend.jsonl) records the cost of every call. The run stops before
the total passes CAP_USD. Clips and tracks are encoded as 64 kb/s mono mp3.
"""

import base64
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import httpx
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import DATA, PRED, audio_path, load_truth, tracks, write_json  # noqa: E402

MODELS = ["qwen/qwen3.8-omni-flash", "google/gemini-3.8-flash"]
LLM = DATA / "llm"
LEDGER = LLM / "spend.jsonl"
CAP_USD = 4.5
LEADS = ["head", "sax", "trumpet", "piano", "bass", "drums", "trade", "collective"]

CLIP_PROMPT = """You hear a {dur:.0f}-second excerpt of a jazz recording ("{title}").
Answer only with one JSON object, no prose:
{{
 "instruments": [instruments you hear anywhere in the excerpt],
 "lead_changes": [{{"t": seconds from the excerpt start, "lead": one of {leads}}}],
 "tempo_bpm": the quarter-note tempo,
 "feel": "swing" | "latin" | "straight" | "ballad" | "free",
 "pulse": "steady" | "rubato" | "free",
 "chorus_starts": [seconds from the excerpt start where bar 1 of a chorus falls]
}}
"lead" is who carries the music: "head" when the band plays the composed theme together,
otherwise the soloist. The first lead_changes entry has t = 0 and names who leads at the start.
Give times with one decimal. Report only what you hear."""

FULL_PROMPT = """You hear a complete jazz recording ("{title}", {dur:.0f} seconds).
Answer only with one JSON object, no prose:
{{
 "sections": [{{"start": seconds, "lead": one of {leads}}}],
 "form": the chorus form, for example "12-bar blues", "32-bar AABA", "16-bar", "modal AABA", "free",
 "tempo_bpm": the quarter-note tempo,
 "chorus_starts": [seconds where bar 1 of each chorus falls, for the whole track]
}}
A section is a span with one leader. "lead" is "head" when the band plays the composed theme
together, otherwise the soloist. Start the first section at 0. Give times with one decimal."""

TITLES = {"blue-7": "Blue 7, Sonny Rollins, 1956", "st-thomas": "St. Thomas, Sonny Rollins, 1956",
          "so-what": "So What, Miles Davis, 1959", "giant-steps": "Giant Steps, John Coltrane, 1959",
          "mr-pc": "Mr. P.C., John Coltrane, 1959", "ghosts": "Ghosts: First Variation, Albert Ayler, 1964",
          "brilliant-corners": "Brilliant Corners, Thelonious Monk, 1956"}


def spent() -> float:
    if not LEDGER.exists():
        return 0.0
    return sum(json.loads(l).get("cost") or 0 for l in LEDGER.read_text().splitlines() if l.strip())


def encode(src: Path, start: float | None = None, dur: float | None = None) -> str:
    cmd = ["ffmpeg", "-v", "error"]
    if start is not None:
        cmd += ["-ss", f"{start:.2f}", "-t", f"{dur:.2f}"]
    cmd += ["-i", str(src), "-vn", "-map_metadata", "-1", "-ac", "1", "-b:a", "64k", "-f", "mp3", "-"]
    return base64.b64encode(subprocess.run(cmd, check=True, capture_output=True).stdout).decode()


def ask(model: str, prompt: str, b64: str, tag: str) -> dict:
    if spent() >= CAP_USD:
        raise SystemExit(f"spend cap reached: {spent():.3f} USD")
    body = {"model": model, "usage": {"include": True}, "temperature": 0,
            "messages": [{"role": "user", "content": [
                {"type": "text", "text": prompt},
                {"type": "input_audio", "input_audio": {"data": b64, "format": "mp3"}}]}]}
    t0 = time.time()
    r = httpx.post("https://openrouter.ai/api/v1/chat/completions", json=body, timeout=600,
                   headers={"Authorization": f"Bearer {os.environ['OPENROUTER_API_KEY']}"})
    j = r.json()
    secs = round(time.time() - t0, 1)
    u = j.get("usage", {})
    LLM.mkdir(parents=True, exist_ok=True)
    with LEDGER.open("a") as fh:
        fh.write(json.dumps({"model": model, "tag": tag, "cost": u.get("cost"), "secs": secs,
                             "prompt_tokens": u.get("prompt_tokens"), "completion_tokens": u.get("completion_tokens")}) + "\n")
    if "choices" not in j:
        return {"error": json.dumps(j.get("error", j))[:300], "secs": secs}
    text = j["choices"][0]["message"]["content"] or ""
    m = re.search(r"\{.*\}", text, re.S)
    try:
        ans = json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        ans = {}
    return {"answer": ans, "raw": text, "secs": secs, "cost": u.get("cost")}


def short(model: str) -> str:
    return model.split("/")[1]


# ---------------------------------------------------------------- clips

def windows(tr: dict) -> list[tuple[float, float]]:
    """Three 60 s windows, each starting 20 s before a change of leader, spread over the track."""
    bounds = []
    prev = None
    for s in tr["sections"]:
        if s["kind"] != prev and s["start"] > 25 and s["start"] < tr["duration"] - 45:
            if not any(a <= s["start"] <= b for a, b in tr.get("disputed", [])):
                bounds.append(s["start"])
        prev = s["kind"]
    if len(bounds) > 3:
        bounds = [bounds[i] for i in np.linspace(0, len(bounds) - 1, 3).round().astype(int)]
    return [(round(b - 20, 1), 60.0) for b in bounds]


def kind_at(secs, t):
    k = None
    for s in secs:
        if s["start"] <= t:
            k = s.get("kind") or s.get("lead")
    return k


def score_clip(tr: dict, start: float, dur: float, ans: dict) -> dict:
    out = {}
    lc = sorted([c for c in ans.get("lead_changes", []) if isinstance(c, dict) and "t" in c],
                key=lambda c: float(c["t"]))
    pred = [{"start": start + float(c["t"]), "kind": str(c.get("lead", "")).lower()} for c in lc]
    grid = np.arange(start + 0.5, start + dur, 1.0)
    grid = [g for g in grid if not any(a <= g <= b for a, b in tr.get("disputed", []))]
    if pred and grid:
        out["who_acc"] = float(np.mean([kind_at(tr["sections"], g) == kind_at(pred, g) for g in grid]))
    tb = [s["start"] for s in tr["sections"] if start + 1 < s["start"] < start + dur - 1]
    pb = [p["start"] for p in pred if start + 1 < p["start"] < start + dur - 1]
    if tb:
        err = [min([abs(p - b) for p in pb] or [99]) for b in tb]
        out["change_err_s"] = float(np.median(err))
        out["change_hit3s"] = float(np.mean([e <= 3 for e in err]))
    out["false_changes"] = sum(1 for p in pb if all(abs(p - b) > 3 for b in tb))
    beats = np.array([b for b in tr.get("beats", []) if start <= b <= start + dur])
    if len(beats) > 8 and ans.get("tempo_bpm"):
        true_bpm = 60 / float(np.median(np.diff(beats)))
        est = float(ans["tempo_bpm"])
        out["tempo_true"] = round(true_bpm, 1)
        out["tempo_est"] = est
        out["tempo_ok"] = abs(est - true_bpm) / true_bpm <= 0.08
        out["tempo_ok_octave"] = any(abs(est * k - true_bpm) / true_bpm <= 0.08 for k in (0.5, 1, 2))
        cs = np.array([c for c in tr.get("chorus_starts", []) if start <= c <= start + dur])
        pc = [start + float(c) for c in ans.get("chorus_starts", []) if isinstance(c, (int, float))]
        if len(cs):
            ibi = float(np.median(np.diff(beats)))
            out["bar1_hit"] = float(np.mean([min([abs(p - c) for p in pc] or [99]) <= ibi / 2 for c in cs]))
    return out


DIGEST_NOTE = """

Below is a machine digest of the same excerpt from local analysis (separated stems, beat_this
beats and bars, bass-stem notes). Its times are TRACK seconds; the excerpt starts at track second
{start:.1f}, so subtract {start:.1f} to get excerpt seconds. Use it with what you hear. Answer in
excerpt seconds, as asked above.

{digest}"""


def run_clips(models, digest=False):
    res_path = LLM / "clip_results.json"
    res = json.loads(res_path.read_text()) if res_path.exists() else {}
    for t in tracks():
        try:
            tr = load_truth(t["id"])
        except FileNotFoundError:
            continue
        for start, dur in windows(tr):
            b64 = encode(audio_path(t), start, dur)
            prompt = CLIP_PROMPT.format(dur=dur, title=TITLES[t["id"]], leads=LEADS)
            if digest:
                dg = DATA / "sheets" / t["id"] / f"{start:.1f}.txt"
                if not dg.exists():
                    continue
                prompt += DIGEST_NOTE.format(start=start, digest=dg.read_text())
            for m in models:
                key = f"{short(m)}{'+digest' if digest else ''}|{t['id']}|{start}"
                if key in res and "answer" in res[key]:
                    continue
                r = ask(m, prompt, b64, f"clip {t['id']} {start}")
                if "answer" in r:
                    r["score"] = score_clip(tr, start, dur, r["answer"])
                res[key] = r
                write_json(res_path, res)
                print(key, r.get("score") or r.get("error"), flush=True)
    print(f"spent so far: {spent():.3f} USD")


# ---------------------------------------------------------------- full tracks

def run_full(models):
    for t in tracks():
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                    str(audio_path(t))], capture_output=True, text=True).stdout)
        b64 = encode(audio_path(t))
        prompt = FULL_PROMPT.format(dur=dur, title=TITLES[t["id"]], leads=LEADS)
        for m in models:
            dest = PRED / f"llm-{short(m)}" / f"{t['id']}.json"
            if dest.exists():
                continue
            r = ask(m, prompt, b64, f"full {t['id']}")
            a = r.get("answer", {})
            secs = [{"start": float(s["start"]), "kind": str(s.get("lead", "")).lower()}
                    for s in a.get("sections", []) if isinstance(s, dict) and "start" in s]
            write_json(dest, {
                "sections": secs,
                "chorus_starts": [float(c) for c in a.get("chorus_starts", []) if isinstance(c, (int, float))],
                "tempo": a.get("tempo_bpm"), "form": a.get("form"),
                "runtime_s": r.get("secs"), "cost_usd": r.get("cost"), "raw": r.get("raw") or r.get("error"),
            })
            print(f"{short(m)} {t['id']}: {len(secs)} sections, {r.get('secs')}s, {r.get('cost')} USD", flush=True)
    print(f"spent so far: {spent():.3f} USD")


if __name__ == "__main__":
    mode, models = sys.argv[1], sys.argv[2:] or MODELS
    {"clip": run_clips, "full": run_full, "clipdigest": lambda ms: run_clips(ms, digest=True)}[mode](models)
